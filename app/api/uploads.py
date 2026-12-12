from fastapi import HTTPException, UploadFile, status

from app.settings import MIB, max_image_bytes


IMAGE_TYPES = {"image/jpeg", "image/png"}


def read_image(upload: UploadFile, field: str) -> bytes:
    if upload.content_type not in IMAGE_TYPES:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail=f"{field} must be a JPEG or PNG image",
        )

    limit = max_image_bytes()
    image = upload.file.read(limit + 1)
    if len(image) > limit:
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail=f"{field} exceeds {limit // MIB} MiB",
        )
    if not image:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"{field} is empty",
        )
    return image
