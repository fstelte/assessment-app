"""Tests for API rate limits and the access log (Task 7, decision 20261222-0930)."""

from __future__ import annotations

import logging
from datetime import timedelta

import pytest

from scaffold.apps.api.models import ApiToken
from scaffold.extensions import db

PATH = "/api/v1/risk-reference"


def _token():
    token, raw = ApiToken.issue(name="t", scopes=["risk:read"], lifetime=timedelta(days=1), created_by=None)
    db.session.commit()
    return token, {"Authorization": f"Bearer {raw}"}


def _get(client, headers=None, ip="10.0.0.1"):
    return client.get(PATH, headers=headers or {}, environ_base={"REMOTE_ADDR": ip})


@pytest.fixture
def limited(api_app):
    api_app.config.update(API_RATE_LIMIT="3/minute", API_AUTH_FAIL_RATE_LIMIT="2/minute")
    return api_app.test_client()


def test_token_limit_returns_429_with_retry_after(limited):
    _, auth = _token()

    statuses = [_get(limited, auth).status_code for _ in range(4)]

    assert statuses == [200, 200, 200, 429]
    response = _get(limited, auth)
    assert int(response.headers["Retry-After"]) >= 1
    assert response.get_json() == {"code": 429, "status": "Too Many Requests", "message": "rate limit exceeded"}


def test_token_limit_is_per_token(limited):
    _, first = _token()
    _, second = _token()
    for _ in range(3):
        _get(limited, first)

    assert _get(limited, first).status_code == 429
    assert _get(limited, second).status_code == 200


def test_failed_auth_limit_blocks_the_ip_even_for_a_valid_token(limited):
    _, auth = _token()
    bad = {"Authorization": "Bearer aat_guess"}

    assert [_get(limited, bad).status_code for _ in range(2)] == [401, 401]
    assert _get(limited, bad).status_code == 429
    assert _get(limited, auth).status_code == 429
    assert _get(limited, auth, ip="10.0.0.2").status_code == 200


def test_access_log_has_prefix_and_no_secret(limited, caplog):
    token, auth = _token()
    raw = auth["Authorization"].split(" ", 1)[1]

    with caplog.at_level(logging.INFO):
        _get(limited, auth)
        _get(limited, {"Authorization": "Bearer aat_guess"})
        limited.get("/api/v1/health")

    lines = [r.getMessage() for r in caplog.records if r.getMessage().startswith("api request")]
    assert len(lines) == 2
    assert f"status=200 prefix={token.token_prefix} reason=-" in lines[0]
    assert "status=401 prefix=- reason=unknown" in lines[1]
    assert raw not in caplog.text
    assert "aat_guess" not in caplog.text
