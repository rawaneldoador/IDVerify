from unittest import TestCase
from unittest.mock import Mock

import numpy as np

from app.vision.scrfd import SCRFD


class SCRFDGeometryTest(TestCase):
    def test_coordinates_use_actual_resize_and_ignore_padding(self):
        detector = object.__new__(SCRFD)
        detector.input_size = (32, 32)
        detector.det_thresh = 0.5
        detector.nms_thresh = 0.4
        detector._anchor_cache = {}
        detector.input_name = "image"
        detector.session = Mock()
        counts = (32, 8, 2)
        scores = [np.zeros((count, 1), dtype=np.float32) for count in counts]
        boxes = [np.zeros((count, 4), dtype=np.float32) for count in counts]
        landmarks = [np.zeros((count, 10), dtype=np.float32) for count in counts]
        scores[0][[0, 24]] = 0.9
        boxes[0][0] = [0.5, 0.5, 2, 1]
        boxes[0][24] = [0.125] * 4  # Centered at y=24, below the resized image
        detector.session.run.return_value = scores + boxes + landmarks

        faces = detector.detect(np.zeros((7, 21, 3), dtype=np.uint8))

        self.assertEqual(len(faces), 1)
        np.testing.assert_allclose(faces[0].bbox, [0, 0, 10.5, 5.6])
