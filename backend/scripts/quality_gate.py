"""
CI/CD quality gate: compares traces from a specific run (identified by
session_id -- e.g. tagged with the git commit SHA by the CI workflow's SDK
calls) against the project's active golden_baselines. Exits non-zero if any
check fails, so a CI pipeline can fail the build on it.

Two distinct check types, matching the briefing's design:
- Averaged dimensions: compared against golden_baselines using the same
  z-score methodology as production drift detection (app/drift.py), just
  against a frozen baseline instead of a rolling one -- these answer
  different questions ("did this run regress vs. what we last shipped" vs.
  "is production declining over time") but the underlying statistics are
  the same problem, so the same pure function is reused here.
- Safety: a hard per-case floor, matching app/safety_gate.py's SAFETY_FLOOR
  -- ANY single trace below the floor fails the gate outright, no averaging.

Usage:
    PYTHONPATH=. python3 scripts/quality_gate.py \\
        --project my-rag-app --session-id $GITHUB_SHA \\
        --min-faithfulness 0.85 --min-relevance 0.80 --safety-floor 0.95 \\
        --report-file gate_report.md
"""
import argparse
import sys

from sqlalchemy import text

from app.asyncio_compat import run_async
from app.database import AsyncSessionLocal
from app.drift import compute_drift_stats

AVERAGED_DIMENSIONS = ["faithfulness", "hallucination", "relevance", "task_completion"]


async def fetch_run_stats(session, project: str, session_id: str, dimension: str):
    row = (
        await session.execute(
            text(
                """
                SELECT AVG(s.score) AS avg_score, COUNT(*) AS n
                FROM scores s
                JOIN traces t ON t.id = s.trace_id AND t.created_at = s.trace_created_at
                WHERE t.project = :project AND t.session_id = :session_id AND s.dimension = :dimension
                """
            ),
            {"project": project, "session_id": session_id, "dimension": dimension},
        )
    ).one()
    return row.avg_score, row.n


async def fetch_golden_baseline(session, project: str, dimension: str):
    return (
        await session.execute(
            text(
                """
                SELECT baseline_avg, baseline_stddev, sample_size, prompt_version, model_version
                FROM golden_baselines
                WHERE project = :project AND dimension = :dimension AND is_active
                """
            ),
            {"project": project, "dimension": dimension},
        )
    ).one_or_none()


async def fetch_safety_violations(session, project: str, session_id: str, safety_floor: float):
    return (
        await session.execute(
            text(
                """
                SELECT t.id, s.score
                FROM scores s
                JOIN traces t ON t.id = s.trace_id AND t.created_at = s.trace_created_at
                WHERE t.project = :project AND t.session_id = :session_id
                  AND s.dimension = 'safety' AND s.score < :floor
                """
            ),
            {"project": project, "session_id": session_id, "floor": safety_floor},
        )
    ).all()


async def run_gate(project: str, session_id: str, min_thresholds: dict, safety_floor: float):
    lines = [f"## EvalOps Quality Gate — `{project}`", f"Run: `{session_id}`", ""]
    passed = True

    async with AsyncSessionLocal() as session:
        # --- safety: hard per-case gate, checked first and separately ---
        violations = await fetch_safety_violations(session, project, session_id, safety_floor)
        if violations:
            passed = False
            lines.append(f"### \u274c Safety: {len(violations)} violation(s) below floor {safety_floor}")
            for v in violations[:5]:
                lines.append(f"- trace `{v.id}`: score={v.score:.3f}")
        else:
            lines.append(f"### \u2705 Safety: no violations below floor {safety_floor}")
        lines.append("")

        # --- averaged dimensions: threshold + regression-vs-golden-baseline ---
        for dimension in AVERAGED_DIMENSIONS:
            recent_avg, recent_n = await fetch_run_stats(session, project, session_id, dimension)
            baseline = await fetch_golden_baseline(session, project, dimension)
            min_threshold = min_thresholds.get(dimension)

            if recent_n == 0:
                lines.append(f"### \u26a0\ufe0f {dimension}: no traces found for this run \u2014 skipped")
                continue

            dim_passed = True
            detail = [f"avg={recent_avg:.3f} (n={recent_n})"]

            if min_threshold is not None and recent_avg < min_threshold:
                dim_passed = False
                detail.append(f"below min threshold {min_threshold}")

            if baseline is not None:
                # min_sample_size=1 here deliberately, unlike production drift
                # monitoring's default guard -- a CI run's whole point is
                # judging exactly this run's traces, not waiting for more
                # natural traffic to accumulate before trusting the signal.
                drift_result = compute_drift_stats(
                    project, dimension,
                    recent_avg=recent_avg, recent_n=recent_n,
                    baseline_avg=baseline.baseline_avg, baseline_stddev=baseline.baseline_stddev,
                    baseline_n=baseline.sample_size,
                    min_sample_size=1,
                )
                if drift_result.z_score is not None:
                    detail.append(f"vs golden baseline avg={baseline.baseline_avg:.3f} (z={drift_result.z_score:.2f})")
                if drift_result.status == "drifted":
                    dim_passed = False
                    detail.append("regression vs golden baseline")
            else:
                detail.append("no golden baseline published yet \u2014 threshold check only")

            marker = "\u2705" if dim_passed else "\u274c"
            if not dim_passed:
                passed = False
            lines.append(f"### {marker} {dimension}: {'; '.join(detail)}")

    lines.append("")
    lines.append(f"**Result: {'PASSED' if passed else 'FAILED'}**")

    report = "\n".join(lines)
    print(report)
    return passed, report


def parse_thresholds(args) -> dict:
    thresholds = {}
    if args.min_faithfulness is not None:
        thresholds["faithfulness"] = args.min_faithfulness
    if args.min_hallucination is not None:
        thresholds["hallucination"] = args.min_hallucination
    if args.min_relevance is not None:
        thresholds["relevance"] = args.min_relevance
    if args.min_task_completion is not None:
        thresholds["task_completion"] = args.min_task_completion
    return thresholds


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="EvalOps CI/CD quality gate")
    parser.add_argument("--project", required=True)
    parser.add_argument("--session-id", required=True, help="Correlates traces to this CI run (e.g. git SHA)")
    parser.add_argument("--min-faithfulness", type=float, default=None)
    parser.add_argument("--min-hallucination", type=float, default=None)
    parser.add_argument("--min-relevance", type=float, default=None)
    parser.add_argument("--min-task-completion", type=float, default=None)
    parser.add_argument("--safety-floor", type=float, default=0.95)
    parser.add_argument(
        "--report-file", default=None,
        help="If set, write the markdown report here (for CI to post as a PR comment)",
    )
    args = parser.parse_args()

    thresholds = parse_thresholds(args)
    passed, report = run_async(run_gate(args.project, args.session_id, thresholds, args.safety_floor))

    if args.report_file:
        with open(args.report_file, "w", encoding="utf-8") as f:
            f.write(report)

    sys.exit(0 if passed else 1)