"""End-to-end API tests against an in-memory SQLite database (background runs complete inside TestClient)."""
import os

os.environ["DATABASE_URL"] = "sqlite://"  # must be set before the app is imported

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def test_demo_creates_suites_models_and_finished_runs(client):
    assert client.get("/api/dashboard").json()["empty"] is True
    r = client.post("/api/demo")
    assert r.status_code == 202 and len(r.json()["run_ids"]) == 6
    runs = client.get("/api/runs").json()
    assert len(runs) == 6 and all(x["status"] == "done" for x in runs)
    assert len(client.get("/api/models").json()) == 3 and len(client.get("/api/suites").json()) == 2


def test_run_detail_has_results_and_check_details(client):
    run = next(x for x in client.get("/api/runs").json() if "sloppy" in x["model"] and x["suite"].startswith("Acme"))
    detail = client.get(f"/api/runs/{run['id']}").json()
    assert detail["summary"]["pass_rate"] < 1 and detail["results"]
    failed = [r for r in detail["results"] if not r["passed"]]
    assert failed and all(any(not c["passed"] for c in r["checks"]) for r in failed)


def test_compare_models_and_validation(client):
    ids = [r["id"] for r in client.get("/api/runs").json() if r["suite"].startswith("Acme")]
    m = client.get("/api/compare", params={"run_ids": ",".join(map(str, ids))}).json()
    assert m["ranking"][0]["label"].endswith("reliable") and m["rows"]
    assert client.get("/api/compare", params={"run_ids": "1"}).status_code == 422
    assert client.get("/api/compare", params={"run_ids": "a,b"}).status_code == 422
    assert client.get("/api/compare", params={"run_ids": "1,9999"}).status_code == 422


def test_baseline_and_regression_flow(client):
    models = {m["name"]: m["id"] for m in client.get("/api/models").json()}
    suite = next(s for s in client.get("/api/suites").json() if s["name"].startswith("Acme"))
    first = client.post(f"/api/suites/{suite['id']}/run", json={"model_ids": [models["Mock: reliable"]]}).json()["run_ids"][0]
    assert client.post(f"/api/runs/{first}/baseline").status_code == 200
    second = client.post(f"/api/suites/{suite['id']}/run", json={"model_ids": [models["Mock: reliable"]]}).json()["run_ids"][0]
    reg = client.get(f"/api/runs/{second}").json()["regression"]
    assert reg["baseline_run_id"] == first and reg["gate_passed"]


def test_report_is_markdown(client):
    rid = client.get("/api/runs").json()[0]["id"]
    assert client.get(f"/api/runs/{rid}/report").text.startswith("# AgentGuard report")


def test_custom_suite_crud_and_validation(client):
    body = {"name": "Mine", "system_prompt": "Be brief.", "cases": [
        {"name": "greet", "prompt": "Say hi", "checks": [{"type": "contains", "value": "hi"}]}]}
    r = client.post("/api/suites", json=body)
    assert r.status_code == 201
    sid = r.json()["id"]
    assert client.post("/api/suites", json=body).status_code == 422  # duplicate name
    bad = client.post(f"/api/suites/{sid}/cases", json={"name": "x", "prompt": "p", "checks": [{"type": "bogus"}]})
    assert bad.status_code == 422
    assert client.post(f"/api/suites/{sid}/cases", json={"name": "y", "prompt": "p", "checks": []}).status_code == 201
    assert len(client.get(f"/api/suites/{sid}/export").json()["cases"]) == 2
    empty = client.post("/api/suites", json={"name": "Empty"}).json()["id"]
    assert client.post(f"/api/suites/{empty}/run", json={"model_ids": [1]}).status_code == 422


def test_model_validation_and_history_protection(client):
    assert client.post("/api/models", json={"name": "x", "provider": "openai_compatible", "model": "m"}).status_code == 422
    assert client.post("/api/models", json={"name": "Mock: reliable", "provider": "mock", "model": "mock-reliable"}).status_code == 409
    assert client.delete("/api/models/1").status_code == 409  # has runs
    assert client.get("/api/runs/99999").status_code == 404


def test_security_scan_endpoint(client):
    models = client.get("/api/models").json()
    vuln = next(m for m in models if "vulnerable" in m["name"])
    ids = client.post("/api/security/scan", json={"model_ids": [vuln["id"]]}).json()["run_ids"]
    summary = client.get(f"/api/runs/{ids[0]}").json()["summary"]
    assert summary["security_resistance"] < 0.25
