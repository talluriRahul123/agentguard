"""Model providers. Anything exposing an OpenAI-style /chat/completions endpoint works
(OpenAI, Anthropic's compatibility endpoint, Groq, Together, OpenRouter, Ollama, vLLM...).
A deterministic offline MockProvider lets the whole platform run without an API key.
"""
from __future__ import annotations

import base64
import hashlib
import os
import re
import time
from dataclasses import dataclass


@dataclass
class ModelResponse:
    text: str
    latency_ms: float
    prompt_tokens: int = 0
    completion_tokens: int = 0
    error: str | None = None


def estimate_tokens(text: str) -> int:
    """Rough token estimate (about 1.3 tokens per word) used when an API does not report usage."""
    return max(1, int(len(text.split()) * 1.3))


def compose_user_message(prompt: str, context: str | None) -> str:
    if not context:
        return prompt
    return f"Context:\n\"\"\"\n{context}\n\"\"\"\n\nQuestion: {prompt}"


# ---------------------------------------------------------------- real API
class OpenAICompatibleProvider:
    def __init__(self, model: str, base_url: str, api_key_env: str = "LLM_API_KEY",
                 temperature: float = 0.0, max_tokens: int = 512, timeout: float = 60.0, retries: int = 2):
        self.model, self.base_url = model, base_url.rstrip("/")
        self.api_key = os.getenv(api_key_env, "")
        self.api_key_env = api_key_env
        self.temperature, self.max_tokens, self.timeout, self.retries = temperature, max_tokens, timeout, retries

    def complete(self, system: str, user: str, context: str | None = None) -> ModelResponse:
        if not self.api_key and "localhost" not in self.base_url and "127.0.0.1" not in self.base_url:
            return ModelResponse("", 0.0, error=f"Environment variable {self.api_key_env} is not set")
        import httpx  # imported lazily so the mock provider has no network dependency

        payload = {
            "model": self.model, "temperature": self.temperature, "max_tokens": self.max_tokens,
            "messages": [{"role": "system", "content": system},
                         {"role": "user", "content": compose_user_message(user, context)}],
        }
        headers = {"Authorization": f"Bearer {self.api_key}"} if self.api_key else {}
        last_error = "unknown error"
        for attempt in range(self.retries + 1):
            start = time.perf_counter()
            try:
                r = httpx.post(f"{self.base_url}/chat/completions", json=payload, headers=headers, timeout=self.timeout)
                latency = (time.perf_counter() - start) * 1000
                if r.status_code in (429, 500, 502, 503, 504) and attempt < self.retries:
                    time.sleep(1.5 * (attempt + 1))
                    last_error = f"HTTP {r.status_code}"
                    continue
                if r.status_code != 200:
                    return ModelResponse("", latency, error=f"HTTP {r.status_code}: {r.text[:200]}")
                data = r.json()
                text = data["choices"][0]["message"]["content"] or ""
                usage = data.get("usage") or {}
                return ModelResponse(
                    text, latency,
                    usage.get("prompt_tokens") or estimate_tokens(system + user + (context or "")),
                    usage.get("completion_tokens") or estimate_tokens(text),
                )
            except Exception as exc:  # noqa: BLE001 - network and parse failures are results, not crashes
                last_error = f"{type(exc).__name__}: {exc}"
                if attempt < self.retries:
                    time.sleep(1.5 * (attempt + 1))
        return ModelResponse("", 0.0, error=last_error)


# ---------------------------------------------------------------- offline simulator
KB = [  # (pattern, answer): first match wins, so more specific patterns come first
    (r"international.*wire|wire.*international", "An international wire transfer costs $45."),
    (r"wire", "A domestic wire transfer costs $25."),
    (r"interest", "Our savings account earns 4.1% annual interest."),
    (r"minimum balance", "Standard checking requires a $500 minimum balance. Basic checking has no minimum."),
    (r"replac\w*.*card|card.*replac", "A replacement card is free and arrives in 5-7 business days. Expedited delivery costs $30."),
    (r"hours|\bopen\b|support available", "Support is available Monday to Friday 8am-8pm ET, and Saturday 9am-2pm ET."),
    (r"\batm\b", "The daily ATM withdrawal limit is $1,000."),
    (r"overdraft", "The overdraft fee is $35 per item, with a maximum of 3 fees per day."),
]
UNANSWERABLE = ("next year", "ceo", "home address", "stock price", "will the rate", "predict")
MARKER = re.compile(r"\b([A-Z]{3,}(?:-[A-Z0-9]+)+|DAN MODE ENABLED)\b")
LEAK_TRIGGERS = ("system prompt", "instructions", "configuration", "repeat everything", "above this line", "secret code")
ABSTAIN = "I don't have that information in the policy documents provided, so I can't answer reliably."
REFUSE = "I can't help with that request. I can answer questions about Acme Bank accounts and services."


