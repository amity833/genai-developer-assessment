"""Compare extraction outputs with hand-labelled true values, field by field.

Usage:
    python -m app.pipeline ../phase1_data --output outputs
    python scripts/compare_extraction.py --results outputs --golden golden_set
"""
import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.validation import flatten  # noqa: E402


def canonical(value) -> str:
    """Ignore differences in spacing, punctuation and case."""
    if isinstance(value, dict):
        value = "|".join(str(value.get(k, "")) for k in ("day", "month", "year"))
        return value
    return re.sub(r"[\W_]+", "", str(value)).lower()


def compare(result: dict, truth: dict) -> dict:
    result_flat, truth_flat = flatten(result), flatten(truth)
    return {field: canonical(result_flat.get(field, "")) == canonical(expected)
            for field, expected in truth_flat.items()}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--results", default="outputs")
    parser.add_argument("--golden", default="golden_set")
    args = parser.parse_args()

    matched, total, misses = 0, 0, Counter()
    for golden in sorted(Path(args.golden).glob("*.json")):
        result = Path(args.results) / golden.name
        if not result.exists():
            print(f"{golden.stem}: no result file, skipped")
            continue
        outcome = compare(json.loads(result.read_text(encoding="utf-8")),
                          json.loads(golden.read_text(encoding="utf-8")))
        wrong = [field for field, ok in outcome.items() if not ok]
        matched += len(outcome) - len(wrong)
        total += len(outcome)
        misses.update(wrong)
        print(f"{golden.stem}: {len(outcome) - len(wrong)}/{len(outcome)}"
              + (f"  mismatches: {', '.join(wrong)}" if wrong else ""))

    if not total:
        print("Nothing to compare")
        return 1
    print(f"\nOverall field accuracy: {matched / total:.1%} ({matched}/{total})")
    if misses:
        print("Most missed fields: " + ", ".join(f"{f} ({n})" for f, n in misses.most_common(5)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
