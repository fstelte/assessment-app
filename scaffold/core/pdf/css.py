"""Rewrite a stylesheet written for browsers into one WeasyPrint can lay out.

The standard PDFs look like the page on screen, so they use the page's own Tailwind
stylesheet. WeasyPrint does not know everything in it: it skips every rule that depends
on the window width, drops a whole rule when one selector in its list is unknown, and has
no ``@property``, ``@supports`` or ``color-mix()``. ``adapt_css`` works those out for a
window of 1280 x 800 px, the size the exports have always been laid out in.

The image build runs this once for ``app.css``::

    python -m scaffold.core.pdf.css scaffold/static/css/app.css scaffold/static/css/app.pdf.css

This module needs only ``tinycss2`` and ``cssselect2``, which come with WeasyPrint.
"""

from __future__ import annotations

import hashlib
import logging
import math
import re
import sys
from pathlib import Path
from typing import Iterable

import cssselect2
import tinycss2
from tinycss2.color4 import parse_color

logger = logging.getLogger(__name__)

WINDOW_WIDTH = 1280
WINDOW_HEIGHT = 800

# Raise this when the output changes, so that an app.pdf.css made by an older version is
# not used any more.
CONVERTER_VERSION = 1

_HEADER = "/* Made by scaffold/core/pdf/css.py; do not edit. source={digest} */"
_HEADER_PATTERN = re.compile(r"\A/\* Made by scaffold/core/pdf/css\.py; do not edit\. source=(\S+) \*/\n")

# A variable that is never set. Reading it gives the fallback, which is what ``initial``
# on a custom property means in a browser; WeasyPrint takes the word literally.
_UNSET = "var(--pdf-unset)"

_PSEUDO_ELEMENTS = {None, "before", "after", "marker", "first-line", "first-letter"}
_INTERACTIVE = {
    "active", "checked", "disabled", "enabled", "focus", "focus-visible", "focus-within",
    "hover", "indeterminate", "invalid", "placeholder-shown", "target", "user-invalid", "visited",
}  # fmt: skip
_IGNORED_PROPERTIES = re.compile(
    r"-(webkit|moz|ms|o)-.*|(transition|animation|scroll|overscroll)(-.*)?|"
    r"(backdrop-)?filter|appearance|cursor|pointer-events|resize|touch-action|user-select|will-change"
)
# Tailwind builds every shadow from these. WeasyPrint draws a blurred shadow with visible
# seams, so they are left out; rings (outlines without blur) stay.
_SHADOW_VARIABLES = {"--tw-shadow", "--tw-inset-shadow"}
_WINDOW_UNITS = {
    prefix + unit: size / 100
    for prefix in ("", "s", "l", "d")
    for unit, size in (("vh", WINDOW_HEIGHT), ("vw", WINDOW_WIDTH))
}


def source_digest(source: str) -> str:
    """Identify a stylesheet together with the version of the conversion."""

    return f"{CONVERTER_VERSION}-{hashlib.sha256(source.strip().encode()).hexdigest()}"


def write_adapted(source_path: Path, target_path: Path) -> None:
    """Convert a file and note which source the result belongs to."""

    source = source_path.read_text(encoding="utf-8")
    header = _HEADER.format(digest=source_digest(source))
    target_path.write_text(f"{header}\n{adapt_css(source)}", encoding="utf-8")


def read_adapted(path: Path) -> tuple[str, str] | None:
    """Return (digest of the source, stylesheet) of a file made by ``write_adapted``."""

    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return None
    match = _HEADER_PATTERN.match(text)
    return (match.group(1), text[match.end() :]) if match else None


def adapt_css(source: str) -> str:
    """Return ``source`` rewritten for WeasyPrint and a 1280 x 800 px window."""

    return _Adapter().adapt(source)


def adapt_declarations(source: str) -> str:
    """The same for the contents of a ``style`` attribute."""

    adapter = _Adapter()
    nodes = tinycss2.parse_blocks_contents(source, skip_comments=True, skip_whitespace=True)
    return ";".join(adapter.declarations(nodes))


