import os
from pathlib import Path

import onnxruntime as ort

from app.infrastructure.verification_audit import LocalVerificationAudit
from app.services.verification import IDVerifier
from app.vision.arcface import ArcFace
from app.vision.scrfd import SCRFD


PROJECT_ROOT = Path(__file__).resolve().parents[2]
WEIGHTS = PROJECT_ROOT / "weights"
DEFAULT_AUDIT_DIR = PROJECT_ROOT / "logs"
DETECTOR_WEIGHTS = "det_10g.onnx"
RECOGNIZER_WEIGHTS = "w600k_r50.onnx"


def _session_options() -> ort.SessionOptions:
    available = len(os.sched_getaffinity(0)) if hasattr(os, "sched_getaffinity") else os.cpu_count()
    configured = os.getenv("IDVERIFY_ORT_THREADS")
    try:
        threads = int(configured) if configured is not None else min(8, available or 1)
    except ValueError as exc:
        raise ValueError("IDVERIFY_ORT_THREADS must be a non-negative integer") from exc
    if threads < 0:
        raise ValueError("IDVERIFY_ORT_THREADS must be a non-negative integer")
    options = ort.SessionOptions()
    options.intra_op_num_threads = threads
    if threads > 0:
        options.add_session_config_entry("session.intra_op.allow_spinning", "0")
    return options


def load_models(
    weights_dir: Path, *, input_size: tuple[int, int] = (640, 640)
) -> tuple[SCRFD, ArcFace]:
    options = _session_options()
    detector = SCRFD(str(weights_dir / DETECTOR_WEIGHTS), input_size=input_size, session_options=options)
    recognizer = ArcFace(str(weights_dir / RECOGNIZER_WEIGHTS), session_options=options)
    return detector, recognizer


def create_verifier(*, require_card: bool = True) -> IDVerifier:
    return IDVerifier(*load_models(WEIGHTS), require_card=require_card)


def load_verifier() -> IDVerifier | None:
    if not all((WEIGHTS / name).is_file() for name in (DETECTOR_WEIGHTS, RECOGNIZER_WEIGHTS)):
        return None
    directory = os.getenv("IDVERIFY_AUDIT_DIR", str(DEFAULT_AUDIT_DIR))
    audit = (
        LocalVerificationAudit(Path(directory).expanduser(), DETECTOR_WEIGHTS, RECOGNIZER_WEIGHTS)
        if directory else None
    )
    return IDVerifier(*load_models(WEIGHTS), audit=audit)
