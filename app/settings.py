import os
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_AUDIT_DIR = PROJECT_ROOT / "logs"
HOSTED_MARKER = PROJECT_ROOT / "weights" / "vercel-runtime"
MIB = 1024 * 1024
MAX_IMAGE_BYTES = 10 * MIB
HOSTED_MAX_IMAGE_BYTES = 2 * MIB
MULTIPART_OVERHEAD = 64 * 1024


def is_hosted() -> bool:
    return HOSTED_MARKER.is_file() or (
        os.getenv("VERCEL") == "1" and os.getenv("VERCEL_ENV") != "development"
    )


def max_image_bytes() -> int:
    return HOSTED_MAX_IMAGE_BYTES if is_hosted() else MAX_IMAGE_BYTES


def max_request_bytes() -> int:
    return 2 * max_image_bytes() + MULTIPART_OVERHEAD


def audit_directory() -> Path | None:
    if is_hosted():
        return None
    directory = os.getenv("IDVERIFY_AUDIT_DIR", str(DEFAULT_AUDIT_DIR))
    return Path(directory).expanduser() if directory else None
