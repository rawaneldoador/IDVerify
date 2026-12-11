"""Compare an ID photo with a selfie using injected vision models."""
from __future__ import annotations

import cv2
import numpy as np

from app.vision.alignment import align_face
from app.vision.contracts import FaceDetector, FaceRecognizer
from app.vision.quality import DEFAULT_LIMITS, assess_face
from app.vision.tiling import find_close_faces, find_small_face, refine_detected_face

# PLACEHOLDERS - must be calibrated on real data (LFW + degraded pairs).
T_HIGH = 0.40   # score >= T_HIGH            -> match
T_LOW = 0.25    # score <  T_LOW             -> no_match; in between -> unable_to_verify


class IDVerifier:
    def __init__(
        self,
        detector: FaceDetector,
        recognizer: FaceRecognizer,
        *,
        t_high: float = T_HIGH,
        t_low: float = T_LOW,
        quality_limits: dict[str, int | float] | None = None,
    ):
        self.det = detector
        self.rec = recognizer
        self.t_high = t_high
        self.t_low = t_low
        self.limits = quality_limits

    @staticmethod
    def _decode(data):
        if not data:
            return None
        try:
            return cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
        except cv2.error:
            return None

    def _prepare(self, data, kind):
        """Returns (aligned face | None, quality dict, reasons)."""
        img = self._decode(data)
        if img is None:
            return None, {}, [f"{kind}_invalid_image"]
        faces = self.det.detect(img)
        primary_detection = bool(faces)
        if not faces:
            faces = find_close_faces(self.det, img)
        if not faces and kind == "id":
            face = find_small_face(self.det, img)
            if face is not None:
                faces = [face]
        if not faces:
            return None, {}, [f"{kind}_no_face"]
        if kind == "selfie" and len(faces) > 1:
            return None, {}, ["selfie_multiple_faces"]
        face = max(faces, key=lambda f: f.area)
        minimum_confidence = (self.limits or {}).get("min_det_score", DEFAULT_LIMITS["min_det_score"])
        if kind == "id" and primary_detection and face.score < minimum_confidence:
            face = refine_detected_face(self.det, img, face)
        q = assess_face(img, face, self.limits)
        reasons = [f"{kind}_{r}" for r in q["reasons"]]
        try:
            aligned = align_face(img, face.landmarks)
        except ValueError:
            return None, q["metrics"], reasons + [f"{kind}_alignment_failed"]
        return aligned, q["metrics"], reasons

    def verify(self, id_bytes, selfie_bytes):
        id_face, id_q, id_r = self._prepare(id_bytes, "id")
        sf_face, sf_q, sf_r = self._prepare(selfie_bytes, "selfie")
        reasons = id_r + sf_r
        out = {"decision": "unable_to_verify", "similarity": None,
               "thresholds": {"match": self.t_high, "no_match": self.t_low},
               "quality": {"id": id_q, "selfie": sf_q}, "reasons": reasons}
        if id_face is None or sf_face is None:
            return out
        id_emb = self.rec.embed(id_face)
        sf_emb = self.rec.embed(sf_face)
        # The recognizer returns unit-normalized embeddings.
        score = float(np.dot(id_emb, sf_emb))
        if not np.isfinite(score):
            reasons.append("invalid_similarity")
            return out
        out["similarity"] = round(score, 4)
        if reasons:                      # bad quality -> never trust the score
            return out
        if score >= self.t_high:
            out["decision"] = "match"
        elif score < self.t_low:
            out["decision"] = "no_match"
        else:
            out["reasons"].append("score_in_gray_zone")
        return out
