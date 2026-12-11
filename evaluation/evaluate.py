"""
Evaluation + threshold calibration on LFW pairs.

Two conditions are measured:
  clean    : image A vs image B, both untouched
  degraded : image A is degraded to look like an ID-card photo (small, blurry,
             JPEG, noise, color shift), image B (the "selfie") stays clean

Usage (from the project root):
  python evaluation/evaluate.py --n_pairs 1000
  python evaluation/evaluate.py --n_pairs 0      # all 6000 pairs, slower
"""
import argparse, json, pathlib, sys, time
ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import cv2
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from sklearn.metrics import roc_curve, roc_auc_score

from idverify.detection.scrfd import SCRFD
from idverify.alignment.align import align_face
from idverify.recognition.arcface import ArcFace

REPORTS = ROOT / "evaluation" / "reports"


# ---------- data ----------
# ---------- data ----------
DATA_HOME = ROOT / "data" / "sklearn_data"      # keep LFW on the project drive, not C:


def read_pair_specs(lfw_home):
    """Reads LFW pairs.txt -> list of (path_a, path_b), labels (1 = same person)."""
    folder = pathlib.Path(lfw_home) / "lfw_funneled"
    specs, labels = [], []
    for line in open(pathlib.Path(lfw_home) / "pairs.txt", encoding="utf-8"):
        c = line.strip().split("\t")
        if len(c) == 3:
            na, ia, nb, ib, y = c[0], int(c[1]), c[0], int(c[2]), 1
        elif len(c) == 4:
            na, ia, nb, ib, y = c[0], int(c[1]), c[2], int(c[3]), 0
        else:
            continue                              # header line
        fa = sorted((folder / na).iterdir())[ia - 1]
        fb = sorted((folder / nb).iterdir())[ib - 1]
        specs.append((str(fa), str(fb))); labels.append(y)
    return specs, np.array(labels)


