from typing import Annotated

from fastapi import APIRouter, File, Request, UploadFile

from app.api.deps import require_verifier
from app.api.uploads import read_image
from app.schemas.verification import VerificationResponse


router = APIRouter()


@router.post(
    "/verify",
    responses={
        400: {"description": "Empty upload"},
        413: {"description": "Image exceeds 10 MiB"},
        415: {"description": "Unsupported image type"},
        503: {"description": "Verification model is unavailable"},
    },
)
def verify(
    request: Request,
    id_image: Annotated[UploadFile, File(description="Photo of the ID card")],
    selfie_image: Annotated[UploadFile, File(description="Selfie to compare with the ID photo")],
) -> VerificationResponse:
    verifier = require_verifier(request)
    id_bytes = read_image(id_image, "id_image")
    selfie_bytes = read_image(selfie_image, "selfie_image")
    return VerificationResponse.model_validate(verifier.verify(id_bytes, selfie_bytes))
