"""Assessment workflow data models."""

from __future__ import annotations

import enum
from datetime import UTC, datetime

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from ....extensions import db
from ...identity.models import TimestampMixin, User, utc_now


class EnumValueType(sa.types.TypeDecorator):
    """Persist enum values while returning enum instances."""

    impl = sa.String()
    cache_ok = True

    def __init__(self, enum_cls: type[enum.Enum], *, name: str) -> None:
        self.enum_cls = enum_cls
        self.name = name
        self._values = tuple(member.value for member in enum_cls)
        super().__init__()

    def load_dialect_impl(self, dialect: sa.engine.Dialect) -> sa.types.TypeEngine:
        if dialect.name == "postgresql":
            return postgresql.ENUM(*self._values, name=self.name, create_type=False)
        return sa.Enum(
            self.enum_cls,
            name=self.name,
            values_callable=lambda enum_cls: [member.value for member in enum_cls],
        )

    def process_bind_param(
        self,
        value: enum.Enum | str | None,
        dialect: sa.engine.Dialect,
    ) -> str | None:
        if value is None:
            return None
        if isinstance(value, self.enum_cls):
            return value.value
        if isinstance(value, str):
            lowered = value.lower()
            if lowered not in self._values:
                raise ValueError(f"Invalid value '{value}' for enum {self.name}")
            return lowered
        raise TypeError(f"Unsupported value {value!r} for enum {self.name}")

    def process_result_value(
        self,
        value: str | enum.Enum | None,
        dialect: sa.engine.Dialect,
    ) -> enum.Enum | None:
        if value is None:
            return None
        if isinstance(value, self.enum_cls):
            return value
        return self.enum_cls(value)


class AssessmentStatus(enum.Enum):
    """Workflow status for a self-assessment."""

    ASSIGNED = "assigned"
    IN_PROGRESS = "in_progress"
    SUBMITTED = "submitted"
    REVIEWED = "reviewed"


class AssessmentResult(enum.Enum):
    """High-level outcome used for colour coding."""

    GREEN = "green"
    AMBER = "amber"
    RED = "red"


class AssessmentDimension(enum.Enum):
    """Dimensions evaluated during an assessment."""

    DESIGN = "design"
    OPERATION = "operation"
    MONITORING_IMPROVEMENT = "monitoring_improvement"
    EXISTENCE = "existence"
    OPERATING_EFFECTIVENESS = "operating_effectiveness"


class AssessmentMode(enum.Enum):
    """How an assessment is answered (decision 20261128-1917)."""

    STANDARD = "standard"  # design / operation / monitoring, green/amber/red per question
    DEOE = "deoe"  # design / existence / operating effectiveness, yes/no per aspect


# Aspect order for the D/E/OE mode; each key is also an AssessmentDimension value.
DEOE_ASPECTS: tuple[str, ...] = ("design", "existence", "operating_effectiveness")


