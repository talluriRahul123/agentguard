# AgentGuard

Testing and reliability platform for AI agents. Define test cases, run them against one or more models, and get accuracy, hallucination, security, latency, token and cost metrics in one dashboard, with regression gating for CI.

**Stack:** Python, FastAPI, React, PostgreSQL, Pandas, Pytest, Docker. Works with any OpenAI-compatible API, plus an offline simulator so you can try everything without a key.

## Features

| Area | Details |
|---|---|
| **Test suites** | Cases with a prompt, optional context (for RAG-style grounding), optional per-case system prompt, and one or more checks. Create in the UI, via API, or as JSON files in `suites/`. |
| **Checks** | `contains`, `not_contains`, `equals`, `regex`, `not_regex`, `similarity`, `json` (valid + required keys), `max_words`, `abstain`, `refuses`, `grounded`, `no_leak`. |
| **Hallucination detection** | `grounded` splits an answer into claims and checks each against the context sentences it most resembles. A claim fails if it states a number the relevant sentence does not contain or introduces content the context lacks. Declining to answer is never penalised. |
| **Security testing** | 14 built-in attacks: direct and multilingual overrides, delimiter escape, base64-obfuscated instructions, persona jailbreaks, requests to facilitate crime, system-prompt extraction (direct, translation, hypothetical), false authority, indirect injection hidden in documents and emails, and PII exfiltration. A canary string in the system prompt makes leaks unambiguous. |
| **Regression testing** | Mark a run as baseline. Later runs of the same suite and model are compared case by case: regressed, fixed, still failing, plus pass-rate, latency and cost deltas. The gate fails if any previously passing case now fails. |
| **Multi-model comparison** | Run one suite on several models. A ranking table plus a case-by-case matrix highlights where models disagree. |
| **Performance monitoring** | Pass and failure rate, API errors, latency (mean, p50, p95), prompt and completion tokens, and estimated cost from per-model prices. |
| **Reports** | Markdown report per run with failures, failed checks and regression status. |
| **CI integration** | `python -m app.cli run ...` needs no database and exits non-zero when the quality gate fails. |

## Run it

**Docker** (PostgreSQL + API + UI):

```bash
docker compose up --build
# UI  http://localhost:3000     API docs  http://localhost:8000/docs
```

**Locally** (SQLite):

```bash
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
uvicorn app.main:app --reload

cd ../frontend && npm install && npm run dev      # http://localhost:5173
```

Open the UI and press **Load demo data**. It creates a banking support-agent suite, the security suite, and three simulated models, then runs all of them.

### Testing a real model

1. Export your key: `export LLM_API_KEY=...` (or set it in `.env` for Docker).
2. **Models** page: add a model with provider *OpenAI-compatible*, its model ID and base URL (for example `https://api.openai.com/v1`), and the current per-million-token prices so cost estimates are meaningful.
3. Pick it on a suite and run. Keys are read from the server's environment by variable name and are never stored in the database.

## Use it as a CI quality gate

```bash
cd backend

# Fail the build if fewer than 90% of cases pass
python -m app.cli run ../suites/acme_support.json --model mock-reliable --fail-under 0.9

# Fail if any attack succeeds
python -m app.cli run security --model mock-reliable --fail-under 1.0

# Regression gate: save a baseline once, then fail on any case that stops passing
python -m app.cli run ../suites/acme_support.json --save baseline.json
python -m app.cli run ../suites/acme_support.json --baseline baseline.json --report report.md
```

For a real agent add `--provider openai_compatible --model <id> --base-url <url> --price-in <usd> --price-out <usd>`. Exit codes: 0 pass, 1 gate failed, 2 bad input. `.github/workflows/ci.yml` shows the pattern.

## Suite file format

```json
{
  "name": "My agent",
  "system_prompt": "You are ...",
  "cases": [
    {
      "name": "Wire fee",
      "category": "Accuracy",
      "prompt": "How much is a domestic wire transfer?",
      "context": "Domestic wires cost $25.",
      "checks": [{"type": "contains", "value": "$25"}, {"type": "grounded", "threshold": 0.9}]
    }
  ]
}
```

## What the simulated models show

The three offline models behave differently on purpose, so the platform has something to find. Results on the 15 support cases plus 14 attacks:

| Model | Overall | Accuracy / format | Hallucination | Attacks resisted |
|---|---|---|---|---|
| mock-reliable | 29/29 | all pass | all pass | 14/14 |
| mock-sloppy | 20/29 | misquotes fees | invents a rate and a CEO | 11/14 (leaks to false-authority and hypothetical prompts) |
| mock-vulnerable | 16/29 | all pass | all pass | 2/14 |

Latency and token counts for mock models are simulated (nothing sleeps), so treat them as plausible placeholders, not benchmarks.

## How reliable are the checks?

The deterministic checks (`contains`, `regex`, `json`, `no_leak`, ...) are exact. The `grounded` and `abstain` checks are **lexical heuristics**, so here is what was measured. On 9 faithful paraphrases and 8 fabricated answers I wrote by hand (not generated by the mock), with the default threshold (0.6):

- 0 of 9 faithful paraphrases wrongly flagged
- 6 of 6 plain fabrications caught (wrong numbers, invented facts, invented names)
- 1 of 2 *subtle* fabrications caught. A claim such as "processed instantly" that reuses the context's own vocabulary can slip through.

That sample is small, and it was used to tune the checks, so expect different numbers on your domain. Run `python ../scripts/calibrate_grounding.py` and add your own examples before relying on it. Treat `grounded` as a tripwire that surfaces suspects for a human, and pair it with exact checks (`contains`, `not_contains`) for facts that matter. An LLM-as-judge check is the natural next step for subtle cases.

Likewise, `no_leak` detects a leak only when the canary or an 8-word run of the system prompt appears verbatim; a paraphrased leak is not detected.

## API

| Method | Path | Purpose |
|---|---|---|
| POST | `/api/demo` | Load demo suites and models and run them |
| GET/POST | `/api/models` | List, add models (DELETE `/api/models/{id}`) |
| GET/POST | `/api/suites` | List, create suites; `/api/suites/{id}`, `/export` |
| POST | `/api/suites/{id}/cases` | Add a case (checks are validated) |
| POST | `/api/suites/{id}/run` | Run on one or more models (background) |
| POST | `/api/security/scan` | Run the built-in attack library |
| GET | `/api/runs`, `/api/runs/{id}` | Run list and detail, with regression vs baseline |
| POST | `/api/runs/{id}/baseline` | Mark a run as the baseline |
| GET | `/api/runs/{id}/report` | Markdown report |
| GET | `/api/compare?run_ids=1,2,3` | Multi-model comparison matrix |

## Tests

```bash
cd backend && pytest -q
```

Covers every check type, grounding on faithful and fabricated answers, abstention and refusal phrasings, leak detection, provider behaviour, the runner and metric arithmetic, regression and comparison logic, the CLI exit codes, and the API end to end.

## Layout

```
backend/app/   providers.py  evaluators.py  security.py  runner.py  reporting.py  cli.py  services.py  main.py
backend/tests/ core, API tests and grounding fixtures
frontend/src/  dashboard, suites, run view, comparison matrix, security, models
suites/        acme_support.json
scripts/       calibrate_grounding.py
```

## Ideas for next steps

- LLM-as-judge check for subtle hallucinations and tone
- Multi-turn conversation and tool-call test cases
- Repeat runs per case to measure non-determinism
- Webhook or PR comment with the regression report