class _Adapter:
    def __init__(self) -> None:
        # name -> initial value (None when there is none) of non-inherited @property rules
        self.registered: dict[str, str | None] = {}
        # name -> percentages its colour is mixed with "transparent" at
        self.tints: dict[str, set[str]] = {}

    def adapt(self, source: str) -> str:
        rules = tinycss2.parse_stylesheet(source, skip_comments=True, skip_whitespace=True)
        self._collect_tints(rules)
        body = "\n".join(self._rules(rules))
        return self._drop_unread_variables(self._registered_defaults(body) + body) + "\n"

    # -- rules ---------------------------------------------------------------------------

    def _rules(self, nodes: Iterable, parents: list[str] | None = None) -> list[str]:
        """Write out rules and declarations; ``parents`` are the selectors around them."""

        out: list[str] = []
        pending: list = []

        def flush() -> None:
            declarations = self.declarations(pending)
            pending.clear()
            if parents and declarations:
                out.append(f"{','.join(parents)}{{{';'.join(declarations)}}}")

        for node in nodes:
            if node.type == "declaration":
                pending.append(node)
                continue
            if node.type == "error":
                logger.debug("skipped CSS: %s", node.message)
                continue
            flush()
            if node.type == "qualified-rule":
                selectors = _selectors(node.prelude, parents)
                if selectors:
                    out.extend(self._rules(_block(node), selectors))
            elif node.type == "at-rule":
                out.extend(self._at_rule(node, parents))
        flush()
        return out

    def _at_rule(self, node, parents: list[str] | None) -> list[str]:
        keyword = node.lower_at_keyword
        prelude = tinycss2.serialize(node.prelude).strip()
        if keyword == "layer":
            if node.content is None:
                return [f"@layer {prelude};"]
            inner = self._rules(_block(node), parents)
            return [f"@layer {prelude}{{", *inner, "}"] if inner else []
        if keyword == "media":
            return self._rules(_block(node), parents) if media_matches(prelude) else []
        if keyword == "supports":
            return self._rules(_block(node), parents) if _supports(prelude) else []
        if keyword == "property":
            self._register(prelude, _block(node))
            return []
        if keyword == "font-face" and "data:" not in tinycss2.serialize(node.content or []):
            return []  # an export has no address, so its other fonts cannot be loaded
        if keyword in ("font-face", "page", "counter-style"):
            return [f"@{keyword} {prelude}{{{tinycss2.serialize(node.content or [])}}}"]
        return []  # @keyframes, @container, @import, @charset

    def _register(self, name: str, nodes: list) -> None:
        values = {n.lower_name: tinycss2.serialize(n.value).strip() for n in nodes if n.type == "declaration"}
        if values.get("inherits") == "false":
            self.registered[name] = values.get("initial-value")

    def _registered_defaults(self, body: str) -> str:
        """Give every element the initial values that ``@property`` would give it."""

        read = _variables_read(body)
        defaults = [f"{name}:{value or _UNSET}" for name, value in self.registered.items() if name in read]
        if not defaults:
            return ""
        return f"@layer properties{{*,::before,::after{{{';'.join(defaults)}}}}}\n"

    @staticmethod
    def _drop_unread_variables(css: str) -> str:
        """Leave out Tailwind's own variables that nothing reads; they cost render time."""

        while True:
            read = _variables_read(css)
            shorter = re.sub(
                r"(?<=[{;])(--tw-[\w-]+):[^;{}]*(;|(?=\}))",
                lambda m, read=read: m.group(0) if m.group(1) in read else "",
                css,
            )
            if shorter == css:
                return re.sub(r"^[^@\n][^{}\n]*\{\}\n", "", css, flags=re.M)
            css = shorter

    # -- declarations --------------------------------------------------------------------

    def declarations(self, nodes: Iterable) -> list[str]:
        out: list[str] = []
        for node in nodes:
            if node.type != "declaration":
                continue
            for name, value in self._declaration(node.name, node.value):
                out.append(f"{name}:{value}{'!important' if node.important else ''}")
        return out

    def _declaration(self, name: str, tokens: list) -> list[tuple[str, str]]:
        custom = name.startswith("--")
        if not custom:
            name = name.lower()
            if _IGNORED_PROPERTIES.fullmatch(name):
                return []
        if name in _SHADOW_VARIABLES:
            return []
        value = self._value(tokens)
        if value is None:
            logger.debug("skipped CSS declaration: %s", name)
            return []
        if custom:
            if value == "initial":
                value = _UNSET
            if "tracking" in name:
                value = _letter_spacing(value)
            tints = [(_tint_name(name, p), self._tint(tokens, p)) for p in sorted(self.tints.get(name, ()))]
            return [(name, value), *((n, v) for n, v in tints if v)]
        if name == "position" and value == "sticky":
            return [(name, "relative")]  # what it is on a page that never scrolls
        if name == "letter-spacing":
            return [(name, _letter_spacing(value))]
        if name == "box-shadow":
            value = _sharp_shadows(value)
            return [(name, value)] if value else []
        if name in ("translate", "rotate", "scale"):
            if value == "none":
                return []
            return [("transform", f"{name}({', '.join(_top_level_parts(tokens, self._value))})")]
        return [(name, value)]

    def _value(self, tokens: list) -> str | None:
        """Serialize a value; None when it has something that cannot be worked out."""

        out: list[str] = []
        for token in tokens:
            if token.type == "dimension" and token.lower_unit in _WINDOW_UNITS:
                out.append(f"{token.value * _WINDOW_UNITS[token.lower_unit]:g}px")
            elif token.type == "function":
                if token.lower_name == "color-mix":
                    inner = self._color_mix(token.arguments)
                    if inner is None:
                        return None
                    out.append(inner)
                else:
                    inner = self._value(token.arguments)
                    if inner is None:
                        return None
                    fixed = _clamped(inner) if token.lower_name == "clamp" else None
                    out.append(fixed or f"{token.name}({inner})")
            elif token.type == "() block":
                inner = self._value(token.content)
                if inner is None:
                    return None
                out.append(f"({inner})")
            else:
                out.append(token.serialize())
        return "".join(out).strip()

    # -- colours -------------------------------------------------------------------------
    #
    # Tailwind writes "this colour at 60%" as color-mix(in oklab, var(--c) 60%, transparent).
    # --c can differ per theme, so it is not worked out here: every place that sets --c also
    # sets --c--60, the same colour at 60%, and the mix becomes var(--c--60).

    def _collect_tints(self, nodes: Iterable) -> None:
        links: dict[str, set[str]] = {}

        def visit(nodes: Iterable) -> None:
            for node in nodes:
                if node.type in ("qualified-rule", "at-rule") and node.content:
                    if node.type == "at-rule" and node.lower_at_keyword in ("font-face", "property", "keyframes"):
                        continue
                    visit(_block(node))
                elif node.type == "declaration":
                    if node.name.startswith("--"):
                        target = _single_variable(node.value)
                        if target:
                            links.setdefault(node.name, set()).add(target)
                    mixes(node.value)

        def mixes(tokens: Iterable) -> None:
            for token in tokens:
                if token.type != "function":
                    continue
                mix = _mix_with_transparent(token) if token.lower_name == "color-mix" else None
                if mix and (name := _single_variable(mix[0])):
                    self.tints.setdefault(name, set()).add(mix[1])
                mixes(token.arguments)

        visit(nodes)
        queue = [(name, percentage) for name, found in self.tints.items() for percentage in found]
        while queue:
            name, percentage = queue.pop()
            for target in links.get(name, ()):
                if percentage not in self.tints.setdefault(target, set()):
                    self.tints[target].add(percentage)
                    queue.append((target, percentage))

    def _color_mix(self, arguments: list) -> str | None:
        mix = _mix_with_transparent(arguments)
        if mix is None:
            return None
        name = _single_variable(mix[0])
        if name:
            return f"var({_tint_name(name, mix[1])})"
        return self._tint(mix[0], mix[1])

    @staticmethod
    def _tint(color_tokens: list, percentage: str) -> str | None:
        """Return the colour with its opacity multiplied by ``percentage``."""

        name = _single_variable(color_tokens)
        if name:
            return f"var({_tint_name(name, percentage)})"
        text = tinycss2.serialize(color_tokens).strip()
        color = parse_color(text)
        if color is None:
            return None
        if color == "currentcolor":
            return "currentcolor"
        red, green, blue = (round(max(0, min(1, c)) * 255) for c in color.to("srgb").coordinates)
        return f"rgba({red},{green},{blue},{color.alpha * float(percentage) / 100:.3g})"


