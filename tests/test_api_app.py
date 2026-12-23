"""Tests for create_api_app (Task 4, decisions 20261222-0830, -0900 and -0930)."""

from __future__ import annotations

import pytest

from scaffold import create_api_app
from scaffold.extensions import db
from tests.conftest import make_api_settings


def test_spec_is_served_with_bearer_scheme(api_client):
    response = api_client.get("/api/v1/openapi.json")

    assert response.status_code == 200
    spec = response.get_json()
    assert spec["info"] == {"title": "Assessment App API", "version": "v1"}
    assert spec["components"]["securitySchemes"]["bearerAuth"] == {"type": "http", "scheme": "bearer"}


def test_docs_are_served_with_docs_csp(api_client):
    response = api_client.get("/api/v1/docs")

    assert response.status_code == 200
    assert b"swagger-ui-dist@5.17.14" in response.data
    assert "https://cdn.jsdelivr.net" in response.headers["Content-Security-Policy"]


def test_docs_and_spec_disabled():
    app = create_api_app(make_api_settings(api_docs_enabled=False))
    client = app.test_client()

    assert client.get("/api/v1/openapi.json").status_code == 404
    assert client.get("/api/v1/docs").status_code == 404


def test_health_ok(api_client):
    response = api_client.get("/api/v1/health")

    assert response.status_code == 200
    assert response.get_json() == {"status": "ok"}


def test_health_reports_unavailable_without_detail(api_client, monkeypatch):
    def broken(*args, **kwargs):
        raise RuntimeError("could not connect to postgresql://user:secret@db/x")

    monkeypatch.setattr(db.session, "execute", broken)
    response = api_client.get("/api/v1/health")

    assert response.status_code == 503
    assert response.get_json() == {"status": "unavailable"}
    assert b"secret" not in response.data


def test_only_api_routes_exist(api_app):
    rules = [rule.rule for rule in api_app.url_map.iter_rules()]

    assert rules
    assert all(rule.startswith("/api/v1/") for rule in rules), rules


def test_security_headers_and_no_cors(api_client):
    response = api_client.get("/api/v1/health", headers={"Origin": "https://evil.example"})

    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert response.headers["X-Frame-Options"] == "DENY"
    assert response.headers["Referrer-Policy"] == "no-referrer"
    assert response.headers["Cache-Control"] == "no-store"
    assert response.headers["Content-Security-Policy"] == "default-src 'none'; frame-ancestors 'none'"
    assert not [name for name in response.headers.keys() if name.lower().startswith("access-control-")]


def test_unknown_path_is_json_404(api_client):
    response = api_client.get("/api/v1/nope")

    assert response.status_code == 404
    assert response.get_json()["code"] == 404


@pytest.mark.parametrize(
    "api_database_url, expected",
    [("", "sqlite:///:memory:"), ("sqlite:///:memory:?mode=ro", "sqlite:///:memory:?mode=ro")],
)
def test_api_database_url_overrides_database_url(api_database_url, expected):
    app = create_api_app(make_api_settings(api_database_url=api_database_url))

    assert app.config["SQLALCHEMY_DATABASE_URI"] == expected
