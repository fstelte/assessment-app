"""PDF export with WeasyPrint. No browser: no script runs and nothing is fetched.

Usage in a route::

    html = render_export_template("bia/export_all_tiers.html", as_pdf=pdf_requested(), ...)
    pdf_bytes = html_to_pdf_bytes(html)

There are two layouts (``PDF_EXPORT_LAYOUT``), described in docs/pdf_export.md:

``screen``
    The export template as it looks on screen, on one long page. The default.
``print``
    An A4 document from ``<template>.print.html`` and ``pdf_print.css``. A deployment can
    put its own stylesheet, templates and fonts in ``PDF_EXPORT_CUSTOM_DIR``.
"""

from __future__ import annotations

import contextlib
import logging
import os
import re
import tempfile
import threading
from collections.abc import Iterator
from datetime import datetime
from pathlib import Path
from xml.sax.saxutils import escape

import click
from flask import Flask, current_app, has_app_context, render_template, request
from flask.cli import with_appcontext
from jinja2 import BaseLoader, FileSystemLoader, TemplateNotFound

logger = logging.getLogger(__name__)

LAYOUTS = ("screen", "print")
STYLESHEET_NAME = "pdf_print.css"
FONT_SUFFIXES = {".ttf", ".otf", ".ttc"}

# In the head of pdf/base.print.html. The RQ worker only gets HTML; this tells it which
# layout the document was written for.
_PRINT_MARKER = re.compile(r'<meta\s+name="pdf-layout"\s+content="print"\s*/?>')
_HEAD_LENGTH = 4096
_SYSTEM_FONTCONFIG = "/etc/fonts/fonts.conf"

# FONTCONFIG_FILE belongs to the whole process.
_fontconfig_lock = threading.Lock()


def html_to_pdf_bytes(html_content: str) -> bytes:
    """Convert a complete HTML document to a PDF.

    Raises ``RuntimeError`` when that fails, so a route can show a message.
    """

    try:
        from .pdf.render import render_print, render_screen
    except OSError as exc:  # WeasyPrint is there, but Pango is not
        raise RuntimeError(f"PDF export needs the Pango library: {exc}") from exc

    # WeasyPrint warns about every style it does not know, hundreds per document.
    logging.getLogger("weasyprint").setLevel(logging.ERROR)
    logging.getLogger("fontTools").setLevel(logging.ERROR)

    try:
        if _PRINT_MARKER.search(html_content, 0, _HEAD_LENGTH):
            with _custom_fonts(_custom_dir()):
                pdf_bytes = render_print(html_content)
        else:
            pdf_bytes = render_screen(html_content)
    except Exception as exc:
        logger.exception("PDF export failed")
        raise RuntimeError("The PDF could not be made.") from exc
    logger.debug("PDF generated (%d bytes)", len(pdf_bytes))
    return pdf_bytes


def pdf_requested() -> bool:
    """Whether the current request asks for a PDF with ``?format=pdf``."""

    return request.args.get("format", "html").lower() == "pdf"


def render_export_template(template_name: str, *, as_pdf: bool, **context: object) -> str:
    """Render an export; a PDF in the print layout gets the print version of the template."""

    if as_pdf and current_app.config.get("PDF_EXPORT_LAYOUT") == "print":
        template_name = f"{template_name.removesuffix('.html')}.print.html"
        context["print_css"] = _print_stylesheet(current_app)
        context["export_date"] = datetime.now()
    return render_template(template_name, **context)


def load_export_css() -> str:
    """Return the compiled Tailwind CSS so standalone export pages are styled."""

    css_path = Path(current_app.root_path) / "static" / "css" / "app.css"
    return css_path.read_text(encoding="utf-8") if css_path.exists() else ""


# -- settings ----------------------------------------------------------------------------


def init_pdf_export(app: Flask) -> None:
    """Check the PDF settings at start and make the custom templates available.

    A wrong setting stops the start, instead of showing up in somebody's first export.
    """

    layout = str(app.config.get("PDF_EXPORT_LAYOUT") or "screen").strip().lower()
    if layout not in LAYOUTS:
        raise RuntimeError(f"PDF_EXPORT_LAYOUT is {layout!r}; use one of: {', '.join(LAYOUTS)}")
    app.config["PDF_EXPORT_LAYOUT"] = layout

    app.cli.add_command(_info_command)

    folder = str(app.config.get("PDF_EXPORT_CUSTOM_DIR") or "").strip()
    app.config["PDF_EXPORT_CUSTOM_DIR"] = folder
    if not folder:
        return
    custom_dir = Path(folder)
    if not custom_dir.is_dir():
        raise RuntimeError(f"PDF_EXPORT_CUSTOM_DIR is {folder!r}, but that folder does not exist (is it mounted?)")
    stylesheet = custom_dir / STYLESHEET_NAME
    templates = custom_dir / "templates"
    fonts = custom_dir / "fonts"
    if not (stylesheet.is_file() or templates.is_dir() or fonts.is_dir()):
        raise RuntimeError(
            f"PDF_EXPORT_CUSTOM_DIR is {folder!r}, but it holds no {STYLESHEET_NAME}, templates/ or fonts/"
        )
    try:
        if stylesheet.is_file():
            stylesheet.read_text(encoding="utf-8")
        for part in (templates, fonts):
            if part.is_dir():
                next(part.iterdir(), None)
    except (OSError, UnicodeDecodeError) as exc:
        raise RuntimeError(f"PDF_EXPORT_CUSTOM_DIR: cannot read {folder!r}: {exc}") from exc

    if templates.is_dir():
        app.jinja_env.loader = _PrintTemplateLoader(templates, app.jinja_env.loader)
    if layout != "print":
        app.logger.warning("PDF_EXPORT_CUSTOM_DIR is only used with PDF_EXPORT_LAYOUT=print (now %r)", layout)
        return
    app.logger.info(
        "PDF export: print layout from %s; own fonts: %s", folder, ", ".join(custom_font_families(fonts)) or "none"
    )


