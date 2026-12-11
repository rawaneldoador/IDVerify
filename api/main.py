from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import FastAPI, File, HTTPException, Request, UploadFile, status

from api.schemas import VerificationResponse
from idverify.pipeline import IDVerifier, WEIGHTS


MAX_IMAGE_BYTES = 10 * 1024 * 1024
IMAGE_TYPES = {"image/jpeg", "image/png"}


def load_verifier() -> IDVerifier | None:
    if not all((WEIGHTS / name).is_file() for name in ("det_10g.onnx", "w600k_r50.onnx")):
        return None
    return IDVerifier()


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.verifier = load_verifier()
    yield


app = FastAPI(
    title="IDVerify API",
    lifespan=lifespan,
    max_body_size=2 * MAX_IMAGE_BYTES + 64 * 1024,
)


def require_verifier(request: Request) -> IDVerifier:
    verifier = request.app.state.verifier
    if verifier is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Verification model is unavailable",
        )
    return verifier


def read_image(upload: UploadFile, field: str) -> bytes:
    if upload.content_type not in IMAGE_TYPES:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail=f"{field} must be a JPEG or PNG image",
        )

    image = upload.file.read(MAX_IMAGE_BYTES + 1)
    if len(image) > MAX_IMAGE_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail=f"{field} exceeds 10 MiB",
        )
    if not image:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"{field} is empty",
        )
    return image


@app.get("/health", responses={503: {"description": "Verification model is unavailable"}})
def health(request: Request) -> dict[str, str]:
    require_verifier(request)
    return {"status": "ok"}


@app.post(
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
