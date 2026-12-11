from typing import Literal

from pydantic import BaseModel


class Thresholds(BaseModel):
    match: float
    no_match: float


class VerificationResponse(BaseModel):
    decision: Literal["match", "no_match", "unable_to_verify"]
    similarity: float | None
    thresholds: Thresholds
    quality: dict[str, dict[str, int | float]]
    reasons: list[str]
    audit_id: str | None = None


class CaptureCheckResponse(BaseModel):
    valid: bool
    quality: dict[str, int | float]
    reasons: list[str]
    audit_id: str | None = None
