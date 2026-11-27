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
    # Bumped whenever accepted page content changes (new page / new content).
    # Reviewers who opened a task under an older snapshot must re-open it.
    material_revision: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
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
    # Materials basis (per covered point -> point material revision) the task was
    # opened under.  A submission against a changed point is STALE_MATERIAL.
    material_snapshot: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    # True when this task is the fresh re-review raised after new page content
    # was confirmed for one of its points (replaces the original task).
    is_rereview: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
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


# ---------------------------------------------------------------------------
# Physical package, pages, point material ranges and custody chain
# ---------------------------------------------------------------------------
class ScriptPackage(Base):
    """The physical paper bundle a script was scanned from.

    ``barcode`` is the exam-stock barcode printed on the bundle; it is NOT a
    unique key on the script because two bundles can share a barcode (a known
    failure mode).  Identity is established by package_no + volume_no + seal.
    """

    __tablename__ = "script_packages"
    __table_args__ = (
        Index("ix_package_barcode", "barcode"),
        {"schema": "review"},
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    script_id: Mapped[int] = mapped_column(ForeignKey("review.scripts.id"), nullable=False)
    barcode: Mapped[str] = mapped_column(String(80), nullable=False)
    volume_no: Mapped[str] = mapped_column(String(80), nullable=False)
    current_seal_no: Mapped[str | None] = mapped_column(String(80))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    pages: Mapped[list["PackagePage"]] = relationship(back_populates="package", order_by="PackagePage.physical_page_no")


class PackagePage(Base):
    """One physical page of the paper bundle.

    ``physical_page_no`` is the absolute page number inside the physical bundle
    (1..page_count).  It may differ from the ``sequence_no`` of an accepted
    image if a page was re-sequenced; the physical number is what the paper
    ledger and the point-page ranges reference.
    """

    __tablename__ = "package_pages"
    __table_args__ = (
        UniqueConstraint("package_id", "physical_page_no", name="uq_package_page_no"),
        {"schema": "review"},
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    package_id: Mapped[int] = mapped_column(ForeignKey("review.script_packages.id"), nullable=False)
    physical_page_no: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="MISSING")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    package: Mapped[ScriptPackage] = relationship(back_populates="pages")
    images: Mapped[list["PageImage"]] = relationship(back_populates="page", order_by="PageImage.id")


class PageImage(Base):
    """A scanned image attached to a physical page.

    Images are append-only: a new scan never deletes prior images (the original
    accepted scan of *other* pages and the superseded scan of the *same* page
    are both retained).  Only one image per page may be ACCEPTED at a time.
    """

    __tablename__ = "page_images"
    __table_args__ = {"schema": "review"}

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    page_id: Mapped[int] = mapped_column(ForeignKey("review.package_pages.id"), nullable=False)
    scan_image_ref: Mapped[str] = mapped_column(String(120), nullable=False)
    scan_barcode: Mapped[str | None] = mapped_column(String(80))
    volume_no: Mapped[str | None] = mapped_column(String(80))
    content_hash: Mapped[str] = mapped_column(String(80), nullable=False)
    content_excerpt: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="QUARANTINED")
    sequence_no: Mapped[int] = mapped_column(Integer, nullable=False)
    case_id: Mapped[int | None] = mapped_column(ForeignKey("review.supplement_cases.id"))
    scanned_by: Mapped[int | None] = mapped_column(ForeignKey("identity.users.id"))
    scanned_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    confirmed_by: Mapped[int | None] = mapped_column(ForeignKey("identity.users.id"))
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    page: Mapped[PackagePage] = relationship(back_populates="images")


