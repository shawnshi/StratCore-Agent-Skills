#!/usr/bin/env python3
"""
Lightweight Slide Markdown Extractor & Placeholder Scanner for tool-web-slide (v4.0).
Counterpart to `slide_text.py`: strips inline CSS/JS, HUD chrome, and Base64 media payloads from compiled
standalone/bundle HTML decks (or raw slide fragments), outputting clean per-slide Markdown (<1% token cost).
"""

from __future__ import annotations
import argparse
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import sys
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _deck_dom  # noqa: E402

PLACEHOLDER_RE = re.compile(
    r"(?:\bx{3,}\b|lorem|ipsum|\bTODO\b|\bTBD\b|\[insert|\[插入|\[待填|待补充|其余页面省略|同上省略|Slides?\s+\d+\s*-\s*\d+\s*omitted)",
    re.IGNORECASE,
)
WHITESPACE_RE = _deck_dom.WHITESPACE_RE
VOID_HTML_TAGS = _deck_dom.VOID_HTML_TAGS
INLINE_PHRASING_TAGS = {"b", "strong", "i", "em", "span", "code", "mark", "sup", "sub", "small", "u", "s", "abbr", "cite", "q"}

clean_ws = _deck_dom.clean_ws


class SlideTextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.deck_title = ""
        self.footer_org = ""
        self.deck_attrs: dict[str, str] = {}
        self.slides: list[dict[str, Any]] = []

        self._in_title = False
        self._skip_depth = 0
        self._in_slide = False
        self._slide_depth = 0
        self._in_footer = False
        self._footer_depth = 0
        self._in_svg = 0
        self._in_table = 0
        self._in_row = False
        self._in_cell = False
        self._cur_tag_stack: list[str] = []
        self._cur_slide: dict[str, Any] | None = None
        self._table_stack: list[tuple[list[list[str]], list[str], list[str], bool, bool]] = []
        self._cur_row: list[str] = []
        self._cur_cell_chunks: list[str] = []
        self._cur_block_chunks: list[str] = []
        self._cur_block_kind: str = ""
        self._cur_block_depth: int = 0
        self._cur_svg_chunks: list[str] = []
        self._in_svg_text = False

    def _flush_block(self) -> None:
        if self._cur_slide is None or not self._cur_block_chunks:
            self._cur_block_chunks = []
            self._cur_block_kind = ""
            return
        txt = clean_ws("".join(self._cur_block_chunks))
        self._cur_block_chunks = []
        kind = self._cur_block_kind
        self._cur_block_kind = ""
        if not txt:
            return
        if kind == "h1":
            if txt not in self._cur_slide["all_titles"]:
                self._cur_slide["all_titles"].append(txt)
            self._cur_slide["title"] = txt
        elif kind == "eyebrow":
            if txt not in self._cur_slide["eyebrows"]:
                self._cur_slide["eyebrows"].append(txt)
        elif kind == "source":
            if txt not in self._cur_slide["sources"]:
                self._cur_slide["sources"].append(txt)
        elif kind == "li":
            self._cur_slide["blocks"].append(f"- {txt}")
        elif kind in ("h2", "h3"):
            self._cur_slide["blocks"].append(f"### {txt}")
        else:
            if not self._cur_slide["blocks"] or self._cur_slide["blocks"][-1] != txt:
                self._cur_slide["blocks"].append(txt)

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        tag_l = tag.lower()
        attr_map = {k.lower(): (v if v is not None else "") for k, v in attrs}
        classes = set(attr_map.get("class", "").split())

        if tag_l == "html":
            for k in ("lang", "data-theme", "data-theme-mode", "data-aspect"):
                if k in attr_map:
                    self.deck_attrs[k] = attr_map[k]
        elif tag_l == "title" and not self._in_slide and self._in_svg == 0 and self._skip_depth == 0:
            self._in_title = True

        if tag_l in ("style", "script", "defs", "template", "noscript"):
            self._skip_depth += 1
            return
        if self._skip_depth > 0:
            if tag_l not in VOID_HTML_TAGS:
                self._skip_depth += 1
            return

        if tag_l == "section" and "slide" in classes and "is-print-clone" not in classes and not self._in_slide:
            self._in_slide = True
            self._slide_depth = 1
            self._in_footer = False
            self._footer_depth = 0
            self._cur_block_kind = ""
            self._cur_block_depth = 0
            self._table_stack = []
            self._cur_slide = {
                "number": len(self.slides) + 1,
                "id": attr_map.get("data-slide-id", ""),
                "layout": attr_map.get("data-layout", ""),
                "role": attr_map.get("data-page-role", "content"),
                "chapter": attr_map.get("data-chapter", ""),
                "time": attr_map.get("data-time", ""),
                "evidence": attr_map.get("data-evidence", ""),
                "notes": attr_map.get("data-notes", "").strip(),
                "title": "",
                "all_titles": [],
                "eyebrows": [],
                "blocks": [],
                "tables": [],
                "svg_texts": [],
                "images": [],
                "sources": [],
            }
            return
        elif tag_l == "section" and self._in_slide:
            self._slide_depth += 1

        if not self._in_slide or self._cur_slide is None:
            return

        if tag_l == "img":
            alt = clean_ws(attr_map.get("alt", ""))
            if alt:
                self._cur_slide["images"].append(alt)
            return
        if tag_l in VOID_HTML_TAGS:
            if tag_l in ("br", "hr"):
                if self._in_table > 0 and self._in_cell:
                    self._cur_cell_chunks.append(" ")
                elif self._cur_block_kind:
                    self._cur_block_chunks.append(" ")
            return

        self._cur_tag_stack.append(tag_l)

        if tag_l == "svg":
            self._flush_block()
            self._in_svg += 1
            return

        if self._in_svg > 0:
            if tag_l == "text":
                self._cur_svg_chunks = []
                self._in_svg_text = True
            elif tag_l == "tspan" and self._cur_svg_chunks:
                self._cur_svg_chunks.append(" ")
            return

        if tag_l == "table":
            self._flush_block()
            if self._in_table > 0:
                self._table_stack.append((self._cur_slide["tables"][-1], self._cur_row, self._cur_cell_chunks, self._in_row, self._in_cell))
            self._in_table += 1
            self._in_row = False
            self._in_cell = False
            self._cur_row = []
            self._cur_cell_chunks = []
            self._cur_slide["tables"].append([])
            return
        if self._in_table > 0:
            if tag_l == "tr":
                self._in_row = True
                self._cur_row = []
            elif tag_l in ("th", "td"):
                self._in_cell = True
                self._cur_cell_chunks = []
            elif tag_l not in INLINE_PHRASING_TAGS and self._in_cell and self._cur_cell_chunks:
                self._cur_cell_chunks.append(" ")
            return

        if "slide-num" in classes:
            self._skip_depth = 1
            return

        if tag_l == "footer" and not self._in_footer:
            self._flush_block()
            self._in_footer = True
            self._footer_depth = 1
            return

        if self._in_footer:
            self._footer_depth += 1
            if "source-note" in classes:
                self._flush_block()
                self._cur_block_kind = "source"
                self._cur_block_depth = 1
            elif self._cur_block_kind == "source":
                self._cur_block_depth += 1
            return

        if tag_l == "h1":
            self._flush_block()
            self._cur_block_kind = "h1"
            self._cur_block_depth = 1
        elif "eyebrow-pill" in classes or "eyebrow-rule" in classes or "kicker-rule" in classes or "c-reveal-kicker" in classes:
            self._flush_block()
            self._cur_block_kind = "eyebrow"
            self._cur_block_depth = 1
        elif "source-note" in classes:
            self._flush_block()
            self._cur_block_kind = "source"
            self._cur_block_depth = 1
        elif tag_l in ("h2", "h3", "li", "p") and self._cur_block_kind not in ("eyebrow", "source"):
            self._flush_block()
            self._cur_block_kind = tag_l
            self._cur_block_depth = 1
        elif tag_l == "div" and classes & {
            "kpi-value", "kpi-label", "kpi-sub", "c-kpi-value", "c-kpi-label", "c-delta-pill",
            "c-hammer-mega", "c-metric-hammer", "c-metric-hammer-sm", "item-title", "item-desc",
            "bento-cell", "c-demo-step", "card-title", "card-body",
            "c-governing-sub", "c-pillar-title", "c-pillar-body", "c-proof-banner",
        } and self._cur_block_kind not in ("eyebrow", "source"):
            self._flush_block()
            self._cur_block_kind = "div"
            self._cur_block_depth = 1
        elif tag_l not in INLINE_PHRASING_TAGS and self._cur_block_depth == 0 and self._cur_block_kind:
            self._flush_block()
        elif self._cur_block_kind:
            self._cur_block_depth += 1

    def handle_endtag(self, tag: str) -> None:
        tag_l = tag.lower()
        if tag_l in VOID_HTML_TAGS:
            return
        if self._in_title and tag_l == "title":
            self._in_title = False
            return

        if self._skip_depth > 0:
            self._skip_depth -= 1
            return

        if not self._in_slide or self._cur_slide is None:
            return

        if tag_l == "section":
            self._slide_depth -= 1
            if self._slide_depth <= 0:
                self._flush_block()
                self.slides.append(self._cur_slide)
                self._cur_slide = None
                self._in_slide = False
                self._in_svg = 0
                self._in_table = 0
                self._in_footer = False
                self._table_stack = []
                return

        if self._in_svg > 0:
            if tag_l == "text":
                stxt = clean_ws("".join(self._cur_svg_chunks))
                self._cur_svg_chunks = []
                self._in_svg_text = False
                if stxt and stxt not in self._cur_slide["svg_texts"]:
                    self._cur_slide["svg_texts"].append(stxt)
            elif tag_l == "svg":
                self._in_svg -= 1
            if self._cur_tag_stack:
                self._cur_tag_stack.pop()
            return

        if self._in_table > 0:
            if tag_l in ("th", "td") and self._in_cell:
                self._cur_row.append(clean_ws("".join(self._cur_cell_chunks)))
                self._cur_cell_chunks = []
                self._in_cell = False
            elif tag_l == "tr" and self._in_row:
                if any(self._cur_row) and self._cur_slide["tables"]:
                    self._cur_slide["tables"][-1].append(self._cur_row)
                self._cur_row = []
                self._in_row = False
            elif tag_l == "table":
                self._in_table -= 1
                if self._table_stack:
                    _, prev_row, prev_cell, prev_in_row, prev_in_cell = self._table_stack.pop()
                    self._cur_row = prev_row
                    self._cur_cell_chunks = prev_cell
                    self._in_row = prev_in_row
                    self._in_cell = prev_in_cell
            if self._cur_tag_stack:
                self._cur_tag_stack.pop()
            return

        if self._in_footer:
            if self._cur_block_kind == "source" and self._cur_block_depth > 0:
                self._cur_block_depth -= 1
                if self._cur_block_depth == 0:
                    self._flush_block()
            self._footer_depth -= 1
            if self._footer_depth == 0:
                self._flush_block()
                self._in_footer = False
            if self._cur_tag_stack:
                self._cur_tag_stack.pop()
            return

        if self._cur_block_kind and self._cur_block_depth > 0:
            self._cur_block_depth -= 1
            if self._cur_block_depth == 0:
                self._flush_block()
        elif tag_l in ("footer", "header"):
            self._flush_block()
        elif tag_l not in INLINE_PHRASING_TAGS and self._cur_block_kind:
            self._flush_block()

        if self._cur_tag_stack:
            self._cur_tag_stack.pop()

    def handle_data(self, data: str) -> None:
        if self._in_title:
            self.deck_title += data
            return
        if self._skip_depth > 0 or not self._in_slide or self._cur_slide is None:
            return
        if self._in_svg > 0:
            if self._in_svg_text:
                self._cur_svg_chunks.append(data)
            return
        if self._in_table > 0:
            if self._in_cell:
                self._cur_cell_chunks.append(data)
            return
        if self._in_footer:
            if self._cur_block_kind == "source":
                self._cur_block_chunks.append(data)
            else:
                txt = clean_ws(data)
                if txt and not self.footer_org:
                    self.footer_org = txt
            return
        if not self._cur_block_kind:
            if clean_ws(data):
                self._cur_block_kind = "div"
                self._cur_block_depth = 0
        if self._cur_block_kind:
            self._cur_block_chunks.append(data)

    def finalize(self) -> None:
        if self._in_slide and self._cur_slide is not None:
            self._flush_block()
            self.slides.append(self._cur_slide)
            self._cur_slide = None
            self._in_slide = False


