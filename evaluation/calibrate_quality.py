"""
Calibrates the image-quality limits and evaluates the WHOLE system
(quality gate + matching + 3 decisions) on LFW pairs.

Step 1 (slow, ~15 min for 600 pairs): collects quality metrics + scores -> reports/quality_data.npz
Step 2 (instant): analysis. Re-run it with different limits as many times as you like.

  python evaluation/calibrate_quality.py --n_pairs 600
  python evaluation/calibrate_quality.py --analyze_only --set min_blur=40 --set min_face_width=60
"""
import argparse, json, pathlib, sys, time
ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "evaluation"))

import cv2
import numpy as np
import onnxruntime as ort
ort.set_default_logger_severity(3)

from evaluate import load_lfw, read_pair_specs, degrade, REPORTS
from idverify.detection.scrfd import SCRFD
from idverify.alignment.align import align_face
from idverify.recognition.arcface import ArcFace
from idverify.quality.assess import assess_face, reasons_from_metrics, DEFAULT_LIMITS

KEYS = ["face_width", "blur", "contrast", "brightness", "yaw", "det_score"]
DATA_FILE = REPORTS / "quality_data.npz"


# ---------------- step 1: collect ----------------
def analyze_image(det, rec, img):
    faces = det.detect(img)
    if not faces:
        return None
    h, w = img.shape[:2]
    cx, cy = w / 2, h / 2
    f = min(faces, key=lambda f: ((f.bbox[0] + f.bbox[2]) / 2 - cx) ** 2
                               + ((f.bbox[1] + f.bbox[3]) / 2 - cy) ** 2)
    m = assess_face(img, f)["metrics"]
    return rec.embed(align_face(img, f.landmarks)), [m[k] for k in KEYS]


def collect(specs, labels, det, rec, seed=0):
    rng = np.random.default_rng(seed)
    Y, SC, SD, M = [], [], [], []
    t0 = time.time()
    for i, (pa, pb) in enumerate(specs):
        a, b = cv2.imread(pa), cv2.imread(pb)
        ra, rd, rb = analyze_image(det, rec, a), analyze_image(det, rec, degrade(a, rng)), analyze_image(det, rec, b)
        if ra and rd and rb:
            Y.append(labels[i]); SC.append(float(ra[0] @ rb[0])); SD.append(float(rd[0] @ rb[0]))
            M.append([ra[1], rd[1], rb[1]])           # A clean, A degraded, B
        if (i + 1) % 50 == 0:
            print(f"  {i + 1}/{len(specs)} pairs ({time.time() - t0:.0f}s)", flush=True)
    REPORTS.mkdir(parents=True, exist_ok=True)
    np.savez(DATA_FILE, y=np.array(Y), s_clean=np.array(SC), s_deg=np.array(SD), M=np.array(M))
    print(f"saved {DATA_FILE}  ({len(Y)} pairs)")


# ---------------- step 2: analysis ----------------
def metrics_dict(row):
    return dict(zip(KEYS, row))


def pair_worst(Mc):
    """Mc: (n, 2 images, 6 metrics) -> worst value per pair for each metric."""
    W = {}
    W["face_width"] = Mc[:, :, 0].min(1)
    W["blur"] = Mc[:, :, 1].min(1)
    W["contrast"] = Mc[:, :, 2].min(1)
    W["brightness_dev"] = np.abs(Mc[:, :, 3] - 128).max(1)     # distance from mid-gray
    W["yaw"] = Mc[:, :, 4].max(1)
    W["det_score"] = Mc[:, :, 5].min(1)
    return W


LOW_IS_BAD = {"face_width", "blur", "contrast", "det_score"}