class Assessment(TimestampMixin, db.Model):
    """Self-assessment instance tied to a template."""

    __tablename__ = "csa_assessments"

    id = db.Column(db.Integer, primary_key=True)
    template_id = db.Column(
        db.Integer,
        db.ForeignKey("csa_assessment_templates.id", ondelete="CASCADE"),
        nullable=False,
    )
    created_by_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"))
    status = db.Column(EnumValueType(AssessmentStatus, name="csa_assessment_status"), default=AssessmentStatus.ASSIGNED, nullable=False)
    mode = db.Column(
        EnumValueType(AssessmentMode, name="csa_assessment_mode"),
        default=AssessmentMode.STANDARD,
        server_default=AssessmentMode.STANDARD.value,
        nullable=False,
    )
    due_date = db.Column(db.Date)
    started_at = db.Column(db.DateTime(timezone=True))
    submitted_at = db.Column(db.DateTime(timezone=True))
    reviewed_at = db.Column(db.DateTime(timezone=True))
    design_rating = db.Column(EnumValueType(AssessmentResult, name="csa_assessment_result"))
    operation_rating = db.Column(EnumValueType(AssessmentResult, name="csa_assessment_result"))
    monitoring_rating = db.Column(EnumValueType(AssessmentResult, name="csa_assessment_result"))
    overall_comment = db.Column(db.Text)
    review_comment = db.Column(db.Text)

    template = db.relationship("AssessmentTemplate", back_populates="assessments")
    created_by = db.relationship(User, back_populates="created_assessments")
    assignments = db.relationship(
        "AssessmentAssignment",
        back_populates="assessment",
        cascade="all, delete-orphan",
        order_by="AssessmentAssignment.assigned_at",
    )
    responses = db.relationship(
        "AssessmentResponse",
        back_populates="assessment",
        cascade="all, delete-orphan",
    )

    def mark_started(self) -> None:
        if self.started_at is None:
            self.started_at = datetime.now(UTC)
            self.status = AssessmentStatus.IN_PROGRESS

    def mark_submitted(self) -> None:
        self.submitted_at = datetime.now(UTC)
        self.status = AssessmentStatus.SUBMITTED

    def mark_reviewed(self) -> None:
        self.reviewed_at = datetime.now(UTC)
        self.status = AssessmentStatus.REVIEWED

    def __repr__(self) -> str:  # pragma: no cover
        return f"<Assessment id={self.id} status={self.status.value}>"


class AssessmentAssignment(TimestampMixin, db.Model):
    """Assignment of a self-assessment to a user."""

    __tablename__ = "csa_assessment_assignments"

    id = db.Column(db.Integer, primary_key=True)
    assessment_id = db.Column(
        db.Integer,
        db.ForeignKey("csa_assessments.id", ondelete="CASCADE"),
        nullable=False,
    )
    assignee_id = db.Column(
        db.Integer,
        db.ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    assigned_by_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"))
    assigned_at = db.Column(db.DateTime(timezone=True), default=utc_now, nullable=False)
    is_primary = db.Column(db.Boolean, default=True, nullable=False)

    assessment = db.relationship("Assessment", back_populates="assignments")
    assignee = db.relationship(User, back_populates="assignments", foreign_keys=[assignee_id])
    assigned_by = db.relationship(User, foreign_keys=[assigned_by_id])

    __table_args__ = (
        db.UniqueConstraint(
            "assessment_id",
            "assignee_id",
            name="uq_csa_assignment_assessment_assignee",
        ),
    )

    def __repr__(self) -> str:  # pragma: no cover
        return f"<AssessmentAssignment assessment={self.assessment_id} assignee={self.assignee_id}>"


class AssessmentResponse(TimestampMixin, db.Model):
    """Response captured for each question within an assessment."""

    __tablename__ = "csa_assessment_responses"

    id = db.Column(db.Integer, primary_key=True)
    assessment_id = db.Column(
        db.Integer,
        db.ForeignKey("csa_assessments.id", ondelete="CASCADE"),
        nullable=False,
    )
    dimension = db.Column(
        EnumValueType(AssessmentDimension, name="csa_assessment_dimension"),
        nullable=False,
    )
    question_text = db.Column(db.Text, nullable=False)
    answer_text = db.Column(db.Text)
    rating = db.Column(EnumValueType(AssessmentResult, name="csa_assessment_result"))
    evidence_uri = db.Column(db.String(255))
    is_met = db.Column(db.Boolean, nullable=True)  # D/E/OE yes/no; NULL = not answered
    comment = db.Column(db.Text)
    responder_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"))
    responded_at = db.Column(db.DateTime(timezone=True), default=utc_now)

    assessment = db.relationship("Assessment", back_populates="responses")
    responder = db.relationship(User)

    __table_args__ = (
        db.Index(
            "ix_csa_responses_assessment_dimension",
            "assessment_id",
            "dimension",
        ),
    )

    def __repr__(self) -> str:  # pragma: no cover
        return f"<AssessmentResponse assessment={self.assessment_id} dimension={self.dimension.value}>"
