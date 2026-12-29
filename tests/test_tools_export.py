"""The results and the PDF of Cloud Sovereignty and the AI Act checker (route /tools/export-pdf)."""

import json
import re
from pathlib import Path

import pytest

import scaffold.apps.tools as tools_package
from scaffold import create_app
from scaffold.apps.tools import ai_act, cloud_sovereignty
from scaffold.apps.tools.answers import InvalidAnswersError
from scaffold.config import Settings
from scaffold.extensions import db
from scaffold.models import AuditLog

AI_ANSWERS = {
    "app_name": "Chat assistant",
    **{key: next(iter(choices)) for key, choices in ai_act.SINGLE_CHOICE.items()},
    **{key: [ai_act.NONE] for key in ai_act.MULTIPLE_CHOICE},
}
ANSWERS = {
    "cloud-sovereignty": {q.id: 1 for d in cloud_sovereignty.DIMENSIONS for q in d.questions},
    "ai-act": AI_ANSWERS,
}


@pytest.fixture
def make_client(monkeypatch):
    """Return a client of an app with the default modules; keyword arguments are settings."""

    monkeypatch.setattr("scaffold.apps.tools.routes.html_to_pdf_bytes", lambda html: b"%PDF-" + html.encode())
    contexts = []

    def make(csrf=False, **overrides):
        values = dict(
            secret_key="test-secret",
            database_url="sqlite:///:memory:",
            session_cookie_secure=False,
        )
        app = create_app(Settings(**{**values, **overrides}))
        app.config.update(TESTING=True, WTF_CSRF_ENABLED=csrf)
        context = app.app_context()
        context.push()
        contexts.append(context)
        db.create_all()
        return app.test_client()

    yield make
    for context in reversed(contexts):
        db.session.remove()
        db.drop_all()
        context.pop()


def form(tool="ai-act", **changes):
    return {"tool": tool, "answers": json.dumps(ANSWERS[tool]), **changes}


OPEN = {"tools_pdf_export_require_login": False}


def test_export_asks_for_a_login_by_default(make_client):
    client = make_client()
    response = client.post("/tools/export-pdf", data=form())
    assert response.status_code == 302
    assert "/auth/login" in response.headers["Location"]
    for page in ("ai-act-checker", "cloud-sovereignty"):
        body = client.get(f"/tools/{page}").text
        assert "exportPDF" not in re.sub(r"<script.*?</script>", "", body, flags=re.S)
        assert "/auth/login" in body


@pytest.mark.parametrize("tool", ANSWERS)
def test_an_export_without_login_can_be_allowed(make_client, tool):
    response = make_client(**OPEN).post("/tools/export-pdf", data=form(tool))
    assert response.status_code == 200
    assert response.mimetype == "application/pdf"
    assert re.search(r'filename="[\w-]+\d{4}-\d\d-\d\d\.pdf"', response.headers["Content-Disposition"])
    event = AuditLog.query.filter_by(event_type="tools.exported").one()
    assert event.payload == {**event.payload, "format": "pdf"}


@pytest.mark.parametrize("tool", ANSWERS)
def test_results_are_for_everyone(make_client, tool):
    response = make_client().post(f"/tools/{tool}/results", data={"answers": json.dumps(ANSWERS[tool])})
    assert response.status_code == 200
    assert "<html" not in response.text


@pytest.mark.parametrize(
    "data",
    [
        {"html": "<script>alert(1)</script>"},
        form(html="<iframe src='http://127.0.0.1/'></iframe>"),
        form(tool="ai-act", answers=json.dumps(ANSWERS["cloud-sovereignty"])),
        form(answers="{"),
        form(answers="[" * 20000),
        form(answers="null"),
        {**form(), "tool": "cvss"},
        {"tool": "ai-act"},
    ],
)
def test_anything_but_answers_is_refused(make_client, data):
    assert make_client(**OPEN).post("/tools/export-pdf", data=data).status_code == 400


