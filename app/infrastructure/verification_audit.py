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
    """Write one private, complete record per processed verification."""

    def __init__(self, directory: Path, detector: str, recognizer: str):
        self.directory = directory
        self.models = {"detector": detector, "recognizer": recognizer}

    def write(
        self,
        result: dict,
        id_face: np.ndarray | None,
        selfie_face: np.ndarray | None,
        elapsed_ms: float,
    ) -> str | None:
        audit_id = uuid4().hex
        try:
            self.directory.mkdir(mode=0o700, parents=True, exist_ok=True)
            with TemporaryDirectory(prefix=".pending-", dir=self.directory) as temp:
                pending = Path(temp)
                crops = {}
                for kind, face in (("id", id_face), ("selfie", selfie_face)):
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
                    "created_at": datetime.now(timezone.utc).isoformat(),
                    "models": self.models,
                    "verification_ms": round(elapsed_ms, 2),
                    "crops": crops,
                    "result": result,
                }
                _write_private(pending / "result.json", (json.dumps(metadata, indent=2, allow_nan=False) + "\n").encode())
                pending.rename(self.directory / audit_id)
        except (OSError, ValueError, cv2.error):
            logger.warning("Could not save verification audit %s", audit_id)
            return None
        return audit_id
