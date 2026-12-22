"""Application factory for the read-only API container.

Decisions 20261222-0830 (separate factory, same image), 20261222-0900
(gateway path /api/v1) and 20261222-0930 (hardening, API_DATABASE_URL).
Only the API blueprints are registered: no login, CSRF, sessions, templates
or UI routes.
"""

from __future__ import annotations

import importlib
import pkgutil
import time

import sqlalchemy as sa
from flask import Flask, g, jsonify, request
from flask_smorest import Api
from werkzeug.exceptions import HTTPException
from werkzeug.middleware.proxy_fix import ProxyFix

from .config import Settings
from .extensions import db, limiter

API_PREFIX = "/api/v1"
_SWAGGER_UI_URL = "https://cdn.jsdelivr.net/npm/swagger-ui-dist@5.17.14/"
_API_CSP = "default-src 'none'; frame-ancestors 'none'"
# flask-smorest's Swagger page loads pinned assets from jsDelivr and has one
# inline script without nonce support, so only /docs gets this policy.
_DOCS_CSP = (
    "default-src 'none'; "
    "script-src https://cdn.jsdelivr.net 'unsafe-inline'; "
    "style-src https://cdn.jsdelivr.net 'unsafe-inline'; "
    "img-src 'self' data: https://cdn.jsdelivr.net; "
    "connect-src 'self'; "
    "frame-ancestors 'none'"
)


def _import_all_models() -> None:
    # scaffold.models does not cover every domain (ssp, threat, dpia, ...); the web
    # app imports those through its module registry. Mapper configuration needs all
    # of them (e.g. ContextScope -> SSPlan), so import every apps/<name>/models.
    # This only defines model classes; no blueprint or route is registered.
    from . import apps, models  # noqa: F401

    for info in pkgutil.iter_modules(apps.__path__):
        name = f"{apps.__name__}.{info.name}.models"
        try:
            importlib.import_module(name)
        except ModuleNotFoundError as exc:
            if exc.name != name:
                raise


def create_api_app(settings: Settings | None = None) -> Flask:
    """Create the Flask app that serves the read-only API."""

    settings = settings or Settings.from_env()
    app = Flask("scaffold", static_folder=None)
    app.config.update(settings.flask_config())
    if settings.api_database_url:
        app.config["SQLALCHEMY_DATABASE_URI"] = settings.api_database_url
    app.config["_settings"] = settings
    if settings.proxy_fix_enabled:
        app.wsgi_app = ProxyFix(  # type: ignore[assignment]
            app.wsgi_app,
            x_for=settings.proxy_fix_x_for,
            x_proto=settings.proxy_fix_x_proto,
            x_host=settings.proxy_fix_x_host,
            x_port=settings.proxy_fix_x_port,
            x_prefix=settings.proxy_fix_x_prefix,
        )

    app.config.update(
        API_TITLE="Assessment App API",
        API_VERSION="v1",
        OPENAPI_VERSION="3.0.3",
        OPENAPI_URL_PREFIX=API_PREFIX if settings.api_docs_enabled else None,
        OPENAPI_JSON_PATH="openapi.json",
        OPENAPI_SWAGGER_UI_PATH="docs",
        OPENAPI_SWAGGER_UI_URL=_SWAGGER_UI_URL,
        OPENAPI_SWAGGER_UI_CONFIG={"validatorUrl": None},
    )

    db.init_app(app)
    if app.config.get("REDIS_URL"):
        app.config.setdefault("RATELIMIT_STORAGE_URI", app.config["REDIS_URL"])
    limiter.init_app(app)
    _import_all_models()

    api = Api(app)
    api.spec.components.security_scheme("bearerAuth", {"type": "http", "scheme": "bearer"})
    from .apps.api.risk_v1 import blp as risk_v1

    api.register_blueprint(risk_v1)

    @app.get(f"{API_PREFIX}/health")
    def health():
        try:
            db.session.execute(sa.text("SELECT 1"))
        except Exception:  # noqa: BLE001 - report unavailable without detail
            app.logger.exception("api health check failed")
            db.session.rollback()
            return jsonify({"status": "unavailable"}), 503
        return jsonify({"status": "ok"})

    @app.errorhandler(Exception)
    def unexpected_error(error):
        if isinstance(error, HTTPException):
            return api.handle_http_exception(error)
        app.logger.exception("unhandled api error")
        return jsonify({"code": 500, "status": "Internal Server Error"}), 500

    @app.before_request
    def start_timer():
        # A reused app context (tests) would otherwise leak the previous request's token.
        g.pop("api_token", None)
        g.pop("api_auth_failure", None)
        g.api_request_started = time.perf_counter()

    @app.after_request
    def access_log(response):
        if request.path != f"{API_PREFIX}/health":  # container healthcheck every 10s
            token = g.get("api_token")
            started = g.get("api_request_started", time.perf_counter())
            app.logger.info(
                "api request method=%s path=%s status=%s prefix=%s reason=%s duration_ms=%d",
                request.method,
                request.path,
                response.status_code,
                token.token_prefix if token else "-",
                g.get("api_auth_failure", "-"),
                (time.perf_counter() - started) * 1000,
            )
        return response

    @app.after_request
    def security_headers(response):
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Cache-Control"] = "no-store"
        docs = request.path == f"{API_PREFIX}/docs"
        response.headers["Content-Security-Policy"] = _DOCS_CSP if docs else _API_CSP
        return response

    return app
