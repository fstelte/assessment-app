"""Bearer token authentication for the read-only API.

Decisions 20261222-0840 (opaque tokens with expiry and scopes) and
20261222-0930 (generic 401 body, reason only in the server log).
"""

from __future__ import annotations

from functools import wraps
from typing import Callable, TypeVar

from flask import current_app, g, jsonify, request

from ...extensions import db
from .models import ApiToken, utc_now

F = TypeVar("F", bound=Callable)

_UNAUTHORIZED_MESSAGE = "invalid or missing token"


def _unauthorized(reason: str, token: ApiToken | None = None):
    # Same body for every reason, so callers cannot tell unknown, expired and
    # revoked tokens apart. The reason is only logged (never the raw token).
    g.api_auth_failure = reason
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

            token.last_used_at = utc_now()
            db.session.commit()
            g.api_token = token
            return view(*args, **kwargs)

        return wrapper  # type: ignore[return-value]

    return decorator
