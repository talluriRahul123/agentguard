# AgentGuard

[![MIT License](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![CI](https://github.com/talluriRahul123/agentguard/actions/workflows/ci.yml/badge.svg)](https://github.com/talluriRahul123/agentguard/actions/workflows/ci.yml)

AgentGuard is a testing and reliability platform for AI agents. It evaluates model responses for accuracy, grounding, security, latency, and cost, and helps catch regressions before release.

![AgentGuard model comparison](docs/images/Compare.png)
![AgentGuard dashboard](docs/images/Dashboard.png)
![AgentGuard security scan](docs/images/SecurityScan.png)

## Features

- Evaluate responses with configurable checks, including exact matches, regex, JSON, similarity, and grounding.
- Detect unsupported claims and probe for prompt injection, jailbreaks, system-prompt leaks, and data exfiltration.
- Compare models, inspect latency and cost, and track regressions against a baseline.
- Run suites from the CLI as a CI quality gate.
- Try the platform offline with built-in mock models, or connect an OpenAI-compatible API.

## Installation

The backend is tested with Python 3.12 and the dashboard requires Node.js. Install the Python dependencies from the repository root:

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

To run the dashboard locally, open another terminal:

```bash
cd agentguard/frontend
npm install
npm run dev
```

## Quick start

Run the included support suite using the offline mock model (no API key required):

```bash
cd agentguard/backend
python -m app.cli run ../suites/acme_support.json \
  --model mock-reliable \
  --fail-under 0.9
```

To start the API locally, from `agentguard/backend` run:

```bash
uvicorn app.main:app --reload
```

The API docs are then available at <http://localhost:8000/docs>. For the complete stack with PostgreSQL and the dashboard, run:

```bash
cd agentguard
docker compose up --build
```

The dashboard is at <http://localhost:3000>; the API docs are at <http://localhost:8000/docs>.

## CLI usage for CI

The CLI exits with `0` when the quality gate passes, `1` when it fails, and `2` for invalid input. Run these commands from `agentguard/backend`:

```bash
# Require at least 90% of suite cases to pass.
python -m app.cli run ../suites/acme_support.json \
  --model mock-reliable --fail-under 0.9

# Fail if any built-in security attack succeeds.
python -m app.cli run security --model mock-reliable --fail-under 1.0

# Save a baseline, then fail if any previously passing case regresses.
python -m app.cli run ../suites/acme_support.json --save baseline.json
python -m app.cli run ../suites/acme_support.json \
  --baseline baseline.json --report report.md
```

For a real OpenAI-compatible model, provide `--provider openai_compatible`, `--base-url`, and `--model`; set the environment variable named by `--api-key-env` (defaults to `LLM_API_KEY`). Prices can be supplied with `--price-in` and `--price-out`, in USD per million tokens.

## Tests

Run the backend unit and API tests from the repository root:

```bash
python -m pip install -r requirements.txt
python -m pytest agentguard/backend -q
```

The GitHub Actions workflow runs this test suite for pushes and pull requests.

## Project layout

```text
agentguard/backend/   Python API, CLI, and tests
agentguard/frontend/  React dashboard
agentguard/suites/    Example suite definitions
agentguard/scripts/   Development utilities
docs/images/          README screenshots
```
