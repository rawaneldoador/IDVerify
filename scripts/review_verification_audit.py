"""Summarize local verification audit metadata without opening face images."""
import argparse
from collections import Counter
import json
from pathlib import Path
from statistics import median, quantiles


def latency_stats(timings: list[float]) -> tuple[float | None, float | None]:
    if not timings:
        return None, None
    p95 = quantiles(timings, n=20, method="inclusive")[18] if len(timings) > 1 else timings[0]
    return round(median(timings), 2), round(p95, 2)


def summarize(directory: Path) -> dict:
    decisions = Counter()
    reasons = Counter()
    timings = []
    capture_outcomes = Counter()
    capture_reasons = Counter()
    capture_timings = []
    both_crops = 0
    skipped = 0
    for path in sorted(directory.glob("*/result.json")):
        if path.parent.name.startswith("."):
            continue
        try:
            record = json.loads(path.read_text())
            result = record["result"]
            if record.get("event") == "capture_check":
                kind = record["capture_kind"]
                outcome = "valid" if result["valid"] else "invalid"
                duration = float(record["processing_ms"])
                case_reasons = set(result["reasons"])
                capture_outcomes[f"{kind}_{outcome}"] += 1
                capture_timings.append(duration)
                capture_reasons.update(case_reasons)
                continue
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
    verify_p50, verify_p95 = latency_stats(timings)
    capture_p50, capture_p95 = latency_stats(capture_timings)
    return {
        "cases": len(timings),
        "unreadable_records": skipped,
        "decisions": dict(decisions),
        "capture_and_comparison_reasons": dict(reasons),
        "cases_with_both_crops": both_crops,
        "verification_ms_p50": verify_p50,
        "verification_ms_p95": verify_p95,
        "capture_checks": len(capture_timings),
        "capture_outcomes": dict(capture_outcomes),
        "capture_reasons": dict(capture_reasons),
        "capture_ms_p50": capture_p50,
        "capture_ms_p95": capture_p95,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    if not args.directory.is_dir():
        parser.error("The audit directory does not exist.")
    print(json.dumps(summarize(args.directory), indent=2))
