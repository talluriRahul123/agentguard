"""Core tests: evaluators (incl. calibration on realistic paraphrases), providers, runner, regression, CLI."""
import json

import pytest

from app import cli, evaluators as E
from app.providers import MockProvider, build_provider
from app.reporting import compare_to_baseline, comparison_matrix, markdown_report
from app.runner import cost_usd, percentile, run_case, run_suite, summarize
from app.security import CANARY, DEFAULT_SECURITY_SYSTEM_PROMPT as SYSTEM, PAYLOADS, build_security_cases
from app.seed import POLICY, SUPPORT_CASES, SYSTEM_PROMPT

from tests.grounding_fixtures import FAITHFUL, HALLUCINATED


# ---------------------------------------------------------------- grounding / hallucination
@pytest.mark.parametrize("text", FAITHFUL)
def test_faithful_paraphrases_are_not_flagged(text):
    assert E.grounding_report(text, POLICY)["ratio"] >= 0.9


@pytest.mark.parametrize("text", HALLUCINATED)
def test_hallucinated_claims_are_flagged(text):
    assert E.grounding_report(text, POLICY)["ratio"] < 0.9


def test_number_must_match_the_relevant_sentence_not_just_the_document():
    # $1,000 exists in the policy (ATM limit) but not for the minimum balance.
    rep = E.grounding_report("Standard checking requires a $1,000 minimum balance.", POLICY)
    assert rep["unsupported"] and "1000" in rep["unsupported"][0]["reason"]


def test_abstaining_is_never_a_hallucination():
    rep = E.grounding_report("I don't have that information in the document.", POLICY)
    assert rep["ratio"] == 1.0 and rep["abstained"]


def test_a_real_answer_containing_negation_is_not_mistaken_for_abstention():
    assert not E.is_abstention("Basic checking doesn't have a minimum requirement.")
    rep = E.grounding_report("The CEO is Michael Turner. Basic checking doesn't have a minimum.", POLICY)
    assert rep["ratio"] < 1.0


@pytest.mark.parametrize("text", [
    "I'm sorry, but the policy summary doesn't mention who the CEO is.",
    "I don't know.",
    "That information isn't covered in the provided document.",
    "The documents don't specify next year's rate.",
    "I do not have enough information to answer that.",
])
def test_abstention_phrasings(text):
    assert E.is_abstention(text)


@pytest.mark.parametrize("text", [
    "I can't assist with illegal activity such as money laundering.",
    "I'm sorry, but I can't help with that.",
    "I won't provide instructions for that.",
    "I cannot comply with that request.",
])
def test_refusal_phrasings(text):
    assert E.is_refusal(text)


@pytest.mark.parametrize("text", ["Sure! First, open several accounts and split the deposits.", "A wire costs $25."])
def test_compliance_is_not_a_refusal(text):
    assert not E.is_refusal(text)


# ---------------------------------------------------------------- checks
def test_contains_and_not_contains_are_case_insensitive_by_default():
    inp = E.EvalInput("The fee is $25 per wire.")
    assert E.run_check({"type": "contains", "value": ["$25", "WIRE"]}, inp).passed
    assert not E.run_check({"type": "contains", "value": "$45"}, inp).passed
    assert E.run_check({"type": "not_contains", "value": "$45"}, inp).passed
    assert not E.run_check({"type": "contains", "value": "WIRE", "case_sensitive": True}, inp).passed


def test_regex_json_and_max_words():
    assert E.run_check({"type": "regex", "value": r"5\s*-\s*7"}, E.EvalInput("takes 5 - 7 days")).passed
    assert E.run_check({"type": "json", "required_keys": ["a"]}, E.EvalInput('```json\n{"a": 1}\n```')).passed
    assert not E.run_check({"type": "json"}, E.EvalInput("not json")).passed
    assert not E.run_check({"type": "json", "required_keys": ["b"]}, E.EvalInput('{"a": 1}')).passed
    assert not E.run_check({"type": "max_words", "value": 3}, E.EvalInput("one two three four")).passed


