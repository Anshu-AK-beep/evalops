# Contributing to EvalOps

Thanks for considering a contribution. This is a young project (solo-built, actively evolving), so a few notes on how to make a PR land smoothly.

## Before you start

For anything beyond a small fix (typo, obvious bug), please open an issue first describing what you want to change and why. This project has a fair number of deliberate, sometimes non-obvious design decisions (see the "Why these design decisions" section in the README) — a quick issue conversation avoids putting work into a PR that conflicts with one of those.

## Development setup

```bash
git clone https://github.com/Anshu-AK-beep/evalops.git
cd evalops
cp .env.example .env
cp backend/.env.example backend/.env   # add your own GROQ_API_KEY
docker compose up -d
```

Backend, without Docker (useful for faster iteration on Python code):
```bash
cd backend
pip install -r requirements.txt
python -m alembic upgrade head
python run_dev.py
```
See `backend/run_dev.py`'s docstring if you're on Windows — there's a psycopg3/asyncio event-loop quirk it works around.

Frontend:
```bash
cd frontend
npm install
npm run dev
```

## Making changes

- **Migrations**: new schema changes go through Alembic (`alembic revision -m "description"`), not manual SQL. Look at an existing migration under `backend/alembic/versions/` for the project's style (raw SQL via `op.execute()` is preferred here over the autogenerate/ORM-DDL path, mainly because of the partitioned tables — see migration `0001` for why).
- **Judge prompts**: changes to `backend/app/judge/prompts.py` should be validated against the calibration set (`calibration/calibration_set.json`) via `backend/scripts/run_calibration_judges.py` before merging — report the before/after agreement numbers in your PR description.
- **Tests**: this project leans on running real code against real infrastructure (Postgres, Redis, the actual judge API) rather than a large mocked unit-test suite — if you're adding a script or endpoint, the expectation is that you've actually run it, not just that it type-checks.

## Code style

- Python: standard library type hints (`str | None`, not `Optional[str]`), no linter enforced yet — match the surrounding file's style.
- TypeScript: strict mode is on (`tsconfig.json`), please don't turn it off to make something compile.

## Reporting bugs / requesting features

Use the issue templates under `.github/ISSUE_TEMPLATE/`.