def load_lfw(n_pairs, seed=0):
    from sklearn.datasets import fetch_lfw_pairs
    # only used to download/extract LFW; resize=0.1 keeps RAM usage tiny
    fetch_lfw_pairs(subset="test", resize=0.1, data_home=str(DATA_HOME))
    specs, labels = read_pair_specs(DATA_HOME / "lfw_home")
    if n_pairs and n_pairs < len(labels):
        rng = np.random.default_rng(seed)
        idx = np.concatenate([
            rng.choice(np.where(labels == 1)[0], n_pairs // 2, replace=False),
            rng.choice(np.where(labels == 0)[0], n_pairs - n_pairs // 2, replace=False)])
        specs, labels = [specs[i] for i in idx], labels[idx]
    return specs, labels


# ---------- ID-card style degradation ----------
def degrade(img, rng):
    h, w = img.shape[:2]
    s = rng.uniform(0.5, 0.8)                                       # lower resolution
    out = cv2.resize(img, (int(w * s), int(h * s)), interpolation=cv2.INTER_AREA)
    sigma = rng.uniform(0, 1.5)
    if sigma > 0.3:
        out = cv2.GaussianBlur(out, (0, 0), sigma)                  # blur
    out = out.astype(np.float32) * rng.uniform(0.7, 1.2) + rng.uniform(-20, 20)  # contrast/brightness
    out += rng.normal(0, rng.uniform(0, 6), out.shape)              # noise
    out = np.clip(out, 0, 255).astype(np.uint8)
    q = int(rng.integers(20, 61))                                   # strong JPEG
    _, enc = cv2.imencode(".jpg", out, [cv2.IMWRITE_JPEG_QUALITY, q])
    return cv2.imdecode(enc, cv2.IMREAD_COLOR)


# ---------- scoring ----------
def embed(det, rec, img):
    faces = det.detect(img)
    if not faces:
        return None
    h, w = img.shape[:2]
    cx, cy = w / 2, h / 2
    f = min(faces, key=lambda f: ((f.bbox[0] + f.bbox[2]) / 2 - cx) ** 2
                               + ((f.bbox[1] + f.bbox[3]) / 2 - cy) ** 2)
    return rec.embed(align_face(img, f.landmarks))


def score_pairs(pairs, labels, det, rec, seed=0):
    rng = np.random.default_rng(seed)
    rows, fails = [], 0
    t0 = time.time()
    for i, (a, b) in enumerate(pairs):
        a = cv2.imread(a) if isinstance(a, str) else a
        b = cv2.imread(b) if isinstance(b, str) else b
        ea, ea_d, eb = embed(det, rec, a), embed(det, rec, degrade(a, rng)), embed(det, rec, b)
        if ea is None or eb is None or ea_d is None:
            fails += 1
        else:
            rows.append((labels[i], float(ea @ eb), float(ea_d @ eb)))
        if (i + 1) % 100 == 0:
            print(f"  {i + 1}/{len(pairs)} pairs  ({time.time() - t0:.0f}s)", flush=True)
    arr = np.array(rows)
    return arr[:, 0].astype(int), arr[:, 1], arr[:, 2], fails


# ---------- metrics ----------
def at_threshold(labels, scores, t):
    pred = scores >= t
    tp = int(((pred == 1) & (labels == 1)).sum()); fp = int(((pred == 1) & (labels == 0)).sum())
    tn = int(((pred == 0) & (labels == 0)).sum()); fn = int(((pred == 0) & (labels == 1)).sum())
    return {"threshold": float(t),
            "accuracy": (tp + tn) / len(labels),
            "precision": tp / (tp + fp) if tp + fp else 0.0,
            "recall": tp / (tp + fn) if tp + fn else 0.0,
            "FAR": fp / (fp + tn) if fp + tn else 0.0,
            "FRR": fn / (fn + tp) if fn + tp else 0.0}


def compute_metrics(labels, scores, far_targets=(0.01, 0.001)):
    fpr, tpr, thr = roc_curve(labels, scores)
    fnr = 1 - tpr
    i = int(np.argmin(np.abs(fpr - fnr)))
    res = {"auc": float(roc_auc_score(labels, scores)),
           "eer": float((fpr[i] + fnr[i]) / 2),
           "at_eer": at_threshold(labels, scores, thr[i])}
    for far in far_targets:
        j = np.where(fpr <= far)[0][-1]
        res[f"at_far_{far}"] = at_threshold(labels, scores, thr[j])
    k = np.where(fnr <= 0.01)[0][0]                       # candidate T_low: FRR <= 1%
    res["t_low_candidate"] = float(thr[k])
    res["_roc"] = (fpr, tpr)
    return res


# ---------- plots ----------
def plot_all(labels, s_clean, s_deg, m_clean, m_deg):
    plt.figure(figsize=(6, 5))
    for name, m in (("clean", m_clean), ("degraded (ID-like)", m_deg)):
        fpr, tpr = m["_roc"]
        plt.plot(np.maximum(fpr, 1e-5), tpr, label=f"{name}  AUC={m['auc']:.4f}  EER={m['eer']*100:.2f}%")
    plt.xscale("log"); plt.xlabel("FAR"); plt.ylabel("TAR (1 - FRR)"); plt.grid(alpha=.3)
    plt.legend(loc="lower right"); plt.title("ROC"); plt.tight_layout()
    plt.savefig(REPORTS / "roc.png", dpi=150); plt.close()

    fig, ax = plt.subplots(1, 2, figsize=(11, 4), sharey=True)
    for a, name, s in zip(ax, ("clean", "degraded (ID-like)"), (s_clean, s_deg)):
        a.hist(s[labels == 1], bins=40, alpha=.6, label="genuine")
        a.hist(s[labels == 0], bins=40, alpha=.6, label="impostor")
        a.set_title(name); a.set_xlabel("cosine similarity"); a.legend()
    plt.tight_layout(); plt.savefig(REPORTS / "score_distributions.png", dpi=150); plt.close()


# ---------- main ----------
def run(pairs, labels, det, rec):
    print(f"Scoring {len(pairs)} pairs ...")
    y, s_clean, s_deg, fails = score_pairs(pairs, labels, det, rec)
    m_clean, m_deg = compute_metrics(y, s_clean), compute_metrics(y, s_deg)
    plot_all(y, s_clean, s_deg, m_clean, m_deg)
    np.savetxt(REPORTS / "scores.csv", np.c_[y, s_clean, s_deg], delimiter=",",
               header="label,score_clean,score_degraded", comments="")
    out = {"n_pairs_scored": int(len(y)), "pairs_failed_detection": fails,
           "genuine": int((y == 1).sum()), "impostor": int((y == 0).sum()),
           "clean": {k: v for k, v in m_clean.items() if k != "_roc"},
           "degraded": {k: v for k, v in m_deg.items() if k != "_roc"}}
    (REPORTS / "results.json").write_text(json.dumps(out, indent=2))

    print(f"\nScored {len(y)} pairs ({out['genuine']} genuine / {out['impostor']} impostor), "
          f"{fails} skipped (no face detected)")
    print(f"{'':10s}{'AUC':>9s}{'EER %':>8s}{'T@FAR1%':>10s}{'T@FAR0.1%':>11s}{'FRR@0.1%':>10s}")
    for name, m in (("clean", m_clean), ("degraded", m_deg)):
        print(f"{name:10s}{m['auc']:9.4f}{m['eer']*100:8.2f}{m['at_far_0.01']['threshold']:10.3f}"
              f"{m['at_far_0.001']['threshold']:11.3f}{m['at_far_0.001']['FRR']*100:9.1f}%")
    print(f"\nSuggested (from degraded/ID-like): T_high = {m_deg['at_far_0.001']['threshold']:.3f}  "
          f"(FAR 0.1%),  T_low = {m_deg['t_low_candidate']:.3f}  (FRR 1%)")
    print(f"Reports saved in {REPORTS}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--n_pairs", type=int, default=1000, help="0 = all 6000 pairs")
    a = ap.parse_args()
    REPORTS.mkdir(parents=True, exist_ok=True)
    det = SCRFD(str(ROOT / "weights" / "det_10g.onnx"), input_size=(320, 320))
    rec = ArcFace(str(ROOT / "weights" / "w600k_r50.onnx"))
    pairs, labels = load_lfw(a.n_pairs)
    run(pairs, labels, det, rec)