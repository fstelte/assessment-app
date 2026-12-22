"""API token model (decisions 20261222-0840 and 20261222-0930)."""

from __future__ import annotations

import hashlib
import secrets
from datetime import UTC, datetime, timedelta

from flask import current_app

from ...extensions import db
from ..identity.models import User

API_SCOPES: dict[str, str] = {"risk:read": "Read risk workspace items"}
TOKEN_PREFIX = "aat_"
_DISPLAY_PREFIX_LENGTH = len(TOKEN_PREFIX) + 6


def utc_now() -> datetime:
    return datetime.now(UTC)


def _as_utc(value: datetime) -> datetime:
    # SQLite returns naive datetimes even for timezone-aware columns.
    return value if value.tzinfo else value.replace(tzinfo=UTC)


class ApiToken(db.Model):
    """Admin-issued bearer token for the read-only API.

    Only the SHA-256 hex digest of the raw token is stored. Every token
    expires and carries an explicit list of scopes.
    """

    __tablename__ = "api_tokens"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    token_prefix = db.Column(db.String(16), nullable=False)
    token_hash = db.Column(db.String(64), unique=True, nullable=False, index=True)
    scopes = db.Column(db.JSON, nullable=False, default=list)
    created_by_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"))
    created_at = db.Column(db.DateTime(timezone=True), default=utc_now, nullable=False)
    expires_at = db.Column(db.DateTime(timezone=True), nullable=False)
    last_used_at = db.Column(db.DateTime(timezone=True))
    revoked_at = db.Column(db.DateTime(timezone=True))
    revoked_by_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"))

    created_by = db.relationship(User, foreign_keys=[created_by_id])
    revoked_by = db.relationship(User, foreign_keys=[revoked_by_id])

    @staticmethod
    def hash_token(raw: str) -> str:
        return hashlib.sha256(raw.encode()).hexdigest()

    @classmethod
    def issue(
        cls,
        *,
        name: str,
        scopes: list[str],
        lifetime: timedelta,
        created_by: User | None,
    ) -> tuple["ApiToken", str]:
        """Create a token and add it to the session (the caller commits).

        Returns the token and the raw value, which must be shown once and
        never stored. Raises ``ValueError`` for invalid input.
        """

        name = (name or "").strip()
        if not name:
            raise ValueError("name is required")
        if not scopes or any(scope not in API_SCOPES for scope in scopes):
            raise ValueError("unknown or missing scope")
        max_days = current_app.config.get("API_TOKEN_MAX_LIFETIME_DAYS", 90)
        if lifetime <= timedelta(0) or lifetime > timedelta(days=max_days):
            raise ValueError(f"lifetime must be between 0 and {max_days} days")

        raw = TOKEN_PREFIX + secrets.token_urlsafe(32)
        token = cls(
            name=name,
            token_prefix=raw[:_DISPLAY_PREFIX_LENGTH],
            token_hash=cls.hash_token(raw),
            scopes=sorted(set(scopes)),
            created_by=created_by,
            expires_at=utc_now() + lifetime,
        )
        db.session.add(token)
        return token, raw

    @classmethod
    def find_by_raw(cls, raw: str) -> "ApiToken | None":
        return cls.query.filter_by(token_hash=cls.hash_token(raw)).first()

    @property
    def is_expired(self) -> bool:
        return _as_utc(self.expires_at) <= utc_now()

    @property
    def is_active(self) -> bool:
        return self.revoked_at is None and not self.is_expired

    def has_scope(self, scope: str) -> bool:
        return scope in (self.scopes or [])

    def revoke(self, by_user: User | None) -> None:
        if self.revoked_at is None:
            self.revoked_at = utc_now()
            self.revoked_by = by_user

    def __repr__(self) -> str:  # pragma: no cover
        return f"<ApiToken id={self.id} prefix={self.token_prefix}>"