def test_a_large_body_is_refused_before_it_is_read(make_client):
    client = make_client(csrf=True, tools_pdf_export_max_bytes=2000, **OPEN)
    for path in ("/tools/export-pdf", "/tools/ai-act/results"):
        assert client.post(path, data=form(answers="x" * 3000)).status_code == 413


def test_a_csrf_token_is_needed(make_client):
    assert make_client(csrf=True, **OPEN).post("/tools/export-pdf", data=form()).status_code == 400


def test_exports_are_limited_per_address(make_client):
    client = make_client(tools_pdf_export_rate_limit="2 per minute", **OPEN)
    codes = [client.post("/tools/export-pdf", data=form()).status_code for _ in range(3)]
    assert codes == [200, 200, 429]


def test_text_from_the_user_is_escaped(make_client):
    answers = {**AI_ANSWERS, "app_name": "<img src=x onerror=alert(1)>"}
    client = make_client(**OPEN)
    for path, data in (("/tools/ai-act/results", {}), ("/tools/export-pdf", {"tool": "ai-act"})):
        body = client.post(path, data={"answers": json.dumps(answers), **data}).text
        assert "<img src=x" not in body
        assert "&lt;img src=x" in body


# -- answers and scoring -----------------------------------------------------------------


@pytest.mark.parametrize(
    "change",
    [
        {"app_name": ""},
        {"app_name": "x" * (ai_act.MAX_NAME_LENGTH + 1)},
        {"app_name": "two\nlines"},
        {"role": "unknown"},
        {"role": None},
        {"prohibited": []},
        {"prohibited": [ai_act.NONE, next(k for k in ai_act.PROHIBITED if k != ai_act.NONE)]},
        {"extra": 1},
    ],
)
def test_ai_act_answers_that_the_page_cannot_send(change):
    with pytest.raises(InvalidAnswersError):
        ai_act.parse_answers({**AI_ANSWERS, **change})


@pytest.mark.parametrize("answers", [[], {"nope": 1}, {"q": 3}, None])
def test_sovereignty_answers_that_the_page_cannot_send(answers):
    with pytest.raises(InvalidAnswersError):
        cloud_sovereignty.parse_answers(answers)


@pytest.mark.parametrize("score", [True, 1.0, "1", -1, 3])
def test_a_score_is_a_whole_number(score):
    question = cloud_sovereignty.DIMENSIONS[0].questions[0].id
    with pytest.raises(InvalidAnswersError):
        cloud_sovereignty.parse_answers({question: score})


def test_a_prohibited_practice_decides_the_classification():
    practice = next(key for key in ai_act.PROHIBITED if key != ai_act.NONE)
    found = ai_act.classify(ai_act.parse_answers({**AI_ANSWERS, "prohibited": [practice]}))
    assert found == ai_act.CLASSIFICATIONS["prohibited"]
    assert ai_act.classify(ai_act.parse_answers(AI_ANSWERS)) != found


def test_the_page_offers_exactly_the_answers_the_server_knows():
    page = (Path(tools_package.__file__).parent / "templates/tools/ai_act_checker.html").read_text(encoding="utf-8")
    offered: dict[str, set[str]] = {}
    for tag in re.findall(r"<button[^>]*data-a1=[^>]*>", page):
        key, value = (re.search(rf'data-a{n}="([^"]*)"', tag)[1] for n in (0, 1))
        offered.setdefault(key, set()).add(value)
    known = {**ai_act.SINGLE_CHOICE, **ai_act.MULTIPLE_CHOICE}
    for key, values in offered.items():
        if key in known:
            assert values == set(known[key]), key
    assert offered
    assert set(known) - set(offered) <= {"role"}


@pytest.mark.parametrize(("score", "percentage"), [(0, 0), (1, 50), (2, 100)])
def test_the_total_follows_the_answers(score, percentage):
    answers = {q.id: score for d in cloud_sovereignty.DIMENSIONS for q in d.questions}
    results = cloud_sovereignty.evaluate(answers)
    assert results.percentage == percentage
    assert {d.percentage for d in results.scores} == {percentage}
    assert bool(results.recommendations) is (score < 2)
