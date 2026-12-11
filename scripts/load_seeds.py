"""Load a course's seed files into the database.

Run from the backend folder:
    python ../scripts/load_seeds.py --course demo
    python ../scripts/load_seeds.py --course demo --check-only     (checks the files, writes nothing)
"""
import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.course_brain.loader import load_into_db, read_seed_files, seed_demo_student, validate_seeds  # noqa: E402
from app.db.session import SessionLocal, init_db  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--course", default="demo", help="folder name under data/seeds/")
    ap.add_argument("--check-only", action="store_true", help="validate the seed files and stop")
    args = ap.parse_args()

    seed_dir = ROOT / "data" / "seeds" / args.course
    if not seed_dir.is_dir():
        sys.exit(f"No seed folder at {seed_dir}")

    data = read_seed_files(seed_dir)
    errors, warnings = validate_seeds(data)
    for w in warnings:
        print(f"  warning: {w}")
    if errors:
        print(f"\n{len(errors)} problem(s) found. Nothing was loaded:\n")
        for e in errors:
            print(f"  ERROR: {e}")
        sys.exit(1)
    print("Seed files are valid.")
    if args.check_only:
        return

    init_db()
    with SessionLocal() as db:
        summary = load_into_db(db, data)
        summary["demo_student"] = seed_demo_student(db)
    print("\nLoaded:")
    for k, v in summary.items():
        print(f"  {k}: {v}")


if __name__ == "__main__":
    main()
