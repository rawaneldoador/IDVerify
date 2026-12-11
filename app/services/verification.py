"""Compare an ID photo with a selfie using injected vision models."""
from __future__ import annotations

from time import perf_counter
from typing import Literal, Protocol

import cv2
import numpy as np

from app.vision.alignment import align_face
from app.vision.capture import capture_metrics, decode_capture, has_upright_landmarks
from app.vision.card import card_detail_ratio, cropped_card_candidate, cropped_card_text_rows, find_card
from app.vision.contracts import FaceDetector, FaceRecognizer
from app.vision.quality import DEFAULT_LIMITS, assess_face
from app.vision.tiling import find_close_faces, find_small_face, refine_detected_face

# PLACEHOLDERS - must be calibrated on real data (LFW + degraded pairs).
T_HIGH = 0.40   # score >= T_HIGH            -> match
T_LOW = 0.25    # score <  T_LOW             -> no_match; in between -> unable_to_verify


CaptureKind = Literal["id", "selfie"]


class VerificationAudit(Protocol):
    def write_capture(self, kind: CaptureKind, result: dict, elapsed_ms: float) -> str | None: ...

    def write(
        self,
        result: dict,
        id_face: np.ndarray | None,
        selfie_face: np.ndarray | None,
        elapsed_ms: float,
    ) -> str | None: ...


