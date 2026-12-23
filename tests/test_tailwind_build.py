"""The committed app.css must be a complete build by the pinned Tailwind version."""

import re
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


@pytest.mark.parametrize(
    ("family", "url"),
    [("Inter", "../fonts/Inter-Variable.woff2"), ("Space Grotesk", "../fonts/SpaceGrotesk-Variable.woff2")],
)
def test_app_css_loads_the_self_hosted_kola_fonts(family, url):
    # The minifier may drop the quotes around the family name.
    faces = re.findall(r"@font-face\{([^}]*)\}", APP_CSS.read_text(encoding="utf-8"))
    assert any(
        re.search(rf"font-family:\"?{family}\"?;", face) and f"src:url({url})" in face for face in faces
    )


def test_app_css_uses_the_kola_dark_page_colour_by_default():
    assert "--page:#1c0d0a" in APP_CSS.read_text(encoding="utf-8")
