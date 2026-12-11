"""Compare an ID photo with a selfie using injected vision models."""
from __future__ import annotations

import cv2
import numpy as np

from app.vision.alignment import align_face
from app.vision.contracts import FaceDetector, FaceRecognizer
from app.vision.quality import assess_face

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
        img = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
        return img  # None if invalid

    def _prepare(self, data, kind):
        """Returns (embedding | None, quality dict, reasons)."""
        img = self._decode(data)
        if img is None:
            return None, {}, [f"{kind}_invalid_image"]
        faces = self.det.detect(img)
        if not faces:
            return None, {}, [f"{kind}_no_face"]
        if kind == "selfie" and len(faces) > 1:
            return None, {}, ["selfie_multiple_faces"]
        face = max(faces, key=lambda f: (f.bbox[2] - f.bbox[0]) * (f.bbox[3] - f.bbox[1]))
        q = assess_face(img, face, self.limits)
        reasons = [f"{kind}_{r}" for r in q["reasons"]]
        emb = self.rec.embed(align_face(img, face.landmarks))
        return emb, q["metrics"], reasons

    def verify(self, id_bytes, selfie_bytes):
        id_emb, id_q, id_r = self._prepare(id_bytes, "id")
        sf_emb, sf_q, sf_r = self._prepare(selfie_bytes, "selfie")
        reasons = id_r + sf_r
        out = {"decision": "unable_to_verify", "similarity": None,
               "thresholds": {"match": self.t_high, "no_match": self.t_low},
               "quality": {"id": id_q, "selfie": sf_q}, "reasons": reasons}
        if id_emb is None or sf_emb is None:
            return out
        # The recognizer returns unit-normalized embeddings.
        score = float(np.dot(id_emb, sf_emb))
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
