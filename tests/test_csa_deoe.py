"""CSA Design / Existence / Operating Effectiveness mode."""

from __future__ import annotations

import re

import pytest
import sqlalchemy as sa

from scaffold.apps.csa.models import (
    Assessment,
    AssessmentDimension,
    AssessmentMode,
    AssessmentResponse,
    AssessmentStatus,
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


def _input_tag(page: bytes, element_id: str) -> str:
    match = re.search(rf'<input[^>]*id="{element_id}"[^>]*>', page.decode())
    assert match, element_id
    return match.group(0)


def _deoe_assessment(user) -> Assessment:
    _ensure_template()
    assessment = _create_assessment_for_user(user)
    assessment.mode = AssessmentMode.DEOE
    db.session.commit()
    return assessment


def _responses_by_aspect(assessment_id: int) -> dict[str, AssessmentResponse]:
    db.session.expire_all()
    return {r.dimension.value: r for r in db.session.get(Assessment, assessment_id).responses}


def test_deoe_detail_shows_three_aspect_cards(app, client, active_user, login):
    assessment = _deoe_assessment(active_user)

    response = client.get(f"/csa/assessments/{assessment.id}")

    assert response.status_code == 200
    for label in (b"Design", b"Existence (implementation)", b"Operating effectiveness"):
        assert label in response.data
    for aspect in DEOE_ASPECTS:
        assert f'name="{aspect}_is_met"'.encode() in response.data
    assert b'name="design_0_rating"' not in response.data


def test_deoe_partial_save_keeps_answers(app, client, active_user, login):
    assessment = _deoe_assessment(active_user)

    response = client.post(
        f"/csa/assessments/{assessment.id}",
        data={
            "save": "1",
            "design_is_met": "yes",
            "design": "Documented in policy P-12.",
            "design_evidence": "https://intranet/p-12",
            "existence_is_met": "no",
        },
    )

    assert response.status_code == 302
    stored = _responses_by_aspect(assessment.id)
    assert (stored["design"].is_met, stored["design"].answer_text, stored["design"].evidence_uri) == (
        True,
        "Documented in policy P-12.",
        "https://intranet/p-12",
    )
    assert stored["existence"].is_met is False
    assert stored["operating_effectiveness"].is_met is None
    assert all(r.rating is None for r in stored.values())
    assert db.session.get(Assessment, assessment.id).design_rating is None

    page = client.get(f"/csa/assessments/{assessment.id}").data
    assert "checked" in _input_tag(page, "design_is_met-0")  # yes
    assert "checked" in _input_tag(page, "existence_is_met-1")  # no
    assert "checked" not in _input_tag(page, "operating_effectiveness_is_met-0")
    assert b"Documented in policy P-12." in page
    assert b"https://intranet/p-12" in page


def test_deoe_detail_is_read_only_after_submit(app, client, active_user, login):
    assessment = _deoe_assessment(active_user)
    assessment.mark_submitted()
    db.session.commit()

    page = client.get(f"/csa/assessments/{assessment.id}").data

    assert "disabled" in _input_tag(page, "design_is_met-0")
    assert "disabled" in _input_tag(page, "design_evidence")
    assert re.search(r'<textarea[^>]*disabled[^>]*id="design"|<textarea[^>]*id="design"[^>]*disabled', page.decode())


def test_standard_detail_still_shows_rated_questions(app, client, active_user, login):
    _ensure_template()
    assessment = _create_assessment_for_user(active_user)

    page = client.get(f"/csa/assessments/{assessment.id}").data

    assert b'name="design_0_rating"' in page
    assert b"_is_met" not in page


def _post_deoe(client, assessment_id: int, action: str, answers: dict[str, tuple[str | None, str]]):
    data = {action: "1"}
    for aspect, (is_met, justification) in answers.items():
        if is_met:
            data[f"{aspect}_is_met"] = is_met
        data[aspect] = justification
    return client.post(f"/csa/assessments/{assessment_id}", data=data)


COMPLETE = {"design": ("yes", ""), "existence": ("yes", ""), "operating_effectiveness": ("no", "Two missed runs.")}


@pytest.mark.parametrize(
    ("answers", "expected_problem"),
    [
        ({**COMPLETE, "existence": (None, "")}, b"Existence (implementation): choose Yes or No."),
        ({**COMPLETE, "operating_effectiveness": ("no", "   ")}, b"Operating effectiveness: add a justification for No."),
    ],
    ids=["unanswered", "no-without-justification"],
)
def test_deoe_submit_refused_when_incomplete(app, client, active_user, login, answers, expected_problem):
    assessment = _deoe_assessment(active_user)

    response = _post_deoe(client, assessment.id, "submit_for_review", answers)

    assert response.status_code == 302
    db.session.expire_all()
    assert db.session.get(Assessment, assessment.id).status is AssessmentStatus.IN_PROGRESS
    assert _responses_by_aspect(assessment.id)["design"].is_met is True  # entered values were saved
    page = client.get(f"/csa/assessments/{assessment.id}").data
    assert b"Not submitted." in page and expected_problem in page


def test_deoe_submit_accepted_when_complete(app, client, active_user, login):
    assessment = _deoe_assessment(active_user)

    response = _post_deoe(client, assessment.id, "submit_for_review", COMPLETE)

    assert response.status_code == 302
    db.session.expire_all()
    assert db.session.get(Assessment, assessment.id).status is AssessmentStatus.SUBMITTED


def test_deoe_save_is_never_blocked(app, client, active_user, login):
    assessment = _deoe_assessment(active_user)

    _post_deoe(client, assessment.id, "save", {"design": ("no", "")})

    page = client.get(f"/csa/assessments/{assessment.id}").data
    assert b"Not submitted." not in page
    assert _responses_by_aspect(assessment.id)["design"].is_met is False


HINT = b"Check the conclusions"


@pytest.mark.parametrize(
    ("design", "existence", "oe", "hint"),
    [
        ("no", "yes", None, True),
        ("no", None, "yes", True),
        ("yes", "no", "yes", True),
        ("yes", "yes", "yes", False),
        ("yes", "no", "no", False),
        ("no", "no", "no", False),
        (None, None, None, False),
    ],
)
def test_deoe_consistency_hint(app, client, active_user, login, design, existence, oe, hint):
    assessment = _deoe_assessment(active_user)
    _post_deoe(
        client,
        assessment.id,
        "save",
        {"design": (design, "x"), "existence": (existence, "x"), "operating_effectiveness": (oe, "x")},
    )

    page = client.get(f"/csa/assessments/{assessment.id}").data

    assert (HINT in page) is hint


def test_deoe_consistency_hint_visible_when_read_only(app, client, active_user, login):
    assessment = _deoe_assessment(active_user)
    _post_deoe(client, assessment.id, "submit_for_review", {**COMPLETE, "design": ("no", "Not documented.")})
    db.session.expire_all()
    assert db.session.get(Assessment, assessment.id).status is AssessmentStatus.SUBMITTED

    assert HINT in client.get(f"/csa/assessments/{assessment.id}").data


def test_overview_shows_deoe_outcome_and_standard_label(app, client, active_user, login):
    ensure_default_roles()
    active_user.roles.append(_ensure_role(ROLE_ASSESSMENT_MANAGER, "Assessment manager"))
    assessment = _deoe_assessment(active_user)
    _create_assessment_for_user(active_user)  # standard mode
    for aspect, is_met in (("design", True), ("existence", False)):
        response = AssessmentResponse()
        response.assessment = assessment
        response.dimension = AssessmentDimension(aspect)
        response.question_text = aspect
        response.is_met = is_met
        db.session.add(response)
    db.session.commit()

    page = client.get("/csa/assessments/overview").data.decode()

    assert "Outcome" in page
    assert '<span class="sr-only">Design: Yes</span>' in page
    assert '<span class="sr-only">Existence (implementation): No</span>' in page
    assert '<span class="sr-only">Operating effectiveness: Not answered</span>' in page
    assert "OE –" in page
    assert ">Standard</span>" in page


def test_deoe_html_export_lists_aspects_and_answers(app, client, active_user, login):
    assessment = _deoe_assessment(active_user)
    _post_deoe(
        client,
        assessment.id,
        "save",
        {"design": ("yes", "Policy P-12."), "existence": ("no", "Not rolled out to site B.")},
    )
    _responses_by_aspect(assessment.id)["design"].evidence_uri = "https://intranet/p-12"
    db.session.commit()

    response = client.get(f"/csa/assessments/{assessment.id}/export?format=html")

    assert response.status_code == 200
    page = response.data.decode()
    for label in ("Design", "Existence (implementation)", "Operating effectiveness"):
        assert label in page
    assert "Is the control designed adequately" in page
    assert "<strong>Conclusion:</strong> Yes" in page
    assert "<strong>Conclusion:</strong> No" in page
    assert "<strong>Conclusion:</strong> Not answered" in page
    assert "Policy P-12." in page and "Not rolled out to site B." in page
    assert "<strong>Evidence:</strong> https://intranet/p-12" in page


def test_standard_html_export_has_no_conclusion_lines(app, client, active_user, login):
    _ensure_template()
    assessment = _create_assessment_for_user(active_user)

    page = client.get(f"/csa/assessments/{assessment.id}/export?format=html").data.decode()

    assert "<strong>Conclusion:</strong>" not in page
