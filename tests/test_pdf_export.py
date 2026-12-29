"""Making PDFs: the renderer, what it refuses to load, and the settings."""

import http.server
import logging
import threading

import pytest
from flask import Flask

# First: skips this file when the Pango library is missing.
from tests.pdf_helpers import by_id, pdf_font_names, text

# isort: split
from weasyprint.formatting_structure import boxes as box_types

from scaffold.config import Settings
from scaffold.core import pdf_export
from scaffold.core.pdf import render, widths
from scaffold.core.pdf_export import html_to_pdf_bytes

PRINT_META = '<meta name="pdf-layout" content="print">'


def page(body, style="", head=""):
    return f"<!doctype html><html><head>{head}<style>body{{margin:0}}{style}</style></head><body>{body}</body></html>"


# -- nothing from outside ----------------------------------------------------------------


@pytest.fixture
def listener():
    """A web server on loopback, as an internal address would be; returns what was asked."""

    asked = []

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            asked.append(self.path)
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"body::after{content:'FROMOUTSIDE'}")

        def log_message(self, *args):
            pass

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}", asked
    server.shutdown()
    server.server_close()


def hostile_page(base, tmp_path, head=""):
    secret = tmp_path / "secret.css"
    secret.write_text("body::before{content:'FROMFILE'}", encoding="utf-8")
    addresses = {"web": base, "file": secret.as_uri()}
    parts = []
    styles = []
    for name, address in addresses.items():
        styles.append(
            f"@import '{address}';@font-face{{font-family:{name};src:url({address})}}"
            f".{name}{{font-family:{name};background:url({address})}}.{name}::after{{content:url({address})}}"
        )
        parts.append(
            f'<link rel="stylesheet" href="{address}"><link rel="attachment" href="{address}">'
            f'<p class="{name}">x</p><img src="{address}"><iframe src="{address}"></iframe>'
            f'<object data="{address}"></object><embed src="{address}"><a rel="attachment" href="{address}">a</a>'
            f'<svg width="9" height="9"><image href="{address}" width="9" height="9"/></svg>'
            "<img src='data:image/svg+xml,<svg xmlns=\"http://www.w3.org/2000/svg\" width=\"9\" height=\"9\">"
            f'<image href="{address}" width="9" height="9"/></svg>\'>'
        )
    script = f"<script>document.body.textContent='SCRIPTRAN';fetch('{base}/js')</script>"
    return page("<p>visible</p>" + "".join(parts) + script, "".join(styles), head)


@pytest.mark.parametrize("head", ["", PRINT_META], ids=["screen", "print"])
def test_nothing_is_fetched_and_no_script_runs(listener, tmp_path, head):
    base, asked = listener
    assert html_to_pdf_bytes(hostile_page(base, tmp_path, head)).startswith(b"%PDF-")
    assert asked == []


def test_refused_content_is_not_in_the_document(listener, tmp_path):
    base, _ = listener
    document = render._lay_out(hostile_page(base, tmp_path), 1280)
    found = text(document)
    assert "visible" in found
    assert not any(word in found for word in ("FROMOUTSIDE", "FROMFILE", "SCRIPTRAN"))


def test_data_addresses_are_loaded():
    svg = "data:image/svg+xml,<svg xmlns='http://www.w3.org/2000/svg' width='40' height='30'></svg>"
    document = render._lay_out(page(f'<img id="picture" src="{svg}">'), 1280)
    box = by_id(document, "picture")
    assert isinstance(box, box_types.ReplacedBox) and (box.width, box.height) == (40, 30)


# -- the standard layout -----------------------------------------------------------------


def page_sizes(html, monkeypatch):
    sizes = []
    original = render._lay_out

    def lay_out(*args):
        document = original(*args)
        write_pdf = document.write_pdf
        document.write_pdf = lambda: sizes.extend((p.width, p.height) for p in document.pages) or write_pdf()
        return document

    monkeypatch.setattr(render, "_lay_out", lay_out)
    render.render_screen(html)
    return sizes