# -- selectors ---------------------------------------------------------------------------


def _selectors(prelude: list, parents: list[str] | None) -> list[str]:
    """Return the selectors of a rule that WeasyPrint can use, written out in full."""

    found: list[str] = []
    for tokens in _split_on_comma(prelude):
        if _needs_interaction(tokens):
            continue
        if parents is None:
            candidates = [tinycss2.serialize(tokens).strip()]
        elif _has_ampersand(tokens):
            candidates = [_replace_ampersand(tokens, parent).strip() for parent in parents]
        else:
            candidates = [f"{parent} {tinycss2.serialize(tokens).strip()}" for parent in parents]
        found.extend(candidate for candidate in candidates if _is_known(candidate))
    return found


def _is_known(selector: str) -> bool:
    try:
        compiled = cssselect2.compile_selector_list(selector)
    except cssselect2.SelectorError:
        return False
    return all(item.pseudo_element in _PSEUDO_ELEMENTS for item in compiled)


def _needs_interaction(tokens: list) -> bool:
    """Whether the selector only matches something under a pointer, focused, and so on."""

    for before, token in zip([None, *tokens], tokens, strict=False):
        after_colon = before is not None and before == ":"
        if token.type == "ident" and after_colon and token.lower_value in _INTERACTIVE:
            return True
        if token.type == "function" and after_colon and token.lower_name in ("is", "where"):
            if all(_needs_interaction(part) for part in _split_on_comma(token.arguments)):
                return True
    return False


