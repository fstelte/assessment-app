"""CSA Design / Existence / Operating Effectiveness mode."""

from __future__ import annotations

import pytest
import sqlalchemy as sa

from scaffold.apps.csa.models import (
    Assessment,
    AssessmentDimension,
    AssessmentMode,
    AssessmentResponse,
    AssessmentTemplate,
    DEOE_ASPECTS,
)
from scaffold.extensions import db

from scaffold.apps.identity.models import ROLE_ASSESSMENT_MANAGER, ensure_default_roles

from .test_csa_authorization import _create_assessment_for_user, _ensure_role, _ensure_template


def test_new_assessment_defaults_to_standard_mode(app, active_user):
    _ensure_template()
    assessment = _create_assessment_for_user(active_user)

    db.session.expire_all()
    assert db.session.get(Assessment, assessment.id).mode is AssessmentMode.STANDARD


def test_insert_without_mode_gets_standard_from_server_default(app):
    """A partial restore from a pre-upgrade backup has no ``mode`` column."""

    _ensure_template()
    template = AssessmentTemplate.query.first()
    db.session.execute(
        sa.text(
            "INSERT INTO csa_assessments (template_id, status, created_at, updated_at) "
            "VALUES (:template_id, 'assigned', CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)"
        ),
        {"template_id": template.id},
    )
    db.session.commit()

    assert Assessment.query.one().mode is AssessmentMode.STANDARD


@pytest.mark.parametrize("is_met", [True, False, None])
def test_deoe_response_round_trips_is_met(app, active_user, is_met):
    _ensure_template()
    assessment = _create_assessment_for_user(active_user)
    assessment.mode = AssessmentMode.DEOE
    for aspect in DEOE_ASPECTS:
        response = AssessmentResponse()
        response.assessment = assessment
        response.dimension = AssessmentDimension(aspect)
        response.question_text = aspect
        response.is_met = is_met
        db.session.add(response)
    db.session.commit()

    db.session.expire_all()
    stored = db.session.get(Assessment, assessment.id)
    assert stored.mode is AssessmentMode.DEOE
    assert {r.dimension.value: r.is_met for r in stored.responses} == {a: is_met for a in DEOE_ASPECTS}


def test_start_form_offers_both_modes(app, client, login):
    _ensure_template()

    response = client.get("/csa/assessments/start")

    assert response.status_code == 200
    assert b'value="standard"' in response.data and b'value="deoe"' in response.data
    assert b"Design / Existence / Operating effectiveness" in response.data


@pytest.mark.parametrize(
    ("posted", "expected"),
    [({"mode": "deoe"}, AssessmentMode.DEOE), ({"mode": "standard"}, AssessmentMode.STANDARD), ({}, AssessmentMode.STANDARD)],
)
def test_start_stores_chosen_mode(app, client, login, posted, expected):
    _ensure_template()
    template = AssessmentTemplate.query.first()

    response = client.post("/csa/assessments/start", data={"template_id": template.id, **posted})

    assert response.status_code == 302
    assert Assessment.query.one().mode is expected


def test_assign_stores_chosen_mode(app, client, active_user, login):
    ensure_default_roles()
    active_user.roles.append(_ensure_role(ROLE_ASSESSMENT_MANAGER, "Assessment manager"))
    _ensure_template()
    db.session.commit()
    template = AssessmentTemplate.query.first()

    response = client.post(
        "/csa/assessments/assign",
        data={"template_id": template.id, "assignee_id": active_user.id, "mode": "deoe"},
    )

    assert response.status_code == 302
    assert Assessment.query.one().mode is AssessmentMode.DEOE
