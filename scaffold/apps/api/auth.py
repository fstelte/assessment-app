"""Bearer token authentication for the read-only API.

Decisions 20261222-0840 (opaque tokens with expiry and scopes) and
20261222-0930 (generic 401 body, reason only in the server log, per-token
and per-IP failed-auth rate limits).
"""

from __future__ import annotations

import time
from functools import wraps
from typing import Callable, TypeVar

from flask import current_app, g, jsonify, request
from limits import parse

from ...extensions import db, limiter
from .models import ApiToken, utc_now

F = TypeVar("F", bound=Callable)

_UNAUTHORIZED_MESSAGE = "invalid or missing token"


# Limits are checked here rather than with flask-limiter decorators, because
# those run before the token is known. The limiter's storage is reused.
def _limit(config_key: str, *identifiers: str):
    return parse(current_app.config[config_key]), ("api", config_key, *identifiers)


def _too_many_requests(reason: str, item, identifiers):
    g.api_auth_failure = reason
    reset_time = limiter.limiter.get_window_stats(item, *identifiers).reset_time
    response = jsonify({"code": 429, "status": "Too Many Requests", "message": "rate limit exceeded"})
    response.status_code = 429
    response.headers["Retry-After"] = str(max(1, int(reset_time - time.time())))
    return response


def _unauthorized(reason: str, token: ApiToken | None = None):
    # Same body for every reason, so callers cannot tell unknown, expired and
    # revoked tokens apart. The reason is only logged (never the raw token).
    g.api_auth_failure = reason
    item, identifiers = _limit("API_AUTH_FAIL_RATE_LIMIT", request.remote_addr or "-")
    limiter.limiter.hit(item, *identifiers)
    current_app.logger.warning(
        "api auth rejected: reason=%s prefix=%s path=%s",
        reason,
        token.token_prefix if token else "-",
        request.path,
    )
    response = jsonify({"code": 401, "status": "Unauthorized", "message": _UNAUTHORIZED_MESSAGE})
    response.status_code = 401
    response.headers["WWW-Authenticate"] = 'Bearer realm="api"'
    return response


def _forbidden(scope: str):
    response = jsonify({"code": 403, "status": "Forbidden", "message": f"token lacks scope '{scope}'"})
    response.status_code = 403
    response.headers["WWW-Authenticate"] = f'Bearer realm="api", error="insufficient_scope", scope="{scope}"'
    return response


def require_api_token(scope: str) -> Callable[[F], F]:
    """Require a valid, unexpired, unrevoked bearer token that has ``scope``."""

    def decorator(view: F) -> F:
        @wraps(view)
        def wrapper(*args, **kwargs):
            # Checked before the token, so a client over the failed-auth limit
            # cannot keep guessing and still be told when a guess is right.
            fail_item, fail_ids = _limit("API_AUTH_FAIL_RATE_LIMIT", request.remote_addr or "-")
            if not limiter.limiter.test(fail_item, *fail_ids):
                return _too_many_requests("rate_limited_ip", fail_item, fail_ids)

            scheme, _, raw = request.headers.get("Authorization", "").partition(" ")
            raw = raw.strip()
            if scheme.lower() != "bearer" or not raw:
                return _unauthorized("missing")

            token = ApiToken.find_by_raw(raw)
            if token is None:
                return _unauthorized("unknown")
            if token.revoked_at is not None:
                return _unauthorized("revoked", token)
            if token.is_expired:
                return _unauthorized("expired", token)
            if not token.has_scope(scope):
                return _forbidden(scope)

            g.api_token = token
            token_item, token_ids = _limit("API_RATE_LIMIT", str(token.id))
            if not limiter.limiter.hit(token_item, *token_ids):
                return _too_many_requests("rate_limited_token", token_item, token_ids)

            token.last_used_at = utc_now()
            db.session.commit()
            return view(*args, **kwargs)

        return wrapper  # type: ignore[return-value]

    return decorator
