"""Tests for require_api_token (Task 3, decisions 20261222-0840 and -0930)."""

from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta

import pytest
from flask import g, jsonify

from scaffold.apps.api.auth import require_api_token
from scaffold.apps.api.models import ApiToken
from scaffold.extensions import db


@pytest.fixture
def api_client(app):
    @require_api_token("risk:read")
    def protected():
        return jsonify({"token_id": g.api_token.id})

    app.add_url_rule("/_test/protected", "test_protected", protected)
    return app.test_client()


@pytest.fixture
def issued(app):
    token, raw = ApiToken.issue(name="t", scopes=["risk:read"], lifetime=timedelta(days=1), created_by=None)
    db.session.commit()
    return token, raw


def _get(client, header=None):
    headers = {"Authorization": header} if header is not None else {}
    return client.get("/_test/protected", headers=headers)


def test_valid_token_passes_and_updates_last_used(api_client, issued):
    token, raw = issued
    assert token.last_used_at is None

    response = _get(api_client, f"Bearer {raw}")

    assert response.status_code == 200
    assert response.get_json() == {"token_id": token.id}
    db.session.refresh(token)
    assert token.last_used_at is not None


def test_scheme_is_case_insensitive(api_client, issued):
    _, raw = issued
    assert _get(api_client, f"bearer {raw}").status_code == 200


def _expire(token):
    token.expires_at = datetime.now(UTC) - timedelta(seconds=1)


def _revoke(token):
    token.revoke(None)


@pytest.mark.parametrize(
    "make_header, mutate",
    [
        (lambda raw: None, None),
        (lambda raw: f"Basic {raw}", None),
        (lambda raw: "Bearer ", None),
        (lambda raw: "Bearer aat_not-a-real-token", None),
        (lambda raw: f"Bearer {raw}", _expire),
        (lambda raw: f"Bearer {raw}", _revoke),
    ],
    ids=["no-header", "wrong-scheme", "empty", "unknown", "expired", "revoked"],
)
def test_rejections_are_generic_401(api_client, issued, make_header, mutate):
    token, raw = issued
    if mutate:
        mutate(token)
        db.session.commit()

    response = _get(api_client, make_header(raw))

    assert response.status_code == 401
    assert response.headers["WWW-Authenticate"].startswith("Bearer")
    assert response.get_json() == {"code": 401, "status": "Unauthorized", "message": "invalid or missing token"}


def test_revoked_wins_over_expired_in_log(api_client, issued, caplog):
    token, raw = issued
    _expire(token)
    _revoke(token)
    db.session.commit()

    with caplog.at_level(logging.WARNING):
        _get(api_client, f"Bearer {raw}")

    assert "reason=revoked" in caplog.text
    assert f"prefix={token.token_prefix}" in caplog.text
    assert raw not in caplog.text


def test_missing_scope_is_403(api_client, issued):
    token, raw = issued
    token.scopes = ["other:read"]
    db.session.commit()

    response = _get(api_client, f"Bearer {raw}")

    assert response.status_code == 403
    assert 'error="insufficient_scope"' in response.headers["WWW-Authenticate"]
    assert response.get_json()["code"] == 403
