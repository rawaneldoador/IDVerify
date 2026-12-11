from dataclasses import dataclass
from typing import Protocol

import numpy as np


@dataclass
class Face:
    bbox: np.ndarray  # x1, y1, x2, y2
    score: float
    landmarks: np.ndarray  # Eyes, nose, and mouth corners

    @property
    def area(self) -> float:
        x1, y1, x2, y2 = self.bbox
        return float((x2 - x1) * (y2 - y1))


class FaceDetector(Protocol):
    def detect(self, img_bgr: np.ndarray) -> list[Face]: ...


class FaceRecognizer(Protocol):
    def embed(self, aligned_bgr: np.ndarray) -> np.ndarray:
        """Return a unit-normalized face embedding."""
        ...
