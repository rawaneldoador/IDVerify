from unittest import TestCase
from unittest.mock import Mock

import cv2
import numpy as np

from app.services.verification import IDVerifier
from app.vision.contracts import Face, FaceDetector, FaceRecognizer


class VerificationServiceTest(TestCase):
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
