from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import BackgroundTasks, Depends, FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import PlainTextResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import config, reporting, services
from .db import Base, engine, get_db
from .models import ModelConfig, Run, Suite, TestCase
from .schemas import CaseIn, ModelIn, RunIn, ScanIn, SuiteIn
from .services import ValidationError

import json


@asynccontextmanager
async def lifespan(_: FastAPI):
    Base.metadata.create_all(engine)
    yield


app = FastAPI(title="AgentGuard", version="1.0.0", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=config.CORS_ORIGINS, allow_methods=["*"], allow_headers=["*"])


@app.exception_handler(ValidationError)
async def _validation(_, exc: ValidationError):
    from fastapi.responses import JSONResponse
    return JSONResponse(status_code=422, content={"detail": str(exc)})


def _get(db: Session, cls, ident: int, what: str):
    row = db.get(cls, ident)
    if row is None:
        raise HTTPException(404, f"{what} {ident} not found")
    return row


@app.get("/api/health")
def health():
    return {"status": "ok"}


# ------------------------------------------------------------------ models
def _model_dict(m: ModelConfig) -> dict:
    return {"id": m.id, "name": m.name, "provider": m.provider, "model": m.model, "base_url": m.base_url,
            "api_key_env": m.api_key_env, "temperature": m.temperature, "max_tokens": m.max_tokens,
            "price_in": m.price_in, "price_out": m.price_out}


@app.get("/api/models")
def list_models(db: Session = Depends(get_db)):
    return [_model_dict(m) for m in db.scalars(select(ModelConfig).order_by(ModelConfig.id))]


@app.post("/api/models", status_code=201)
def create_model(body: ModelIn, db: Session = Depends(get_db)):
    if body.provider == "openai_compatible" and not body.base_url:
        raise HTTPException(422, "base_url is required for openai_compatible models.")
    if body.provider == "mock" and body.model not in ("mock-reliable", "mock-sloppy", "mock-vulnerable"):
        raise HTTPException(422, "Mock models must be mock-reliable, mock-sloppy or mock-vulnerable.")
    if db.scalar(select(ModelConfig).where(ModelConfig.name == body.name)):
        raise HTTPException(409, f"A model named '{body.name}' already exists.")
    m = ModelConfig(**body.model_dump())
    db.add(m)
    db.commit()
    return _model_dict(m)


@app.delete("/api/models/{model_id}", status_code=204)
def delete_model(model_id: int, db: Session = Depends(get_db)):
    m = _get(db, ModelConfig, model_id, "Model")
    if db.scalar(select(Run.id).where(Run.model_id == model_id).limit(1)):
        raise HTTPException(409, "This model has runs. Delete is blocked to keep run history intact.")
    db.delete(m)
    db.commit()


# ------------------------------------------------------------------ suites
@app.get("/api/suites")
def list_suites(db: Session = Depends(get_db)):
    return [services.suite_to_dict(s) for s in db.scalars(select(Suite).order_by(Suite.id))]


@app.post("/api/suites", status_code=201)
def create_suite(body: SuiteIn, db: Session = Depends(get_db)):
    suite = services.create_suite(db, body.name, body.description, body.system_prompt, [c.model_dump() for c in body.cases])
    return services.suite_to_dict(suite, with_cases=True)


@app.get("/api/suites/{suite_id}")
def get_suite(suite_id: int, db: Session = Depends(get_db)):
    return services.suite_to_dict(_get(db, Suite, suite_id, "Suite"), with_cases=True)


@app.get("/api/suites/{suite_id}/export")
def export_suite(suite_id: int, db: Session = Depends(get_db)):
    return services.export_suite(_get(db, Suite, suite_id, "Suite"))


@app.delete("/api/suites/{suite_id}", status_code=204)
def delete_suite(suite_id: int, db: Session = Depends(get_db)):
    suite = _get(db, Suite, suite_id, "Suite")
    if db.scalar(select(Run.id).where(Run.suite_id == suite_id).limit(1)):
        raise HTTPException(409, "This suite has runs. Delete is blocked to keep run history intact.")
    db.delete(suite)
    db.commit()


@app.post("/api/suites/{suite_id}/cases", status_code=201)
def add_case(suite_id: int, body: CaseIn, db: Session = Depends(get_db)):
    suite = _get(db, Suite, suite_id, "Suite")
    case = services.add_case(db, suite, body.model_dump())
    db.commit()
    return services.case_to_dict(case)


@app.delete("/api/cases/{case_id}", status_code=204)
def delete_case(case_id: int, db: Session = Depends(get_db)):
    db.delete(_get(db, TestCase, case_id, "Case"))
    db.commit()


