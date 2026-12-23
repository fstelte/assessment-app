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
    [r".bg-red-900", r".bg-slate-600", r".bg-amber-500\/30", r".bg-sky-500\/30", r".text-black", r".bg-black"],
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


def test_primary_palette_is_remapped_to_kola_orange():
    css = APP_CSS.read_text(encoding="utf-8")
    assert "--color-primary-600:#ff9142" in css
    assert "#4f46e5" not in css  # the old indigo primary-600


def test_white_text_on_primary_buttons_becomes_on_brand():
    css = APP_CSS.read_text(encoding="utf-8")
    rule = re.search(r"\.text-white:is\(([^)]*)\)\{color:var\(--on-brand\)\}", css)
    assert rule and ".bg-primary-600" in rule.group(1)


def test_app_css_defines_the_kola_dashboard_header():
    css = APP_CSS.read_text(encoding="utf-8")
    for name in ("--hero-bg", "--hero-ink", "--hero-accent", "--hero-line"):
        assert f"{name}:" in css, name


@pytest.mark.parametrize(
    "template",
    [
        "bia/templates/bia/dashboard.html",
        "bia/templates/bia/context_detail.html",
        "csa/templates/csa/dashboard.html",
        "dpia/templates/dpia/dashboard.html",
        "incident/templates/incident/dashboard.html",
        "maturity/templates/maturity/index.html",
        "threat/templates/threat/dashboard.html",
    ],
)
def test_dashboard_headers_use_the_kola_header(template):
    html = (APP_CSS.parents[2] / "apps" / template).read_text(encoding="utf-8")
    assert "background: var(--hero-bg);" in html


def test_every_referenced_palette_variable_is_defined():
    # Aliases such as --color-gray-800: var(--color-slate-800) need their target in the build.
    css = APP_CSS.read_text(encoding="utf-8")
    defined = set(re.findall(r"(--color-[a-z]+-\d+):", css))
    referenced = set(re.findall(r"var\((--color-[a-z]+-\d+)\)", css))
    assert referenced <= defined