class IDVerifier:
    def __init__(
        self,
        detector: FaceDetector,
        recognizer: FaceRecognizer,
        *,
        t_high: float = T_HIGH,
        t_low: float = T_LOW,
        quality_limits: dict[str, int | float] | None = None,
        require_card: bool = True,
        audit: VerificationAudit | None = None,
    ):
        self.det = detector
        self.rec = recognizer
        self.t_high = t_high
        self.t_low = t_low
        self.limits = quality_limits
        self.require_card = require_card
        self.audit = audit

    def check_capture(self, data: bytes, kind: CaptureKind) -> dict:
        started = perf_counter()
        aligned, metrics, reasons = self._prepare(data, kind)
        result = {"valid": aligned is not None and not reasons, "quality": metrics, "reasons": reasons}
        if self.audit is not None:
            audit_id = self.audit.write_capture(kind, result, (perf_counter() - started) * 1000)
            if audit_id:
                result["audit_id"] = audit_id
        return result

    def _prepare(self, data: bytes, kind: CaptureKind):
        image, error = decode_capture(data)
        if error is not None:
            return None, {}, [f"{kind}_{error}"]

        height, width = image.shape[:2]
        metrics = {"image_width": width, "image_height": height}
        reasons = []
        cropped_card = False
        if self.require_card and kind == "id":
            card = find_card(image)
            if card is None:
                candidate = cropped_card_candidate(image)
                if candidate is None:
                    return None, metrics, ["id_card_not_found"]
                cropped_card = True
                image = candidate
                metrics["card_width"] = image.shape[1]
                if image.shape[1] < 400:
                    reasons.append("id_card_too_small")
            else:
                metrics.update(card_coverage=card.coverage, card_width=card.width)
                if card.coverage < 0.20 or card.width < 400:
                    reasons.append("id_card_too_small")
                image = card.rectify(image)

        faces = self.det.detect(image)
        if self.require_card and kind == "id" and not any(map(has_upright_landmarks, faces)):
            # Landscape framing leaves two possible orientations. An upside-down
            # detection can still have a bounding box but inconsistent landmarks.
            rotated = cv2.rotate(image, cv2.ROTATE_180)
            rotated_faces = self.det.detect(rotated)
            if rotated_faces and (not faces or any(map(has_upright_landmarks, rotated_faces))):
                faces = rotated_faces
                image = rotated
        primary_detection = bool(faces)
        if not faces:
            faces = find_close_faces(self.det, image)
        if not faces and kind == "id":
            face = find_small_face(self.det, image)
            if face is not None:
                faces = [face]
        if not faces:
            if cropped_card:
                return None, metrics, ["id_card_not_found"]
            return None, metrics, reasons + [f"{kind}_no_face"]
        if kind == "selfie" and len(faces) > 1:
            return None, metrics, ["selfie_multiple_faces"]

        face = max(faces, key=lambda item: item.area)
        if self.require_card and kind == "id" and any(
            other is not face and other.area >= 0.75 * face.area for other in faces
        ):
            return None, metrics, reasons + ["id_ambiguous_portrait"]

        minimum_confidence = (self.limits or {}).get("min_det_score", DEFAULT_LIMITS["min_det_score"])
        if kind == "id" and primary_detection and face.score < minimum_confidence:
            face = refine_detected_face(self.det, image, face)
        if cropped_card:
            print_rows = cropped_card_text_rows(image, face.bbox)
            metrics["card_text_rows"] = print_rows
            if print_rows < 3:
                return None, metrics, ["id_card_not_found"]

        quality = assess_face(image, face, self.limits)
        metrics.update(quality["metrics"])
        reasons.extend(f"{kind}_{reason}" for reason in quality["reasons"])
        if self.require_card:
            capture = capture_metrics(image, face)
            metrics.update(capture)
            if capture["face_border_margin"] < 0.01:
                reasons.append(f"{kind}_face_clipped")
            if kind == "id":
                detail_ratio = card_detail_ratio(image, face.bbox)
                metrics["card_detail_ratio"] = detail_ratio
                if detail_ratio < 0.012:
                    reasons.append("id_card_details_unclear")
                if capture["eye_distance"] < 18:
                    reasons.append("id_portrait_low_resolution")
            else:
                if capture["eye_distance"] < 24 or capture["face_fraction"] < 0.16:
                    reasons.append("selfie_face_too_far")
                if capture["roll_degrees"] > 25:
                    reasons.append("selfie_head_tilted")
                card = find_card(image)
                if card is not None and card.coverage >= 0.35:
                    center = tuple(map(float, face.bbox.reshape(2, 2).mean(axis=0)))
                    area_ratio = face.area / (card.coverage * image.shape[0] * image.shape[1])
                    if area_ratio < 0.19 and cv2.pointPolygonTest(card.corners, center, False) >= 0:
                        reasons.append("selfie_document_detected")
                if "selfie_document_detected" not in reasons and cropped_card_text_rows(image, face.bbox) >= 3:
                    reasons.append("selfie_document_detected")
                if metrics["highlight_fraction"] > 0.22:
                    reasons.append("selfie_face_glare")

        try:
            aligned = align_face(image, face.landmarks)
        except ValueError:
            return None, metrics, reasons + [f"{kind}_alignment_failed"]
        return aligned, metrics, reasons

    def verify(self, id_bytes, selfie_bytes):
        started = perf_counter()
        id_face, id_q, id_r = self._prepare(id_bytes, "id")
        sf_face, sf_q, sf_r = self._prepare(selfie_bytes, "selfie")
        reasons = id_r + sf_r
        out = {"decision": "unable_to_verify", "similarity": None,
               "thresholds": {"match": self.t_high, "no_match": self.t_low},
               "quality": {"id": id_q, "selfie": sf_q}, "reasons": reasons}
        if self.require_card and id_bytes and id_bytes == selfie_bytes:
            reasons.append("selfie_same_as_id")
        if id_face is not None and sf_face is not None and not reasons:
            self._compare(id_face, sf_face, out)

        if self.audit is not None:
            audit_id = self.audit.write(out, id_face, sf_face, (perf_counter() - started) * 1000)
            if audit_id:
                out["audit_id"] = audit_id
        return out

    def _compare(self, id_face: np.ndarray, selfie_face: np.ndarray, result: dict) -> None:
        id_emb = self.rec.embed(id_face)
        sf_emb = self.rec.embed(selfie_face)
        # The recognizer returns unit-normalized embeddings.
        score = float(np.dot(id_emb, sf_emb))
        if not np.isfinite(score):
            result["reasons"].append("invalid_similarity")
            return
        result["similarity"] = round(score, 4)
        if score >= self.t_high:
            result["decision"] = "match"
        elif score < self.t_low:
            result["decision"] = "no_match"
        else:
            result["reasons"].append("score_in_gray_zone")
