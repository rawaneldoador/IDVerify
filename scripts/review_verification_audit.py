"""Summarize local verification audit metadata without opening face images."""
import argparse
from collections import Counter
import json
from pathlib import Path
from statistics import median, quantiles


def summarize(directory: Path) -> dict:
    decisions = Counter()
    reasons = Counter()
    timings = []
    both_crops = 0
    skipped = 0
    for path in sorted(directory.glob("*/result.json")):
        if path.parent.name.startswith("."):
            continue
        try:
            record = json.loads(path.read_text())
            result = record["result"]
            decision = result["decision"]
            duration = float(record["verification_ms"])
            case_reasons = set(result["reasons"])
            has_both_crops = {"id", "selfie"} <= record["crops"].keys()
        except (AttributeError, OSError, KeyError, ValueError, TypeError):
            skipped += 1
            continue
        decisions[decision] += 1
        reasons.update(case_reasons)
        timings.append(duration)
        both_crops += has_both_crops
    return {
        "cases": len(timings),
        "unreadable_records": skipped,
        "decisions": dict(decisions),
        "capture_and_comparison_reasons": dict(reasons),
        "cases_with_both_crops": both_crops,
        "verification_ms_p50": round(median(timings), 2) if timings else None,
        "verification_ms_p95": round(quantiles(timings, n=20, method="inclusive")[18], 2)
        if len(timings) > 1 else (timings[0] if timings else None),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    if not args.directory.is_dir():
        parser.error("The audit directory does not exist.")
    print(json.dumps(summarize(args.directory), indent=2))
