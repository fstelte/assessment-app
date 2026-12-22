"""Tests for the admin API token page (Task 8, decisions 20261222-0840 and -0930)."""

from __future__ import annotations

import re
from datetime import timedelta

import pytest

from scaffold.apps.api.models import ApiToken
from scaffold.apps.identity.models import Role, User, UserStatus
from scaffold.extensions import db
from scaffold.models import AuditLog


def _admin() -> User:
    # Created in the fixture's app context; a nested context would detach it.
    role = Role.query.filter_by(name="admin").first() or Role(name="admin")
    admin = User(email="admin@example.com", status=UserStatus.ACTIVE)
    admin.set_password("Password123!")
    admin.roles.append(role)
    db.session.add(admin)
    db.session.commit()
    return admin


@pytest.fixture
def admin_client(app, client, login):
    admin = _admin()
    with client.session_transaction() as sess:
        sess["_user_id"] = admin.get_id()
    return client, admin


def _create(client, **form):
    data = {"name": "Power BI", "lifetime": "30d", "scopes": ["risk:read"]}
    data.update(form)
    return client.post("/admin/api/tokens/create", data=data)


def test_non_admin_is_forbidden(client, login):
    assert client.get("/admin/api/tokens").status_code == 403
    assert client.post("/admin/api/tokens/create", data={"name": "x"}).status_code == 403


def test_create_shows_token_once_and_stores_only_hash(admin_client):
    client, admin = admin_client

    response = _create(client)

    assert response.status_code == 200
    assert response.headers["Cache-Control"] == "no-store"
    raw = re.search(r"aat_[A-Za-z0-9_-]{40,}", response.get_data(as_text=True)).group(0)
    token = ApiToken.query.one()
    assert token.token_hash == ApiToken.hash_token(raw)
    assert token.created_by_id == admin.id
    assert token.scopes == ["risk:read"]

    listing = client.get("/admin/api/tokens")
    assert listing.headers["Cache-Control"] == "no-store"
    assert raw not in listing.get_data(as_text=True)
    assert token.token_prefix in listing.get_data(as_text=True)

    event = AuditLog.query.filter_by(event_type="api_token_created").one()
    assert event.payload["name"] == "Power BI"
    assert event.payload["prefix"] == token.token_prefix
    assert raw not in str(event.payload)


@pytest.mark.parametrize(
    "form",
    [{"name": ""}, {"lifetime": "365d"}, {"scopes": []}, {"scopes": ["risk:write"]}],
    ids=["no-name", "unknown-lifetime", "no-scope", "unknown-scope"],
)
def test_invalid_input_creates_nothing(admin_client, form):
    client, _ = admin_client

    response = _create(client, **form)

    assert response.status_code == 302
    assert ApiToken.query.count() == 0


def test_lifetime_above_config_cap_is_rejected(app, admin_client):
    client, _ = admin_client
    app.config["API_TOKEN_MAX_LIFETIME_DAYS"] = 7

    assert _create(client, lifetime="30d").status_code == 302
    assert ApiToken.query.count() == 0
    assert 'value="30d"' not in client.get("/admin/api/tokens").get_data(as_text=True)


def test_revoke_records_admin_and_audit(admin_client):
    client, admin = admin_client
    token, _ = ApiToken.issue(name="t", scopes=["risk:read"], lifetime=timedelta(days=1), created_by=None)
    db.session.commit()

    response = client.post(f"/admin/api/tokens/{token.id}/revoke")

    assert response.status_code == 302
    db.session.refresh(token)
    assert token.revoked_at is not None
    assert token.revoked_by_id == admin.id
    assert AuditLog.query.filter_by(event_type="api_token_revoked").count() == 1


def test_token_without_creator_shows_deleted_user(admin_client):
    client, _ = admin_client
    ApiToken.issue(name="orphan", scopes=["risk:read"], lifetime=timedelta(days=1), created_by=None)
    db.session.commit()

    assert "Deleted user" in client.get("/admin/api/tokens").get_data(as_text=True)
