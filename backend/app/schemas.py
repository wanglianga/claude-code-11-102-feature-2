from __future__ import annotations

from decimal import Decimal

from pydantic import BaseModel, Field, field_validator

from .constants import MODE_SPLIT, MODE_WHOLE


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=80)
    password: str = Field(min_length=1, max_length=200)


class ScoreItemInput(BaseModel):
    point_key: str = Field(min_length=1, max_length=20)
    score: Decimal | None = None
    comment: str | None = None


class DraftRequest(BaseModel):
    items: list[ScoreItemInput]

    @field_validator("items")
    @classmethod
    def items_bounded(cls, value: list[ScoreItemInput]) -> list[ScoreItemInput]:
        if len(value) > 32:
            raise ValueError("评分项过多")
        return value


class SubmitRequest(BaseModel):
    items: list[ScoreItemInput]

    @field_validator("items")
    @classmethod
    def items_bounded(cls, value: list[ScoreItemInput]) -> list[ScoreItemInput]:
        if len(value) > 32:
            raise ValueError("评分项过多")
        return value


class DispatchRequest(BaseModel):
    mode: str
    point_keys: list[str] | None = None

    @field_validator("mode")
    @classmethod
    def mode_valid(cls, value: str) -> str:
        if value not in {MODE_WHOLE, MODE_SPLIT}:
            raise ValueError("派发模式只能是整卷双评或拆点评阅")
        return value


class AssignTaskRequest(BaseModel):
    reviewer_user_id: int


class AssignAdjudicatorRequest(BaseModel):
    adjudicator_user_id: int


class CancelTaskRequest(BaseModel):
    reason: str = Field(min_length=3, max_length=300)


class AdjudicationRequest(BaseModel):
    final_score: Decimal
    reason: str = Field(min_length=5, max_length=2000)


class PublishRequest(BaseModel):
    explanation: str = Field(min_length=10, max_length=2000)
    expected_snapshot_hash: str | None = Field(default=None, max_length=80)


class QualificationRequest(BaseModel):
    user_id: int
    subject_id: int
    point_key: str
    capability: str = "REVIEW"

    @field_validator("capability")
    @classmethod
    def capability_valid(cls, value: str) -> str:
        if value not in {"REVIEW", "ADJUDICATE"}:
            raise ValueError("资格类型只能是 REVIEW 或 ADJUDICATE")
        return value


class RevokeQualificationRequest(BaseModel):
    reason: str = Field(min_length=3, max_length=300)


# ---------------------------------------------------------------------------
# Missing-page supplement & custody
# ---------------------------------------------------------------------------
class RaiseCaseRequest(BaseModel):
    missing_page_nos: list[int] = Field(min_length=1, max_length=32)
    reason: str = Field(min_length=5, max_length=1000)
    scope: str = "TARGETED"

    @field_validator("scope")
    @classmethod
    def scope_valid(cls, value: str) -> str:
        if value not in {"TARGETED", "FULL"}:
            raise ValueError("补正范围只能是 TARGETED 或 FULL")
        return value

    @field_validator("missing_page_nos")
    @classmethod
    def pages_positive(cls, value: list[int]) -> list[int]:
        if any(v < 1 for v in value):
            raise ValueError("物理页码必须为正整数")
        return value


class RetrieveRequest(BaseModel):
    retrieved_barcode: str = Field(min_length=1, max_length=80)
    retrieved_volume_no: str = Field(min_length=1, max_length=80)
    retrieved_seal_no: str | None = Field(default=None, max_length=80)
    retrieved_page_count: int = Field(ge=0, le=10000)
    scanner_user_id: int
    place: str | None = Field(default=None, max_length=120)


class OpenRequest(BaseModel):
    seal_no: str | None = Field(default=None, max_length=80)
    place: str | None = Field(default=None, max_length=120)


class HandoverRequest(BaseModel):
    place: str | None = Field(default=None, max_length=120)


class ReturnRequest(BaseModel):
    returned_page_count: int = Field(ge=0, le=10000)
    returned_seal_no: str | None = Field(default=None, max_length=80)
    place: str | None = Field(default=None, max_length=120)


class ResealRequest(BaseModel):
    new_seal_no: str = Field(min_length=1, max_length=80)
    place: str | None = Field(default=None, max_length=120)


class ResolveAnomalyRequest(BaseModel):
    note: str = Field(min_length=3, max_length=1000)


class MarkUnfoundRequest(BaseModel):
    note: str = Field(min_length=5, max_length=1000)


class ScanUploadRequest(BaseModel):
    package_id: int
    physical_page_no: int = Field(ge=1)
    scan_image_ref: str = Field(min_length=1, max_length=120)
    scan_barcode: str = Field(min_length=1, max_length=80)
    scan_volume_no: str = Field(min_length=1, max_length=80)
    content_excerpt: str = Field(min_length=1, max_length=4000)
    content_hash: str | None = Field(default=None, max_length=80)


class ConfirmPageRequest(BaseModel):
    outcome: str
    link_outcome: str
    reason: str = Field(min_length=5, max_length=2000)
    page_complete: bool = True

    @field_validator("outcome")
    @classmethod
    def outcome_valid(cls, value: str) -> str:
        if value not in {"SAME_CONTENT", "NEW_CONTENT", "REJECTED"}:
            raise ValueError("复核结论只能是 SAME_CONTENT / NEW_CONTENT / REJECTED")
        return value

    @field_validator("link_outcome")
    @classmethod
    def link_valid(cls, value: str) -> str:
        if value not in {"SAME_PAGE_NEW_IMAGE", "SAME_PAGE_REPLACEMENT", "OTHER_PAGE", "DIFFERENT_VOLUME"}:
            raise ValueError("页归属结论无效")
        return value
