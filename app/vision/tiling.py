from itertools import product

import cv2
import numpy as np

from app.vision.contracts import Face, FaceDetector


MIN_RETRY_EDGE = 960
MAX_WORKING_EDGE = 1120
TILE_EDGE = 720


def find_close_faces(detector: FaceDetector, image: np.ndarray) -> list[Face]:
    """Retry a tightly cropped photo with context around the original frame."""
    height, width = image.shape[:2]
    if min(height, width) < 60 or max(height, width) > 512:
        return []

    x, y = width // 2, height // 2
    padded = cv2.copyMakeBorder(image, y, y, x, x, cv2.BORDER_CONSTANT)
    offset = np.array([x, y], dtype=np.float32)
    bounds = np.array([width, height], dtype=np.float32)
    faces = []
    for face in detector.detect(padded):
        box = face.bbox.reshape(2, 2) - offset
        center = box.mean(axis=0)
        if np.any(center < 0) or np.any(center >= bounds):
            continue
        box = np.clip(box, 0, bounds)
        if np.all(box[1] > box[0]):
            faces.append(Face(box.reshape(4), face.score, face.landmarks - offset))
    return faces


def refine_detected_face(detector: FaceDetector, image: np.ndarray, face: Face) -> Face:
    """Focus on a known portrait and keep a better detection in the same region."""
    height, width = image.shape[:2]
    x1, y1, x2, y2 = face.bbox
    margin_x, margin_y = x2 - x1, y2 - y1
    left, top = max(0, int(x1 - margin_x)), max(0, int(y1 - margin_y))
    right, bottom = min(width, int(np.ceil(x2 + margin_x))), min(height, int(np.ceil(y2 + margin_y)))
    if (left, top, right, bottom) == (0, 0, width, height):
        return face

    offset = np.array([left, top], dtype=np.float32)
    best = face
    for candidate in detector.detect(image[top:bottom, left:right]):
        if candidate.score <= best.score:
            continue
        box = candidate.bbox.reshape(2, 2) + offset
        overlap_size = np.minimum(box[1], [x2, y2]) - np.maximum(box[0], [x1, y1])
        intersection = float(np.maximum(overlap_size, 0).prod())
        if intersection >= 0.5 * (face.area + candidate.area - intersection):
            best = Face(box.reshape(4), candidate.score, candidate.landmarks + offset)
    return best


def find_small_face(detector: FaceDetector, image: np.ndarray) -> Face | None:
    """Look for a small ID portrait in at most four overlapping crops."""
    height, width = image.shape[:2]
    if max(height, width) < MIN_RETRY_EDGE:
        return None

    ratio = min(1.0, MAX_WORKING_EDGE / max(height, width))
    small_w, small_h = max(1, round(width * ratio)), max(1, round(height * ratio))
    working = (
        cv2.resize(image, (small_w, small_h), interpolation=cv2.INTER_AREA)
        if ratio < 1 else image
    )
    tile_w, tile_h = min(small_w, TILE_EDGE), min(small_h, TILE_EDGE)
    xs = (0, small_w - tile_w) if small_w > tile_w else (0,)
    ys = (0, small_h - tile_h) if small_h > tile_h else (0,)
    axes = np.array([small_w / width, small_h / height], dtype=np.float32)
    best = None

    for x, y in product(xs, ys):
        for face in detector.detect(working[y:y + tile_h, x:x + tile_w]):
            x1, y1, x2, y2 = face.bbox
            # Ignore faces cut by an interior tile edge; the adjacent tile overlaps it.
            if (
                x > 0 and x1 <= 0
                or y > 0 and y1 <= 0
                or x + tile_w < small_w and x2 >= tile_w
                or y + tile_h < small_h and y2 >= tile_h
            ):
                continue
            offset = np.array([x, y], dtype=np.float32)
            candidate = Face(
                ((face.bbox.reshape(2, 2) + offset) / axes).reshape(4),
                face.score,
                (face.landmarks + offset) / axes,
            )
            if best is None or (candidate.area, candidate.score) > (best.area, best.score):
                best = candidate
    return best
