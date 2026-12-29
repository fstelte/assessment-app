"""Shared by the tools that work out their results on the server."""

from __future__ import annotations


class InvalidAnswersError(ValueError):
    """The posted answers are not something the questionnaire can send."""
