from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base


# ---------------------------------------------------------------------------
# identity schema — candidate identity is kept apart from review materials
# ---------------------------------------------------------------------------
class Person(Base):
    __tablename__ = "persons"
    __table_args__ = {"schema": "identity"}

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    full_name: Mapped[str] = mapped_column(String(80), nullable=False)
    note: Mapped[str | None] = mapped_column(String(200))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    users: Mapped[list["User"]] = relationship(back_populates="person")


class User(Base):
    __tablename__ = "users"
    __table_args__ = {"schema": "identity"}

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    username: Mapped[str] = mapped_column(String(80), nullable=False, unique=True)
    display_name: Mapped[str] = mapped_column(String(80), nullable=False)
    role: Mapped[str] = mapped_column(String(40), nullable=False)
    capabilities: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    person_id: Mapped[int] = mapped_column(ForeignKey("identity.persons.id"), nullable=False)
    password_hash: Mapped[str] = mapped_column(String(300), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    person: Mapped[Person] = relationship(back_populates="users")


class CandidateProfile(Base):
    __tablename__ = "candidates"
    __table_args__ = {"schema": "identity"}

    user_id: Mapped[int] = mapped_column(ForeignKey("identity.users.id"), primary_key=True)
    candidate_no: Mapped[str] = mapped_column(String(60), nullable=False, unique=True)
    full_name: Mapped[str] = mapped_column(String(80), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class CandidateIdentityMap(Base):
    """script_id lives in review.scripts but is intentionally not a FK across schemas.

    Only the publication release service and the candidate self-query read this
    table; reviewer and dispatcher endpoints never join it.
    """

    __tablename__ = "candidate_identity_map"
    __table_args__ = {"schema": "identity"}

    script_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    candidate_user_id: Mapped[int] = mapped_column(ForeignKey("identity.users.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


# ---------------------------------------------------------------------------
# review schema
# ---------------------------------------------------------------------------
class Subject(Base):
    __tablename__ = "subjects"
    __table_args__ = {"schema": "review"}

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    code: Mapped[str] = mapped_column(String(40), nullable=False, unique=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)


class Rubric(Base):
    __tablename__ = "rubrics"
    __table_args__ = {"schema": "review"}

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    subject_id: Mapped[int] = mapped_column(ForeignKey("review.subjects.id"), nullable=False)
    code: Mapped[str] = mapped_column(String(60), nullable=False, unique=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    diff_threshold: Mapped[Decimal] = mapped_column(Numeric(4, 2), nullable=False, default=Decimal("2"))
    description: Mapped[str | None] = mapped_column(Text)

    subject: Mapped[Subject] = relationship()
    points: Mapped[list["RubricPoint"]] = relationship(back_populates="rubric", order_by="RubricPoint.ordinal")


class RubricPoint(Base):
    __tablename__ = "rubric_points"
    __table_args__ = (
        UniqueConstraint("rubric_id", "point_key", name="uq_rubric_point_key"),
        {"schema": "review"},
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    rubric_id: Mapped[int] = mapped_column(ForeignKey("review.rubrics.id"), nullable=False)
    point_key: Mapped[str] = mapped_column(String(20), nullable=False)
    title: Mapped[str] = mapped_column(String(120), nullable=False)
    criteria: Mapped[str] = mapped_column(Text, nullable=False)
    max_score: Mapped[Decimal] = mapped_column(Numeric(6, 2), nullable=False)
    step: Mapped[Decimal] = mapped_column(Numeric(4, 2), nullable=False)
    estimated_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=5)
    ordinal: Mapped[int] = mapped_column(Integer, nullable=False, default=1)

    rubric: Mapped[Rubric] = relationship(back_populates="points")


class Script(Base):
    __tablename__ = "scripts"
    __table_args__ = {"schema": "review"}

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    script_code: Mapped[str] = mapped_column(String(60), nullable=False, unique=True)
    subject_id: Mapped[int] = mapped_column(ForeignKey("review.subjects.id"), nullable=False)
    rubric_id: Mapped[int] = mapped_column(ForeignKey("review.rubrics.id"), nullable=False)
    answer_text: Mapped[str] = mapped_column(Text, nullable=False)
    answer_excerpts: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="REVIEWING")
    score_revision: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    subject: Mapped[Subject] = relationship()
    rubric: Mapped[Rubric] = relationship()


class ReviewerQualification(Base):
    __tablename__ = "reviewer_qualifications"
    __table_args__ = (
        UniqueConstraint("user_id", "subject_id", "point_key", "capability", name="uq_qualification"),
        {"schema": "review"},
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("identity.users.id"), nullable=False)
    subject_id: Mapped[int] = mapped_column(ForeignKey("review.subjects.id"), nullable=False)
    point_key: Mapped[str] = mapped_column(String(20), nullable=False)
    capability: Mapped[str] = mapped_column(String(20), nullable=False, default="REVIEW")
    granted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revoked_reason: Mapped[str | None] = mapped_column(String(300))
    created_by: Mapped[int | None] = mapped_column(ForeignKey("identity.users.id"))


class DispatchPlan(Base):
    __tablename__ = "dispatch_plans"
    __table_args__ = (
        UniqueConstraint("script_id", "generation", name="uq_plan_generation"),
        {"schema": "review"},
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    script_id: Mapped[int] = mapped_column(ForeignKey("review.scripts.id"), nullable=False)
    mode: Mapped[str] = mapped_column(String(30), nullable=False)
    generation: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="ACTIVE")
    created_by: Mapped[int] = mapped_column(ForeignKey("identity.users.id"), nullable=False)
    estimate_snapshot: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Task(Base):
    __tablename__ = "tasks"
    __table_args__ = (
        UniqueConstraint("plan_id", "task_no", name="uq_plan_task_no"),
        Index(
            "uq_task_whole_slot",
            "plan_id",
            "slot",
            unique=True,
            postgresql_where=text("status <> 'CANCELLED' AND mode = 'WHOLE_SCRIPT'"),
        ),
        Index(
            "uq_task_split_slot",
            "plan_id",
            "point_key",
            "slot",
            unique=True,
            postgresql_where=text("status <> 'CANCELLED' AND mode = 'SPLIT_POINTS'"),
        ),
        {"schema": "review"},
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    plan_id: Mapped[int] = mapped_column(ForeignKey("review.dispatch_plans.id"), nullable=False)
    script_id: Mapped[int] = mapped_column(ForeignKey("review.scripts.id"), nullable=False)
    task_no: Mapped[int] = mapped_column(Integer, nullable=False)
    mode: Mapped[str] = mapped_column(String(30), nullable=False)
    slot: Mapped[str] = mapped_column(String(2), nullable=False)
    point_key: Mapped[str | None] = mapped_column(String(20))
    covered_point_keys: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="OPEN")
    reviewer_user_id: Mapped[int | None] = mapped_column(ForeignKey("identity.users.id"))
    draft_items: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    estimated_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    assigned_by: Mapped[int | None] = mapped_column(ForeignKey("identity.users.id"))
    assigned_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    claimed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    draft_saved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cancelled_by: Mapped[int | None] = mapped_column(ForeignKey("identity.users.id"))
    cancel_reason: Mapped[str | None] = mapped_column(String(300))
    replaces_task_id: Mapped[int | None] = mapped_column(ForeignKey("review.tasks.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    script: Mapped[Script] = relationship(foreign_keys=[script_id])
    plan: Mapped[DispatchPlan] = relationship()


class TaskCoverage(Base):
    """DB-level guarantee that one person never covers the same point twice.

    Rows exist only while the covering task is active (claimed / drafted /
    submitted).  A unique violation is translated into a 409 response.
    """

    __tablename__ = "task_coverages"
    __table_args__ = (
        UniqueConstraint("plan_id", "point_key", "person_id", name="uq_coverage_person"),
        UniqueConstraint("task_id", "point_key", name="uq_coverage_task_point"),
        {"schema": "review"},
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    plan_id: Mapped[int] = mapped_column(ForeignKey("review.dispatch_plans.id"), nullable=False)
    task_id: Mapped[int] = mapped_column(ForeignKey("review.tasks.id"), nullable=False)
    point_key: Mapped[str] = mapped_column(String(20), nullable=False)
    person_id: Mapped[int] = mapped_column(ForeignKey("identity.persons.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Submission(Base):
    __tablename__ = "submissions"
    __table_args__ = {"schema": "review"}

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    task_id: Mapped[int] = mapped_column(ForeignKey("review.tasks.id"), nullable=False, unique=True)
    script_id: Mapped[int] = mapped_column(ForeignKey("review.scripts.id"), nullable=False)
    reviewer_user_id: Mapped[int] = mapped_column(ForeignKey("identity.users.id"), nullable=False)
    reviewer_person_id: Mapped[int] = mapped_column(ForeignKey("identity.persons.id"), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="VALID")
    void_reason: Mapped[str | None] = mapped_column(String(300))
    voided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    submitted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    task: Mapped[Task] = relationship()
    items: Mapped[list["SubmissionItem"]] = relationship(back_populates="submission")


class SubmissionItem(Base):
    __tablename__ = "submission_items"
    __table_args__ = (
        UniqueConstraint("submission_id", "point_key", name="uq_submission_point"),
        {"schema": "review"},
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    submission_id: Mapped[int] = mapped_column(ForeignKey("review.submissions.id"), nullable=False)
    point_key: Mapped[str] = mapped_column(String(20), nullable=False)
    score: Mapped[Decimal] = mapped_column(Numeric(8, 4), nullable=False)
    comment: Mapped[str] = mapped_column(Text, nullable=False)

    submission: Mapped[Submission] = relationship(back_populates="items")


class Dispute(Base):
    __tablename__ = "disputes"
    __table_args__ = (
        Index(
            "uq_dispute_active_point",
            "script_id",
            "point_key",
            unique=True,
            postgresql_where=text("status IN ('OPEN', 'ASSIGNED', 'ADJUDICATED')"),
        ),
        Index(
            "uq_dispute_active_adjudicator_person",
            "adjudicator_person_id",
            unique=True,
            postgresql_where=text("status = 'ASSIGNED' AND adjudicator_person_id IS NOT NULL"),
        ),
        {"schema": "review"},
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    script_id: Mapped[int] = mapped_column(ForeignKey("review.scripts.id"), nullable=False)
    point_key: Mapped[str] = mapped_column(String(20), nullable=False)
    submission_a_id: Mapped[int] = mapped_column(ForeignKey("review.submissions.id"), nullable=False)
    submission_b_id: Mapped[int] = mapped_column(ForeignKey("review.submissions.id"), nullable=False)
    score_a: Mapped[Decimal] = mapped_column(Numeric(8, 4), nullable=False)
    score_b: Mapped[Decimal] = mapped_column(Numeric(8, 4), nullable=False)
    diff: Mapped[Decimal] = mapped_column(Numeric(8, 4), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="OPEN")
    adjudicator_user_id: Mapped[int | None] = mapped_column(ForeignKey("identity.users.id"))
    adjudicator_person_id: Mapped[int | None] = mapped_column(ForeignKey("identity.persons.id"))
    assigned_by: Mapped[int | None] = mapped_column(ForeignKey("identity.users.id"))
    assigned_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    final_score: Mapped[Decimal | None] = mapped_column(Numeric(8, 4))
    reason: Mapped[str | None] = mapped_column(Text)
    adjudicated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class PointResolution(Base):
    """Persisted exact resolution for each point (means are stored unrounded)."""

    __tablename__ = "point_resolutions"
    __table_args__ = (
        UniqueConstraint("script_id", "point_key", name="uq_resolution_point"),
        {"schema": "review"},
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    script_id: Mapped[int] = mapped_column(ForeignKey("review.scripts.id"), nullable=False)
    point_key: Mapped[str] = mapped_column(String(20), nullable=False)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="INCOMPLETE")
    source: Mapped[str | None] = mapped_column(String(20))
    mean_exact: Mapped[Decimal | None] = mapped_column(Numeric(8, 4))
    effective_score: Mapped[Decimal | None] = mapped_column(Numeric(8, 4))
    submission_a_id: Mapped[int | None] = mapped_column(ForeignKey("review.submissions.id"))
    submission_b_id: Mapped[int | None] = mapped_column(ForeignKey("review.submissions.id"))
    dispute_id: Mapped[int | None] = mapped_column(ForeignKey("review.disputes.id"))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class PublicationPreview(Base):
    __tablename__ = "publication_previews"
    __table_args__ = (
        UniqueConstraint("script_id", "snapshot_hash", name="uq_preview_hash"),
        {"schema": "review"},
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    script_id: Mapped[int] = mapped_column(ForeignKey("review.scripts.id"), nullable=False)
    snapshot_hash: Mapped[str] = mapped_column(String(80), nullable=False)
    payload: Mapped[dict] = mapped_column(JSONB, nullable=False)
    created_by: Mapped[int] = mapped_column(ForeignKey("identity.users.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Publication(Base):
    __tablename__ = "publications"
    __table_args__ = (
        Index(
            "uq_publication_approved_script",
            "script_id",
            unique=True,
            postgresql_where=text("status = 'APPROVED'"),
        ),
        {"schema": "review"},
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    script_id: Mapped[int] = mapped_column(ForeignKey("review.scripts.id"), nullable=False)
    exact_total: Mapped[Decimal] = mapped_column(Numeric(12, 4), nullable=False)
    published_score: Mapped[int] = mapped_column(Integer, nullable=False)
    breakdown: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    explanation: Mapped[str] = mapped_column(Text, nullable=False)
    snapshot_hash: Mapped[str] = mapped_column(String(80), nullable=False)
    snapshot: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    approved_by: Mapped[int] = mapped_column(ForeignKey("identity.users.id"), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="APPROVED")
    invalidated_reason: Mapped[str | None] = mapped_column(String(300))
    invalidated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    approved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class AuditLog(Base):
    __tablename__ = "audit_logs"
    __table_args__ = {"schema": "review"}

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    actor_user_id: Mapped[int | None] = mapped_column(ForeignKey("identity.users.id"))
    action: Mapped[str] = mapped_column(String(80), nullable=False)
    entity_type: Mapped[str] = mapped_column(String(60), nullable=False)
    entity_id: Mapped[int | None] = mapped_column(Integer)
    detail: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
