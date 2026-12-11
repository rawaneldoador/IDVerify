"""IDVerifier: the single class the API calls."""
import pathlib
import cv2
import numpy as np
from .detection.scrfd import SCRFD
from .alignment.align import align_face
from .recognition.arcface import ArcFace, cosine
from .quality.assess import assess_face

WEIGHTS = pathlib.Path(__file__).resolve().parents[1] / "weights"

# PLACEHOLDERS - must be calibrated on real data (LFW + degraded pairs).
T_HIGH = 0.40   # score >= T_HIGH            -> match
T_LOW = 0.25    # score <  T_LOW             -> no_match; in between -> unable_to_verify


class IDVerifier:
    def __init__(self, weights_dir=WEIGHTS, t_high=T_HIGH, t_low=T_LOW, quality_limits=None):
        weights_dir = pathlib.Path(weights_dir)
        self.det = SCRFD(str(weights_dir / "det_10g.onnx"))
        self.rec = ArcFace(str(weights_dir / "w600k_r50.onnx"))
        self.t_high, self.t_low, self.limits = t_high, t_low, quality_limits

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
        score = cosine(id_emb, sf_emb)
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