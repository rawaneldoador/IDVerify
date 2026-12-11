from fastapi import HTTPException, UploadFile, status


MAX_IMAGE_BYTES = 10 * 1024 * 1024
MAX_REQUEST_BYTES = 2 * MAX_IMAGE_BYTES + 64 * 1024
IMAGE_TYPES = {"image/jpeg", "image/png"}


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