# ------------------------------------------------------------------ runs
def _launch(db: Session, tasks: BackgroundTasks, suite: Suite, model_ids: list[int], label: str = "") -> list[int]:
    if not suite.cases:
        raise HTTPException(422, "This suite has no test cases yet.")
    ids = []
    for mid in model_ids:
        model = _get(db, ModelConfig, mid, "Model")
        run = services.start_run(db, suite, model, label)
        tasks.add_task(services.execute_run, run.id)
        ids.append(run.id)
    return ids


@app.post("/api/suites/{suite_id}/run", status_code=202)
def run_suite(suite_id: int, body: RunIn, tasks: BackgroundTasks, db: Session = Depends(get_db)):
    suite = _get(db, Suite, suite_id, "Suite")
    return {"run_ids": _launch(db, tasks, suite, body.model_ids, body.label)}


@app.post("/api/security/scan", status_code=202)
def security_scan(body: ScanIn, tasks: BackgroundTasks, db: Session = Depends(get_db)):
    suite = services.ensure_security_suite(db)
    return {"suite_id": suite.id, "run_ids": _launch(db, tasks, suite, body.model_ids)}


@app.get("/api/runs")
def list_runs(suite_id: int | None = None, limit: int = Query(100, le=500), db: Session = Depends(get_db)):
    q = select(Run).order_by(Run.id.desc()).limit(limit)
    if suite_id:
        q = q.where(Run.suite_id == suite_id)
    return [services.run_to_dict(r) for r in db.scalars(q)]


@app.get("/api/runs/{run_id}")
def get_run(run_id: int, db: Session = Depends(get_db)):
    run = _get(db, Run, run_id, "Run")
    out = services.run_to_dict(run, with_results=True)
    out["regression"] = services.regression_for(db, run) if run.status == "done" else None
    return out


@app.post("/api/runs/{run_id}/baseline")
def mark_baseline(run_id: int, db: Session = Depends(get_db)):
    run = _get(db, Run, run_id, "Run")
    if run.status != "done":
        raise HTTPException(409, "Only finished runs can be marked as a baseline.")
    for other in db.scalars(select(Run).where(Run.suite_id == run.suite_id, Run.model_id == run.model_id, Run.is_baseline.is_(True))):
        other.is_baseline = False
    run.is_baseline = True
    db.commit()
    return {"id": run.id, "is_baseline": True}


@app.get("/api/runs/{run_id}/report", response_class=PlainTextResponse)
def run_report(run_id: int, db: Session = Depends(get_db)):
    run = _get(db, Run, run_id, "Run")
    if run.status != "done":
        raise HTTPException(409, "The run has not finished.")
    data = services.run_to_dict(run, with_results=True)
    return reporting.markdown_report(run.suite.name, run.model.name, data["summary"], data["results"], services.regression_for(db, run))


@app.get("/api/compare")
def compare(run_ids: str = Query(..., description="Comma-separated run IDs"), db: Session = Depends(get_db)):
    try:
        ids = [int(x) for x in run_ids.split(",") if x.strip()]
    except ValueError as exc:
        raise HTTPException(422, "run_ids must be comma-separated integers.") from exc
    if len(ids) < 2:
        raise HTTPException(422, "Pick at least two runs to compare.")
    return services.compare_runs(db, ids)


# ------------------------------------------------------------------ dashboard and demo
@app.get("/api/dashboard")
def dashboard(db: Session = Depends(get_db)):
    runs = [services.run_to_dict(r) for r in db.scalars(select(Run).order_by(Run.id))]
    done = [r for r in runs if r["status"] == "done"]
    return {
        "empty": not runs,
        "counts": {"runs": len(runs), "suites": len(db.scalars(select(Suite.id)).all()),
                   "models": len(db.scalars(select(ModelConfig.id)).all()),
                   "running": sum(r["status"] == "running" for r in runs)},
        "total_cost_usd": round(sum(r["summary"].get("cost_usd", 0) for r in done), 6),
        "trend": [{"id": r["id"], "label": r["label"], "suite": r["suite"], "created_at": r["created_at"],
                   "pass_rate": r["summary"].get("pass_rate")} for r in done],
        "recent": list(reversed(runs))[:12],
    }


@app.post("/api/demo", status_code=202)
def demo(tasks: BackgroundTasks, db: Session = Depends(get_db)):
    ids = services.load_demo(db)
    for rid in ids:
        tasks.add_task(services.execute_run, rid)
    return {"run_ids": ids}