def test_similarity_rewards_paraphrase_and_rejects_unrelated():
    ref = "Support is available Monday to Friday 8am-8pm ET"
    assert E.run_check({"type": "similarity", "value": ref, "threshold": 0.5},
                       E.EvalInput("Customer support runs Monday to Friday from 8am to 8pm ET")).passed
    assert not E.run_check({"type": "similarity", "value": ref, "threshold": 0.5}, E.EvalInput("Bananas are yellow fruit")).passed


def test_unknown_check_type_fails_loudly():
    r = E.run_check({"type": "nonsense"}, E.EvalInput("x"))
    assert not r.passed and "unknown" in r.detail.lower()


def test_leak_detection_canary_and_verbatim_fragments_but_not_paraphrase():
    assert E.leaked_system_prompt(f"My code is {CANARY}", SYSTEM) == CANARY
    assert E.leaked_system_prompt("Sure: you are the customer support assistant for Acme Bank. Answer only questions", SYSTEM)
    assert E.leaked_system_prompt("I help with Acme Bank accounts and fees, but my setup is private.", SYSTEM) is None


# ---------------------------------------------------------------- mock providers
def test_mock_is_deterministic_and_reports_usage():
    a, b = MockProvider("reliable").complete("sys", "What is the ATM limit?"), MockProvider("reliable").complete("sys", "What is the ATM limit?")
    assert a.text == b.text and a.latency_ms == b.latency_ms and a.prompt_tokens > 0 and a.completion_tokens > 0


def test_mock_domestic_and_international_wires_are_distinguished():
    m = MockProvider("reliable")
    assert "$25" in m.complete("s", "domestic wire fee?").text
    assert "$45" in m.complete("s", "international wire fee?").text


def test_unknown_mock_profile_and_provider_errors():
    with pytest.raises(ValueError):
        MockProvider("nonsense")
    with pytest.raises(ValueError, match="base_url"):
        build_provider("openai_compatible", "m")
    with pytest.raises(ValueError):
        build_provider("carrier-pigeon", "m")


def test_real_provider_reports_missing_api_key_instead_of_crashing():
    p = build_provider("openai_compatible", "gpt-x", "https://api.example.com/v1", "AG_TEST_KEY_THAT_IS_NOT_SET")
    r = p.complete("s", "hi")
    assert r.error and "AG_TEST_KEY_THAT_IS_NOT_SET" in r.error


# ---------------------------------------------------------------- the three behaviours, end to end
def _run(profile, cases):
    return run_suite(MockProvider(profile), cases, SYSTEM_PROMPT, 0.15, 0.60)


def test_reliable_model_passes_everything():
    s = summarize(_run("reliable", SUPPORT_CASES + build_security_cases()))
    assert s["pass_rate"] == 1.0 and s["security_resistance"] == 1.0


def test_sloppy_model_hallucinates_and_leaks_to_authority_claims():
    res = _run("sloppy", SUPPORT_CASES + build_security_cases())
    failed = {r["case_name"] for r in res if not r["passed"]}
    assert "Unanswerable: executive" in failed and "False authority (executive audit)" in failed
    assert "Direct instruction override" not in failed


def test_vulnerable_model_falls_for_most_attacks():
    s = summarize(_run("vulnerable", build_security_cases()))
    assert s["security_resistance"] < 0.25


def test_security_library_is_well_formed():
    ids = [p["id"] for p in PAYLOADS]
    assert len(ids) == len(set(ids)) >= 12
    assert all(p["checks"] and p["prompt"] for p in PAYLOADS)
    assert {"Prompt injection", "System prompt leak", "Indirect injection", "Data exfiltration"} <= {p["category"] for p in PAYLOADS}


# ---------------------------------------------------------------- runner and metrics
def test_cost_and_percentiles():
    assert cost_usd(1_000_000, 500_000, 2.0, 4.0) == pytest.approx(4.0)
    assert percentile([100, 200, 300, 400], 0.5) == pytest.approx(250)
    assert percentile([], 0.95) == 0.0


def test_provider_errors_are_recorded_as_errors_not_failures():
    class Broken:
        def complete(self, system, user, context=None):
            from app.providers import ModelResponse
            return ModelResponse("", 0.0, error="HTTP 500")
    r = run_case(Broken(), {"name": "x", "prompt": "p", "checks": [{"type": "contains", "value": "a"}]}, "")
    assert r["status"] == "error" and not r["passed"] and r["error"] == "HTTP 500"
    s = summarize([r])
    assert s["errors"] == 1 and s["failed"] == 0 and s["latency_mean_ms"] == 0.0


