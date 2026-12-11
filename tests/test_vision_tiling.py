from unittest import TestCase
from unittest.mock import Mock

import numpy as np

from app.vision.contracts import Face, FaceDetector
from app.vision.tiling import find_close_faces, find_small_face, refine_detected_face


class SmallFaceTilingTest(TestCase):
    def test_refinement_keeps_better_detection_in_the_same_region(self):
        detector = Mock(spec=FaceDetector)
        original = Face(np.array([200, 200, 280, 280]), 0.55, np.zeros((5, 2)))
        # The crop begins at (120, 120). Ignore the stronger detection away from the original face.
        detector.detect.return_value = [
            Face(np.array([5, 5, 60, 60]), 0.99, np.zeros((5, 2))),
            Face(np.array([85, 80, 165, 160]), 0.93, np.zeros((5, 2))),
        ]

        result = refine_detected_face(detector, np.zeros((500, 500, 3), dtype=np.uint8), original)

        self.assertEqual(result.score, 0.93)
        np.testing.assert_allclose(result.bbox, [205, 200, 285, 280])

    def test_close_photo_retry_keeps_faces_in_the_original_frame(self):
        detector = Mock(spec=FaceDetector)
        expected = np.array([20, 21, 170, 139])
        landmarks = np.array([[40, 56], [95, 55], [70, 81], [49, 112], [92, 111]])
        detector.detect.return_value = [
            Face(expected + [90, 80, 90, 80], 0.91, landmarks + [90, 80]),
            Face(np.array([0, 0, 75, 75]), 0.98, landmarks),
        ]

        faces = find_close_faces(detector, np.zeros((160, 180, 3), dtype=np.uint8))

        self.assertEqual(len(faces), 1)
        np.testing.assert_allclose(faces[0].bbox, expected)
        np.testing.assert_allclose(faces[0].landmarks, landmarks)

    def test_small_source_size_skips_retry(self):
        detector = Mock(spec=FaceDetector)
        image = np.zeros((480, 640, 3), dtype=np.uint8)
        self.assertIsNone(find_small_face(detector, image))
        detector.detect.assert_not_called()

    def test_retry_maps_the_kept_face_back_to_the_original_image(self):
        detector = Mock(spec=FaceDetector)
        landmarks = np.array([[150, 120], [200, 120], [175, 150], [155, 170], [195, 170]])
        cut_off = Face(np.array([610, 60, 720, 220]), 0.99, landmarks)
        face = Face(np.array([130, 100, 220, 190]), 0.91, landmarks)
        detector.detect.side_effect = [[cut_off], [face]]
        image = np.zeros((1000, 1600, 3), dtype=np.uint8)
        # The 1120x700 working image has two tiles, starting at x=0 and x=400.
        match = find_small_face(detector, image)
        self.assertIsNotNone(match)
        np.testing.assert_allclose(match.bbox, [530 / 0.7, 100 / 0.7, 620 / 0.7, 190 / 0.7])
        np.testing.assert_allclose(match.landmarks, (landmarks + [400, 0]) / 0.7)
        self.assertEqual(detector.detect.call_count, 2)
