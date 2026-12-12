from pathlib import Path

from fastapi import APIRouter
from fastapi.responses import FileResponse


UI_DIRECTORY = Path(__file__).resolve().parents[2] / "static" / "test"
router = APIRouter(include_in_schema=False)


@router.get("/")
@router.get("/test")
def verification_page() -> FileResponse:
    return FileResponse(UI_DIRECTORY / "index.html", media_type="text/html")
