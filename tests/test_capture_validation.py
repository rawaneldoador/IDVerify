from unittest import TestCase
from unittest.mock import Mock

import cv2
import numpy as np

from app.services.verification import IDVerifier
from app.vision.capture import decode_capture
from app.vision.card import card_detail_ratio, cropped_card_text_rows, find_card
from app.vision.contracts import Face, FaceDetector, FaceRecognizer


def encode(picture, extension=".png"):
    success, image = cv2.imencode(extension, picture)
    assert success
    return image.tobytes()


class CaptureValidationTest(TestCase):
    def test_tightly_cropped_card_uses_print_rows_and_the_portrait(self):
        card = np.full((410, 660, 3), 220, dtype=np.uint8)
        face = Face(
            np.array([65, 106, 170, 280]), 0.95,
            np.array([[89, 166], [144, 166], [117, 202], [94, 238], [140, 238]]),
        )
        portrait = card[106:280, 65:170]
        portrait[:] = 128
        portrait[::9] = 62
        for y, line in zip((86, 154, 237, 315), ("IDENTITY CARD", "PUBLIC SAMPLE", "ID 48210", "SAMPLE DETAILS")):
            cv2.putText(card, line, (319, y), cv2.FONT_HERSHEY_SIMPLEX, 0.95, (30, 30, 30), 2, cv2.LINE_AA)
        self.assertIsNone(find_card(card))
        self.assertGreaterEqual(cropped_card_text_rows(card, face.bbox), 3)
        detector = Mock(spec=FaceDetector)
        detector.detect.return_value = [face]
        verifier = IDVerifier(detector, Mock(spec=FaceRecognizer))
        result = verifier.check_capture(encode(cv2.rotate(card, cv2.ROTATE_90_CLOCKWISE)), "id")
        self.assertTrue(result["valid"], result)

        card[:, 300:] = 220
        self.assertFalse(verifier.check_capture(encode(card), "id")["valid"])

    def test_text_beside_large_selfie_does_not_make_it_a_card(self):
        image = np.full((410, 660, 3), 220, dtype=np.uint8)
        for y in (86, 154, 237, 315):
            cv2.putText(image, "PRINTED TEXT", (368, y), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (30, 30, 30), 2)
        self.assertEqual(cropped_card_text_rows(image, np.array([45, 26, 345, 380])), 0)

    def test_visible_card_is_rectified_and_plain_rectangle_has_no_details(self):
        image = np.full((600, 900, 3), 26, dtype=np.uint8)
        points = np.array([[110, 110], [795, 124], [778, 525], [125, 490]])
        cv2.fillConvexPoly(image, points, (230, 230, 230))
        card = find_card(image)
        self.assertIsNotNone(card)
        self.assertGreater(card.coverage, 0.40)
        rectified = card.rectify(image)
        self.assertGreater(rectified.shape[1] / rectified.shape[0], 1.55)
        self.assertLess(card_detail_ratio(rectified, np.array([50, 50, 180, 180])), 0.012)

    def test_non_card_is_rejected_before_face_detection(self):
        detector = Mock(spec=FaceDetector)
        recognizer = Mock(spec=FaceRecognizer)
        audit = Mock()
        audit.write_capture.return_value = "capture-demo"
        verifier = IDVerifier(detector, recognizer, audit=audit)
        image = np.full((350, 480, 3), 100, dtype=np.uint8)
        result = verifier.check_capture(encode(image), "id")
        self.assertFalse(result["valid"])
        self.assertEqual(result["reasons"], ["id_card_not_found"])
        self.assertEqual(result["audit_id"], "capture-demo")
        audit.write_capture.assert_called_once()
        kind, logged_result, elapsed = audit.write_capture.call_args.args
        self.assertEqual(kind, "id")
        self.assertFalse(logged_result["valid"])
        self.assertGreaterEqual(elapsed, 0)
        audit.write.assert_not_called()
        detector.detect.assert_not_called()

    def test_card_in_selfie_slot_is_rejected_without_embedding(self):
        image = np.full((650, 900, 3), 26, dtype=np.uint8)
        cv2.rectangle(image, (80, 80), (820, 550), (225, 225, 225), -1)
        detector = Mock(spec=FaceDetector)
        detector.detect.return_value = [
            Face(np.array([145, 165, 300, 345]), 0.95, np.array([[177, 205], [254, 205], [218, 250], [183, 288], [253, 288]]))
        ]
        recognizer = Mock(spec=FaceRecognizer)
        verifier = IDVerifier(detector, recognizer)
        result = verifier.check_capture(encode(image), "selfie")
        self.assertFalse(result["valid"])
        self.assertIn("selfie_document_detected", result["reasons"])
        recognizer.embed.assert_not_called()

    def test_decoder_rejects_real_unsupported_formats_and_tiny_images(self):
        self.assertEqual(decode_capture(encode(np.zeros((100, 100, 3), dtype=np.uint8), ".bmp")), (None, "unsupported_image_format"))
        self.assertEqual(decode_capture(encode(np.zeros((64, 100, 3), dtype=np.uint8))), (None, "image_too_small"))
