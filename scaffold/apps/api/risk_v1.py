"""Risk workspace endpoints of the read-only API, v1 (decision 20261222-0850)."""

from __future__ import annotations

from flask_smorest import Blueprint

blp = Blueprint(
    "risk_v1",
    __name__,
    url_prefix="/api/v1",
    description="Risk workspace items (read-only).",
)