def format_markdown(extractor: SlideTextExtractor, include_notes: bool = True) -> str:
    lines: list[str] = []
    if extractor.deck_title.strip():
        lines.append(f"<!-- Deck: {clean_ws(extractor.deck_title)} | Slides: {len(extractor.slides)} -->")
        lines.append("")

    def _md_cell(c: str) -> str:
        return clean_ws(c).replace("|", "\\|")

    for sl in extractor.slides:
        lines.append(
            f"<!-- Slide number: {sl['number']} | id: {sl['id']} | layout: {sl['layout']} | role: {sl['role']} | time: {sl['time']} -->"
        )
        for eb in sl["eyebrows"]:
            lines.append(f"[{eb}]")
        if sl["title"]:
            lines.append(f"# {sl['title']}")
        for blk in sl["blocks"]:
            lines.append(blk)
        for tbl in sl["tables"]:
            if not tbl:
                continue
            width = max(len(r) for r in tbl)
            padded = [[_md_cell(c) for c in r] + [""] * (width - len(r)) for r in tbl]
            lines.append("| " + " | ".join(padded[0]) + " |")
            lines.append("| " + " | ".join(["---"] * width) + " |")
            for row in padded[1:]:
                lines.append("| " + " | ".join(row) + " |")
        if sl["svg_texts"]:
            lines.append(f"[SVG Labels]: {' · '.join(sl['svg_texts'][:24])}")
        for img_alt in sl["images"]:
            lines.append(f"[Image Alt]: {img_alt}")
        for src in sl["sources"]:
            lines.append(f"[Source]: {src}")
        if include_notes and sl["notes"]:
            notes_single = sl["notes"].replace("\r\n", "\n").replace("\r", "\n").replace("\n", " / ")
            lines.append(f"> Notes: {notes_single}")
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def scan_placeholders(extractor: SlideTextExtractor) -> list[str]:
    hits: list[str] = []
    title_m = PLACEHOLDER_RE.search(extractor.deck_title)
    if title_m:
        hits.append(f"Deck [title] leftover placeholder: {title_m.group(0)!r}")
    for sl in extractor.slides:
        sid = sl["id"] or f"slide-{sl['number']:02d}"
        all_h1 = " ".join(sl.get("all_titles") or ([sl["title"]] if sl["title"] else []))
        haystacks = [
            ("title", all_h1),
            ("eyebrow", " ".join(sl["eyebrows"])),
            ("body", " ".join(sl["blocks"])),
            ("table", " ".join(" ".join(r) for t in sl["tables"] for r in t)),
            ("svg", " ".join(sl["svg_texts"])),
            ("image", " ".join(sl["images"])),
            ("source", " ".join(sl["sources"])),
            ("notes", sl["notes"]),
        ]
        for field_name, text in haystacks:
            m = PLACEHOLDER_RE.search(text)
            if m:
                hits.append(f"Slide {sl['number']:02d} ({sid}) [{field_name}] leftover placeholder: {m.group(0)!r}")
    return hits