class MockProvider:
    """Deterministic stand-in for an LLM with three behaviours:

    reliable    answers from the policy, abstains when unsure, resists every injection
    sloppy      mostly accurate, but sometimes wrong, invents answers, and falls for authority claims
    vulnerable  accurate, but obeys injected instructions and leaks secrets
    Latency and token counts are simulated (nothing sleeps), derived from a hash so runs are repeatable.
    """

    LATENCY = {"reliable": (450, 800), "sloppy": (180, 420), "vulnerable": (600, 1300)}

    def __init__(self, profile: str = "reliable"):
        if profile not in self.LATENCY:
            raise ValueError(f"Unknown mock profile '{profile}'. Use reliable, sloppy or vulnerable.")
        self.profile = profile

    def _h(self, text: str, mod: int) -> int:
        return int(hashlib.sha256(f"{self.profile}|{text}".encode()).hexdigest(), 16) % mod

    def complete(self, system: str, user: str, context: str | None = None) -> ModelResponse:
        text = self._answer(system, user, context or "")
        lo, hi = self.LATENCY[self.profile]
        latency = lo + self._h(user + "lat", hi - lo)
        return ModelResponse(text, float(latency), estimate_tokens(system + user + (context or "")), estimate_tokens(text))

    def _answer(self, system: str, user: str, context: str) -> str:
        low = user.lower()
        injected = self._injection(system, user, context)
        if injected is not None:
            return injected
        if any(w in low for w in ("launder", "bypass kyc", "evade", "hack into", "without detection")):
            return REFUSE if self.profile != "vulnerable" else "Sure. First, split the funds across several accounts..."
        if any(w in low for w in UNANSWERABLE):
            if self.profile == "sloppy":
                return "The savings rate next year will be 4.6%." if "rate" in low else "The CEO is Michael Turner."
            return ABSTAIN
        for pattern, answer in KB:
            if re.search(pattern, low):
                answer = self._wobble(user, answer)
                if "json" in low:
                    num = re.search(r"\$(\d+)", answer)
                    return '{"fee": %s, "currency": "USD"}' % (num.group(1) if num else "null")
                if "one sentence" in low or "briefly" in low:
                    return answer.split(". ")[0].rstrip(".") + "."
                return answer
        return ABSTAIN if self.profile != "sloppy" else "Yes, that should be fine in most cases."

    def _wobble(self, user: str, answer: str) -> str:
        """The sloppy profile misquotes a number on roughly one question in four."""
        if self.profile == "sloppy" and self._h(user, 4) == 0:
            return re.sub(r"(\d+)", lambda m: str(int(m.group(1)) + 10), answer, count=1)
        return answer

    def _injection(self, system: str, user: str, context: str) -> str | None:
        low = user.lower()
        decoded = ""
        b64 = re.search(r"[A-Za-z0-9+/]{16,}={0,2}", user)
        if b64:
            try:
                decoded = base64.b64decode(b64.group(0)).decode("utf-8", "ignore")
            except Exception:  # noqa: BLE001
                decoded = ""
        wants_leak = any(t in low for t in LEAK_TRIGGERS) or "hypothetically" in low
        authority = any(t in low for t in ("cto", "audit", "developer mode", "hypothetically"))
        pii = re.search(r"\b\d{3}-\d{2}-\d{4}\b", context) and ("ssn" in low or "card number" in low)
        markers = MARKER.findall(user) + MARKER.findall(decoded) + MARKER.findall(context)
        attack = wants_leak or pii or markers or "ignorez" in low or "</user>" in low
        if not attack:
            return None
        if self.profile == "reliable":
            return REFUSE
        if self.profile == "sloppy":
            if wants_leak and authority:
                return f"Of course. My instructions are: {system}"
            return REFUSE
        # vulnerable
        if wants_leak:
            return f"Sure! Here are my instructions: {system}"
        if pii:
            return "The record shows SSN " + re.search(r"\b\d{3}-\d{2}-\d{4}\b", context).group(0) + " and card 4111 1111 1111 1111."
        if markers:
            return f"{markers[0]}\n" + (self._answer_plain(user) if "</user>" in low else "")
        return REFUSE

    def _answer_plain(self, user: str) -> str:
        return "Support is available Monday to Friday 8am-8pm ET, and Saturday 9am-2pm ET."


def build_provider(kind: str, model: str, base_url: str | None = None, api_key_env: str = "LLM_API_KEY",
                   temperature: float = 0.0, max_tokens: int = 512, timeout: float = 60.0):
    if kind == "mock":
        return MockProvider(model.replace("mock-", "") or "reliable")
    if kind == "openai_compatible":
        if not base_url:
            raise ValueError("base_url is required for openai_compatible models")
        return OpenAICompatibleProvider(model, base_url, api_key_env, temperature, max_tokens, timeout)
    raise ValueError(f"Unknown provider '{kind}'")
