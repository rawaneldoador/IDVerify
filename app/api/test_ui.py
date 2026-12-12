from pathlib import Path

from fastapi import APIRouter, Response
from fastapi.responses import FileResponse

from app.settings import audit_directory, is_hosted, max_image_bytes


UI_DIRECTORY = Path(__file__).resolve().parents[2] / "static" / "test"
router = APIRouter(include_in_schema=False)


@router.get("/")
@router.get("/test")
def verification_page() -> FileResponse:
    return FileResponse(UI_DIRECTORY / "index.html", media_type="text/html")


@router.get("/test-config")
def test_page_config(response: Response) -> dict[str, int | bool]:
    response.headers["Cache-Control"] = "no-store"
    return {
        "max_image_bytes": max_image_bytes(),
        "hosted": is_hosted(),
        "audit_enabled": audit_directory() is not None,
    }
