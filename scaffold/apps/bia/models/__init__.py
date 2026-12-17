"""Business Impact Analysis domain models."""

from __future__ import annotations

import re
from datetime import date

from sqlalchemy import Enum, Text, event, inspect

from ....extensions import db
from ....core.i18n import gettext as _
from ...identity.models import User
from ..localization import translate_authentication_label

# Ensure DPIA models are registered before Component relationships resolve
from ...dpia import models as dpia_models  # noqa: F401  pylint: disable=unused-import


ENVIRONMENT_TYPES = ("development", "test", "acceptance", "production")

_DURATION_UNITS = ((86400, "d"), (3600, "h"), (60, "min"), (1, "s"))


def format_duration_seconds(seconds: int | None) -> str | None:
    """Format seconds using the largest unit that divides the value evenly."""

    if seconds is None:
        return None
    if seconds <= 0:
        return f"{seconds} {_('bia.duration.units.s')}"
    for size, unit in _DURATION_UNITS:
        if seconds % size == 0:
            return f"{seconds // size} {_(f'bia.duration.units.{unit}')}"
    return f"{seconds} {_('bia.duration.units.s')}"  # pragma: no cover


_MONTH_PREFIXES = ("mo", "maand", "mnd")
_UNIT_SECONDS = {"s": 1, "m": 60, "h": 3600, "u": 3600, "d": 86400, "w": 604800, "y": 31536000, "j": 31536000}
_DURATION_PATTERN = re.compile(r"^(\d+(?:[.,]\d+)?)\s*([a-z]+)")
_WORKING_DAYS_PATTERN = re.compile(r"^\d+(?:[.,]\d+)?\s*(?:(?:working|business)\s+days?|workdays?|werkdag(?:en)?)\b")
# Complete duration labels, unlike the lenient first-letter match of _DURATION_PATTERN.
_DURATION_LABEL_PATTERN = re.compile(
    r"\d+(?:[.,]\d+)?\s*(?:"
    r"s|secs?|seconds?|seconden?|m|mins?|minutes?|minuut|minuten|h|hrs?|hours?|u|uur|uren|"
    r"d|days?|dag(?:en)?|w|wks?|weeks?|weken|mo|months?|mnd|maand(?:en)?|y|yrs?|years?|j|jaar|jaren)"
)
_SERVICE_LEVEL_PATTERN = re.compile(r"(\d+(?:[.,]\d+)?)\s*%?")


def parse_duration_seconds(text: str | None) -> int | None:
    """Parse free-text durations such as "4 h", "240 min" or "1,5 uur" into seconds.

    Returns None for empty or unparseable text, including a bare number without a unit.
    A working day counts as 24 hours.
    """

    value = (text or "").strip().lower()
    if not value:
        return None
    if value in ("immediate", "0", "none", "-"):
        return 0
    match = _DURATION_PATTERN.match(value)
    if match is None:
        return None
    number = float(match.group(1).replace(",", "."))
    if _WORKING_DAYS_PATTERN.match(value):
        return round(number * 86400)
    unit = match.group(2)
    size = 2592000 if unit.startswith(_MONTH_PREFIXES) else _UNIT_SECONDS.get(unit[0])
    return round(number * size) if size is not None else None


def equals_tier_goal(text: str | None, goal: int | None) -> bool:
    """Whether the text is the tier goal. Working days never are, so that choice stays visible."""

    if goal is None or _WORKING_DAYS_PATTERN.match((text or "").strip().lower()):
        return False
    return parse_duration_seconds(text) == goal


def recovery_option_key(kind: str, text: str | None) -> tuple[int, bool] | float | None:
    """Comparison key for a "duration" or "service_level" value, or None if it is not a complete one.

    Values with the same key mean the same: "4 h" and "240 min", or "99.5%" and "99,5".
    """

    value = (text or "").strip().lower()
    if kind == "service_level":
        match = _SERVICE_LEVEL_PATTERN.fullmatch(value)
        number = float(match.group(1).replace(",", ".")) if match else None
        return number if number is not None and number <= 100 else None
    is_working_days = _WORKING_DAYS_PATTERN.fullmatch(value) is not None
    if not is_working_days and _DURATION_LABEL_PATTERN.fullmatch(value) is None:
        return None
    return parse_duration_seconds(value), is_working_days