def analyze(limits, t_high, t_low):
    d = np.load(DATA_FILE)
    y, M = d["y"], d["M"]
    lim = {**DEFAULT_LIMITS, **limits}
    conds = {"clean": (d["s_clean"], [0, 2]), "degraded": (d["s_deg"], [1, 2])}
    print(f"\n{len(y)} pairs ({(y == 1).sum()} genuine / {(y == 0).sum()} impostor)")
    print("Limits in use:", {k: lim[k] for k in DEFAULT_LIMITS})

    # A) distribution of each metric and how many images the limits reject
    print("\n=== A) Metric distributions per image (p1 / p5 / median / p95 / p99) ===")
    for cname, idx_imgs in (("clean", [0, 2]), ("degraded", [1])):
        imgs = M[:, idx_imgs, :].reshape(-1, len(KEYS))
        print(f"-- {cname} images ({len(imgs)})")
        for j, k in enumerate(KEYS):
            p = np.percentile(imgs[:, j], [1, 5, 50, 95, 99])
            print(f"   {k:11s} " + "  ".join(f"{v:9.2f}" for v in p))
        rs = [reasons_from_metrics(metrics_dict(r), lim) for r in imgs]
        names = sorted({x for r in rs for x in r})
        flagged = np.mean([bool(r) for r in rs]) * 100
        detail = ", ".join(f"{n}: {np.mean([n in r for r in rs]) * 100:.1f}%" for n in names) or "none"
        print(f"   rejected by quality: {flagged:.1f}%   ({detail})")

    # B) does quality actually predict matching errors? (genuine pairs, both conditions pooled)
    print(f"\n=== B) Genuine pairs: matching reliability vs. quality (T_HIGH={t_high}) ===")
    print("Pairs are sorted from WORST to BEST quality and split in 5 groups.")
    pooled = {}
    for cname, (sc, idx_imgs) in conds.items():
        W = pair_worst(M[:, idx_imgs, :])
        for k, v in W.items():
            pooled.setdefault(k, []).append(v)
        pooled.setdefault("score", []).append(sc); pooled.setdefault("y", []).append(y)
    P = {k: np.concatenate(v) for k, v in pooled.items()}
    g = P["y"] == 1
    base = (P["score"][g] < t_high).mean() * 100
    print(f"overall: {g.sum()} genuine samples, {base:.1f}% below T_HIGH")
    for k in ["face_width", "blur", "contrast", "brightness_dev", "yaw", "det_score"]:
        v = P[k][g]; s = P["score"][g]
        order = np.argsort(v) if k in LOW_IS_BAD else np.argsort(-v)
        print(f"-- {k}  ({'low' if k in LOW_IS_BAD else 'high'} = bad)")
        for grp in np.array_split(order, 5):
            if len(grp) == 0: continue
            print(f"   {v[grp].min():9.2f} .. {v[grp].max():9.2f}   n={len(grp):4d}   "
                  f"mean score {s[grp].mean():.3f}   below T_HIGH {(s[grp] < t_high).mean() * 100:5.1f}%")

    # C) the whole system with the chosen limits
    print(f"\n=== C) Full system  (T_HIGH={t_high}, T_LOW={t_low}) ===")
    for cname, (sc, idx_imgs) in conds.items():
        rejected = np.array([any(reasons_from_metrics(metrics_dict(M[i, j]), lim) for j in idx_imgs)
                             for i in range(len(y))])
        match = ~rejected & (sc >= t_high)
        nomatch = ~rejected & (sc < t_low)
        gray = ~rejected & ~match & ~nomatch
        print(f"-- {cname}")
        for lbl, name in ((1, "same person "), (0, "different   ")):
            s = y == lbl
            print(f"   {name}: match {match[s].mean() * 100:5.1f}%  no_match {nomatch[s].mean() * 100:5.1f}%  "
                  f"unable(quality) {rejected[s].mean() * 100:5.1f}%  unable(gray zone) {gray[s].mean() * 100:5.1f}%")
        fa = match[y == 0].sum()
        print(f"   false accepts: {fa} of {(y == 0).sum()}  |  genuine wrongly rejected as no_match: "
              f"{nomatch[y == 1].sum()} of {(y == 1).sum()}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--n_pairs", type=int, default=600)
    ap.add_argument("--analyze_only", action="store_true")
    ap.add_argument("--set", action="append", default=[], help="override a limit, e.g. --set min_blur=40")
    ap.add_argument("--t_high", type=float, default=0.40)
    ap.add_argument("--t_low", type=float, default=0.25)
    ap.add_argument("--lfw_home", default=None, help="skip sklearn download, read an extracted LFW folder")
    a = ap.parse_args()
    if not a.analyze_only:
        det = SCRFD(str(ROOT / "weights" / "det_10g.onnx"), input_size=(320, 320))
        rec = ArcFace(str(ROOT / "weights" / "w600k_r50.onnx"))
        if a.lfw_home:
            specs, labels = read_pair_specs(a.lfw_home)
        else:
            specs, labels = load_lfw(a.n_pairs)
        collect(specs, labels, det, rec)
    overrides = {kv.split("=")[0]: float(kv.split("=")[1]) for kv in a.set}
    analyze(overrides, a.t_high, a.t_low)