from pathlib import Path

from app.services.verification import IDVerifier
from app.vision.arcface import ArcFace
from app.vision.scrfd import SCRFD


WEIGHTS = Path(__file__).resolve().parents[2] / "weights"
DETECTOR_WEIGHTS = "det_10g.onnx"
RECOGNIZER_WEIGHTS = "w600k_r50.onnx"


def load_models(
    weights_dir: Path, *, input_size: tuple[int, int] = (640, 640)
) -> tuple[SCRFD, ArcFace]:
    detector = SCRFD(str(weights_dir / DETECTOR_WEIGHTS), input_size=input_size)
    recognizer = ArcFace(str(weights_dir / RECOGNIZER_WEIGHTS))
    return detector, recognizer


def create_verifier() -> IDVerifier:
    return IDVerifier(*load_models(WEIGHTS))


def load_verifier() -> IDVerifier | None:
    if not all((WEIGHTS / name).is_file() for name in (DETECTOR_WEIGHTS, RECOGNIZER_WEIGHTS)):
        return None
    return create_verifier()