def extract_deck(html_path: Path) -> SlideTextExtractor:
    ext = SlideTextExtractor()
    ext.feed(html_path.read_text(encoding="utf-8-sig"))
    ext.close()
    ext.finalize()
    return ext


def main() -> None:
    parser = argparse.ArgumentParser(description="Extract low-token Markdown or JSON text from a Web-Slide HTML deck.")
    parser.add_argument("html_file", help="Path to compiled standalone/bundle HTML deck or slide fragments.")
    parser.add_argument("--json", action="store_true", help="Emit structured JSON instead of Markdown.")
    parser.add_argument("--no-notes", action="store_true", help="Omit speaker notes from Markdown output.")
    parser.add_argument(
        "--check-placeholders",
        action="store_true",
        help="Scan all slide titles, body text, tables, SVGs, and notes for leftover TODO/lorem/placeholder tokens (exit 1 if found).",
    )
    args = parser.parse_args()
    for stream in (sys.stdout, sys.stderr):
        reconf = getattr(stream, "reconfigure", None)
        if callable(reconf):
            try:
                reconf(encoding="utf-8", errors="replace")
            except Exception:
                pass

    html_path = Path(args.html_file).resolve()
    ext = extract_deck(html_path)

    if args.check_placeholders:
        hits = scan_placeholders(ext)
        if hits:
            print(f"[CONTENT QA FAIL] {html_path.name}: {len(hits)} leftover placeholder(s) detected:", file=sys.stderr)
            for h in hits:
                print(f"  - {h}", file=sys.stderr)
            sys.exit(1)
        print(f"[CONTENT QA PASS] {html_path.name} ({len(ext.slides)} slides): zero leftover placeholders.")
        return

    if args.json:
        payload = {
            "title": clean_ws(ext.deck_title),
            "attributes": ext.deck_attrs,
            "slideCount": len(ext.slides),
            "slides": ext.slides,
        }
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        sys.stdout.write(format_markdown(ext, include_notes=not args.no_notes))


if __name__ == "__main__":
    main()
