"""Four corrections to the width calculation of WeasyPrint 70.0.

- An ``inline-flex`` box gets the full width of its line. In a browser it is as wide as its
  contents, which is what every badge in the app relies on.
- The widths a flex row asks for leave out the gaps between its items, so an icon next to a
  label is squeezed and table columns come out too narrow.
- ``min-width`` and ``max-width`` count as the width of the contents there, also when
  ``box-sizing: border-box`` (Tailwind's default) says that they include the padding.
- A table that sets the width of the box around it grows until every column fits its
  percentage on one line. Browsers leave the percentages out of that question.

They replace functions that are private to WeasyPrint. That is why the version is pinned to
one release; ``tests/test_pdf_export.py`` fails when a correction stops working or is no
longer needed.
"""

from __future__ import annotations

from weasyprint.css.properties import Dimension
from weasyprint.formatting_structure import boxes
from weasyprint.layout import flex, inline, preferred

_original_flex_layout = inline.flex_layout
_original_min_max = preferred.min_max
_original_table_widths = preferred.table_and_columns_preferred_widths


def _flex_layout(context, box, bottom_space, skip_stack, containing_block, *args):
    if isinstance(box, boxes.InlineFlexBox) and box.width == "auto":
        around = box.padding_left + box.padding_right + box.border_left_width + box.border_right_width
        available = containing_block.width - box.margin_left - box.margin_right - around
        width = preferred.shrink_to_fit(context, box, available)
        width = max(min(width, box.max_width), box.min_width)
        if box.style["box_sizing"] == "border-box":
            width += around
        box = box.copy()
        box.style = box.style.copy()
        box.style["width"] = Dimension(width, "px")
        box.width = width - around if box.style["box_sizing"] == "border-box" else width
    return _original_flex_layout(context, box, bottom_space, skip_stack, containing_block, *args)


def _content_width(context, box, outer, item_width, *, wraps: bool):
    widths = [item_width(context, child) for child in box.children if child.is_flex_item]
    if not widths:
        return preferred.adjust(box, outer, 0)
    if wraps or not box.style["flex_direction"].startswith("row"):
        return preferred.adjust(box, outer, max(widths))
    gap_width = _pixels(box.style["column_gap"], 0)
    return preferred.adjust(box, outer, sum(widths) + gap_width * (len(widths) - 1))


def _flex_min_content_width(context, box, outer=True):
    wraps = box.style["flex_wrap"] != "nowrap"
    return _content_width(context, box, outer, preferred.min_content_width, wraps=wraps)


def _flex_max_content_width(context, box, outer=True):
    return _content_width(context, box, outer, preferred.max_content_width, wraps=False)


def _min_max(box, width):
    if box.style["box_sizing"] != "border-box" or isinstance(box, boxes.ReplacedBox):
        return _original_min_max(box, width)
    around = box.style["border_left_width"] + box.style["border_right_width"]
    around += _pixels(box.style["padding_left"], 0) + _pixels(box.style["padding_right"], 0)
    smallest = max(0, _pixels(box.style["min_width"], 0) - around)
    largest = max(0, _pixels(box.style["max_width"], float("inf")) - around)
    return max(smallest, min(width, largest))


def _table_widths(context, box, outer=True):
    result = _original_table_widths(context, box, outer)
    smallest, largest, _, column_widths, percentages, _, spacing, _ = result
    if not any(percentages):
        return result
    natural = preferred.adjust(box, outer, sum(column_widths) + spacing)
    return (smallest, max(smallest, min(largest, natural)), *result[2:])


def _pixels(value, otherwise):
    """Return a length in px; percentages and calculations are not known at this point."""

    return value.value if getattr(value, "unit", None) == "px" else otherwise


# Only for the box around a table: the table itself keeps its percentages.
REPLACEMENTS = (
    (inline, "flex_layout", _flex_layout),
    (preferred, "min_max", _min_max),
    (flex, "min_max", _min_max),
    (preferred, "table_and_columns_preferred_widths", _table_widths),
    (preferred, "flex_min_content_width", _flex_min_content_width),
    (preferred, "flex_max_content_width", _flex_max_content_width),
)
ORIGINALS = tuple((module, name, getattr(module, name)) for module, name, _ in REPLACEMENTS)


def install() -> None:
    """Put the corrections in place; safe to call more than once."""

    for module, name, replacement in REPLACEMENTS:
        setattr(module, name, replacement)
