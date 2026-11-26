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
