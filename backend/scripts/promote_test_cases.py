"""
Manually triggers the batch failure-promotion job, without needing a Celery
Beat process running. Useful for testing, or a one-off backfill of a
specific recent window.

Usage:
    PYTHONPATH=. python3 scripts/promote_test_cases.py
    PYTHONPATH=. python3 scripts/promote_test_cases.py --hours 48
"""
import argparse

from app.asyncio_compat import run_async
from app.database import AsyncSessionLocal
from app.promotion import promote_failures


async def main(hours: int) -> None:
    async with AsyncSessionLocal() as session:
        result = await promote_failures(session, hours=hours)

    print(f"Candidates considered: {result['candidates']}")
    print(f"Promoted (new test_cases rows): {result['promoted']}")
    print(f"Skipped as duplicates: {result['skipped_duplicate']}")
    print(f"Errors: {result['errors']}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Promote low-scoring recent traces into test_cases")
    parser.add_argument("--hours", type=int, default=24, help="Lookback window in hours (default: 24)")
    args = parser.parse_args()

    run_async(main(args.hours))