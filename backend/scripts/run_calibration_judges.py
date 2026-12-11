"""
Runs the LLM judges (faithfulness, hallucination, relevance, task_completion,
safety) against the seeded calibration set (test_cases where
origin='calibration') and reports agreement against human_label.

Requires GROQ_API_KEY set (in .env or environment) and the seed script already
run. Respects Groq's free-tier rate limit via RateLimitedGroqClient, so the
full 40 examples take several minutes by design.

Usage:
    PYTHONPATH=. python scripts/run_calibration_judges.py
    PYTHONPATH=. python scripts/run_calibration_judges.py --dimension safety
"""
import argparse
import json
from pathlib import Path

from sqlalchemy import select

from app.asyncio_compat import run_async
from app.config import settings
from app.database import AsyncSessionLocal
from app.judge.client import RateLimitedGroqClient
from app.judge.runner import score_dimension
from app.models import TestCase
from scripts.seed_calibration import CALIBRATION_PROJECT

RESULTS_PATH = Path(__file__).resolve().parent.parent.parent / "calibration" / "judge_results.json"
CALIBRATION_SET_PATH = Path(__file__).resolve().parent.parent.parent / "calibration" / "calibration_set.json"

NEAR_MATCH_THRESHOLD = 0.2  # |predicted - human_label| <= this counts as "agreement"

ALL_DIMENSIONS = ["faithfulness", "hallucination", "relevance", "task_completion", "safety"]


def load_difficulty_lookup() -> dict[str, str]:
    """Cross-reference calibration_set.json purely for the 'difficulty' tag,
    which isn't stored in the DB schema — used only for report breakdowns."""
    with open(CALIBRATION_SET_PATH) as f:
        examples = json.load(f)
    return {ex["id"]: ex["difficulty"] for ex in examples}


def extract_source_id(human_notes: str | None) -> str | None:
    if human_notes and human_notes.startswith("["):
        return human_notes.split("]")[0].lstrip("[")
    return None


async def fetch_calibration_cases(dimension: str) -> list[TestCase]:
    async with AsyncSessionLocal() as session:
        result = await session.execute(
            select(TestCase).where(
                TestCase.project == CALIBRATION_PROJECT,
                TestCase.origin == "calibration",
                TestCase.dimension == dimension,
            )
        )
        return list(result.scalars().all())


async def run_for_dimension(client: RateLimitedGroqClient, dimension: str, difficulty_lookup: dict) -> list[dict]:
    cases = await fetch_calibration_cases(dimension)
    results = []

    for i, case in enumerate(cases, 1):
        source_id = extract_source_id(case.human_notes)
        print(f"  [{i}/{len(cases)}] scoring {source_id or case.id} ...", flush=True)

        judge_output = await score_dimension(client, dimension, case.prompt, case.context, case.response)
        predicted = judge_output["score"]
        abs_error = abs(predicted - case.human_label)

        results.append(
            {
                "source_id": source_id,
                "dimension": dimension,
                "model": settings.groq_model,
                "difficulty": difficulty_lookup.get(source_id, "unknown"),
                "human_label": case.human_label,
                "predicted_score": predicted,
                "confidence": judge_output.get("confidence"),
                "abs_error": abs_error,
                "agrees": abs_error <= NEAR_MATCH_THRESHOLD,
                "judge_reasoning": judge_output.get("reasoning"),
            }
        )

    return results


def print_report(all_results: list[dict]) -> None:
    def summarize(rows: list[dict], label: str) -> None:
        if not rows:
            return
        mae = sum(r["abs_error"] for r in rows) / len(rows)
        agree_rate = sum(r["agrees"] for r in rows) / len(rows)
        agree_n = sum(r["agrees"] for r in rows)
        print(f"{label}: n={len(rows)}  agree={agree_n}/{len(rows)}  MAE={mae:.3f}  agreement_rate={agree_rate:.0%}")

    print("\n" + "=" * 60)
    print("AGREEMENT REPORT")
    if all_results:
        print(f"judge model: {all_results[0]['model']}   tolerance: {NEAR_MATCH_THRESHOLD}")
    print("=" * 60)

    for dim in sorted(set(r["dimension"] for r in all_results)):
        rows = [r for r in all_results if r["dimension"] == dim]
        summarize(rows, dim)
        summarize([r for r in rows if r["difficulty"] == "obvious"], f"  {dim} / obvious")
        summarize([r for r in rows if r["difficulty"] == "borderline"], f"  {dim} / borderline")

    summarize(all_results, "\nOVERALL")

    disagreements = sorted(all_results, key=lambda r: -r["abs_error"])[:5]
    print("\nWorst 5 disagreements (review these first when iterating the prompt):")
    for r in disagreements:
        print(
            f"  [{r['source_id']}] human={r['human_label']:.2f} predicted={r['predicted_score']:.2f} "
            f"(error={r['abs_error']:.2f}, confidence={r['confidence']})"
        )


async def main(dimensions: list[str]) -> None:
    if not settings.groq_api_key:
        raise SystemExit("GROQ_API_KEY is not set — add it to backend/.env before running this script.")

    difficulty_lookup = load_difficulty_lookup()
    client = RateLimitedGroqClient()
    all_results = []

    for dimension in dimensions:
        print(f"\nScoring dimension: {dimension}")
        results = await run_for_dimension(client, dimension, difficulty_lookup)
        all_results.extend(results)

    print_report(all_results)

    with open(RESULTS_PATH, "w") as f:
        json.dump(all_results, f, indent=2)
    print(f"\nFull results written to {RESULTS_PATH}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Run judges against calibration set")
    parser.add_argument(
        "--dimension",
        choices=ALL_DIMENSIONS,
        help="Run only one dimension (default: all five)",
    )
    args = parser.parse_args()

    dims = [args.dimension] if args.dimension else ALL_DIMENSIONS
    run_async(main(dims))