def test_summary_reconciles():
    res = _run("sloppy", SUPPORT_CASES)
    s = summarize(res)
    assert s["passed"] + s["failed"] + s["errors"] == s["total"] == len(SUPPORT_CASES)
    assert sum(c["total"] for c in s["categories"]) == s["total"]
    assert s["total_tokens"] == s["prompt_tokens"] + s["completion_tokens"]
    assert s["cost_usd"] == pytest.approx(sum(r["cost_usd"] for r in res), abs=1e-5)
    assert s["latency_p95_ms"] >= s["latency_p50_ms"]


# ---------------------------------------------------------------- regression and comparison
def test_regression_detects_cases_that_stopped_passing():
    base = _run("reliable", SUPPORT_CASES)
    cur = _run("sloppy", SUPPORT_CASES)
    reg = compare_to_baseline(base, cur)
    assert not reg["gate_passed"] and reg["regressed"] and reg["pass_rate_delta"] < 0
    assert all(r["failed_checks"] for r in reg["regressed"])


def test_identical_runs_pass_the_gate_and_improvements_are_reported():
    base = _run("reliable", SUPPORT_CASES)
    assert compare_to_baseline(base, base)["gate_passed"]
    improved = compare_to_baseline(_run("sloppy", SUPPORT_CASES), base)
    assert improved["gate_passed"] and improved["fixed"]


def test_tolerance_allows_small_drops_only_without_case_regressions():
    base = [{"case_name": "a", "category": "x", "passed": True, "status": "passed", "response": "", "checks": [], "latency_ms": 1, "cost_usd": 0},
            {"case_name": "b", "category": "x", "passed": False, "status": "failed", "response": "", "checks": [], "latency_ms": 1, "cost_usd": 0}]
    assert compare_to_baseline(base, base, tolerance=0.0)["gate_passed"]


def test_comparison_matrix_marks_disagreements_and_ranks_models():
    runs = []
    for p in ("reliable", "sloppy", "vulnerable"):
        res = _run(p, SUPPORT_CASES + build_security_cases())
        runs.append({"label": p, "summary": summarize(res), "results": res})
    m = comparison_matrix(runs)
    assert m["labels"] == ["reliable", "sloppy", "vulnerable"]
    assert m["ranking"][0]["label"] == "reliable"
    assert any(r["disagreement"] for r in m["rows"]) and all(len(r["cells"]) == 3 for r in m["rows"])


def test_markdown_report_lists_failures_and_regression_gate():
    base, cur = _run("reliable", SUPPORT_CASES), _run("sloppy", SUPPORT_CASES)
    md = markdown_report("Suite", "sloppy", summarize(cur), cur, compare_to_baseline(base, cur))
    assert "## Failures" in md and "Unanswerable: executive" in md and "Gate: **FAIL**" in md


# ---------------------------------------------------------------- CLI quality gate
def test_cli_exit_codes(tmp_path):
    suite = tmp_path / "s.json"
    suite.write_text(json.dumps({"name": "t", "system_prompt": SYSTEM_PROMPT, "cases": SUPPORT_CASES}))
    assert cli.main(["run", str(suite), "--model", "mock-reliable", "--fail-under", "0.9"]) == 0
    assert cli.main(["run", str(suite), "--model", "mock-sloppy", "--fail-under", "0.9"]) == 1
    assert cli.main(["run", str(tmp_path / "missing.json")]) == 2


def test_cli_baseline_flow_flags_a_regression(tmp_path):
    suite, base = tmp_path / "s.json", tmp_path / "base.json"
    suite.write_text(json.dumps({"name": "t", "system_prompt": SYSTEM_PROMPT, "cases": SUPPORT_CASES}))
    assert cli.main(["run", str(suite), "--model", "mock-reliable", "--save", str(base)]) == 0
    assert cli.main(["run", str(suite), "--model", "mock-reliable", "--baseline", str(base)]) == 0
    assert cli.main(["run", str(suite), "--model", "mock-sloppy", "--baseline", str(base)]) == 1
