"""
Loads calibration/calibration_set.json into the test_cases table with
origin='calibration'.

Idempotent: each source example's id (e.g. "faith-001") is stamped as a prefix
on human_notes (e.g. "[faith-001] exact match"). Re-running the script skips
any id already present, so it's safe to run repeatedly as the calibration set
grows — you don't get duplicate rows just from re-seeding.

Does NOT call Groq and does NOT compute embeddings (both deferred — see
PROGRESS.md). This is a pure DB load.

Usage:
    PYTHONPATH=. python3 scripts/seed_calibration.py
    PYTHONPATH=. python3 scripts/seed_calibration.py --file ../calibration/calibration_set.json
"""
import argparse
import json
from pathlib import Path

from sqlalchemy import select

from app.asyncio_compat import run_async
from app.database import AsyncSessionLocal
from app.models import TestCase

CALIBRATION_PROJECT = "calibration"
DEFAULT_PATH = Path(__file__).resolve().parent.parent.parent / "calibration" / "calibration_set.json"


def note_prefix(source_id: str) -> str:
    return f"[{source_id}]"


async def already_seeded_ids(session) -> set[str]:
    """Return the set of source ids (e.g. 'faith-001') already loaded, by
    parsing the '[id] ...' prefix back out of human_notes."""
    result = await session.execute(
        select(TestCase.human_notes).where(TestCase.project == CALIBRATION_PROJECT)
    )
    seeded = set()
    for (notes,) in result.all():
        if notes and notes.startswith("["):
            seeded.add(notes.split("]")[0].lstrip("["))
    return seeded


async def seed(file_path: Path) -> None:
    with open(file_path) as f:
        examples = json.load(f)

    async with AsyncSessionLocal() as session:
        existing = await already_seeded_ids(session)
        inserted, skipped = 0, 0

        for ex in examples:
            if ex["id"] in existing:
                skipped += 1
                continue

            test_case = TestCase(
                project=CALIBRATION_PROJECT,
                dimension=ex["dimension"],
                prompt=ex["prompt"],
                context=ex.get("context"),
                response=ex["response"],
                origin="calibration",
                human_label=ex["human_label"],
                human_notes=f"{note_prefix(ex['id'])} {ex['human_notes']}",
                # embedding intentionally left NULL — computed in Phase 4
            )
            session.add(test_case)
            inserted += 1

        await session.commit()
        print(f"Seeded {inserted} new calibration test_cases ({skipped} already present, skipped).")


def main() -> None:
    parser = argparse.ArgumentParser(description="Seed calibration_set.json into test_cases")
    parser.add_argument("--file", type=Path, default=DEFAULT_PATH, help="Path to calibration_set.json")
    args = parser.parse_args()

    if not args.file.exists():
        raise SystemExit(f"Calibration file not found: {args.file}")

    run_async(seed(args.file))


if __name__ == "__main__":
    main()