"""Tests for the risk v1 endpoints (Tasks 5 and 6, decision 20261222-0850)."""

from __future__ import annotations

from datetime import timedelta

import pytest

from scaffold.apps.api.models import ApiToken
from scaffold.apps.identity.models import User, UserStatus
from scaffold.apps.risk.models import (
    Risk,
    RiskChance,
    RiskImpact,
    RiskSeverity,
    RiskSeverityThreshold,
    RiskTicketLink,
    RiskTreatmentOption,
)
from scaffold.apps.risk.services import load_thresholds, serialize_risk
from scaffold.extensions import db


@pytest.fixture
def auth(api_app):
    _, raw = ApiToken.issue(name="t", scopes=["risk:read"], lifetime=timedelta(days=1), created_by=None)
    db.session.commit()
    return {"Authorization": f"Bearer {raw}"}


@pytest.fixture
def thresholds(api_app):
    db.session.add_all(
        [
            RiskSeverityThreshold(severity=RiskSeverity.LOW, min_score=1, max_score=5),
            RiskSeverityThreshold(severity=RiskSeverity.MODERATE, min_score=6, max_score=10),
            RiskSeverityThreshold(severity=RiskSeverity.HIGH, min_score=11, max_score=17),
            RiskSeverityThreshold(severity=RiskSeverity.CRITICAL, min_score=18, max_score=25),
        ]
    )
    db.session.commit()


def make_risk(**kwargs) -> Risk:
    values = dict(
        title="Ransomware",
        description="Encrypted file shares",
        impact=RiskImpact.MAJOR,
        chance=RiskChance.LIKELY,
        treatment=RiskTreatmentOption.ACCEPT,
    )
    values.update(kwargs)
    risk = Risk(**values)
    db.session.add(risk)
    db.session.commit()
    return risk


def test_get_risk_matches_serializer(api_client, auth, thresholds):
    owner = User(email="owner@example.com", status=UserStatus.ACTIVE)
    owner.set_password("Password123!")
    db.session.add(owner)
    risk = make_risk(treatment_owner=owner)
    db.session.add(RiskTicketLink(risk=risk, label="Ticket", url="https://jira.example/R-1", sort_order=0))
    db.session.commit()

    response = api_client.get(f"/api/v1/risks/{risk.id}", headers=auth)

    assert response.status_code == 200
    body = response.get_json()
    assert body == serialize_risk(risk, load_thresholds())
    assert body["severity"] == "high"
    assert body["treatment_owner"]["email"] == "owner@example.com"
    assert body["ticket_links"][0]["url"] == "https://jira.example/R-1"


def test_get_unknown_risk_is_json_404(api_client, auth):
    response = api_client.get("/api/v1/risks/999", headers=auth)

    assert response.status_code == 404
    assert response.get_json()["code"] == 404


@pytest.mark.parametrize("path", ["/api/v1/risks/1", "/api/v1/risk-reference"])
def test_endpoints_require_token(api_client, path):
    assert api_client.get(path).status_code == 401


def test_risk_reference(api_client, auth, thresholds):
    response = api_client.get("/api/v1/risk-reference", headers=auth)

    assert response.status_code == 200
    body = response.get_json()
    assert body["severity_thresholds"][0] == {"severity": "low", "min_score": 1, "max_score": 5}
    assert {"value": "catastrophic", "weight": 5} in body["impact"]
    assert {"value": "almost_certain", "weight": 5} in body["chance"]
    assert body["treatment"] == ["accept", "avoid", "mitigate", "transfer"]
    assert body["approval_state"] == ["no_owner", "awaiting", "approved", "rejected"]
    assert "privacy" in body["impact_areas"]


def test_spec_documents_paths_with_bearer_auth(api_client):
    paths = api_client.get("/api/v1/openapi.json").get_json()["paths"]

    for path in ("/api/v1/risks/{risk_id}", "/api/v1/risk-reference"):
        operation = paths[path]["get"]
        assert operation["security"] == [{"bearerAuth": []}]
        assert {"200", "401", "403"} <= set(operation["responses"])
