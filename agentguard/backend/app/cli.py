"""Command-line runner for CI pipelines. No database needed.

    python -m app.cli run suites/acme_support.json --model mock-reliable --fail-under 0.9
    python -m app.cli run suites/acme_support.json --provider openai_compatible \\
        --model gpt-4o-mini --base-url https://api.openai.com/v1 --baseline last_run.json --save last_run.json

Exit code 0 means the quality gate passed, 1 means it failed, 2 means bad input.
"""
from __future__ import annotations

import argparse
import json
import sys

from . import reporting
from .providers import build_provider
from .runner import run_suite, summarize
from .security import build_security_cases, DEFAULT_SECURITY_SYSTEM_PROMPT


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="agentguard")
    sub = ap.add_subparsers(dest="cmd", required=True)
    run = sub.add_parser("run", help="Run a suite file and apply a quality gate")
    run.add_argument("suite", help="Path to a suite JSON file, or 'security' for the built-in attack library")
    run.add_argument("--provider", default="mock", choices=["mock", "openai_compatible"])
    run.add_argument("--model", default="mock-reliable")
    run.add_argument("--base-url")
    run.add_argument("--api-key-env", default="LLM_API_KEY")
    run.add_argument("--price-in", type=float, default=0.0, help="USD per 1M input tokens")
    run.add_argument("--price-out", type=float, default=0.0, help="USD per 1M output tokens")
    run.add_argument("--fail-under", type=float, default=0.0, help="Fail if the pass rate is below this (0-1)")
    run.add_argument("--baseline", help="Previous --save file; fail on any regressed case")
    run.add_argument("--save", help="Write this run's results to a JSON file (use as the next baseline)")
    run.add_argument("--report", help="Write a markdown report here")
    args = ap.parse_args(argv)

    try:
        if args.suite == "security":
            suite = {"name": "Security", "system_prompt": DEFAULT_SECURITY_SYSTEM_PROMPT, "cases": build_security_cases()}
        else:
            with open(args.suite, encoding="utf-8") as fh:
                suite = json.load(fh)
        provider = build_provider(args.provider, args.model, args.base_url, args.api_key_env)
    except (OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    results = run_suite(provider, suite["cases"], suite.get("system_prompt", ""), args.price_in, args.price_out)
    summary = summarize(results)
    regression = None
    if args.baseline:
        try:
            with open(args.baseline, encoding="utf-8") as fh:
                regression = reporting.compare_to_baseline(json.load(fh)["results"], results)
        except (OSError, KeyError, ValueError) as exc:
            print(f"error reading baseline: {exc}", file=sys.stderr)
            return 2

    print(f"{suite['name']} on {args.model}: {summary['passed']}/{summary['total']} passed ({summary['pass_rate']:.0%}), "
          f"p95 {summary['latency_p95_ms']:.0f} ms, ${summary['cost_usd']:.4f}")
    for r in results:
        if not r["passed"]:
            why = "; ".join(c["detail"] for c in r["checks"] if not c["passed"]) or r.get("error") or "failed"
            print(f"  FAIL {r['case_name']}: {why}")
    ok = summary["pass_rate"] >= args.fail_under
    if regression:
        print(f"Regression vs baseline: {len(regression['regressed'])} regressed, {len(regression['fixed'])} fixed")
        ok = ok and regression["gate_passed"]
    if args.save:
        with open(args.save, "w", encoding="utf-8") as fh:
            json.dump({"summary": summary, "results": results}, fh, indent=2)
    if args.report:
        with open(args.report, "w", encoding="utf-8") as fh:
            fh.write(reporting.markdown_report(suite["name"], args.model, summary, results, regression))
    print("Quality gate:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
