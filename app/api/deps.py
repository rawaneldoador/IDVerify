from fastapi import HTTPException, Request, status

from app.services.verification import IDVerifier


def require_verifier(request: Request) -> IDVerifier:
    verifier = request.app.state.verifier
    if verifier is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Verification model is unavailable",
        )
    return verifier
