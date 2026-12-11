"""
Shows the lowest-scoring GENUINE LFW pairs (with the detected face boxes drawn)
to understand why they fail: wrong face picked? bad alignment? label error?

Usage (project root):  python evaluation/inspect_errors.py --n 200
Output: evaluation/reports/worst_genuine.jpg  + printed list
"""
import argparse, pathlib, sys
ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "evaluation"))

import cv2
import numpy as np
from evaluate import read_pair_specs, DATA_HOME, REPORTS
from idverify.detection.scrfd import SCRFD
from idverify.alignment.align import align_face
from idverify.recognition.arcface import ArcFace


def face_emb(det, rec, img):
    faces = det.detect(img)
    if not faces:
        return None, None, 0
    h, w = img.shape[:2]
    cx, cy = w / 2, h / 2
    f = min(faces, key=lambda f: ((f.bbox[0] + f.bbox[2]) / 2 - cx) ** 2
                               + ((f.bbox[1] + f.bbox[3]) / 2 - cy) ** 2)
    return rec.embed(align_face(img, f.landmarks)), f, len(faces)

def draw(img, f, n_faces, text):
    img = cv2.resize(img, (250, 250)).copy()
    if f is not None:
        x1, y1, x2, y2 = [int(v) for v in f.bbox]
        cv2.rectangle(img, (x1, y1), (x2, y2), (0, 255, 0), 2)
        for px, py in f.landmarks:
            cv2.circle(img, (int(px), int(py)), 2, (0, 0, 255), -1)
    cv2.putText(img, f"{text} faces={n_faces}", (4, 244), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (0, 255, 255), 1)
    return img


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=200, help="genuine pairs to sample")
    ap.add_argument("--worst", type=int, default=8)
    ap.add_argument("--lfw_home", default=str(DATA_HOME / "lfw_home"))
    a = ap.parse_args()

    det = SCRFD(str(ROOT / "weights" / "det_10g.onnx"))
    rec = ArcFace(str(ROOT / "weights" / "w600k_r50.onnx"))
    specs, labels = read_pair_specs(a.lfw_home)
    genuine = [s for s, l in zip(specs, labels) if l == 1]
    rng = np.random.default_rng(0)
    genuine = [genuine[i] for i in rng.choice(len(genuine), min(a.n, len(genuine)), replace=False)]

    results = []
    for i, (pa, pb) in enumerate(genuine):
        ia, ib = cv2.imread(pa), cv2.imread(pb)
        ea, fa, na = face_emb(det, rec, ia)
        eb, fb, nb = face_emb(det, rec, ib)
        if ea is not None and eb is not None:
            results.append((float(ea @ eb), pa, pb, ia, ib, fa, fb, na, nb))
        if (i + 1) % 50 == 0:
            print(f"  {i + 1}/{len(genuine)}", flush=True)

    results.sort(key=lambda r: r[0])
    scores = np.array([r[0] for r in results])
    print(f"\nGenuine pairs scored: {len(results)}  |  mean={scores.mean():.3f}  "
          f"below 0.2: {(scores < 0.2).sum()}  below 0.0: {(scores < 0).sum()}")
    rows = []
    for s, pa, pb, ia, ib, fa, fb, na, nb in results[:a.worst]:
        print(f"{s:6.3f}  {pathlib.Path(pa).name}  vs  {pathlib.Path(pb).name}")
        rows.append(np.hstack([draw(ia, fa, na, f"{s:.2f}"), draw(ib, fb, nb, "")]))
    REPORTS.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(REPORTS / "worst_genuine.jpg"), np.vstack(rows))
    print("saved", REPORTS / "worst_genuine.jpg")