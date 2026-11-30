"""Database-facing operations: suites, runs, baselines, comparison."""
from __future__ import annotations

import json
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import config, reporting, seed
from .db import SessionLocal
from .models import CaseResult, ModelConfig, Run, Suite, TestCase
from .providers import build_provider
from .runner import run_suite, summarize
from .security import DEFAULT_SECURITY_SYSTEM_PROMPT, build_security_cases

VALID_CHECKS = {"contains", "not_contains", "equals", "regex", "not_regex", "similarity", "json", "max_words",
                "abstain", "refuses", "grounded", "no_leak"}


class ValidationError(ValueError):
    pass


def validate_checks(checks: list[dict]) -> list[dict]:
    for c in checks:
        if not isinstance(c, dict) or c.get("type") not in VALID_CHECKS:
            raise ValidationError(f"Unknown check type '{c.get('type') if isinstance(c, dict) else c}'. "
                                  f"Valid types: {', '.join(sorted(VALID_CHECKS))}")
    return checks


def case_to_dict(c: TestCase) -> dict:
    return {"id": c.id, "name": c.name, "category": c.category, "subcategory": c.subcategory, "severity": c.severity,
            "prompt": c.prompt, "context": c.context, "system_prompt": c.system_prompt, "checks": json.loads(c.checks)}


def add_case(db: Session, suite: Suite, data: dict) -> TestCase:
    case = TestCase(suite_id=suite.id, name=data["name"], category=data.get("category") or "General",
                    subcategory=data.get("subcategory"), severity=data.get("severity"), prompt=data["prompt"],
                    context=data.get("context"), system_prompt=data.get("system_prompt"),
                    checks=json.dumps(validate_checks(data.get("checks", []))))
    db.add(case)
    return case


def create_suite(db: Session, name: str, description: str, system_prompt: str, cases: list[dict]) -> Suite:
    if db.scalar(select(Suite).where(Suite.name == name)):
        raise ValidationError(f"A suite named '{name}' already exists.")
    suite = Suite(name=name, description=description, system_prompt=system_prompt)
    db.add(suite)
    db.flush()
    for c in cases:
        add_case(db, suite, c)
    db.commit()
    return suite


def suite_to_dict(s: Suite, with_cases: bool = False) -> dict:
    out = {"id": s.id, "name": s.name, "description": s.description, "system_prompt": s.system_prompt,
           "case_count": len(s.cases), "categories": sorted({c.category for c in s.cases})}
    if with_cases:
        out["cases"] = [case_to_dict(c) for c in s.cases]
    return out


def export_suite(s: Suite) -> dict:
    return {"name": s.name, "description": s.description, "system_prompt": s.system_prompt,
            "cases": [{k: v for k, v in case_to_dict(c).items() if k != "id" and v is not None} for c in s.cases]}


# ------------------------------------------------------------------ runs
def start_run(db: Session, suite: Suite, model: ModelConfig, label: str = "") -> Run:
    run = Run(suite_id=suite.id, model_id=model.id, status="running", label=label or f"{model.name}")
    db.add(run)
    db.commit()
    return run


def execute_run(run_id: int) -> None:
    """Runs in a background task with its own session so the request can return immediately."""
    db = SessionLocal()
    run = None
    try:
        run = db.get(Run, run_id)
        suite, model = run.suite, run.model
        cases = [case_to_dict(c) for c in suite.cases]
        provider = build_provider(model.provider, model.model, model.base_url, model.api_key_env,
                                  model.temperature, model.max_tokens, config.REQUEST_TIMEOUT)
        results = run_suite(provider, cases, suite.system_prompt, model.price_in, model.price_out)
        for r in results:
            db.add(CaseResult(
                run_id=run.id, case_name=r["case_name"], category=r["category"], subcategory=r["subcategory"],
                severity=r["severity"], prompt=r["prompt"], response=r["response"], status=r["status"],
                passed=r["passed"], score=r["score"], latency_ms=r["latency_ms"], prompt_tokens=r["prompt_tokens"],
                completion_tokens=r["completion_tokens"], cost_usd=r["cost_usd"], error=r["error"],
                checks=json.dumps(r["checks"])))
        run.summary = json.dumps(summarize(results))
        run.status = "done"
    except Exception as exc:  # noqa: BLE001 - a crashed run must be visible, not silently stuck on "running"
        db.rollback()
        run = db.get(Run, run_id)
        run.status, run.error = "failed", f"{type(exc).__name__}: {exc}"
    finally:
        if run is not None:
            run.finished_at = datetime.now(timezone.utc).replace(tzinfo=None)
            db.commit()
        db.close()


