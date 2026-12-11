"""Measure the full verifier on a CSV of labeled ID/selfie pairs."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import csv
import json
from pathlib import Path
import sys
from time import perf_counter

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.infrastructure.verification import create_verifier


def read_pairs(manifest: Path) -> list[tuple[bytes, bytes, str]]:
    pairs = []
    with manifest.open(newline="", encoding="utf-8") as source:
        rows = csv.DictReader(source)
        required = {"id_image", "selfie_image", "same_person"}
        if not rows.fieldnames or not required.issubset(rows.fieldnames):
            raise ValueError("CSV columns must include id_image, selfie_image and same_person")
        for row in rows:
            if row["same_person"] not in {"0", "1"}:
                raise ValueError("same_person must be 1 (genuine) or 0 (impostor)")
            pairs.append((
                (manifest.parent / row["id_image"]).read_bytes(),
                (manifest.parent / row["selfie_image"]).read_bytes(),
                "genuine" if row["same_person"] == "1" else "impostor",
            ))
    if not pairs:
        raise ValueError("The manifest has no pairs")
    return pairs


def benchmark(pairs: list[tuple[bytes, bytes, str]], workers: int, *, face_only: bool = False) -> dict:
    verifier = create_verifier(require_card=not face_only)
    for id_image, selfie_image, _ in pairs[:4]:
        verifier.verify(id_image, selfie_image)

    def verify_pair(pair):
        id_image, selfie_image, label = pair
        start = perf_counter()
        result = verifier.verify(id_image, selfie_image)
        return label, result, 1000 * (perf_counter() - start)

    start = perf_counter()
    if workers == 1:
        results = list(map(verify_pair, pairs))
    else:
        with ThreadPoolExecutor(max_workers=workers) as pool:
            results = list(pool.map(verify_pair, pairs))
    elapsed = perf_counter() - start

    decisions = {
        label: dict.fromkeys(("match", "no_match", "unable_to_verify"), 0)
        for label in ("genuine", "impostor")
    }
    reasons = Counter()
    times = []
    for label, result, duration in results:
        decisions[label][result["decision"]] += 1
        reasons.update(set(result["reasons"]))
        times.append(duration)
    genuine = sum(decisions["genuine"].values())
    impostor = sum(decisions["impostor"].values())
    return {
        "pairs": len(pairs),
        "workers": workers,
        "mode": "face_only" if face_only else "capture_validation",
        "decisions": decisions,
        "false_accept_rate": decisions["impostor"]["match"] / impostor if impostor else None,
        "true_accept_rate": decisions["genuine"]["match"] / genuine if genuine else None,
        "reasons": dict(reasons),
        "latency_ms": {
            "p50": round(float(np.percentile(times, 50)), 1),
            "p95": round(float(np.percentile(times, 95)), 1),
        },
        "pairs_per_second": round(len(pairs) / elapsed, 2),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--workers", type=int, default=1)
    parser.add_argument("--face-only", action="store_true", help="Compare face pair datasets that contain no ID cards")
    args = parser.parse_args()
    if args.workers < 1:
        parser.error("--workers must be at least 1")
    try:
        print(json.dumps(benchmark(read_pairs(args.manifest), args.workers, face_only=args.face_only), indent=2))
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
