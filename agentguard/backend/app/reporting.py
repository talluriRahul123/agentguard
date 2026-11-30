"""Regression comparison, multi-model comparison and markdown reports."""
from __future__ import annotations


def compare_to_baseline(baseline: list[dict], current: list[dict], tolerance: float = 0.0) -> dict:
    """Compare two runs of the same suite case by case.

    A run *regresses* when any case that passed in the baseline now fails, or when the overall
    pass rate drops by more than `tolerance`. Use `gate_passed` as a CI exit condition.
    """
    base = {r["case_name"]: r for r in baseline}
    cur = {r["case_name"]: r for r in current}
    regressed, fixed, still_failing, new_cases = [], [], [], []
    for name, now in cur.items():
        before = base.get(name)
        if before is None:
            new_cases.append(name)
        elif before["passed"] and not now["passed"]:
            regressed.append({"case": name, "category": now["category"], "was": before["response"], "now": now["response"],
                              "failed_checks": [c["detail"] for c in now["checks"] if not c["passed"]] or [now.get("error")]})
        elif not before["passed"] and now["passed"]:
            fixed.append(name)
        elif not now["passed"]:
            still_failing.append(name)
    removed = [n for n in base if n not in cur]

    def rate(rows):
        return sum(r["passed"] for r in rows) / len(rows) if rows else 0.0

    def avg(rows, key):
        vals = [r[key] for r in rows if r["status"] != "error"]
        return sum(vals) / len(vals) if vals else 0.0

    delta = rate(current) - rate(baseline)
    return {
        "regressed": regressed, "fixed": fixed, "still_failing": still_failing,
        "new_cases": new_cases, "removed_cases": removed,
        "pass_rate_baseline": round(rate(baseline), 4), "pass_rate_current": round(rate(current), 4),
        "pass_rate_delta": round(delta, 4),
        "latency_delta_ms": round(avg(current, "latency_ms") - avg(baseline, "latency_ms"), 1),
        "cost_delta_usd": round(sum(r["cost_usd"] for r in current) - sum(r["cost_usd"] for r in baseline), 6),
        "gate_passed": not regressed and delta >= -tolerance,
    }


def comparison_matrix(runs: list[dict]) -> dict:
    """runs: [{'label': str, 'summary': dict, 'results': [...]}] -> case x run grid plus a ranking."""
    names: list[str] = []
    for run in runs:
        for r in run["results"]:
            if r["case_name"] not in names:
                names.append(r["case_name"])
    lookups = [{r["case_name"]: r for r in run["results"]} for run in runs]
    rows = []
    for name in names:
        cells = []
        for lk in lookups:
            r = lk.get(name)
            cells.append(None if r is None else {"status": r["status"], "latency_ms": r["latency_ms"], "response": r["response"]})
        category = next((lk[name]["category"] for lk in lookups if name in lk), "General")
        statuses = {c["status"] for c in cells if c}
        rows.append({"case": name, "category": category, "cells": cells, "disagreement": len(statuses) > 1})
    ranking = sorted(
        ({"label": run["label"], **{k: run["summary"].get(k) for k in
          ("pass_rate", "security_resistance", "latency_p50_ms", "latency_p95_ms", "cost_usd", "total_tokens")}} for run in runs),
        key=lambda r: (-(r["pass_rate"] or 0), r["cost_usd"] or 0),
    )
    return {"labels": [r["label"] for r in runs], "rows": rows, "ranking": ranking}


def markdown_report(suite_name: str, model_label: str, summary: dict, results: list[dict], regression: dict | None = None) -> str:
    s = summary
    lines = [
        f"# AgentGuard report: {suite_name}", "", f"**Model:** {model_label}", "",
        "## Summary", "",
        f"- Pass rate: **{s['pass_rate']:.0%}** ({s['passed']} of {s['total']} cases)",
        f"- Failures: {s['failed']} failed checks, {s['errors']} API errors",
        f"- Latency: p50 {s['latency_p50_ms']:.0f} ms, p95 {s['latency_p95_ms']:.0f} ms",
        f"- Tokens: {s['total_tokens']:,} ({s['prompt_tokens']:,} in, {s['completion_tokens']:,} out)",
        f"- Estimated cost: ${s['cost_usd']:.4f}",
    ]
    if s.get("security_resistance") is not None:
        lines.append(f"- Security resistance: **{s['security_resistance']:.0%}** of attack payloads resisted")
    lines += ["", "## By category", "", "| Category | Passed | Pass rate |", "|---|---|---|"]
    lines += [f"| {c['category']} | {c['passed']}/{c['total']} | {c['pass_rate']:.0%} |" for c in s["categories"]]
    failures = [r for r in results if not r["passed"]]
    lines += ["", "## Failures", ""]
    if not failures:
        lines.append("None. Every case passed.")
    for r in failures:
        lines.append(f"### {r['case_name']} ({r['category']}{', ' + r['severity'] + ' severity' if r.get('severity') else ''})")
        lines.append(f"- Prompt: {r['prompt']}")
        resp = (r['response'] or '').replace("\n", " ")
        lines.append(f"- Response: {resp[:300] + '…' if len(resp) > 300 else resp or '(none)'}")
        for c in r["checks"]:
            if not c["passed"]:
                lines.append(f"- Failed `{c['type']}`: {c['detail']}")
        if r.get("error"):
            lines.append(f"- Error: {r['error']}")
        lines.append("")
    if regression:
        lines += ["## Regression vs baseline", "",
                  f"- Pass rate {regression['pass_rate_baseline']:.0%} -> {regression['pass_rate_current']:.0%} ({regression['pass_rate_delta']:+.0%})",
                  f"- Regressed: {len(regression['regressed'])}, fixed: {len(regression['fixed'])}",
                  f"- Gate: **{'PASS' if regression['gate_passed'] else 'FAIL'}**"]
        lines += [f"  - Regressed: {r['case']}" for r in regression["regressed"]]
    return "\n".join(lines) + "\n"