@pytest.mark.parametrize(
    ("body", "expected"),
    [
        ("<div>short</div>", [(1280, 810)]),
        ('<div style="height:2000px">long</div>', [(1280, 2010)]),
        ('<div style="width:1400px;height:900px">wide</div>', [(1400, 910)]),
        ('<div style="height:900px;overflow:hidden"><div style="height:3000px">cut</div></div>', [(1280, 910)]),
    ],
)
def test_the_page_is_as_large_as_its_content(body, expected, monkeypatch):
    # Guards the use of Page._page_box, which is private to WeasyPrint.
    assert page_sizes(page(body), monkeypatch) == expected


def test_a_very_long_export_is_split_at_what_pdf_readers_can_show(monkeypatch):
    rows = "<div style='height:1000px'>x</div>" * 25
    first, second = page_sizes(page(rows), monkeypatch)
    assert first == (1280, render.MAX_PAGE_HEIGHT)
    assert second[1] == 25000 - 19000 + 10


def test_the_prepared_stylesheet_is_used_only_for_its_own_source(monkeypatch):
    monkeypatch.setattr(render, "_prepared_app_css", lambda: (render.source_digest(".a{}"), "PREPARED"))
    assert render._adapted(".a{}") == "PREPARED"
    assert render._adapted(".a{color:red}") != "PREPARED"


def test_failure_is_a_runtime_error(monkeypatch):
    monkeypatch.setattr(render, "render_screen", lambda html: 1 / 0)
    with pytest.raises(RuntimeError, match="could not be made"):
        html_to_pdf_bytes("<p>x</p>")


# -- corrections to WeasyPrint -----------------------------------------------------------
# Each test looks at the layout with and without the correction. When "without" passes the
# same check, WeasyPrint has fixed it and the correction can go.

INLINE_FLEX = page('<span id="x" style="display:inline-flex"><b style="width:50px">a</b></span>')
GAP = page(
    '<div style="display:flex"><div id="x" style="display:flex;gap:20px">'
    '<b style="width:50px">a</b><b style="width:50px">b</b></div></div>'
)
MINIMUM = page(
    '<div style="display:flex"><div id="x">'
    '<div style="box-sizing:border-box;min-width:100px;padding:0 20px">a</div></div></div>'
)
TABLE = page(
    '<div style="display:flex"><div id="x"><table style="border-spacing:0"><tr>'
    '<td style="width:10%;padding:0"><div style="width:100px">a</div></td>'
    '<td style="width:90%;padding:0"><div style="width:100px">b</div></td></tr></table></div></div>'
)


@pytest.mark.parametrize(
    ("html", "expected"),
    [(INLINE_FLEX, 50), (GAP, 120), (MINIMUM, 100), (TABLE, 200)],
    ids=["inline-flex", "gap", "border-box minimum", "table percentages"],
)
def test_widths_follow_the_browser_and_still_need_the_correction(html, expected, monkeypatch):
    def width():
        return by_id(render._lay_out(html, 1280), "x").border_width()

    assert width() == pytest.approx(expected, abs=0.5)

    for module, name, original in widths.ORIGINALS:
        monkeypatch.setattr(module, name, original)
    assert width() != pytest.approx(expected, abs=0.5)


# -- settings ----------------------------------------------------------------------------


def small_app(**config):
    app = Flask("scaffold")
    app.config.update(PDF_EXPORT_LAYOUT="screen", PDF_EXPORT_CUSTOM_DIR="")
    app.config.update(config)
    pdf_export.init_pdf_export(app)
    return app


def test_defaults_and_environment(monkeypatch):
    for name in ("PDF_EXPORT_LAYOUT", "PDF_EXPORT_CUSTOM_DIR", "TOOLS_PDF_EXPORT_REQUIRE_LOGIN"):
        monkeypatch.delenv(name, raising=False)
    settings = Settings.from_env()
    assert (settings.pdf_export_layout, settings.pdf_export_custom_dir) == ("screen", "")
    assert settings.tools_pdf_export_require_login is True
    monkeypatch.setenv("PDF_EXPORT_LAYOUT", "print")
    monkeypatch.setenv("PDF_EXPORT_CUSTOM_DIR", "/house-style")
    monkeypatch.setenv("TOOLS_PDF_EXPORT_REQUIRE_LOGIN", "false")
    settings = Settings.from_env()
    assert (settings.pdf_export_layout, settings.pdf_export_custom_dir) == ("print", "/house-style")
    assert settings.tools_pdf_export_require_login is False


