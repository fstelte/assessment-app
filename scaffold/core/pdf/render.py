"""Lay out HTML with WeasyPrint. Nothing outside the document is ever loaded."""

from __future__ import annotations

import functools
import logging
import math
from pathlib import Path

from weasyprint import HTML
from weasyprint.urls import URLFetcher

from . import widths
from .css import (
    WINDOW_HEIGHT,
    WINDOW_WIDTH,
    adapt_css,
    adapt_declarations,
    read_adapted,
    source_digest,
)

logger = logging.getLogger(__name__)

widths.install()

_CSS_DIR = Path(__file__).resolve().parents[2] / "static" / "css"
SCREEN_CSS = _CSS_DIR / "pdf_screen.css"
ADAPTED_APP_CSS = _CSS_DIR / "app.pdf.css"

# 14,400 pt (200 inch), the largest page many PDF readers can show.
MAX_PAGE_HEIGHT = 19200
# Room under the content, as the exports always had.
_BOTTOM_SPACE = 10


def _parse(html: str) -> HTML:
    # Only data: addresses, whatever asks for them: images, stylesheets, fonts, SVG,
    # attachments. A refused address is skipped. This has to be a URLFetcher object;
    # WeasyPrint 70 fails on a refusal that comes from a plain function.
    fetcher = URLFetcher(allowed_protocols=("data",), allow_redirects=False)
    return HTML(string=html, url_fetcher=fetcher)


def render_print(html: str) -> bytes:
    """Render a print document: its own stylesheet decides about pages and layout."""

    return _parse(html).write_pdf()


def render_screen(html: str) -> bytes:
    """Render a page of the app as it looks in a 1280 px window, on one long page."""

    document, width = _lay_out(html, WINDOW_WIDTH), WINDOW_WIDTH
    needed = math.ceil(max(_content_size(page._page_box)[0] for page in document.pages))
    if needed > width:
        # Something sticks out: widen the page, as a browser does.
        document = _lay_out(html, needed)
    last = document.pages[-1]
    height = _content_size(last._page_box)[1]
    if len(document.pages) == 1:
        height = max(height, WINDOW_HEIGHT)
    last.height = min(math.ceil(height) + _BOTTOM_SPACE, MAX_PAGE_HEIGHT)
    return document.write_pdf()


def _lay_out(html: str, width: int):
    source = _parse(html)
    root = source.etree_element
    for parent in list(root.iter()):
        for child in list(parent):
            is_stylesheet = child.tag == "link" and "stylesheet" in (child.get("rel") or "").lower()
            if is_stylesheet or child.tag in ("noscript", "script"):
                child.tag, child.text = "template", None  # shows nothing; keeps the text after it
                child.attrib.clear()
                for grandchild in list(child):
                    child.remove(grandchild)
    for element in root.iter("style"):
        element.text = _adapted(element.text or "")
    for element in root.iter():
        style = element.get("style")
        if style and any(word in style for word in ("vh", "vw", "color-mix", "sticky", "shadow", "letter-spacing")):
            element.set("style", adapt_declarations(style))
    extra = root.makeelement("style", {})
    page = f"@page{{size:{width}px {MAX_PAGE_HEIGHT}px;margin:0}}"
    extra.text = SCREEN_CSS.read_text(encoding="utf-8") + page
    root.append(extra)
    return source.render()


def _adapted(css: str) -> str:
    prepared = _prepared_app_css()
    if prepared and prepared[0] == source_digest(css):
        return prepared[1]
    return _adapt_cached(css)


@functools.lru_cache(maxsize=1)
def _prepared_app_css() -> tuple[str, str] | None:
    return read_adapted(ADAPTED_APP_CSS)


@functools.lru_cache(maxsize=16)
def _adapt_cached(css: str) -> str:
    return adapt_css(css)


def _content_size(page_box) -> tuple[float, float]:
    """Return how far the content reaches to the right and down, in px.

    ``Page._page_box`` is private to WeasyPrint; the version is pinned and a test checks it.
    """

    right = bottom = 0.0
    stack = list(page_box.children)
    while stack:
        box = stack.pop()
        if getattr(box, "width", None) in (None, "auto") or getattr(box, "height", None) in (None, "auto"):
            stack.extend(getattr(box, "children", ()))
            continue
        right = max(right, box.position_x + box.margin_left + box.border_width())
        bottom = max(bottom, box.position_y + box.margin_top + box.border_height())
        if box.style["overflow"] == "visible":
            stack.extend(getattr(box, "children", ()))
    return right, bottom
