#!/usr/bin/env python3
"""
Shared HTML Slide DOM Primitives & Optical Text Estimators for tool-web-slide (v4.0).

Eliminates duplicated `HTMLParser` boilerplate across `unpack_deck.py`, `audit_deck.py`,
`build_standalone.py`, and `deck_text.py`.
"""

from __future__ import annotations
import hashlib
from html.parser import HTMLParser
import re

VOID_HTML_TAGS = {
    "area", "base", "br", "col", "embed", "hr", "img",
    "input", "link", "meta", "param", "source", "track", "wbr",
}
WHITESPACE_RE = re.compile(r"\s+")
CJK_RE = re.compile(r"[\u2E80-\u9FFF\uF900-\uFAFF\uFF00-\uFFEF]")
WIDE_UPPER_SET = set("MW@%&")
NARROW_ASCII_SET = set("IJLijlfrt1.,:;'/|()[] ")


def clean_ws(text: str) -> str:
    return WHITESPACE_RE.sub(" ", text).strip()


def estimate_optical_units(plain_text: str, safety_slack: float = 1.08) -> float:
    """Estimate optical width in CJK-character equivalents across mixed CJK + Uppercase/Lowercase Latin strings."""
    total = 0.0
    for ch in plain_text:
        if CJK_RE.match(ch):
            total += 1.00
        elif ch in WIDE_UPPER_SET:
            total += 0.86
        elif "A" <= ch <= "Z":
            total += 0.76
        elif ch in NARROW_ASCII_SET:
            total += 0.34
        else:
            total += 0.56
    return total * safety_slack


def _line_col_offsets(text: str) -> list[int]:
    offs = [0]
    for ln in text.splitlines(keepends=True):
        offs.append(offs[-1] + len(ln))
    return offs


class _SlideSectionSpanParser(HTMLParser):
    """Attribute-, comment-, script/style-, and nested-`<section>`-safe balanced slide locator."""

    def __init__(self, text: str) -> None:
        super().__init__(convert_charrefs=False)
        self._text = text
        self._line_offs = _line_col_offsets(text)
        self.spans: list[tuple[str, int, int]] = []
        self._active_start: int | None = None
        self._active_sid: str = ""
        self._depth = 0
        self._in_raw_text = ""

    def _offset(self) -> int:
        line, col = self.getpos()
        if 1 <= line <= len(self._line_offs):
            return self._line_offs[line - 1] + col
        return len(self._text)

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        tag_l = tag.lower()
        if self._in_raw_text:
            return
        if tag_l in ("script", "style"):
            self._in_raw_text = tag_l
            return
        if tag_l != "section":
            return
        attr_map = {k.lower(): (v or "") for k, v in attrs}
        classes = set(attr_map.get("class", "").split())
        if self._active_start is None:
            if "slide" in classes and "is-print-clone" not in classes:
                self._active_start = self._offset()
                self._active_sid = attr_map.get("data-slide-id", "")
                self._depth = 1
        else:
            self._depth += 1

    def handle_endtag(self, tag: str) -> None:
        tag_l = tag.lower()
        if self._in_raw_text:
            if tag_l == self._in_raw_text:
                self._in_raw_text = ""
            return
        if tag_l == "section" and self._active_start is not None:
            self._depth -= 1
            if self._depth <= 0:
                end_pos = self._text.find(">", self._offset())
                end_idx = (end_pos + 1) if end_pos != -1 else self._offset()
                self.spans.append((self._active_sid, self._active_start, end_idx))
                self._active_start = None
                self._active_sid = ""
                self._depth = 0


def extract_slide_spans(html_text: str, require_id: bool = False) -> list[tuple[str, int, int]]:
    parser = _SlideSectionSpanParser(html_text)
    parser.feed(html_text)
    parser.close()
    if parser._active_start is not None:
        parser.spans.append((parser._active_sid, parser._active_start, len(html_text)))
    if require_id:
        return [(sid, s, e) for sid, s, e in parser.spans if sid]
    return parser.spans


def extract_slide_sections(html_text: str) -> list[str]:
    return [html_text[s:e] for _sid, s, e in extract_slide_spans(html_text, require_id=False)]


def extract_slide_hashes(html_text: str) -> dict[str, str]:
    """Compute normalized SHA256 digest per `data-slide-id` (ignoring slide-num footer counter changes)."""
    num_re = re.compile(
        r'(<span\b[^>]*class=["\'][^"\']*\bslide-num\b[^"\']*["\'][^>]*>).*?(</span>)',
        re.IGNORECASE | re.DOTALL,
    )
    hashes: dict[str, str] = {}
    for sid, st, en in extract_slide_spans(html_text, require_id=True):
        sec = html_text[st:en]
        norm = re.sub(r"\s+", " ", num_re.sub(r"\1NN/TT\2", sec)).strip()
        hashes[sid] = hashlib.sha256(norm.encode("utf-8")).hexdigest()
    return hashes


class _HeadMetaParser(HTMLParser):
    """Extract `<html ...>` attrs and non-SVG `<title>` text without matching inside comments or SVG."""

    def __init__(self) -> None:
        super().__init__()
        self.html_attrs: dict[str, str] = {}
        self.title: str = ""
        self._in_svg = 0
        self._in_head_title = False
        self._got_title = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        tl = tag.lower()
        if tl == "html" and not self.html_attrs:
            self.html_attrs = {k: (v if v is not None else "") for k, v in attrs}
        elif tl == "svg":
            self._in_svg += 1
        elif tl == "title" and self._in_svg == 0 and not self._got_title:
            self._in_head_title = True

    def handle_endtag(self, tag: str) -> None:
        tl = tag.lower()
        if tl == "svg" and self._in_svg > 0:
            self._in_svg -= 1
        elif tl == "title" and self._in_head_title:
            self._in_head_title = False
            self._got_title = True

    def handle_data(self, data: str) -> None:
        if self._in_head_title:
            self.title += data


def extract_head_meta(html_text: str) -> tuple[dict[str, str], str]:
    p = _HeadMetaParser()
    p.feed(html_text)
    p.close()
    return p.html_attrs, p.title.strip()
