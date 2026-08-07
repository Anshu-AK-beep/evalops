"""
Runs drift detection across every (project, dimension) pair that has a
stored baseline, and prints a report. Meant to be run manually for now, or
wired into Phase 3's dashboard / an alerting integration later -- this script
itself doesn't alert anywhere, just reports.

Usage:
    PYTHONPATH=. python3 scripts/check_drift.py
"""
from sqlalchemy import text

from app.asyncio_compat import run_async
from app.database import AsyncSessionLocal
from app.drift import check_drift


async def main() -> None:
    async with AsyncSessionLocal() as session:
        pairs = (
            await session.execute(
                text("SELECT DISTINCT project, dimension FROM drift_baselines ORDER BY project, dimension")
            )
        ).all()

        if not pairs:
            print("No drift_baselines rows yet -- nothing to check. The nightly pg_cron job "
                  "(compute-drift-baselines-nightly) needs to have run at least once, or you "
                  "can call SELECT compute_drift_baselines(); manually to seed one now.")
            return

        print(f"Checking drift for {len(pairs)} project/dimension pairs...\n")
        for project, dimension in pairs:
            result = await check_drift(session, project, dimension)

            if result.status == "no_baseline":
                print(f"[{project} / {dimension}] no baseline")
            elif result.status == "insufficient_data":
                print(
                    f"[{project} / {dimension}] insufficient recent data "
                    f"(n={result.recent_n}, need >= 10) -- skipped to avoid false positive"
                )
            elif result.status == "drifted":
                print(
                    f"[{project} / {dimension}] *** DRIFT DETECTED *** "
                    f"recent_avg={result.recent_avg:.3f} (n={result.recent_n}) vs "
                    f"baseline_avg={result.baseline_avg:.3f} (n={result.baseline_n}) "
                    f"z={result.z_score:.2f}"
                )
            else:
                print(
                    f"[{project} / {dimension}] ok — recent_avg={result.recent_avg:.3f} "
                    f"vs baseline_avg={result.baseline_avg:.3f} (z={result.z_score:.2f})"
                )


if __name__ == "__main__":
    run_async(main())