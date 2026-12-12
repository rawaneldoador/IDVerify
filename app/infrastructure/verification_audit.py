import json
import logging
import os
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

import cv2
import numpy as np


logger = logging.getLogger(__name__)


def _write_private(path: Path, data: bytes) -> None:
    with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as file:
        file.write(data)


class LocalVerificationAudit:
    """Write private capture-check and verification records."""

    def __init__(self, directory: Path, detector: str, recognizer: str):
        self.directory = directory
        self.models = {"detector": detector, "recognizer": recognizer}

    def write_capture(self, kind: str, result: dict, elapsed_ms: float) -> str | None:
        return self._write_record(
            result,
            (),
            {"event": "capture_check", "capture_kind": kind, "processing_ms": round(elapsed_ms, 2)},
        )

    def write(
        self,
        result: dict,
        id_face: np.ndarray | None,
        selfie_face: np.ndarray | None,
        elapsed_ms: float,
    ) -> str | None:
        return self._write_record(
            result,
            (("id", id_face), ("selfie", selfie_face)),
            {"event": "verification", "verification_ms": round(elapsed_ms, 2)},
        )

    def _write_record(
        self,
        result: dict,
        face_images: tuple[tuple[str, np.ndarray | None], ...],
        details: dict[str, str | float],
    ) -> str | None:
        created_at = datetime.now(timezone.utc)
        timestamp = created_at.astimezone().strftime("%Y-%m-%d_%H-%M-%S")
        audit_id = f"{timestamp}_{uuid4().hex}"
        if details["event"] == "capture_check":
            audit_id = f"capture-{audit_id}"
        try:
            self.directory.mkdir(mode=0o700, parents=True, exist_ok=True)
            with TemporaryDirectory(prefix=".pending-", dir=self.directory) as temp:
                pending = Path(temp)
                crops = {}
                for kind, face in face_images:
                    if face is None:
                        continue
                    encoded, png = cv2.imencode(".png", face)
                    if not encoded:
                        raise OSError("Could not encode aligned face")
                    filename = f"{kind}_face.png"
                    _write_private(pending / filename, png.tobytes())
                    crops[kind] = filename
                metadata = {
                    "schema_version": 1,
                    "audit_id": audit_id,
                    "created_at": created_at.isoformat(),
                    "models": self.models,
                    **details,
                    "crops": crops,
                    "result": result,
                }
                _write_private(pending / "result.json", (json.dumps(metadata, indent=2, allow_nan=False) + "\n").encode())
                pending.rename(self.directory / audit_id)
        except (OSError, ValueError, cv2.error):
            logger.warning("Could not save verification audit %s", audit_id)
            return None
        return audit_id