class PointPageRange(Base):
    """The page range a scoring point's material cites, per package.

    This is the evidence that lets a reviewer know which physical pages a point
    depends on — e.g. P2 spans pages 2..3, so a missing page 2 blocks P2.
    """

    __tablename__ = "point_page_ranges"
    __table_args__ = (
        UniqueConstraint("package_id", "point_key", name="uq_package_point_range"),
        {"schema": "review"},
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    package_id: Mapped[int] = mapped_column(ForeignKey("review.script_packages.id"), nullable=False)
    point_key: Mapped[str] = mapped_column(String(20), nullable=False)
    start_page: Mapped[int] = mapped_column(Integer, nullable=False)
    end_page: Mapped[int] = mapped_column(Integer, nullable=False)
    requires_continuity: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class PointMaterial(Base):
    """Frozen, reviewer-safe material for a point once its pages are complete.

    Text is a neutral transcription neutralisation-free excerpt (no candidate
    identity) so reviewers/supplement reviewers never need to see raw scans of
    unrelated pages.  ``page_refs`` lists the exact pages a point cites.
    """

    __tablename__ = "point_materials"
    __table_args__ = (
        UniqueConstraint("package_id", "point_key", name="uq_package_point_material"),
        {"schema": "review"},
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    package_id: Mapped[int] = mapped_column(ForeignKey("review.script_packages.id"), nullable=False)
    point_key: Mapped[str] = mapped_column(String(20), nullable=False)
    excerpt: Mapped[str] = mapped_column(Text, nullable=False)
    page_refs: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    revision: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class SupplementCase(Base):
    """A missing-page correction case raised against one script package."""

    __tablename__ = "supplement_cases"
    __table_args__ = {"schema": "review"}

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    script_id: Mapped[int] = mapped_column(ForeignKey("review.scripts.id"), nullable=False)
    package_id: Mapped[int] = mapped_column(ForeignKey("review.script_packages.id"), nullable=False)
    scope: Mapped[str] = mapped_column(String(20), nullable=False, default="TARGETED")
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="OPEN")
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    missing_page_nos: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    affected_point_keys: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    opened_by: Mapped[int] = mapped_column(ForeignKey("identity.users.id"), nullable=False)
    opened_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    closed_by: Mapped[int | None] = mapped_column(ForeignKey("identity.users.id"))
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    close_note: Mapped[str | None] = mapped_column(Text)


class RetrievalWorkOrder(Base):
    """Paper custody order: the chain that pulls the bundle from the vault,
    opens it, hands the paper to the scanner, and returns + reseals it.

    ``lineage`` snapshots what the custodian believed the bundle contained at
    retrieval time (page count, previous seal, barcode) so a wrong-volume or
    same-barcode mix-up is detectable rather than silently trusted.
    """

    __tablename__ = "retrieval_work_orders"
    __table_args__ = {"schema": "review"}

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    case_id: Mapped[int] = mapped_column(ForeignKey("review.supplement_cases.id"), nullable=False)
    package_id: Mapped[int] = mapped_column(ForeignKey("review.script_packages.id"), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="REQUESTED")

    # Package identity the order is *for* (lineage); copied at raise time.
    barcode: Mapped[str] = mapped_column(String(80), nullable=False)
    volume_no: Mapped[str] = mapped_column(String(80), nullable=False)
    page_count: Mapped[int] = mapped_column(Integer, nullable=False)
    prior_seal_no: Mapped[str | None] = mapped_column(String(80))
    reissued_seal_no: Mapped[str | None] = mapped_column(String(80))

    # The physical package the custodian actually retrieved (after checking).
    retrieved_barcode: Mapped[str | None] = mapped_column(String(80))
    retrieved_volume_no: Mapped[str | None] = mapped_column(String(80))
    retrieved_seal_no: Mapped[str | None] = mapped_column(String(80))
    retrieved_page_count: Mapped[int | None] = mapped_column(Integer)

    # Digital / paper completion are tracked separately and must each be cleared.
    pages_confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    paper_returned_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    sealed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    cap_granted: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    cap_granted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    # The one scanner this order's package access is issued to.
    scanner_user_id: Mapped[int | None] = mapped_column(ForeignKey("identity.users.id"))

    requested_by: Mapped[int] = mapped_column(ForeignKey("identity.users.id"), nullable=False)
    requested_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    retrieved_by: Mapped[int | None] = mapped_column(ForeignKey("identity.users.id"))
    opened_by: Mapped[int | None] = mapped_column(ForeignKey("identity.users.id"))
    returned_by: Mapped[int | None] = mapped_column(ForeignKey("identity.users.id"))
    sealed_by: Mapped[int | None] = mapped_column(ForeignKey("identity.users.id"))


class PageConfirmation(Base):
    """The supplement reviewer's decision on one re-scanned image."""

    __tablename__ = "page_confirmations"
    __table_args__ = {"schema": "review"}

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    case_id: Mapped[int] = mapped_column(ForeignKey("review.supplement_cases.id"), nullable=False)
    page_id: Mapped[int] = mapped_column(ForeignKey("review.package_pages.id"), nullable=False)
    image_id: Mapped[int] = mapped_column(ForeignKey("review.page_images.id"), nullable=False)
    outcome: Mapped[str] = mapped_column(String(30), nullable=False)
    link_outcome: Mapped[str] = mapped_column(String(30), nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    affects_points: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    confirmed_by: Mapped[int] = mapped_column(ForeignKey("identity.users.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class CustodyAnomaly(Base):
    """A paper-custody discrepancy the custodian must resolve (seal / count)."""

    __tablename__ = "custody_anomalies"
    __table_args__ = {"schema": "review"}

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    work_order_id: Mapped[int] = mapped_column(ForeignKey("review.retrieval_work_orders.id"), nullable=False)
    kind: Mapped[str] = mapped_column(String(40), nullable=False)
    detail: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="OPEN")
    raised_by: Mapped[int | None] = mapped_column(ForeignKey("identity.users.id"))
    raised_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    resolved_by: Mapped[int | None] = mapped_column(ForeignKey("identity.users.id"))
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    resolution_note: Mapped[str | None] = mapped_column(Text)


class CustodyEvent(Base):
    """Append-only custody log (who moved/opened/returned what, and when)."""

    __tablename__ = "custody_events"
    __table_args__ = {"schema": "review"}

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    work_order_id: Mapped[int] = mapped_column(ForeignKey("review.retrieval_work_orders.id"), nullable=False)
    action: Mapped[str] = mapped_column(String(40), nullable=False)
    actor_user_id: Mapped[int | None] = mapped_column(ForeignKey("identity.users.id"))
    place: Mapped[str | None] = mapped_column(String(120))
    detail: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
