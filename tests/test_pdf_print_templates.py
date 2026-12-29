"""The print layout: every PDF has a print template, and a deployment can restyle all of them."""

import ast
import json
from pathlib import Path

import pytest
from flask import render_template

import scaffold
from scaffold import create_app
from scaffold.apps.bia.models import Component, ContextScope
from scaffold.apps.identity.models import User, UserStatus
from scaffold.apps.tools.routes import RESULTS_TOOLS
from scaffold.config import Settings
from scaffold.core.pdf_export import STYLESHEET_NAME
from scaffold.extensions import db
from tests.test_tools_export import ANSWERS

ROOT = Path(scaffold.__file__).parent
MODULES = [
    "auth.routes", "admin", "bia", "csa", "dpia", "risk", "risk.api", "pages", "maturity",
    "template", "tools", "threat", "ssp", "incident",
]  # fmt: skip


def exported_templates():
    """Return the names of the templates that become a PDF, read from the code."""

    names = {tool.export_template for tool in RESULTS_TOOLS.values()}
    for path in (ROOT / "apps").rglob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        given = [
            node.args[0]
            for node in ast.walk(tree)
            if isinstance(node, ast.Call) and getattr(node.func, "id", "") == "render_export_template"
        ]
        # A name that is worked out first: template = "a.html" if ... else "b.html"
        variables = {node.id for node in given if isinstance(node, ast.Name)}
        given += [
            node.value
            for node in ast.walk(tree)
            if isinstance(node, ast.Assign) and variables & {getattr(target, "id", None) for target in node.targets}
        ]
        names |= {
            part.value
            for expression in given
            for part in ast.walk(expression)
            if isinstance(part, ast.Constant) and str(part.value).endswith(".html")
        }
    return names


@pytest.fixture
def make_app():
    contexts = []

    def make(**overrides):
        app = create_app(
            Settings(
                **{
                    "secret_key": "test-secret",
                    "database_url": "sqlite:///:memory:",
                    "session_cookie_secure": False,
                    "app_modules": [f"scaffold.apps.{name}" for name in MODULES],
                    "tools_pdf_export_require_login": False,
                    **overrides,
                }
            )
        )
        app.config.update(TESTING=True, WTF_CSRF_ENABLED=False)
        context = app.app_context()
        context.push()
        contexts.append(context)
        db.create_all()
        return app

    yield make
    for context in reversed(contexts):
        db.session.remove()
        db.drop_all()
        context.pop()


@pytest.fixture
def documents(monkeypatch):
    """The HTML of every PDF the routes ask for."""

    made = []

    def convert(html):
        made.append(html)
        return b"%PDF-"

    for module in ("bia", "csa", "incident", "maturity", "threat", "tools"):  # the SSP uses the BIA's
        monkeypatch.setattr(f"scaffold.apps.{module}.routes.html_to_pdf_bytes", convert)
    return made


def signed_in(app):
    user = User(email="user@example.com", status=UserStatus.ACTIVE)
    user.set_password("Password123!")
    db.session.add(user)
    db.session.commit()
    client = app.test_client()
    with client.session_transaction() as session:
        session.update(_user_id=user.get_id(), _fresh=True)
    return client


def test_every_pdf_has_a_print_template(make_app):
    app = make_app()
    names = exported_templates()
    assert len(names) == 17
    for name in names:
        source = app.jinja_env.loader.get_source(app.jinja_env, name.removesuffix(".html") + ".print.html")[0]
        assert '{% extends "pdf/base.print.html" %}' in source, name
        app.jinja_env.compile(source)


def test_no_pdf_goes_around_the_print_layout():
    # A route that calls the converter must choose its template with render_export_template.
    for path in (ROOT / "apps").glob("*/routes.py"):
        source = path.read_text(encoding="utf-8")
        assert "html_to_pdf_bytes(" not in source or "render_export_template(" in source, path


def test_translations_of_the_frame():
    for language in ("en", "nl"):
        texts = json.loads((ROOT / "translations" / f"{language}.json").read_text(encoding="utf-8"))
        assert set(texts["pdf"]["print"]) == {"classification", "contents", "date", "last_update", "page"}


@pytest.mark.parametrize("layout", ["screen", "print"])
def test_the_setting_chooses_the_layout_of_the_pdf_only(make_app, documents, layout):
    app = make_app(pdf_export_layout=layout)
    client = signed_in(app)
    scope = ContextScope(name="Portal <b>", responsible="Operations")
    db.session.add_all([scope, Component(name="Web shop", context_scope=scope)])
    db.session.commit()
    url = f"/bia/item/{scope.id}/export"
    assert client.get(f"{url}?format=pdf").status_code == 200
    (document,) = documents
    assert ('content="print"' in document) is (layout == "print")
    assert "Portal &lt;b&gt;" in document and "Web shop" in document
    assert 'content="print"' not in client.get(f"{url}?format=html").text


def test_a_deployment_can_replace_stylesheet_and_frame(make_app, documents, tmp_path):
    (tmp_path / STYLESHEET_NAME).write_text(".house-style{color:red}", encoding="utf-8")
    folder = tmp_path / "templates" / "pdf"
    folder.mkdir(parents=True)
    (folder / "document_frame.html").write_text(
        "{% macro document_frame(kind, title, date, classification=none) %}FRAME {{ kind }}/{{ title }}{% endmacro %}"
        "{% macro table_of_contents(entries) %}CONTENTS {{ entries | length }}{% endmacro %}",
        encoding="utf-8",
    )
    # Only print templates can be replaced, never a page of the app.
    (tmp_path / "templates" / "base.html").write_text("HIJACKED", encoding="utf-8")
    app = make_app(pdf_export_layout="print", pdf_export_custom_dir=str(tmp_path))
    client = app.test_client()
    for tool, answers in ANSWERS.items():
        data = {"tool": tool, "answers": json.dumps(answers)}
        assert client.post("/tools/export-pdf", data=data).status_code == 200
    assert len(documents) == 2
    for document in documents:
        assert ".house-style{color:red}" in document
        assert "FRAME " in document and "CONTENTS " in document
    with app.test_request_context():
        assert "HIJACKED" not in render_template("tools/index.html", tools=[])


ROUTES = [
    ("get", "/bia/item/1/export?format=pdf"),
    ("get", "/bia/export_component_inventory?format=pdf"),
    ("get", "/bia/export_authentication_overview?format=pdf"),
    ("get", "/bia/export_all_consequences?format=pdf"),
    ("get", "/bia/export_availability_requirements?format=pdf"),
    ("get", "/bia/export_all_dependencies?format=pdf"),
    ("get", "/bia/export_all_tiers?format=pdf"),
    ("get", "/ssp/1/export/pdf?format=pdf"),
    ("get", "/csa/assessments/1/export?format=pdf"),
    ("get", "/maturity/export/pdf"),
    ("get", "/threat/1/export/pdf"),
    ("post", "/threat/1/export/pdf/request"),
    ("get", "/incident/scenario/1/export/pdf"),
]


def test_the_other_routes_send_an_anonymous_visitor_to_the_login(make_app, documents):
    client = make_app().test_client()
    for method, url in ROUTES:
        response = getattr(client, method)(url)
        assert response.status_code == 302 and "login" in response.headers["Location"], url
    assert documents == []


def test_the_exports_without_data_work_in_both_layouts(make_app, documents):
    for layout in ("screen", "print"):
        client = signed_in(make_app(pdf_export_layout=layout))
        for _, url in ROUTES[1:7] + ROUTES[9:10]:
            assert client.get(url).status_code == 200, (layout, url)