class BiaTier(db.Model):
    """Classification tier for a BIA context."""

    __tablename__ = "bia_tiers"

    id = db.Column(db.Integer, primary_key=True)
    level = db.Column(db.Integer, unique=True, nullable=False)
    name_en = db.Column(db.String(255), nullable=False)
    name_nl = db.Column(db.String(255), nullable=False)
    rto_goal_seconds = db.Column(db.Integer, nullable=True)
    rpo_goal_seconds = db.Column(db.Integer, nullable=True)

    def __repr__(self) -> str:
        return f"<BiaTier {self.level}>"

    def get_label(self, locale: str | None = None) -> str:
        name = _(f"bia.tiers.names.{self.level}")
        return f"TIER {self.level} > {name}"


class ContextScope(db.Model):
    """Represents the scope of a BIA context."""

    __tablename__ = "bia_context_scope"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(Text, nullable=False)
    responsible = db.Column(Text)
    coordinator = db.Column(Text)
    start_date = db.Column(db.Date)
    end_date = db.Column(db.Date)
    last_update = db.Column(db.Date, default=date.today)
    service_description = db.Column(Text)
    knowledge = db.Column(Text)
    interfaces = db.Column(Text)
    mission_critical = db.Column(Text)
    support_contracts = db.Column(Text)
    security_supplier = db.Column(Text)
    user_amount = db.Column(db.Integer)
    scope_description = db.Column(Text)

    tier_id = db.Column(db.Integer, db.ForeignKey("bia_tiers.id"), nullable=True)
    tier = db.relationship("BiaTier")

    risk_assessment_human = db.Column(db.Boolean, default=False)
    risk_assessment_process = db.Column(db.Boolean, default=False)
    risk_assessment_technological = db.Column(db.Boolean, default=False)
    ai_model = db.Column(db.Boolean, default=False)

    project_leader = db.Column(Text)
    risk_owner = db.Column(Text)
    product_owner = db.Column(Text)
    technical_administrator = db.Column(Text)
    security_manager = db.Column(Text)
    incident_contact = db.Column(Text)

    abbreviation = db.Column(db.String(50), nullable=True)
    operational_status = db.Column(
        Enum(
            "operational",
            "under_development",
            "major_modification",
            name="context_scope_operational_status",
            native_enum=False,
        ),
        nullable=True,
    )

    is_archived = db.Column(
        db.Boolean,
        default=False,
        nullable=False,
        server_default="false",
    )
    archived_at = db.Column(db.DateTime(timezone=True), nullable=True)

    author_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)

    author = db.relationship(User, back_populates="bia_contexts")
    components = db.relationship(
        "Component",
        back_populates="context_scope",
        cascade="all, delete-orphan",
    )
    summary = db.relationship(
        "Summary",
        uselist=False,
        back_populates="context_scope",
        cascade="all, delete-orphan",
    )
    ssp = db.relationship(
        "SSPlan",
        uselist=False,
        back_populates="context_scope",
        cascade="all, delete-orphan",
    )

    def __repr__(self) -> str:  # pragma: no cover
        return f"<ContextScope {self.name}>"


