from unittest import TestCase
from unittest.mock import Mock, patch

import cv2
import numpy as np

from app.services.verification import IDVerifier
from app.vision.contracts import Face, FaceDetector, FaceRecognizer


class VerificationServiceTest(TestCase):
    def test_missing_face_skips_both_embeddings(self):
        detector = Mock(spec=FaceDetector)
        detector.detect.return_value = []
        recognizer = Mock(spec=FaceRecognizer)
        verifier = IDVerifier(detector, recognizer, require_card=False)
        _, png = cv2.imencode(".png", np.zeros((112, 112, 3), dtype=np.uint8))
        result = verifier.verify(png.tobytes(), b"")
        self.assertEqual(result["reasons"], ["id_no_face", "selfie_invalid_image"])
        recognizer.embed.assert_not_called()

    def test_small_face_retry_only_applies_to_the_id(self):
        detector = Mock(spec=FaceDetector)
        detector.detect.return_value = []
        recognizer = Mock(spec=FaceRecognizer)
        verifier = IDVerifier(detector, recognizer, require_card=False)
        _, png = cv2.imencode(".png", np.zeros((112, 112, 3), dtype=np.uint8))
        with patch("app.services.verification.find_small_face", return_value=None) as retry:
            result = verifier.verify(png.tobytes(), png.tobytes())
        self.assertEqual(result["reasons"], ["id_no_face", "selfie_no_face"])
        retry.assert_called_once()

    def test_degenerate_landmarks_return_an_unable_to_verify_result(self):
        detector = Mock(spec=FaceDetector)
        detector.detect.return_value = [
            Face(np.array([8, 8, 104, 104]), 0.99, np.full((5, 2), 56))
        ]
        recognizer = Mock(spec=FaceRecognizer)
        verifier = IDVerifier(detector, recognizer, require_card=False)
        _, png = cv2.imencode(".png", np.full((112, 112, 3), 128, dtype=np.uint8))

        result = verifier.verify(png.tobytes(), png.tobytes())

        self.assertEqual(result["decision"], "unable_to_verify")
        self.assertIn("id_alignment_failed", result["reasons"])
        self.assertIn("selfie_alignment_failed", result["reasons"])
        recognizer.embed.assert_not_called()

    def test_close_selfie_retry_preserves_the_multiple_face_check(self):
        detector = Mock(spec=FaceDetector)
        face = Face(
            np.array([8, 8, 104, 104]),
            0.99,
            np.array([[38, 52], [73, 52], [56, 72], [42, 92], [71, 92]]),
        )
        detector.detect.side_effect = [[face], []]
        recognizer = Mock(spec=FaceRecognizer)
        verifier = IDVerifier(detector, recognizer, require_card=False)
        _, png = cv2.imencode(".png", np.full((112, 112, 3), 128, dtype=np.uint8))

        with patch("app.services.verification.find_close_faces", return_value=[face, face]):
            result = verifier.verify(png.tobytes(), png.tobytes())

        self.assertEqual(result["decision"], "unable_to_verify")
        self.assertIn("selfie_multiple_faces", result["reasons"])
        recognizer.embed.assert_not_called()

    def test_similarity_bands_with_injected_vision_models(self):
        detector = Mock(spec=FaceDetector)
        detector.detect.return_value = [
            Face(
                bbox=np.array([8, 8, 104, 104]),
                score=0.99,
                landmarks=np.array([[38, 52], [73, 52], [56, 72], [42, 92], [71, 92]]),
            )
        ]
        recognizer = Mock(spec=FaceRecognizer)
        verifier = IDVerifier(
            detector,
            recognizer,
            quality_limits={"min_blur": 0, "min_contrast": 0},
            require_card=False,
        )
        image = np.full((112, 112, 3), 128, dtype=np.uint8)
        encoded, png = cv2.imencode(".png", image)
        self.assertTrue(encoded)

        for score, decision, reasons in (
            (1.0, "match", []),
            (0.0, "no_match", []),
            (0.3, "unable_to_verify", ["score_in_gray_zone"]),
        ):
            with self.subTest(score=score):
                recognizer.embed.side_effect = [
                    np.array([1.0, 0.0]),
                    np.array([score, np.sqrt(1.0 - score ** 2)]),
                ]
                result = verifier.verify(png.tobytes(), png.tobytes())
                self.assertEqual(result["similarity"], score)
                self.assertEqual(result["decision"], decision)
                self.assertEqual(result["reasons"], reasons)

        recognizer.embed.side_effect = [np.array([1.0, 0.0]), np.array([np.nan, 0.0])]
        result = verifier.verify(png.tobytes(), png.tobytes())
        self.assertEqual(result["decision"], "unable_to_verify")
        self.assertIsNone(result["similarity"])
        self.assertEqual(result["reasons"], ["invalid_similarity"])
