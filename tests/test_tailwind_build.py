"""The committed app.css must be a complete build by the pinned Tailwind version."""

from pathlib import Path

import pytest

from scaffold.tailwind_cli import DEFAULT_VERSION

APP_CSS = Path(__file__).parent.parent / "scaffold" / "static" / "css" / "app.css"


def test_app_css_is_built_with_the_pinned_version():
    assert APP_CSS.read_text(encoding="utf-8").startswith(f"/*! tailwindcss v{DEFAULT_VERSION} ")


@pytest.mark.parametrize(
    "selector",
    [r".bg-red-900", r".bg-slate-500", r".bg-amber-500\/30", r".bg-sky-500\/30", r".text-black", r".bg-black"],
)
def test_app_css_contains_badge_classes_set_only_in_python(selector):
    assert f"{selector}{{" in APP_CSS.read_text(encoding="utf-8")
