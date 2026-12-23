"""Risk workspace endpoints of the read-only API, v1 (decision 20261222-0850)."""

from __future__ import annotations

from datetime import UTC

import sqlalchemy as sa
from flask import request, url_for
from flask_smorest import Blueprint, abort

from ..bia.models import Component
from ..risk.models import (
    CHANCE_WEIGHTS,
    IMPACT_WEIGHTS,
    Risk,
    RiskApprovalStatus,
    RiskImpactArea,
    RiskSeverity,
    RiskTreatmentOption,
)
from ..risk.services import load_thresholds, serialize_risk
from .auth import require_api_token
from .schemas import APPROVAL_STATES, ErrorSchema, RiskListArgsSchema, RiskReferenceSchema, RiskSchema

blp = Blueprint(
    "risk_v1",
    __name__,
    url_prefix="/api/v1",
    description="Risk workspace items (read-only).",
)

_SECURITY = [{"bearerAuth": []}]


def _risk_query():
    # Same eager loading as the in-app risk API (scaffold/apps/risk/api.py).
    return Risk.query.options(
        sa.orm.selectinload(Risk.components).selectinload(Component.context_scope),
        sa.orm.selectinload(Risk.impact_area_links),
        sa.orm.selectinload(Risk.controls),
        sa.orm.selectinload(Risk.treatment_owner),
        sa.orm.selectinload(Risk.approval_decided_by),
        sa.orm.selectinload(Risk.ticket_links),
    )


def _link_header(page: int, page_size: int, total: int) -> str:
    last = max(1, -(-total // page_size))
    targets = {"first": 1, "last": last}
    if page > 1:
        targets["prev"] = min(page - 1, last)
    if page < last:
        targets["next"] = page + 1
    args = request.args.to_dict()
    links = []
    for rel, target in targets.items():
        args.update(page=target, page_size=page_size)
        links.append(f'<{url_for("risk_v1.list_risks", _external=True, **args)}>; rel="{rel}"')
    return ", ".join(links)


@blp.get("/risks")
@blp.doc(security=_SECURITY, summary="List risks")
@blp.arguments(RiskListArgsSchema, location="query", as_kwargs=True)
@blp.response(200, RiskSchema(many=True))
@blp.alt_response(401, schema=ErrorSchema, description="Missing, invalid, expired or revoked token")
@blp.alt_response(403, schema=ErrorSchema, description="Token lacks the risk:read scope")
@blp.paginate(page_size=50, max_page_size=200)
@require_api_token("risk:read")
def list_risks(pagination_parameters, status="all", updated_since=None):
    """Risks ordered by updated_at then id, so incremental pulls are stable."""

    query = _risk_query()
    if status == "open":
        query = query.filter(Risk.closed_at.is_(None), Risk.mitigated_at.is_(None))
    elif status == "mitigated":
        query = query.filter(Risk.mitigated_at.isnot(None), Risk.closed_at.is_(None))
    elif status == "closed":
        query = query.filter(Risk.closed_at.isnot(None))
    if updated_since is not None:
        since = updated_since.astimezone(UTC) if updated_since.tzinfo else updated_since.replace(tzinfo=UTC)
        query = query.filter(Risk.updated_at >= since)

    total = query.count()
    pagination_parameters.item_count = total
    page, page_size = pagination_parameters.page, pagination_parameters.page_size
    risks = (
        query.order_by(Risk.updated_at.asc(), Risk.id.asc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    thresholds = load_thresholds()
    headers = {"X-Total-Count": str(total), "Link": _link_header(page, page_size, total)}
    return [serialize_risk(risk, thresholds) for risk in risks], 200, headers


@blp.get("/risks/<int:risk_id>")
@blp.doc(security=_SECURITY, summary="Get one risk")
@blp.response(200, RiskSchema)
@blp.alt_response(401, schema=ErrorSchema, description="Missing, invalid, expired or revoked token")
@blp.alt_response(403, schema=ErrorSchema, description="Token lacks the risk:read scope")
@blp.alt_response(404, schema=ErrorSchema, description="Risk not found")
@require_api_token("risk:read")
def get_risk(risk_id: int):
    risk = _risk_query().filter(Risk.id == risk_id).first()
    if risk is None:
        abort(404, message="risk not found")
    return serialize_risk(risk, load_thresholds())


@blp.get("/risk-reference")
@blp.doc(security=_SECURITY, summary="Severity thresholds and allowed values")
@blp.response(200, RiskReferenceSchema)
@blp.alt_response(401, schema=ErrorSchema, description="Missing, invalid, expired or revoked token")
@blp.alt_response(403, schema=ErrorSchema, description="Token lacks the risk:read scope")
@require_api_token("risk:read")
def risk_reference():
    return {
        "severity_thresholds": [
            {"severity": t.severity.value, "min_score": t.min_score, "max_score": t.max_score}
            for t in load_thresholds()
        ],
        "severity": [member.value for member in RiskSeverity],
        "impact": [{"value": impact.value, "weight": weight} for impact, weight in IMPACT_WEIGHTS.items()],
        "chance": [{"value": chance.value, "weight": weight} for chance, weight in CHANCE_WEIGHTS.items()],
        "treatment": [member.value for member in RiskTreatmentOption],
        "approval_status": [member.value for member in RiskApprovalStatus],
        "approval_state": list(APPROVAL_STATES),
        "impact_areas": [member.value for member in RiskImpactArea],
    }