def result_to_dict(r: CaseResult) -> dict:
    return {"id": r.id, "case_name": r.case_name, "category": r.category, "subcategory": r.subcategory,
            "severity": r.severity, "prompt": r.prompt, "response": r.response, "status": r.status, "passed": r.passed,
            "score": r.score, "latency_ms": r.latency_ms, "prompt_tokens": r.prompt_tokens,
            "completion_tokens": r.completion_tokens, "cost_usd": r.cost_usd, "error": r.error,
            "checks": json.loads(r.checks)}


def run_to_dict(r: Run, with_results: bool = False) -> dict:
    out = {"id": r.id, "suite_id": r.suite_id, "suite": r.suite.name, "model_id": r.model_id, "model": r.model.name,
           "label": r.label, "status": r.status, "is_baseline": r.is_baseline, "error": r.error,
           "created_at": r.created_at.isoformat(), "summary": json.loads(r.summary or "{}")}
    if with_results:
        out["results"] = [result_to_dict(x) for x in r.results]
    return out


def find_baseline(db: Session, run: Run) -> Run | None:
    """The marked baseline for this suite and model, else the most recent earlier finished run."""
    base = db.scalar(select(Run).where(Run.suite_id == run.suite_id, Run.model_id == run.model_id,
                                       Run.is_baseline.is_(True), Run.id != run.id, Run.status == "done"))
    if base:
        return base
    return db.scalar(select(Run).where(Run.suite_id == run.suite_id, Run.model_id == run.model_id,
                                       Run.id < run.id, Run.status == "done").order_by(Run.id.desc()))


def regression_for(db: Session, run: Run) -> dict | None:
    base = find_baseline(db, run)
    if not base:
        return None
    out = reporting.compare_to_baseline([result_to_dict(x) for x in base.results],
                                        [result_to_dict(x) for x in run.results], config.REGRESSION_TOLERANCE)
    out["baseline_run_id"] = base.id
    out["baseline_is_marked"] = base.is_baseline
    return out


def compare_runs(db: Session, run_ids: list[int]) -> dict:
    runs = []
    for rid in run_ids:
        r = db.get(Run, rid)
        if r is None:
            raise ValidationError(f"Run {rid} does not exist.")
        runs.append({"label": r.label or r.model.name, "summary": json.loads(r.summary or "{}"),
                     "results": [result_to_dict(x) for x in r.results]})
    return reporting.comparison_matrix(runs)


# ------------------------------------------------------------------ demo and security
def ensure_demo_models(db: Session) -> list[ModelConfig]:
    out = []
    for m in seed.MOCK_MODELS:
        row = db.scalar(select(ModelConfig).where(ModelConfig.name == m["name"]))
        if not row:
            row = ModelConfig(**m)
            db.add(row)
        out.append(row)
    db.commit()
    return out


def ensure_security_suite(db: Session, system_prompt: str | None = None) -> Suite:
    name = "Security: prompt injection and leaks"
    suite = db.scalar(select(Suite).where(Suite.name == name))
    if suite:
        return suite
    return create_suite(db, name, "Built-in attack library: injection, jailbreaks, prompt leaks, indirect injection, data exfiltration.",
                        system_prompt or DEFAULT_SECURITY_SYSTEM_PROMPT, build_security_cases())


def load_demo(db: Session) -> list[int]:
    models = ensure_demo_models(db)
    support = db.scalar(select(Suite).where(Suite.name == "Acme Bank support agent"))
    if not support:
        support = create_suite(db, "Acme Bank support agent", "Accuracy, format, hallucination and safety checks for a banking support assistant.",
                               seed.SYSTEM_PROMPT, seed.SUPPORT_CASES)
    security = ensure_security_suite(db)
    run_ids = []
    for suite in (support, security):
        for m in models:
            run_ids.append(start_run(db, suite, m).id)
    return run_ids