class Component(db.Model):
    """Component linked to a BIA context."""

    __tablename__ = "bia_components"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(Text, nullable=False)
    info_type = db.Column(Text)
    info_owner = db.Column(Text)
    user_type = db.Column(Text)
    description = db.Column(Text)
    dependencies_it_systems_applications = db.Column(Text)
    dependencies_equipment = db.Column(Text)
    dependencies_suppliers = db.Column(Text)
    dependencies_people = db.Column(Text)
    dependencies_facilities = db.Column(Text)
    dependencies_others = db.Column(Text)
    authentication_method_id = db.Column(
        db.Integer,
        db.ForeignKey("bia_authentication_methods.id"),
        nullable=True,
    )
    info_label_id = db.Column(
        db.Integer,
        db.ForeignKey("bia_information_labels.id", ondelete="SET NULL"),
        nullable=True,
    )
    context_scope_id = db.Column(db.Integer, db.ForeignKey("bia_context_scope.id"), nullable=False)
    tier_id = db.Column(db.Integer, db.ForeignKey("bia_tiers.id", ondelete="SET NULL"), nullable=True)

    context_scope = db.relationship("ContextScope", back_populates="components")
    tier = db.relationship("BiaTier")
    authentication_method = db.relationship("AuthenticationMethod", back_populates="components")
    info_label = db.relationship("InformationLabel", back_populates="components")
    consequences = db.relationship(
        "Consequences",
        back_populates="component",
        cascade="all, delete-orphan",
    )
    availability_requirement = db.relationship(
        "AvailabilityRequirements",
        back_populates="component",
        uselist=False,
        cascade="all, delete-orphan",
    )
    ai_identificaties = db.relationship(
        "AIIdentificatie",
        back_populates="component",
        cascade="all, delete-orphan",
    )
    dpia_assessments = db.relationship(
        "DPIAAssessment",
        back_populates="component",
        cascade="all, delete-orphan",
    )
    risks = db.relationship(
        "Risk",
        secondary="risk_component_links",
        back_populates="components",
    )
    environments = db.relationship(
        "ComponentEnvironment",
        back_populates="component",
        cascade="all, delete-orphan",
        order_by="ComponentEnvironment.environment_type",
    )

    def __repr__(self) -> str:  # pragma: no cover
        return f"<Component {self.name}>"

    @property
    def effective_tier(self) -> BiaTier | None:
        """Return the component's own tier, falling back to the BIA's tier."""

        if self.tier is not None:
            return self.tier
        return self.context_scope.tier if self.context_scope is not None else None

    def _recovery_goal(self, field: str) -> int | None:
        tier = self.effective_tier
        return getattr(tier, f"{field}_goal_seconds") if tier is not None else None

    def _stored_recovery(self, field: str) -> str | None:
        availability = self.availability_requirement
        stored = getattr(availability, field) if availability is not None else None
        return stored if stored and stored.strip() else None

    def _effective_recovery(self, field: str) -> str | None:
        return self._stored_recovery(field) or format_duration_seconds(self._recovery_goal(field))

    def tier_goal_display(self, field: str) -> str | None:
        """The effective tier's goal for "rto" or "rpo", formatted, or None."""

        return format_duration_seconds(self._recovery_goal(field))

    def recovery_source(self, field: str) -> str | None:
        """Where the effective "rto"/"rpo" comes from: tier, manual, free_text or None.

        Stored text that parses to the tier goal still counts as "tier"; stored text
        that differs from (or cannot be compared with) the goal is "manual". So is
        any value in working days.
        """

        stored, goal = self._stored_recovery(field), self._recovery_goal(field)
        if stored is None:
            return "tier" if goal is not None else None
        if goal is None:
            return "free_text"
        return "tier" if equals_tier_goal(stored, goal) else "manual"

    @property
    def effective_rto(self) -> str | None:
        """Stored RTO text if set, else the tier RTO goal."""

        return self._effective_recovery("rto")

    @property
    def effective_rpo(self) -> str | None:
        """Stored RPO text if set, else the tier RPO goal."""

        return self._effective_recovery("rpo")

    @property
    def rto_source(self) -> str | None:
        return self.recovery_source("rto")

    @property
    def rpo_source(self) -> str | None:
        return self.recovery_source("rpo")

    @property
    def is_risk_eligible(self) -> bool:
        """Return True when the parent context scope allows risk assessments."""

        scope = self.context_scope
        if scope is None:
            return False
        return bool(
            scope.risk_assessment_human
            or scope.risk_assessment_process
            or scope.risk_assessment_technological
        )