def _has_ampersand(tokens: Iterable) -> bool:
    return any(
        token == "&" or _has_ampersand(getattr(token, "arguments", None) or getattr(token, "content", None) or ())
        for token in tokens
        if token.type in ("literal", "function", "[] block", "() block")
    )


def _replace_ampersand(tokens: Iterable, parent: str) -> str:
    out: list[str] = []
    for token in tokens:
        if token == "&":
            out.append(parent)
        elif token.type == "function":
            out.append(f"{token.name}({_replace_ampersand(token.arguments, parent)})")
        else:
            out.append(token.serialize())
    return "".join(out)


# -- conditions --------------------------------------------------------------------------


def media_matches(query: str) -> bool:
    """Evaluate a media query for a printed 1280 x 800 px window."""

    return any(_media_query(part.strip().lower()) for part in query.split(","))


def _media_query(query: str) -> bool:
    if query.startswith("not "):
        return not _media_query(query[4:])
    query = query.removeprefix("only ")
    return all(_media_feature(part.strip()) for part in re.split(r"\s+and\s+", query))


def _media_feature(feature: str) -> bool:
    if not feature.startswith("("):
        return feature in ("all", "print")  # Chromium also printed with print rules
    text = feature.strip("() ")
    if match := re.fullmatch(r"(min|max)-(width|height)\s*:\s*(\S+)", text):
        actual, limit = _window(match[2]), _pixels(match[3])
        return actual >= limit if match[1] == "min" else actual <= limit
    if match := re.fullmatch(r"(width|height)\s*(<=|>=|<|>|=)\s*(\S+)", text):
        return _compare(_window(match[1]), match[2], _pixels(match[3]))
    if match := re.fullmatch(r"(\S+)\s*(<=|<)\s*(width|height)\s*(<=|<)\s*(\S+)", text):
        actual = _window(match[3])
        return _compare(_pixels(match[1]), match[2], actual) and _compare(actual, match[4], _pixels(match[5]))
    return re.sub(r"\s", "", text) in {
        "hover:hover", "hover", "pointer:fine", "orientation:landscape",
        "prefers-color-scheme:light", "prefers-reduced-motion:no-preference",
    }  # fmt: skip