def test_an_unknown_layout_stops_the_start():
    with pytest.raises(RuntimeError, match="PDF_EXPORT_LAYOUT is 'a4'; use one of: screen, print"):
        small_app(PDF_EXPORT_LAYOUT="a4")


def test_a_missing_folder_stops_the_start(tmp_path):
    with pytest.raises(RuntimeError, match="does not exist"):
        small_app(PDF_EXPORT_LAYOUT="print", PDF_EXPORT_CUSTOM_DIR=str(tmp_path / "nothing"))


def test_an_empty_folder_stops_the_start(tmp_path):
    with pytest.raises(RuntimeError, match="holds no pdf_print.css"):
        small_app(PDF_EXPORT_LAYOUT="print", PDF_EXPORT_CUSTOM_DIR=str(tmp_path))


def test_a_folder_without_the_print_layout_is_mentioned(tmp_path, caplog):
    (tmp_path / "pdf_print.css").write_text("", encoding="utf-8")
    with caplog.at_level(logging.WARNING):
        small_app(PDF_EXPORT_CUSTOM_DIR=str(tmp_path))
    assert "only used with PDF_EXPORT_LAYOUT=print" in caplog.text


# -- fonts of a deployment ---------------------------------------------------------------


@pytest.fixture
def house_font(tmp_path):
    """A folder with one font, "House Sans", whose letters are all 2 em wide."""

    from fontTools.fontBuilder import FontBuilder
    from fontTools.pens.ttGlyphPen import TTGlyphPen

    pen = TTGlyphPen(None)
    pen.moveTo((0, 0))
    pen.lineTo((0, 700))
    pen.lineTo((1900, 700))
    pen.closePath()
    glyph = pen.glyph()
    letters = {ord(ch): "wide" for ch in "abcdefghijklmnopqrstuvwxyz"}
    builder = FontBuilder(1000, isTTF=True)
    builder.setupGlyphOrder([".notdef", "wide"])
    builder.setupCharacterMap(letters)
    builder.setupGlyf({".notdef": glyph, "wide": glyph})
    builder.setupHorizontalMetrics({".notdef": (2000, 0), "wide": (2000, 0)})
    builder.setupHorizontalHeader(ascent=800, descent=-200)
    builder.setupNameTable({"familyName": "House Sans", "styleName": "Regular"})
    builder.setupOS2(sTypoAscender=800, usWinAscent=800, usWinDescent=200)
    builder.setupPost()
    (tmp_path / "fonts").mkdir()
    builder.save(tmp_path / "fonts" / "house.ttf")
    return tmp_path


def test_font_names_are_read_and_broken_files_are_reported(house_font, caplog):
    fonts = house_font / "fonts"
    (fonts / "broken.ttf").write_bytes(b"not a font")
    (fonts / "licence.txt").write_text("text", encoding="utf-8")
    assert pdf_export.custom_font_families(fonts) == ["House Sans"]
    assert "broken.ttf" in caplog.text


@pytest.mark.parametrize(("head", "used"), [(PRINT_META, True), ("", False)], ids=["print", "screen"])
def test_only_print_documents_get_the_fonts_of_the_deployment(house_font, head, used):
    app = small_app(PDF_EXPORT_LAYOUT="print", PDF_EXPORT_CUSTOM_DIR=str(house_font))
    with app.app_context():
        pdf = html_to_pdf_bytes(page("<p>abc</p>", "p{font-family:'House Sans',sans-serif}", head))
    assert ("House-Sans" in pdf_font_names(pdf)) is used


def test_the_info_command_names_what_is_used(house_font):
    folder = house_font / "templates" / "pdf"
    folder.mkdir(parents=True)
    (folder / "document_frame.html").write_text("", encoding="utf-8")
    (house_font / "templates" / "mistyped.html").write_text("", encoding="utf-8")
    app = small_app(PDF_EXPORT_LAYOUT="print", PDF_EXPORT_CUSTOM_DIR=str(house_font))
    output = app.test_cli_runner().invoke(args=["pdf-export-info"]).output
    assert "Stylesheet: built-in" in output
    assert "Template: pdf/document_frame.html\n" in output
    assert "mistyped.html  (not used" in output
    assert "Fonts: House Sans" in output


