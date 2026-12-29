"""Shared by the PDF tests: read back what WeasyPrint laid out."""

import re
import zlib

import pytest

try:
    from weasyprint import HTML  # noqa: F401
except OSError as exc:  # the Python package is there, the Pango library is not
    pytest.skip(f"WeasyPrint cannot load Pango: {exc}", allow_module_level=True)


def boxes(box):
    yield box
    for child in getattr(box, "children", ()):
        yield from boxes(child)


def by_id(document, wanted):
    """Return the box of the element with this id on the first page."""

    for box in boxes(document.pages[0]._page_box):
        if "::" not in (box.element_tag or "::") and box.element is not None and box.element.get("id") == wanted:
            return box
    raise AssertionError(f"no box for #{wanted}")


def text(document) -> str:
    found = []
    for page in document.pages:
        found += [box.text for box in boxes(page._page_box) if getattr(box, "text", None)]
    return " ".join(found)


def pdf_font_names(pdf: bytes) -> set[str]:
    """Return the names of the embedded fonts, without the subset prefix."""

    plain = pdf
    for stream in re.findall(rb"stream\r?\n(.*?)\r?\nendstream", pdf, re.S):
        try:
            plain += zlib.decompress(stream)
        except zlib.error:
            continue
    return {name.decode() for name in re.findall(rb"/FontName\s*/(?:[A-Z]{6}\+)?([\w-]+)", plain)}