def _window(axis: str) -> float:
    return WINDOW_WIDTH if axis == "width" else WINDOW_HEIGHT


def _compare(left: float, operator: str, right: float) -> bool:
    return {
        "<": left < right, "<=": left <= right, ">": left > right, ">=": left >= right, "=": left == right,
    }[operator]  # fmt: skip


def _pixels(length: str) -> float:
    match = re.fullmatch(r"([\d.]+)(px|rem|em)?", length)
    if not match:
        return float("nan")  # every comparison is false
    return float(match[1]) * (16 if match[2] in ("rem", "em") else 1)


def _supports(condition: str) -> bool:
    """Choose the branch for current browsers; the only others are for old Firefox/Safari."""

    return "-moz-orient" not in condition


# -- values ------------------------------------------------------------------------------


def _letter_spacing(value: str) -> str:
    """Keep 0.1em just below a tenth: from there PDF readers see a space between letters."""

    return ".096em" if re.fullmatch(r"0?\.10*em", value) else value


def _clamped(arguments: str) -> str | None:
    """Work out clamp() when all three lengths are known, now that vw and vh are."""

    lengths = [_pixels(part.strip()) for part in arguments.split(",")]
    if len(lengths) != 3 or any(math.isnan(length) for length in lengths):
        return None
    smallest, preferred, largest = lengths
    return f"{max(smallest, min(preferred, largest)):g}px"


def _sharp_shadows(value: str) -> str:
    """Keep Tailwind's ring variables and shadows without blur."""

    if "var(--tw-" in value:
        return value
    kept = []
    for shadow in re.split(r",(?![^(]*\))", value):
        lengths = re.findall(r"(?<![\w#.])-?[\d.]+(?:px|r?em)?(?![\w%(])", re.sub(r"\w+\([^)]*\)|#\w+", "", shadow))
        if len(lengths) < 3 or float(re.sub(r"[a-z]+", "", lengths[2]) or 0) != 0 or "var(" in shadow:
            continue
        kept.append(shadow.strip())
    return ",".join(kept)


def _top_level_parts(tokens: list, serialize) -> list[str]:
    return [text for t in tokens if t.type not in ("whitespace", "comment") and (text := serialize([t]))]


def _mix_with_transparent(token_or_arguments) -> tuple[list, str] | None:
    """Split ``color-mix(in ..., COLOUR 60%, transparent)`` into (COLOUR, "60")."""

    arguments = getattr(token_or_arguments, "arguments", token_or_arguments)
    parts = _split_on_comma(arguments)
    if len(parts) != 3 or tinycss2.serialize(parts[2]).strip().lower() != "transparent":
        return None
    color = [t for t in parts[1] if t.type not in ("whitespace", "comment")]
    if len(color) < 2 or color[-1].type != "percentage":
        return None
    return color[:-1], f"{color[-1].value:g}"


def _tint_name(name: str, percentage: str) -> str:
    return f"{name}--{percentage.replace('.', '_')}"


def _single_variable(tokens: list) -> str | None:
    """Return the name when the value is exactly ``var(--name)``."""

    tokens = [t for t in tokens if t.type not in ("whitespace", "comment")]
    if len(tokens) == 1 and tokens[0].type == "function" and tokens[0].lower_name == "var":
        arguments = [t for t in tokens[0].arguments if t.type not in ("whitespace", "comment")]
        if len(arguments) == 1:
            return arguments[0].value
    return None


def _variables_read(css: str) -> set[str]:
    return set(re.findall(r"var\(\s*(--[\w-]+)", css))


def _split_on_comma(tokens: Iterable) -> list[list]:
    parts: list[list] = [[]]
    for token in tokens:
        if token == ",":
            parts.append([])
        else:
            parts[-1].append(token)
    return parts


def _block(node) -> list:
    return tinycss2.parse_blocks_contents(node.content or [], skip_comments=True, skip_whitespace=True)


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit("usage: python -m scaffold.core.pdf.css SOURCE TARGET")
    write_adapted(Path(sys.argv[1]), Path(sys.argv[2]))