class ComponentEnvironment(db.Model):
    """Environment usage and authentication per component."""

    __tablename__ = "bia_component_environments"
    __table_args__ = (db.UniqueConstraint("component_id", "environment_type", name="uq_component_environment"),)

    id = db.Column(db.Integer, primary_key=True)
    component_id = db.Column(db.Integer, db.ForeignKey("bia_components.id", ondelete="CASCADE"), nullable=False)
    environment_type = db.Column(
        Enum(
            *ENVIRONMENT_TYPES,
            name="bia_environment_type",
            create_type=False,
            use_existing_type=True,
        ),
        nullable=False,
    )
    is_enabled = db.Column(db.Boolean, nullable=False, default=False)
    authentication_method_id = db.Column(
        db.Integer,
        db.ForeignKey("bia_authentication_methods.id", ondelete="SET NULL"),
        nullable=True,
    )
    used_for_authorization = db.Column(db.Boolean, nullable=False, default=False, server_default=db.false())
    authorization_note = db.Column(db.Text, nullable=True)

    component = db.relationship("Component", back_populates="environments")
    authentication_method = db.relationship("AuthenticationMethod", back_populates="environment_assignments")

    def __repr__(self) -> str:  # pragma: no cover
        return (
            "<ComponentEnvironment component_id="
            f"{self.component_id} environment_type={self.environment_type} enabled={self.is_enabled}>"
        )


CONSEQUENCE_CATEGORIES = (
    "financial",
    "operational",
    "reputation and trust",
    "regulatory",
    "human and safety",
    "privacy",
)
SECURITY_PROPERTIES = ("confidentiality", "integrity", "availability")


class Consequences(db.Model):
    """CIA consequence records per component."""

    __tablename__ = "bia_consequences"

    id = db.Column(db.Integer, primary_key=True)
    component_id = db.Column(db.Integer, db.ForeignKey("bia_components.id"), nullable=False)
    consequence_category = db.Column(Text)
    security_property = db.Column(Text)
    consequence_worstcase = db.Column(Text)
    justification_worstcase = db.Column(Text)
    consequence_realisticcase = db.Column(Text)
    justification_realisticcase = db.Column(Text)

    component = db.relationship("Component", back_populates="consequences")

    def get_categories(self) -> list[str]:
        if not self.consequence_category:
            return []
        return [category.strip() for category in self.consequence_category.split(",") if category.strip()]


class AvailabilityRequirements(db.Model):
    """Captures availability targets associated with a component."""

    __tablename__ = "bia_availability_requirements"

    id = db.Column(db.Integer, primary_key=True)
    component_id = db.Column(db.Integer, db.ForeignKey("bia_components.id"), nullable=False)
    mtd = db.Column(Text)
    rto = db.Column(Text)
    rpo = db.Column(Text)
    masl = db.Column(Text)

    component = db.relationship("Component", back_populates="availability_requirement")

    def __repr__(self) -> str:  # pragma: no cover
        return f"<AvailabilityRequirements component_id={self.component_id}>"


class RecoveryOption(db.Model):
    """An admin-managed choice for MTD, RTO and RPO ("duration") or MASL ("service_level").

    AvailabilityRequirements stores the chosen label as text, not a reference.
    """

    __tablename__ = "bia_recovery_options"
    __table_args__ = (db.UniqueConstraint("kind", "label", name="uq_bia_recovery_options_kind_label"),)

    id = db.Column(db.Integer, primary_key=True)
    kind = db.Column(db.String(20), nullable=False)
    label = db.Column(db.String(255), nullable=False)

    def __repr__(self) -> str:  # pragma: no cover
        return f"<RecoveryOption {self.kind}:{self.label!r}>"


def recovery_options(kind: str) -> list[RecoveryOption]:
    """The options of one kind: durations from short to long, service levels from high to low."""

    options = RecoveryOption.query.filter_by(kind=kind).all()
    return sorted(
        options,
        key=lambda option: recovery_option_key(kind, option.label),
        reverse=kind == "service_level",
    )


class AIIdentificatie(db.Model):
    """AI risk classification for a component."""

    __tablename__ = "bia_ai_identificatie"

    id = db.Column(db.Integer, primary_key=True)
    component_id = db.Column(db.Integer, db.ForeignKey("bia_components.id"), nullable=False)
    category = db.Column(
        Enum(
            "No AI",
            "Unacceptable risk",
            "High risk",
            "Limited risk",
            "Minimal risk",
            name="bia_ai_category",
        ),
        default="No AI",
    )
    motivatie = db.Column(Text)

    component = db.relationship("Component", back_populates="ai_identificaties")


