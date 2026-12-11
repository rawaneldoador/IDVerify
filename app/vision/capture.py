"""Validate image payloads and measure the original capture."""
from io import BytesIO

import cv2
import numpy as np
from PIL import Image, UnidentifiedImageError

from app.vision.contracts import Face


MAX_PIXELS = 24_000_000
MAX_EDGE = 8192
IMAGE_FORMATS = {"JPEG", "PNG"}


def decode_capture(data: bytes) -> tuple[np.ndarray | None, str | None]:
    if not data:
        return None, "invalid_image"
    try:
        with Image.open(BytesIO(data)) as header:
            if header.format not in IMAGE_FORMATS:
                return None, "unsupported_image_format"
            width, height = header.size
            if max(width, height) > MAX_EDGE or width * height > MAX_PIXELS:
                return None, "image_dimensions_too_large"
            if min(width, height) < 96:
                return None, "image_too_small"
            if getattr(header, "n_frames", 1) != 1:
                return None, "unsupported_image_format"
        image = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
    except Image.DecompressionBombError:
        return None, "image_dimensions_too_large"
    except (UnidentifiedImageError, OSError, ValueError, cv2.error):
        return None, "invalid_image"
    return (image, None) if image is not None else (None, "invalid_image")


def capture_metrics(image: np.ndarray, face: Face) -> dict[str, int | float]:
    height, width = image.shape[:2]
    x1, y1, x2, y2 = face.bbox
    eye_vector = face.landmarks[1] - face.landmarks[0]
    return {
        "eye_distance": float(np.linalg.norm(eye_vector)),
        "roll_degrees": float(abs(np.degrees(np.arctan2(eye_vector[1], eye_vector[0])))),
        "face_fraction": float((x2 - x1) / min(height, width)),
        "face_border_margin": float(min(x1, y1, width - x2, height - y2) / min(width, height)),
    }


def has_upright_landmarks(face: Face) -> bool:
    """Check that the landmark layout is consistent with an upright portrait."""
    left_eye, right_eye, nose, left_mouth, right_mouth = face.landmarks
    eye_y = (left_eye[1] + right_eye[1]) / 2
    mouth_y = (left_mouth[1] + right_mouth[1]) / 2
    face_width = face.bbox[2] - face.bbox[0]
    face_height = face.bbox[3] - face.bbox[1]
    return bool(
        right_eye[0] - left_eye[0] >= 0.16 * face_width
        and mouth_y - eye_y >= 0.12 * face_height
        and eye_y <= nose[1] <= mouth_y
    )