class _PrintTemplateLoader(BaseLoader):
    """Search the custom folder first, but only for templates of the print layout.

    A file there can restyle a PDF. It can never replace a page of the app.
    """

    def __init__(self, folder: Path, app_loader: BaseLoader) -> None:
        self._custom = FileSystemLoader(folder)
        self._app = app_loader

    def get_source(self, environment, template):
        if template.startswith("pdf/") or template.endswith(".print.html"):
            with contextlib.suppress(TemplateNotFound):
                return self._custom.get_source(environment, template)
        return self._app.get_source(environment, template)

    def list_templates(self) -> list[str]:
        return self._app.list_templates()


def _custom_dir() -> Path | None:
    if has_app_context():
        folder = current_app.config.get("PDF_EXPORT_CUSTOM_DIR")
    else:
        from ..config import Settings

        folder = Settings.from_env().pdf_export_custom_dir
    return Path(folder) if folder else None


def _print_stylesheet(app: Flask) -> str:
    custom_dir = app.config.get("PDF_EXPORT_CUSTOM_DIR")
    if custom_dir and (own := Path(custom_dir) / STYLESHEET_NAME).is_file():
        return own.read_text(encoding="utf-8")
    return (Path(app.root_path) / "static" / "css" / STYLESHEET_NAME).read_text(encoding="utf-8")


# -- fonts -------------------------------------------------------------------------------


@contextlib.contextmanager
def _custom_fonts(custom_dir: Path | None) -> Iterator[None]:
    """Let fontconfig know the fonts of the custom folder while one document is made.

    Only print documents get them. The templates of the screen layout name Arial and
    Inter; with those fonts installed for everything, the standard PDFs would change.
    """

    fonts = custom_dir / "fonts" if custom_dir else None
    if fonts is None or not fonts.is_dir():
        yield
        return
    with _fontconfig_lock, tempfile.TemporaryDirectory(prefix="pdf-fonts-") as work:
        before = os.environ.get("FONTCONFIG_FILE")
        config = Path(work) / "fonts.conf"
        config.write_text(
            '<?xml version="1.0"?>\n<!DOCTYPE fontconfig SYSTEM "urn:fontconfig:fonts.dtd">\n<fontconfig>\n'
            f'  <include ignore_missing="yes">{escape(before or _SYSTEM_FONTCONFIG)}</include>\n'
            f"  <dir>{escape(str(fonts.resolve()))}</dir>\n"
            f"  <cachedir>{escape(work)}</cachedir>\n</fontconfig>\n",
            encoding="utf-8",
        )
        os.environ["FONTCONFIG_FILE"] = str(config)
        try:
            yield
        finally:
            if before is None:
                del os.environ["FONTCONFIG_FILE"]
            else:
                os.environ["FONTCONFIG_FILE"] = before


def custom_font_families(fonts: Path) -> list[str]:
    """Return the names a stylesheet can use for the fonts in a folder."""

    from fontTools.ttLib import TTCollection, TTFont

    families: set[str] = set()
    if not fonts.is_dir():
        return []
    for path in sorted(fonts.rglob("*")):
        if path.suffix.lower() not in FONT_SUFFIXES:
            continue
        try:
            if path.suffix.lower() == ".ttc":
                families.update(font["name"].getBestFamilyName() or "" for font in TTCollection(path, lazy=True))
            else:
                with TTFont(path, lazy=True) as font:
                    families.add(font["name"].getBestFamilyName() or "")
        except Exception as exc:  # fontTools raises many kinds of errors on a broken file
            logger.warning("PDF export: cannot read font %s: %s", path, exc)
    return sorted(families - {""})


@click.command("pdf-export-info")
@with_appcontext
def _info_command() -> None:
    """Show which layout, stylesheet, templates and fonts the PDF exports use."""

    config = current_app.config
    click.echo(f"Layout: {config['PDF_EXPORT_LAYOUT']}")
    custom_dir = config["PDF_EXPORT_CUSTOM_DIR"]
    click.echo(f"Custom folder: {custom_dir or 'none'}")
    if not custom_dir:
        return
    folder = Path(custom_dir)
    click.echo(f"Stylesheet: {'own' if (folder / STYLESHEET_NAME).is_file() else 'built-in'}")
    templates = folder / "templates"
    known = {name for name in current_app.jinja_env.list_templates() if name.endswith(".print.html")}
    for path in sorted(p for p in templates.rglob("*") if p.is_file()) if templates.is_dir() else ():
        name = path.relative_to(templates).as_posix()
        used = name in known or name.startswith("pdf/")
        click.echo(f"Template: {name}{'' if used else '  (not used: no print template has this name)'}")
    click.echo(f"Fonts: {', '.join(custom_font_families(folder / 'fonts')) or 'none'}")

