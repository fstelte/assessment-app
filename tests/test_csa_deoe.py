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

from .test_csa_authorization import _create_assessment_for_user, _ensure_template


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
