from fastapi import APIRouter, Request

from app.api.deps import require_verifier


router = APIRouter()


@router.get("/health", responses={503: {"description": "Verification model is unavailable"}})
def health(request: Request) -> dict[str, str]:
    require_verifier(request)
    return {"status": "ok"}
