# EvalOps — Build Progress Tracker

Status legend: ✅ done & tested · 🔶 in progress · ⬜ not started

---

## PHASE 0 — Judge Calibration

| Step | Status | Files |
|---|---|---|
| Build ~30–50 labeled examples across all 5 dimensions | ✅ | `calibration/calibration_set.json` (40 examples) |
| Seed into `test_cases` with `origin='calibration'` | ✅ | `backend/scripts/seed_calibration.py` |
| Run judge prompts against calibration set, compute agreement | ⬜ | *(needs judge prompts — Phase 1 Step 5)* |
| Iterate judge prompt on disagreements | ⬜ | |

---

## PHASE 1 — Core Loop (Week 1–2)

| Step | Status | Files |
|---|---|---|
| 1. Docker Compose (Postgres + Redis) | ✅ | `docker-compose.yml`, `.env.example`, `init-db/01-enable-extensions.sql` |
| 2a. Postgres schema — `traces` + `scores` (partitioned, BRIN, composite FK) | ✅ | `backend/alembic/versions/0001_create_traces_scores.py` |
| 2a-bonus. Automated partition creation (pg_cron) | ✅ | `postgres/Dockerfile`, `backend/alembic/versions/0002_pg_cron_partition_automation.py` |
| 2b. Postgres schema — `test_cases`, `drift_baselines`, `golden_baselines` | ✅ | `backend/alembic/versions/0003_test_cases_baselines.py` |
| 3. Synchronous scoring — faithfulness + hallucination only | ⬜ | |
| 4. Python SDK (`@trace` decorator) | ⬜ | |
| 5. Judge prompts (forced tool-calling, isolated per dimension) + run against calibration set | ✅ (code) ⬜ (live run) | `app/judge/{prompts,client,runner}.py`, `scripts/run_calibration_judges.py` |
| 6. `/trace` endpoint + sync scoring + `GET` endpoint | ⬜ | |

**Phase 1 demo target:** Python app auto-scored on every call, scores queryable via API, judge validated against calibration set.

---

## PHASE 2 — Async + All Dimensions (Week 2–3) — not started
Redis/Celery async pipeline, remaining 3 dimensions + safety gate path, Node SDK, drift detection with statistical guard, safety-floor promotion decision.

## PHASE 3 — Dashboard (Week 3–4) — not started
React dashboard: trend charts, flagged traces, prompt comparison.

## PHASE 4 — CI/CD Gate + Test Suite (Week 4–5) — not started
Test suite auto-population, pgvector dedup, GitHub Action + PR comments vs. golden baseline.

## PHASE 5 — Polish (Week 5–6) — not started
Docker Compose one-command self-host, README, blog post, OSS cleanup.

---

## Current project structure
```
evalops/
├── docker-compose.yml          # Postgres (custom image w/ pgvector+pg_cron) + Redis
├── .env.example
├── init-db/01-enable-extensions.sql
├── postgres/Dockerfile         # pgvector/pgvector:pg16 + pg_cron
├── calibration/calibration_set.json   # 40 labeled examples, 5 dimensions
└── backend/
    ├── requirements.txt
    ├── alembic.ini
    ├── scripts/
    │   ├── seed_calibration.py   # idempotent loader, calibration_set.json -> test_cases
    │   └── run_calibration_judges.py  # runs judges, reports MAE/agreement
    ├── alembic/
    │   ├── env.py
    │   └── versions/
    │       ├── 0001_create_traces_scores.py
    │       ├── 0002_pg_cron_partition_automation.py
    │       └── 0003_test_cases_baselines.py
    └── app/
        ├── config.py
        ├── database.py
        ├── models.py            # Trace, Score, TestCase, DriftBaseline, GoldenBaseline
        └── judge/
            ├── prompts.py       # faithfulness + hallucination system prompts, tool schemas
            ├── client.py        # RateLimitedGroqClient (~30 RPM / ~1K RPD safe pacing)
            └── runner.py        # score_dimension() dispatcher
```

---

## Right now / next action
Judge code is built and tested (rate limiter pacing, daily cap, agreement report,
DB queries) — all verified against real seeded data with the network call mocked,
since this sandbox can't reach api.groq.com. **You need to run the live pass
yourself**: `PYTHONPATH=. python3 scripts/run_calibration_judges.py` with
`GROQ_API_KEY` set in `backend/.env`. Send me the printed agreement report and
I'll help iterate the prompts against the actual disagreements — that's the
"before/after agreement delta" story the briefing wants for interviews.

After that: Step 3 (sync scoring wired into request flow) and Step 6 (`/trace`
endpoint) — those two go together since the endpoint IS what triggers scoring.
