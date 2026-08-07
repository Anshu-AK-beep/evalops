# EvalOps

**An open-source LLM evaluation pipeline that scores AI application outputs in production, detects quality regressions, and gates CI/CD deployments — because traditional monitoring catches latency and 500s, not a chatbot that got quietly worse.**

Traditional APM tells you when an API breaks. It has nothing to say when an LLM starts hallucinating more, misreading its own context, or leaking PII — no error, no alert, no signal, until a customer complains. EvalOps closes that gap: instrument any LLM app with one line, get every response scored across 5 quality dimensions, catch regressions before they ship.

## What it actually does

- **Scores every response** across 5 dimensions — faithfulness, hallucination, relevance, task completion, and safety — via isolated, chain-of-thought LLM-as-judge calls with forced structured output (not a single mega-prompt, not regex-parsed free text)
- **Validates its own judge** against a hand-labeled calibration set — **87.5% agreement with human judgment** (100% on unambiguous cases, 75% on genuinely borderline ones), not an unverified "trust the LLM" claim
- **Treats safety as a hard gate, not an averaged score** — a single violation alerts immediately and auto-promotes into the regression suite, architecturally separate from the four dimensions that get averaged and trended
- **Detects production drift with actual statistics** — minimum-sample-size and z-score-based comparison against rolling baselines, not a raw percentage threshold that false-alarms on small windows
- **Gates CI/CD deployments** against a frozen golden baseline, with automatic test-suite growth (low-scoring production traces get deduplicated via embedding similarity and promoted into permanent regression tests)
- **Ships as real infrastructure** — Python and Node.js SDKs, a React dashboard, one-command Docker self-host — not a notebook demo

## Architecture

```mermaid
flowchart TB
    subgraph Client["Instrumented App"]
        SDK["Python / Node.js SDK<br/>@trace decorator"]
    end

    subgraph API["FastAPI"]
        Trace["POST /trace"]
        Analytics["GET /analytics/*"]
    end

    subgraph Async["Celery (Redis-backed)"]
        MainQ["celery queue<br/>4 averaged dimensions"]
        SafetyQ["safety queue<br/>hard gate, real-time alert"]
        Beat["celery beat<br/>hourly: promote failures<br/>nightly: drift baselines"]
    end

    subgraph Judge["LLM-as-Judge"]
        Groq["Groq (Llama 3.3 70B)<br/>forced tool-calling, CoT-before-score"]
    end

    subgraph DB["PostgreSQL"]
        Traces[("traces / scores<br/>partitioned, BRIN-indexed")]
        TestCases[("test_cases<br/>pgvector dedup")]
        Baselines[("drift_baselines (rolling)<br/>golden_baselines (frozen)")]
        Alerts[("safety_alerts")]
    end

    subgraph Dashboard["React Dashboard"]
        Charts["Trend / Radar /<br/>Model Comparison / Flagged"]
    end

    subgraph CI["CI/CD"]
        Gate["quality_gate.py<br/>vs. golden_baseline"]
    end

    SDK -->|instant, non-blocking| Trace
    Trace --> MainQ
    Trace --> SafetyQ
    MainQ --> Groq
    SafetyQ --> Groq
    MainQ --> Traces
    SafetyQ --> Traces
    SafetyQ -. violation .-> Alerts
    SafetyQ -. violation .-> TestCases
    Beat -. hourly .-> TestCases
    Beat -. nightly .-> Baselines
    Traces --> Analytics
    Analytics --> Charts
    Baselines --> Gate
    Traces --> Gate
```

## Quickstart

```bash
git clone https://github.com/Anshu-AK-beep/evalops.git
cd evalops
cp .env.example .env
cp backend/.env.example backend/.env   # add your GROQ_API_KEY here
docker compose up -d
```

That's it — one command brings up Postgres (with pgvector + pg_cron), Redis, the API, the Celery worker, the Celery beat scheduler, and the dashboard. Check `docker compose ps` until everything shows `healthy`, then:

- API docs: [http://localhost:8000/docs](http://localhost:8000/docs)
- Dashboard: [http://localhost:5173](http://localhost:5173)

Instrument your app in one line:

```python
from evalops import trace

@trace(project="my-rag-app")
def ask_llm(question, context):
    return call_your_llm(question, context)
```

```javascript
const { trace } = require('evalops');
const askLlm = trace({ project: 'my-rag-app' }, async (question, context) => {
  return await callYourLlm(question, context);
});
```

## Why these design decisions

A few things that aren't obvious from the code alone:

- **Safety gets its own Celery queue**, not just its own scoring logic — a violation shouldn't sit in line behind four other rate-limited judge calls before it's flagged. "Real-time alerting" has to mean something operationally, not just conceptually.
- **`scores.trace_created_at` looks redundant with `trace_id` alone — it isn't.** `traces` is partitioned by `created_at` for time-series performance (BRIN indexing), and Postgres requires foreign keys into a partitioned table to reference its *full* partition key, not just the row's UUID.
- **The judge schema accepts `["number", "string"]` for `score`/`confidence`**, not just `"number"`. Groq's model occasionally emits `"0.0"` (a string) instead of `0.0`, and Groq's own tool-call validation rejects a strict schema before the response even reaches this codebase — discovered during the actual calibration run, not anticipated in advance.
- **Golden baselines and drift baselines are deliberately separate tables**, not one. They answer different questions — "did this deployment regress vs. what we last shipped" (fixed comparison) vs. "is production quality declining over time" (rolling window) — and conflating them produces false regressions as a test suite naturally grows.

## Tech stack

Python · FastAPI · Celery · Redis · PostgreSQL · pgvector · pg_cron · SQLAlchemy 2.0 (async) · Alembic · Groq (Llama 3.3 70B) · sentence-transformers · React · TypeScript · Vite · Recharts · Docker Compose · GitHub Actions

## Project structure

```
evalops/
├── docker-compose.yml
├── backend/            # FastAPI + Celery, judge prompts, migrations, CI gate scripts
├── frontend/            # React dashboard (Vite + TypeScript + Recharts)
├── sdk/
│   ├── python/           # pip-installable @trace decorator
│   └── node/            # zero-dependency Node.js @trace wrapper
└── calibration/          # hand-labeled judge calibration set
```

## Status

All 5 build phases complete and verified against real infrastructure — see [`PROGRESS.md`](./PROGRESS.md) for the full build log, including real bugs found and fixed along the way.

## License

MIT — see [LICENSE](./LICENSE).