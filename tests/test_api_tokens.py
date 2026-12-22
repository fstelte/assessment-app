"""Tests for the ApiToken model (Task 2, decisions 20261222-0840 and -0930)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from scaffold.apps.api.models import TOKEN_PREFIX, ApiToken
from scaffold.extensions import db


def _issue(lifetime=timedelta(days=1), scopes=("risk:read",), created_by=None):
    token, raw = ApiToken.issue(name="Power BI", scopes=list(scopes), lifetime=lifetime, created_by=created_by)
    db.session.commit()
    return token, raw


def test_issue_stores_hash_and_prefix_not_raw(app, active_user):
    token, raw = _issue(created_by=active_user)

    assert raw.startswith(TOKEN_PREFIX)
    assert token.token_hash == ApiToken.hash_token(raw)
    assert token.token_hash != raw
    assert raw.startswith(token.token_prefix) and len(token.token_prefix) < len(raw) // 4
    assert raw not in {token.name, token.token_prefix, token.token_hash}
    assert token.scopes == ["risk:read"]
    assert token.created_by_id == active_user.id
    assert token.is_active


def test_find_by_raw(app):
    token, raw = _issue()

    assert ApiToken.find_by_raw(raw).id == token.id
    assert ApiToken.find_by_raw(raw + "x") is None


@pytest.mark.parametrize("scopes", [[], ["risk:write"], ["risk:read", "bia:read"]])
def test_issue_rejects_unknown_or_missing_scopes(app, scopes):
    with pytest.raises(ValueError):
        ApiToken.issue(name="x", scopes=scopes, lifetime=timedelta(days=1), created_by=None)


@pytest.mark.parametrize("lifetime", [timedelta(0), timedelta(days=-1), timedelta(days=90, seconds=1)])
def test_issue_rejects_lifetime_outside_cap(app, lifetime):
    with pytest.raises(ValueError):
        ApiToken.issue(name="x", scopes=["risk:read"], lifetime=lifetime, created_by=None)


def test_issue_cap_follows_config(app):
    app.config["API_TOKEN_MAX_LIFETIME_DAYS"] = 7

    with pytest.raises(ValueError):
        ApiToken.issue(name="x", scopes=["risk:read"], lifetime=timedelta(days=8), created_by=None)
    token, _ = ApiToken.issue(name="x", scopes=["risk:read"], lifetime=timedelta(days=7), created_by=None)
    assert token.expires_at is not None


def test_expired_token_is_inactive(app):
    token, _ = _issue()
    token.expires_at = datetime.now(UTC) - timedelta(seconds=1)
    db.session.commit()
    db.session.refresh(token)  # SQLite hands back a naive datetime

    assert token.is_expired
    assert not token.is_active


def test_revoke_records_who_and_when(app, active_user):
    token, _ = _issue()

    token.revoke(active_user)
    db.session.commit()

    assert token.revoked_at is not None
    assert token.revoked_by_id == active_user.id
    assert not token.is_active


def test_has_scope(app):
    token, _ = _issue()

    assert token.has_scope("risk:read")
    assert not token.has_scope("risk:write")
