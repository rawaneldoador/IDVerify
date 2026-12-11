"""Simple image-quality checks on a detected face. Returns metrics + reasons."""
import cv2
import numpy as np

DEFAULT_LIMITS = {
    "min_face_width": 60,      # px
    "min_blur": 20.0,          # variance of Laplacian (on a 112x112 face crop)
    "min_brightness": 60,      # mean gray level
    "max_brightness": 200,
    "min_contrast": 15,        # std of gray level
    "max_yaw": 0.6,            # 0 = frontal, bigger = turned
    "min_det_score": 0.7,
}


def estimate_yaw(landmarks):
    """Rough yaw from 5 landmarks: where the nose sits between the two eyes (0 = centered)."""
    le, re, nose = landmarks[0], landmarks[1], landmarks[2]
    eye_dist = np.linalg.norm(re - le) + 1e-6
    proj = np.dot(nose - le, re - le) / (eye_dist ** 2)   # 0.5 when centered
    return float(abs(proj - 0.5) * 2)


def reasons_from_metrics(m, lim):
    """Applies the limits to a metrics dict -> list of reason strings."""
    reasons = []
    if m["face_width"] < lim["min_face_width"]: reasons.append("face_too_small")
    if m["blur"] < lim["min_blur"]:             reasons.append("blurry")
    if m["brightness"] < lim["min_brightness"]: reasons.append("too_dark")
    if m["brightness"] > lim["max_brightness"]: reasons.append("too_bright")
    if m["contrast"] < lim["min_contrast"]:     reasons.append("low_contrast")
    if m["yaw"] > lim["max_yaw"]:               reasons.append("face_not_frontal")
    if m["det_score"] < lim["min_det_score"]:   reasons.append("low_face_confidence")
    return reasons


def assess_face(img_bgr, face, limits=None):
    lim = {**DEFAULT_LIMITS, **(limits or {})}
    x1, y1, x2, y2 = [int(v) for v in face.bbox]
    h, w = img_bgr.shape[:2]
    crop = img_bgr[max(0, y1):min(h, y2), max(0, x1):min(w, x2)]
    gray = cv2.cvtColor(cv2.resize(crop, (112, 112)), cv2.COLOR_BGR2GRAY)

    m = {
        "face_width": int(x2 - x1),
        "blur": float(cv2.Laplacian(gray, cv2.CV_64F).var()),
        "brightness": float(gray.mean()),
        "contrast": float(gray.std()),
        "highlight_fraction": float(np.mean(gray >= 248)),
        "yaw": estimate_yaw(face.landmarks),
        "det_score": float(face.score),
    }
    reasons = reasons_from_metrics(m, lim)
    return {"metrics": m, "reasons": reasons, "ok": not reasons}
