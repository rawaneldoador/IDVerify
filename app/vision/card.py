"""Detect and rectify a fully visible card-shaped document."""
from dataclasses import dataclass

import cv2
import numpy as np


@dataclass(frozen=True)
class CardOutline:
    corners: np.ndarray
    coverage: float
    width: int
    height: int

    def rectify(self, image: np.ndarray) -> np.ndarray:
        scale = min(1.0, 1600 / self.width)
        width, height = round(self.width * scale), round(self.height * scale)
        destination = np.float32([[0, 0], [width - 1, 0], [width - 1, height - 1], [0, height - 1]])
        transform = cv2.getPerspectiveTransform(self.corners, destination)
        return cv2.warpPerspective(image, transform, (width, height))


def find_card(image: np.ndarray) -> CardOutline | None:
    height, width = image.shape[:2]
    scale = min(1.0, 800 / max(height, width))
    thumbnail = cv2.resize(image, (round(width * scale), round(height * scale)), interpolation=cv2.INTER_AREA)
    gray = cv2.cvtColor(thumbnail, cv2.COLOR_BGR2GRAY)
    edges = cv2.Canny(cv2.GaussianBlur(gray, (5, 5), 0), 35, 110)
    edges = cv2.morphologyEx(edges, cv2.MORPH_CLOSE, np.ones((5, 5), dtype=np.uint8))
    contours, _ = cv2.findContours(edges, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
    bounds = np.array([gray.shape[1] - 3, gray.shape[0] - 3])
    original_scale = np.array([width / gray.shape[1], height / gray.shape[0]], dtype=np.float32)

    for contour in sorted(contours, key=cv2.contourArea, reverse=True)[:16]:
        if cv2.contourArea(contour) < gray.size * 0.10:
            break
        perimeter = cv2.arcLength(contour, True)
        for tolerance in (0.015, 0.022, 0.035):
            quad = cv2.approxPolyDP(contour, tolerance * perimeter, True)
            if len(quad) != 4 or not cv2.isContourConvex(quad):
                continue
            corners = quad.reshape(4, 2)
            if np.any(corners < 2) or np.any(corners > bounds):
                continue
            coverage = cv2.contourArea(quad) / gray.size
            if not 0.10 <= coverage <= 0.97:
                continue
            corners = corners.astype(np.float32) * original_scale
            edges = np.roll(corners, -1, axis=0) - corners
            lengths = np.linalg.norm(edges, axis=1)
            if float(lengths.min()) == 0:
                continue
            unit_edges = edges / lengths[:, None]
            right_angles = np.abs((unit_edges * np.roll(unit_edges, 1, axis=0)).sum(axis=1))
            if right_angles.max() > 0.45:
                continue
            side_a, side_b = lengths[::2].mean(), lengths[1::2].mean()
            ratio = max(side_a, side_b) / min(side_a, side_b)
            if not 1.28 <= ratio <= 2.05:
                continue
            # Keep the contour winding clockwise so the warp never mirrors the photo.
            if cv2.contourArea(corners, oriented=True) < 0:
                corners = corners[::-1]
            corners = np.roll(corners, -int(corners.sum(axis=1).argmin()), axis=0)
            if np.linalg.norm(corners[1] - corners[0]) < np.linalg.norm(corners[2] - corners[1]):
                corners = np.roll(corners, -1, axis=0)
            return CardOutline(
                np.ascontiguousarray(corners), coverage, round(max(side_a, side_b)), round(min(side_a, side_b))
            )
    return None


def card_detail_ratio(image: np.ndarray, face_box: np.ndarray) -> float:
    """Measure edges away from the portrait, where printed details should be visible."""
    height, width = image.shape[:2]
    scale = min(1.0, 512 / width)
    gray = cv2.resize(
        cv2.cvtColor(image, cv2.COLOR_BGR2GRAY),
        (round(width * scale), round(height * scale)),
        interpolation=cv2.INTER_AREA,
    )
    edges = cv2.Canny(gray, 30, 90)
    h, w = gray.shape
    margin = max(2, round(min(h, w) * 0.04))
    mask = np.zeros_like(gray, dtype=bool)
    mask[margin:-margin, margin:-margin] = True
    x1, y1, x2, y2 = (face_box * np.array([w / width, h / height] * 2)).astype(int)
    mask[max(0, y1 - margin):y2 + margin, max(0, x1 - margin):x2 + margin] = False
    return float(np.count_nonzero(edges[mask]) / max(1, np.count_nonzero(mask)))
