"""
Publishes a golden baseline: scores every ACTIVE test_case for a project
(across the 4 averaged dimensions -- safety is a gate, never part of a
golden baseline, matching its exclusion from golden_baselines' CHECK
constraint since migration 0003) through the CURRENT judge, computes
avg/stddev/sample_size per dimension, and publishes it as the new active
golden_baselines row for that project+dimension.

Deliberately NOT automatic -- publishing a new golden baseline redefines
"acceptable quality" for the CI gate going forward. Invoked explicitly (e.g.
as a deploy-time step once the current test suite results are judged an
acceptable bar), not on a schedule.

Usage:
    PYTHONPATH=. python3 scripts/publish_golden_baseline.py \\
        --project my-rag-app --prompt-version v1.2 --model-version gpt-4o-mini
"""
import argparse
import statistics
import uuid

from sqlalchemy import select, text

from app.asyncio_compat import run_async
from app.database import AsyncSessionLocal
from app.judge.client import RateLimitedGroqClient
from app.judge.runner import score_dimension
from app.models import GoldenBaseline, TestCase

AVERAGED_DIMENSIONS = ["faithfulness", "hallucination", "relevance", "task_completion"]


async def publish(project: str, prompt_version: str, model_version: str) -> None:
    client = RateLimitedGroqClient()
    snapshot_id = uuid.uuid4()

    async with AsyncSessionLocal() as session:
        for dimension in AVERAGED_DIMENSIONS:
            result = await session.execute(
                select(TestCase).where(
                    TestCase.project == project,
                    TestCase.dimension == dimension,
                    TestCase.status == "active",
                )
            )
            test_cases = list(result.scalars().all())

            if not test_cases:
                print(f"[{dimension}] no active test_cases -- skipping")
                continue

            print(f"[{dimension}] scoring {len(test_cases)} test cases...")
            scores = []
            for i, tc in enumerate(test_cases, 1):
                judge_result = await score_dimension(client, dimension, tc.prompt, tc.context, tc.response)
                scores.append(judge_result["score"])
                print(f"  [{i}/{len(test_cases)}] score={judge_result['score']:.3f}")

            avg = statistics.mean(scores)
            stddev = statistics.stdev(scores) if len(scores) > 1 else 0.0

            # Only one active baseline per (project, dimension) -- deactivate
            # the previous one first, within the same transaction, so the
            # partial-unique-index from migration 0003 never sees two active
            # rows at once.
            await session.execute(
                text(
                    "UPDATE golden_baselines SET is_active = false "
                    "WHERE project = :project AND dimension = :dimension AND is_active"
                ),
                {"project": project, "dimension": dimension},
            )

            session.add(
                GoldenBaseline(
                    project=project,
                    prompt_version=prompt_version,
                    model_version=model_version,
                    dimension=dimension,
                    baseline_avg=avg,
                    baseline_stddev=stddev,
                    sample_size=len(scores),
                    test_suite_snapshot_id=snapshot_id,
                    is_active=True,
                )
            )
            print(f"[{dimension}] published: avg={avg:.3f} stddev={stddev:.3f} n={len(scores)}")

        await session.commit()

    print(f"\nGolden baseline published. snapshot_id={snapshot_id}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Publish a golden baseline for CI/CD comparison")
    parser.add_argument("--project", required=True)
    parser.add_argument("--prompt-version", required=True)
    parser.add_argument("--model-version", required=True)
    args = parser.parse_args()

    run_async(publish(args.project, args.prompt_version, args.model_version))