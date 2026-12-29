"""The stylesheet conversion for the standard PDFs (scaffold/core/pdf/css.py)."""

import pytest

from scaffold.core.pdf import css


def adapted(source):
    return css.adapt_css(source).replace("\n", "").replace(" ", "")


@pytest.mark.parametrize(
    ("query", "applies"),
    [
        ("(width >= 40rem)", True),
        ("(width >= 80rem)", True),  # 1280 px, exactly the window
        ("(width >= 96rem)", False),
        ("(min-width: 1024px)", True),
        ("(max-width: 1024px)", False),
        ("print", True),  # Chromium printed with these too
        ("speech", False),
    ],
)
def test_rules_for_a_window_width_are_worked_out_for_1280_px(query, applies):
    result = adapted(f"@media {query} {{ .a {{ color: red }} }}")
    assert ("color:red" in result) is applies
    assert "@media" not in result


def test_an_unknown_selector_does_not_take_the_rest_of_its_rule_along():
    assert ".a{margin:0}" in adapted(".a, ::backdrop, ::file-selector-button { margin: 0 }")


def test_nested_rules_are_written_out():
    assert ".a.b{color:red}" in adapted(".a { &.b { color: red } }")


def test_registered_variables_get_their_initial_value():
    result = adapted('@property --tw-x { syntax: "*"; inherits: false; initial-value: 0 } .a { top: var(--tw-x) }')
    assert "@property" not in result
    assert "--tw-x:0" in result


def test_clamp_is_calculated():
    # 5vw of 1280 px is 64 px; the upper bound of 2rem wins.
    assert "font-size:32px" in adapted("h1 { font-size: clamp(1rem, 5vw, 2rem) }")


def test_a_file_remembers_which_stylesheet_it_was_made_from(tmp_path):
    source, target = tmp_path / "app.css", tmp_path / "app.pdf.css"
    source.write_text(".a{color:red}", encoding="utf-8")
    css.write_adapted(source, target)
    digest, stylesheet = css.read_adapted(target)
    assert digest == css.source_digest(".a{color:red}")
    assert digest != css.source_digest(".a{color:blue}")
    assert "color:red" in stylesheet
    assert css.read_adapted(tmp_path / "missing.css") is None