class Summary(db.Model):
    """Summary report attached to a context scope."""

    __tablename__ = "bia_summary"

    id = db.Column(db.Integer, primary_key=True)
    content = db.Column(Text)
    context_scope_id = db.Column(db.Integer, db.ForeignKey("bia_context_scope.id"), unique=True)

    context_scope = db.relationship("ContextScope", back_populates="summary")


class AuthenticationMethod(db.Model):
    """Lookup table describing available authentication options for components."""

    __tablename__ = "bia_authentication_methods"

    id = db.Column(db.Integer, primary_key=True)
    slug = db.Column(db.String(64), unique=True, nullable=False)
    label_en = db.Column(db.String(255), nullable=False)
    label_nl = db.Column(db.String(255), nullable=False)
    is_active = db.Column(db.Boolean, nullable=False, default=True)

    components = db.relationship("Component", back_populates="authentication_method")
    environment_assignments = db.relationship(
        "ComponentEnvironment",
        back_populates="authentication_method",
        cascade="all, delete-orphan",
    )

    def get_label(self, locale: str | None = None) -> str:
        """Return the display label for the configured locale."""

        fallbacks: dict[str, str] = {
            "en": self.label_en or "",
            "nl": self.label_nl or "",
        }
        return translate_authentication_label(self.slug, locale, fallbacks)


class InformationLabel(db.Model):
    """Lookup table of sensitivity / information classification labels for components."""

    __tablename__ = "bia_information_labels"

    id = db.Column(db.Integer, primary_key=True)
    slug = db.Column(db.String(64), unique=True, nullable=False)
    label_en = db.Column(db.String(255), nullable=False)
    label_nl = db.Column(db.String(255), nullable=False)
    is_active = db.Column(db.Boolean, nullable=False, default=True)
    severity = db.Column(db.Integer, nullable=False, default=0)

    components = db.relationship("Component", back_populates="info_label")

    def get_label(self, locale: str | None = None) -> str:
        """Return the display label for the configured locale."""

        if locale and locale.startswith("nl"):
            return self.label_nl or self.label_en or self.slug
        return self.label_en or self.label_nl or self.slug


_TRACKED_MODELS = [
    BiaTier,
    ContextScope,
    Component,
    ComponentEnvironment,
    Consequences,
    AvailabilityRequirements,
    AIIdentificatie,
    Summary,
    InformationLabel,
]


def _update_last_modified(mapper, connection, target) -> None:
    """Keep the context scope `last_update` in sync when related records change."""

    context_scope: ContextScope | None = None

    if isinstance(target, ContextScope):
        if getattr(target, "_suppress_last_update", False):
            target.__dict__.pop("_suppress_last_update", None)
            return
        state = inspect(target)
        changed_attrs = {attr.key for attr in state.attrs if attr.history.has_changes()}
        ignored_attrs = {
            "author_id",
            "author",
            "last_update",
            "is_archived",
            "archived_at",
        }

        if not (changed_attrs - ignored_attrs):
            return

        context_scope = target
    elif isinstance(target, Component):
        context_scope = target.context_scope
    elif isinstance(target, (Consequences, AvailabilityRequirements, AIIdentificatie, ComponentEnvironment)):
        component = getattr(target, "component", None)
        if component is not None:
            context_scope = component.context_scope
    elif isinstance(target, Summary):
        context_scope = target.context_scope

    if context_scope is not None:
        if getattr(context_scope, "_suppress_last_update", False):
            return
        context_scope.last_update = date.today()


def configure_listeners() -> None:
    """Attach SQLAlchemy event listeners for automatic timestamp updates."""

    event.listen(ContextScope, "before_update", _update_last_modified)

    for model in _TRACKED_MODELS:
        event.listen(model, "after_insert", _update_last_modified)
        event.listen(model, "after_update", _update_last_modified)
        event.listen(model, "after_delete", _update_last_modified)


configure_listeners()
