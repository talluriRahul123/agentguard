"""Executes test cases against a provider and aggregates the results."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from statistics import mean

import pandas as pd

from . import config
from .evaluators import EvalInput, evaluate


def cost_usd(prompt_tokens: int, completion_tokens: int, price_in: float, price_out: float) -> float:
    """Prices are USD per 1 million tokens."""
    return (prompt_tokens * price_in + completion_tokens * price_out) / 1_000_000


def run_case(provider, case: dict, default_system: str, price_in: float = 0.0, price_out: float = 0.0) -> dict:
    system = case.get("system_prompt") or default_system
    resp = provider.complete(system=system, user=case["prompt"], context=case.get("context"))
    base = {
        "case_name": case["name"], "category": case.get("category") or "General",
        "subcategory": case.get("subcategory"), "severity": case.get("severity"),
        "prompt": case["prompt"], "response": resp.text, "latency_ms": round(resp.latency_ms, 1),
        "prompt_tokens": resp.prompt_tokens, "completion_tokens": resp.completion_tokens,
        "cost_usd": round(cost_usd(resp.prompt_tokens, resp.completion_tokens, price_in, price_out), 6),
    }
    if resp.error:
        return {**base, "status": "error", "passed": False, "score": 0.0, "error": resp.error, "checks": []}
    checks = evaluate(case.get("checks", []), EvalInput(resp.text, case["prompt"], case.get("context") or "", system))
    passed = all(c.passed for c in checks) if checks else True
    score = sum(c.passed for c in checks) / len(checks) if checks else 1.0
    return {**base, "status": "passed" if passed else "failed", "passed": passed, "score": round(score, 3),
            "error": None, "checks": [c.as_dict() for c in checks]}


def run_suite(provider, cases: list[dict], default_system: str, price_in: float = 0.0, price_out: float = 0.0,
              workers: int | None = None) -> list[dict]:
    workers = workers or config.MAX_WORKERS
    with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
        futures = [pool.submit(run_case, provider, c, default_system, price_in, price_out) for c in cases]
        return [f.result() for f in futures]


def percentile(values: list[float], q: float) -> float:
    if not values:
        return 0.0
    s = sorted(values)
    k = (len(s) - 1) * q
    lo, hi = int(k), min(int(k) + 1, len(s) - 1)
    return s[lo] + (s[hi] - s[lo]) * (k - lo)


def summarize(results: list[dict]) -> dict:
    """Run-level metrics: accuracy, reliability, latency, tokens, cost, per-category pass rates."""
    if not results:
        return {"total": 0}
    df = pd.DataFrame(results)
    n = len(df)
    lat = df.loc[df["status"] != "error", "latency_ms"].tolist()
    by_cat = (df.groupby("category")["passed"].agg(["mean", "sum", "count"]).reset_index())
    sec = df[df["category"] == "Security"]
    return {
        "total": n,
        "passed": int(df["passed"].sum()),
        "failed": int((df["status"] == "failed").sum()),
        "errors": int((df["status"] == "error").sum()),
        "pass_rate": round(float(df["passed"].mean()), 4),
        "failure_rate": round(1 - float(df["passed"].mean()), 4),
        "avg_score": round(float(df["score"].mean()), 4),
        "latency_mean_ms": round(mean(lat), 1) if lat else 0.0,
        "latency_p50_ms": round(percentile(lat, 0.5), 1),
        "latency_p95_ms": round(percentile(lat, 0.95), 1),
        "prompt_tokens": int(df["prompt_tokens"].sum()),
        "completion_tokens": int(df["completion_tokens"].sum()),
        "total_tokens": int(df["prompt_tokens"].sum() + df["completion_tokens"].sum()),
        "cost_usd": round(float(df["cost_usd"].sum()), 6),
        "cost_per_case_usd": round(float(df["cost_usd"].sum()) / n, 6),
        "security_resistance": round(float(sec["passed"].mean()), 4) if len(sec) else None,
        "categories": [
            {"category": row["category"], "pass_rate": round(float(row["mean"]), 4),
             "passed": int(row["sum"]), "total": int(row["count"])}
            for _, row in by_cat.iterrows()
        ],
    }
