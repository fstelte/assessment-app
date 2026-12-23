"""Response schemas for the read-only API (decision 20261222-0850).

The schemas document ``serialize_risk()`` and act as an allow-list: a key the
serializer gains later only reaches API clients once it is added here.
"""

from __future__ import annotations

from marshmallow import Schema, fields
from marshmallow.validate import OneOf

from ..risk.models import (
    RiskApprovalStatus,
    RiskChance,
    RiskImpact,
    RiskImpactArea,
    RiskSeverity,
    RiskTreatmentOption,
)

APPROVAL_STATES = ("no_owner", "awaiting", "approved", "rejected")


def _values(enum_cls) -> list[str]:
    return [member.value for member in enum_cls]


def _date(**kwargs) -> fields.String:
    return fields.String(allow_none=True, metadata={"format": "date", **kwargs})


def _datetime(**kwargs) -> fields.String:
    return fields.String(allow_none=True, metadata={"format": "date-time", **kwargs})


class ErrorSchema(Schema):
    code = fields.Integer()
    status = fields.String()
    message = fields.String()


class ImpactSchema(Schema):
    value = fields.String(validate=OneOf(_values(RiskImpact)))
    weight = fields.Integer()


class ChanceSchema(Schema):
    value = fields.String(validate=OneOf(_values(RiskChance)))
    weight = fields.Integer()


class UserRefSchema(Schema):
    id = fields.Integer()
    name = fields.String(allow_none=True)
    email = fields.String()


class ComponentRefSchema(Schema):
    id = fields.Integer()
    name = fields.String(allow_none=True)
    context = fields.String(allow_none=True)


class ControlSchema(Schema):
    id = fields.Integer()
    domain = fields.String(allow_none=True)
    section = fields.String(allow_none=True)
    description = fields.String(allow_none=True)


class TicketLinkSchema(Schema):
    id = fields.Integer()
    label = fields.String(allow_none=True)
    url = fields.String()
    sort_order = fields.Integer()


class RiskSchema(Schema):
    id = fields.Integer()
    title = fields.String()
    description = fields.String()
    discovered_on = _date()
    impact = fields.Nested(ImpactSchema)
    chance = fields.Nested(ChanceSchema)
    score = fields.Integer()
    severity = fields.String(allow_none=True, validate=OneOf(_values(RiskSeverity)))
    mitigated_at = _datetime()
    residual_impact = fields.Nested(ImpactSchema, allow_none=True)
    residual_chance = fields.Nested(ChanceSchema, allow_none=True)
    residual_score = fields.Integer(allow_none=True)
    actual_score = fields.Integer()
    actual_severity = fields.String(allow_none=True, validate=OneOf(_values(RiskSeverity)))
    treatment = fields.String(validate=OneOf(_values(RiskTreatmentOption)))
    treatment_plan = fields.String(allow_none=True)
    treatment_due_date = _date()
    treatment_owner = fields.Nested(UserRefSchema, allow_none=True)
    approval_status = fields.String(allow_none=True, validate=OneOf(_values(RiskApprovalStatus)))
    approval_state = fields.String(validate=OneOf(APPROVAL_STATES))
    approval_decided_at = _datetime()
    approval_decided_by = fields.Nested(UserRefSchema, allow_none=True)
    approval_comment = fields.String(allow_none=True)
    component_ids = fields.List(fields.Integer())
    components = fields.List(fields.Nested(ComponentRefSchema))
    impact_areas = fields.List(fields.String(validate=OneOf(_values(RiskImpactArea))))
    controls = fields.List(fields.Nested(ControlSchema))
    control_ids = fields.List(fields.Integer())
    control = fields.Nested(
        ControlSchema, allow_none=True, metadata={"deprecated": True, "description": "First of `controls`."}
    )
    ticket_links = fields.List(fields.Nested(TicketLinkSchema))
    ticket_url = fields.String(
        allow_none=True, metadata={"deprecated": True, "description": "URL of the first ticket link."}
    )
    closed_at = _datetime()
    created_at = _datetime()
    updated_at = _datetime()


class RiskListArgsSchema(Schema):
    status = fields.String(
        load_default="all",
        validate=OneOf(["open", "mitigated", "closed", "all"]),
        metadata={"description": "open: not closed and not mitigated; mitigated: mitigated, not closed; closed."},
    )
    updated_since = fields.DateTime(
        metadata={"description": "ISO-8601. Only risks with updated_at at or after this time. No offset means UTC."},
    )


class SeverityThresholdSchema(Schema):
    severity = fields.String(validate=OneOf(_values(RiskSeverity)))
    min_score = fields.Integer()
    max_score = fields.Integer()


class RiskReferenceSchema(Schema):
    severity_thresholds = fields.List(fields.Nested(SeverityThresholdSchema))
    severity = fields.List(fields.String())
    impact = fields.List(fields.Nested(ImpactSchema))
    chance = fields.List(fields.Nested(ChanceSchema))
    treatment = fields.List(fields.String())
    approval_status = fields.List(fields.String())
    approval_state = fields.List(fields.String())
    impact_areas = fields.List(fields.String())
