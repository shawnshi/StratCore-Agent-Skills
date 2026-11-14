#!/usr/bin/env python3
"""
Static Contract, Deterministic Density/Geometry Gate, MWG 1.0 Platform Gate & Six-Pillar Keynote Auditor (v3.1).
Enhancements in v3.1 (GoogleChrome/modern-web-guidance v1.0 Deterministic Rules):
1. MWG-HTML-01: Enforces `<meta name="color-scheme">` declaration in `<head>` to prevent FOUC and theme native UI.
2. MWG-UI-01: Enforces native Top-Layer `<dialog id="notes-drawer" popover>` instead of legacy hidden `<div>`/`<aside>`.
3. MWG-A11Y-01: Blocks `aria-hidden="true"` on focusable interactive elements or their non-inert/non-hidden ancestors.
4. MWG-A11Y-02: Blocks positive `tabindex` values (> 0) that corrupt sequential keyboard navigation.
5. MWG-A11Y-03: Enforces accessible names on `<button>` controls (rejecting `title`-only icon buttons) and flags
   `aria-label` / `aria-labelledby` placed on generic `<div>` / `<span>` elements without a `role`.
6. MWG-A11Y-04: Enforces `alt` attributes on all `<img>` tags inside slides (`alt=""` for decorative, descriptive otherwise).
7. MWG-UI-02: Flags redundant `aria-controls` on `[data-tab-target]` tabs per MWG Tabbed Interfaces guidance.
"""

from __future__ import annotations
import argparse
from html.parser import HTMLParser
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
from typing import Any

SKILL_ROOT = Path(__file__).resolve().parent.parent

BANNED_CLASS_RE = re.compile(
    r"\b(?:text-white|text-black|bg-white|bg-black|text-slate-\d+|bg-slate-\d+|text-gray-\d+|bg-gray-\d+|border-slate-\d+)\b"
)
HARDCODED_COLOR_RE = re.compile(
    r"(?:#[0-9a-fA-F]{3,8}\b|\brgba?\s*\(|\bhsla?\s*\()", re.IGNORECASE
)
LAZY_PLACEHOLDER_RE = re.compile(r"(其余页面省略|同上省略|<!--\s*TODO|Slides?\s+\d+\s*-\s*\d+\s*omitted)", re.IGNORECASE)
CLICHE_CLOSING_RE = re.compile(r"(谢谢大家|感谢聆听|敬请批评指正|Thank\s+you\s+for\s+listening)", re.IGNORECASE)
SLIDE_ID_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
SVG_GRADIENT_VAR_RE = re.compile(r"var\(--surface-(?:card|elevated|highlight)-bg\)")
TOPIC_COLON_RE = re.compile(r"^[^：:]{2,9}[：:]")
CAUSAL_VERB_RE = re.compile(
    r"(驱动|倒逼|压缩|阻断|跃升|跃迁|重构|重塑|打通|锚定|释放|消除|突破|穿透|拉升|压降|收敛|转化|赋能|构建|转向|延伸|延展|实现|杜绝|根治|摒弃|对齐|践行|沉淀|护航|激活|加速|缩短|揭晓|回归|浓缩)"
)
ROSE_TOKEN_RE = re.compile(r"(?:\bis-rose\b|\bt-rose\b|\bswiss-left-rose\b|\bis-critical\b|--accent-rose)")
AMBER_TOKEN_RE = re.compile(r"(?:\bis-amber\b|\bt-amber\b|\bswiss-left-amber\b|--accent-amber|\bc-journal-badge\b|\bc-award-banner\b)")
INDIGO_TOKEN_RE = re.compile(r"(?:\bis-indigo\b|\bt-indigo\b|\bswiss-left-indigo\b|--accent-indigo)")
SECONDARY_TOKEN_RE = re.compile(r"(?:\bis-secondary\b|\bt-accent-sec\b|\bswiss-left-sec\b|--accent-secondary)")
ACCENT_TOKEN_RE = re.compile(r"(?:\bis-accent\b|\bt-accent\b|\bswiss-left\b|var\(--accent\))")
GLYPH_ARROW_ONLY_RE = re.compile(r"^[\s➔→➡⟶▶▷►]+$")

CJK_CHAR_RE = re.compile(r"[\u2E80-\u9FFF\uF900-\uFAFF]")
COL_SPAN_RE = re.compile(r"^col-span-(\d+)$")
GRID_COLS_RE = re.compile(r"^grid-cols-(\d+)$")

BOXED_CARD_CLASSES = {
    "surface-card", "surface-elevated", "surface-highlight",
    "c-pillar", "c-challenge-item", "c-solution-item", "c-kpi-card", "c-case-card", "bento-cell",
}
OPEN_CANVAS_CLASSES = {
    "stage-open", "surface-ghost",
    "c-open-row", "kn-open-row", "c-muted-item", "kn-muted-item",
    "c-pitch-bad", "c-pitch-good", "kn-pitch-bad", "kn-pitch-good",
    "c-sparkbar", "c-harvey", "c-multiplier-bar",
}
HAMMER_CLASSES = {
    "c-hammer-mega", "c-metric-hammer", "c-metric-hammer-sm", "c-quote-monument", "c-sec-numeral",
    "kn-hammer", "kn-hammer-sm", "kn-quote-stage", "kn-sec-num", "hero-display",
}
PIVOT_ROLES = {"pivot", "reveal", "breather", "summary"}
PIVOT_LAYOUTS = {"focus", "reveal", "billboard", "bento-summary"}
NARROW_MAXW_CLASSES = {"max-w-2xl", "max-w-3xl", "max-w-4xl", "max-w-5xl"}
BOLD_UTILITY_CLASSES = {"font-bold", "font-extrabold", "font-black"}
VOID_HTML_TAGS = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source", "track", "wbr"}


def parse_mmss_seconds(mmss: str) -> int:
    if not mmss:
        return 60
    parts = mmss.strip().split(":")
    if len(parts) == 2 and parts[0].isdigit() and parts[1].isdigit():
        return int(parts[0]) * 60 + int(parts[1])
    return 60


def load_valid_layouts() -> set[str]:
    layouts_file = SKILL_ROOT / "references/layouts.json"
    data = json.loads(layouts_file.read_text(encoding="utf-8"))
    return {item["id"] for item in data.get("layouts", [])}


def load_valid_icons() -> set[str]:
    icon_js = (SKILL_ROOT / "assets/icon-runtime.js").read_text(encoding="utf-8")
    keys = re.findall(r"^\s*['\"]?([a-z0-9-]+)['\"]?\s*:\s*\[\[", icon_js, flags=re.MULTILINE)
    return set(keys)


def load_defined_css_classes(html_text: str) -> set[str]:
    css_sources = re.findall(r"<style[^>]*>(.*?)</style>", html_text, flags=re.DOTALL | re.IGNORECASE)
    for css_name in ("core.css", "magazine.css", "winning.css"):
        p = SKILL_ROOT / "assets" / css_name
        if p.is_file():
            css_sources.append(p.read_text(encoding="utf-8"))
    joined = "\n".join(css_sources)
    raw_classes = re.findall(r"\.((?:[a-zA-Z0-9_-]|\\.)+)", joined)
    return {c.replace("\\", "") for c in raw_classes}


class DeckASTAuditor(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.slides: list[dict[str, Any]] = []
        self._in_slide = False
        self._slide_section_depth = 0
        self._in_svg = 0
        self._in_defs = 0
        self._in_svg_text = False
        self._in_h1 = False
        self._inactive_tab_depth = 0
        self._svg_viewbox: tuple[float, float, float, float] | None = None
        self._svg_container_px: float = 1700.0
        self._col_context_stack: list[tuple[str, float]] = []
        self._grid_cols_stack: list[tuple[str, int]] = []
        self._italic_depth = 0
        self._svg_heavy_weight_depth = 0
        self._bold_dom_depth = 0
        self._cur_slide: dict[str, Any] | None = None

        # MWG 1.0 Platform & Accessibility AST State
        self.has_deck = False
        self.has_hud = False
        self.has_notes_drawer = False
        self.notes_drawer_is_popover_dialog = False
        self.has_color_scheme_meta = False
        self._a11y_ancestors: list[dict[str, Any]] = []
        self._button_stack: list[dict[str, Any]] = []
        self.mwg_aria_hidden_focusables: list[tuple[str, str]] = []
        self.mwg_positive_tabindex: list[tuple[str, str]] = []
        self.mwg_nameless_buttons: list[tuple[str, str]] = []
        self.mwg_generic_aria_labels: list[tuple[str, str]] = []
        self.mwg_missing_img_alt: list[tuple[str, str]] = []
        self.mwg_tab_aria_controls: list[tuple[str, str]] = []

        self.lucide_icons: list[tuple[str, str]] = []
        self.inline_events: list[tuple[str, str]] = []
        self.svg_small_fonts: list[tuple[str, str]] = []
        self.svg_effective_small_fonts: list[tuple[str, str]] = []
        self.svg_cjk_heavy_weights: list[tuple[str, str]] = []
        self.svg_glyph_arrows: list[tuple[str, str]] = []
        self.cjk_faux_italics: list[tuple[str, str]] = []
        self.hardcoded_colors: list[tuple[str, str]] = []
        self.svg_invalid_fills: list[tuple[str, str]] = []
        self.svg_oob_coords: list[tuple[str, str]] = []
        self.banned_classes: list[tuple[str, str]] = []
        self.used_slide_classes: list[tuple[str, str]] = []

    def _current_container_width(self) -> float:
        if self._col_context_stack:
            return self._col_context_stack[-1][1]
        if self._grid_cols_stack:
            gcols = self._grid_cols_stack[-1][1]
            if gcols in (2, 3, 4):
                return (1740.0 / gcols) - 44.0
        return 1696.0

    def _current_sid(self) -> str:
        return (self._cur_slide["id"] or f"slide#{len(self.slides)+1}") if self._cur_slide else "global"

    def _is_inside_aria_hidden_without_inert(self) -> bool:
        aria_hidden = any(a["aria_hidden"] for a in self._a11y_ancestors)
        inert_or_hidden = any(a["inert_or_hidden"] for a in self._a11y_ancestors)
        return aria_hidden and not inert_or_hidden

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        tag_l = tag.lower()
        attr_map = {k.lower(): (v if v is not None else "") for k, v in attrs}
        el_id = attr_map.get("id", "")
        cls_str = attr_map.get("class", "")
        style_str = attr_map.get("style", "")
        classes = cls_str.split()
        sid_ctx = self._current_sid()

        if tag_l == "meta" and attr_map.get("name", "").lower() == "color-scheme" and attr_map.get("content", "").strip():
            self.has_color_scheme_meta = True

        if el_id == "deck":
            self.has_deck = True
        elif el_id == "hud":
            self.has_hud = True
        elif el_id == "notes-drawer":
            self.has_notes_drawer = True
            if tag_l == "dialog" and "popover" in attr_map:
                self.notes_drawer_is_popover_dialog = True

        # MWG-A11Y-02: Positive tabindex check
        if "tabindex" in attr_map:
            try:
                ti_val = int(attr_map["tabindex"].strip())
                if ti_val > 0:
                    self.mwg_positive_tabindex.append((sid_ctx, f"{tag_l}[tabindex={ti_val}]"))
            except ValueError:
                ti_val = None
        else:
            ti_val = None

        # MWG-A11Y-03: aria-label / aria-labelledby on generic div/span without role
        if self._in_svg == 0 and tag_l in ("div", "span"):
            if (attr_map.get("aria-label", "").strip() or attr_map.get("aria-labelledby", "").strip()) and not attr_map.get("role", "").strip():
                self.mwg_generic_aria_labels.append((sid_ctx, f"{tag_l}#{el_id}" if el_id else f"{tag_l}.{'.'.join(classes[:2])}"))

        # MWG-A11Y-04: <img> alt requirement
        if tag_l == "img" and "alt" not in {k.lower() for k, _ in attrs}:
            self.mwg_missing_img_alt.append((sid_ctx, attr_map.get("src", "img")[:40]))

        # MWG-UI-02: redundant aria-controls on [data-tab-target] or orphan aria-selected without tab role
        if "data-tab-target" in attr_map and "aria-controls" in attr_map:
            self.mwg_tab_aria_controls.append((sid_ctx, f"{tag_l}[data-tab-target={attr_map['data-tab-target']}]"))
        if "aria-selected" in attr_map and "data-tab-target" not in attr_map and attr_map.get("role", "").lower() not in ("tab", "option", "gridcell", "row", "treeitem"):
            self.mwg_tab_aria_controls.append((sid_ctx, f"{tag_l}[aria-selected-without-role]"))

        # Push A11y ancestor state for non-void elements
        this_aria_hidden = attr_map.get("aria-hidden", "").strip().lower() == "true"
        this_inert_or_hidden = ("inert" in attr_map) or ("hidden" in attr_map) or ("hidden" in classes)
        if tag_l not in VOID_HTML_TAGS:
            self._a11y_ancestors.append({
                "tag": tag_l,
                "aria_hidden": this_aria_hidden,
                "inert_or_hidden": this_inert_or_hidden,
            })

        # MWG-A11Y-01: Focusable element inside aria-hidden="true" without inert/hidden
        is_native_focusable = (
            (tag_l in ("button", "input", "select", "textarea", "summary") and "disabled" not in attr_map)
            or (tag_l == "a" and "href" in attr_map)
            or (ti_val is not None and ti_val >= 0)
        )
        if is_native_focusable and ti_val != -1:
            if (this_aria_hidden and not this_inert_or_hidden) or self._is_inside_aria_hidden_without_inert():
                self.mwg_aria_hidden_focusables.append((sid_ctx, f"{tag_l}#{el_id}" if el_id else tag_l))

        # MWG-A11Y-03: Track <button> accessible name
        if tag_l == "button":
            has_aria_name = bool(attr_map.get("aria-label", "").strip() or attr_map.get("aria-labelledby", "").strip())
            self._button_stack.append({
                "sid": sid_ctx,
                "label_id": f"button#{el_id}" if el_id else f"button.{'.'.join(classes[:2])}",
                "has_aria_name": has_aria_name,
                "visible_chars": 0,
            })

        for k in attr_map:
            if k.startswith("on"):
                self.inline_events.append((sid_ctx, f"{tag_l}[{k}]"))

        if tag_l == "section" and "slide" in classes and not self._in_slide:
            self._in_slide = True
            self._slide_section_depth = 1
            self._col_context_stack.clear()
            self._grid_cols_stack.clear()
            self._cur_slide = {
                "id": attr_map.get("data-slide-id", ""),
                "layout": attr_map.get("data-layout", ""),
                "role": attr_map.get("data-page-role", "content"),
                "act": attr_map.get("data-act", ""),
                "evidence": attr_map.get("data-evidence", ""),
                "alert_level": attr_map.get("data-alert-level", ""),
                "time": attr_map.get("data-time", ""),
                "notes": attr_map.get("data-notes", ""),
                "h1_chunks": [],
                "h1_classes": [],
                "text_chunks": [],
                "bold_chars": 0,
                "total_chars": 0,
                "has_source_note": False,
                "has_case_card": False,
                "table_rows": 0,
                "boxed_cards": 0,
                "bento_cells": 0,
                "open_rows": 0,
                "hammers": 0,
                "mega_hammers": 0,
                "kicker_rules": 0,
                "eyebrow_pills": 0,
                "flow_lines": 0,
                "interactions": set(),
                "svg_count": 0,
                "pulse_wave_like": False,
                "grid_cols": [],
                "rose_hits": 0,
                "amber_hits": 0,
                "color_families": set(),
            }
        elif tag_l == "section" and self._in_slide:
            self._slide_section_depth += 1

        if self._in_slide and self._cur_slide is not None:
            sid = self._cur_slide["id"] or f"slide#{len(self.slides)+1}"

            if style_str:
                style_no_pct = re.sub(r"--pct\s*:\s*[\d.]+%?", "", style_str)
                style_no_data = re.sub(r"url\([^)]+\)", "", style_no_pct)
                hc = HARDCODED_COLOR_RE.search(style_no_data)
                if hc:
                    self.hardcoded_colors.append((sid, f"{tag_l}[style={hc.group(0)}]"))
            for p_attr in ("fill", "stroke", "stop-color", "color"):
                pval = attr_map.get(p_attr, "").strip()
                if pval and not pval.startswith("var(") and not pval.startswith("url(") and pval not in ("none", "currentColor", "inherit", "transparent"):
                    if HARDCODED_COLOR_RE.search(pval):
                        self.hardcoded_colors.append((sid, f"{tag_l}[{p_attr}={pval}]"))

            pushed_col = False
            bento_span_map = {
                "bento-3x1": 3, "bento-4x1": 4, "bento-4x2": 4,
                "bento-5x2": 5, "bento-6x1": 6, "bento-6x2": 6, "bento-8x1": 8,
            }
            if "scene-media" in classes or any(c in ("is-grid-biostat", "grid-asymmetric-7-5", "grid-2-7-5") for c in classes):
                self._col_context_stack.append((tag_l, 1740.0 * (7.0 / 12.0) - 44.0))
                pushed_col = True
            elif any(c in ("is-grid-8-4", "grid-asymmetric-8-4", "grid-2-8-4") for c in classes):
                self._col_context_stack.append((tag_l, 1740.0 * (8.0 / 12.0) - 44.0))
                pushed_col = True
            elif "scene-kpis" in classes:
                self._col_context_stack.append((tag_l, 1740.0 * (5.0 / 12.0) - 44.0))
                pushed_col = True
            else:
                for c in classes:
                    if c in bento_span_map:
                        frac = bento_span_map[c] / 12.0
                        self._col_context_stack.append((tag_l, 1740.0 * frac - 44.0))
                        pushed_col = True
                        break
                    m_span = COL_SPAN_RE.match(c)
                    if m_span:
                        sp = int(m_span.group(1))
                        parent_cols = self._grid_cols_stack[-1][1] if self._grid_cols_stack else 12
                        frac = min(1.0, sp / max(1, parent_cols))
                        self._col_context_stack.append((tag_l, 1740.0 * frac - 44.0))
                        pushed_col = True
                        break
            if not pushed_col and self._col_context_stack:
                self._col_context_stack.append((tag_l, self._col_context_stack[-1][1]))

            pushed_grid = False
            if "layout-tri-terminal" in classes or "layout-tri-grid" in classes:
                self._grid_cols_stack.append((tag_l, 3))
                pushed_grid = True
            elif "c-bento-grid" in classes:
                self._grid_cols_stack.append((tag_l, 12))
                pushed_grid = True
            elif any(c in ("is-grid-split", "grid-asymmetric-5-7", "is-grid-biostat", "grid-asymmetric-7-5", "grid-2-7-5", "is-grid-8-4", "grid-asymmetric-8-4", "grid-2-8-4") for c in classes):
                self._grid_cols_stack.append((tag_l, 2))
                pushed_grid = True
            elif "c-staircase-grid" in classes:
                self._grid_cols_stack.append((tag_l, 4))
                pushed_grid = True
            else:
                for c in classes:
                    m_gc = GRID_COLS_RE.match(c)
                    if m_gc:
                        self._grid_cols_stack.append((tag_l, int(m_gc.group(1))))
                        pushed_grid = True
                        break
            if not pushed_grid and self._grid_cols_stack:
                self._grid_cols_stack.append((tag_l, self._grid_cols_stack[-1][1]))

            if tag_l == "h1":
                self._in_h1 = True
                self._cur_slide["h1_classes"].extend(classes)

            if "eyebrow-pill" in classes:
                self._cur_slide["eyebrow_pills"] += 1
            if "eyebrow-rule" in classes or "kicker-rule" in classes or "c-reveal-kicker" in classes:
                self._cur_slide["kicker_rules"] += 1
            if "svg-flow-line" in classes and self._inactive_tab_depth == 0:
                self._cur_slide["flow_lines"] += 1
            if "c-case-card" in classes or "c-hospital-card" in classes:
                self._cur_slide["has_case_card"] = True

            is_italic_here = ("italic" in classes and "not-italic" not in classes) or ("font-style:italic" in style_str.replace(" ", "").lower()) or (attr_map.get("font-style", "").lower() == "italic")
            if self._italic_depth > 0 or is_italic_here:
                self._italic_depth += 1

            is_bold_here = any(c in BOLD_UTILITY_CLASSES for c in classes) or tag_l in ("h1", "h2", "h3", "strong", "b", "th")
            if self._bold_dom_depth > 0 or is_bold_here:
                self._bold_dom_depth += 1

            if self._inactive_tab_depth > 0:
                self._inactive_tab_depth += 1
            elif "c-tab-panel" in classes and "is-active" not in classes:
                self._inactive_tab_depth = 1

            if "source-note" in classes:
                self._cur_slide["has_source_note"] = True
            if tag_l == "tr" and self._inactive_tab_depth == 0:
                self._cur_slide["table_rows"] += 1

            if "data-tabs" in attr_map:
                self._cur_slide["interactions"].add("tabs")
            if "data-spotlight-group" in attr_map:
                self._cur_slide["interactions"].add("spotlight")
            if "data-stepper" in attr_map:
                self._cur_slide["interactions"].add("stepper")
            if "data-live-demo" in attr_map:
                self._cur_slide["interactions"].add("live-demo")

            if self._inactive_tab_depth == 0 and tag_l != "header":
                if "bento-cell" in classes:
                    self._cur_slide["bento_cells"] += 1
                if any(c in BOXED_CARD_CLASSES for c in classes) and "eyebrow-pill" not in classes:
                    self._cur_slide["boxed_cards"] += 1
                if any(c in OPEN_CANVAS_CLASSES for c in classes):
                    self._cur_slide["open_rows"] += 1
                if any(c in HAMMER_CLASSES for c in classes):
                    self._cur_slide["hammers"] += 1
                if "c-hammer-mega" in classes:
                    self._cur_slide["mega_hammers"] += 1
                for c in classes:
                    if c.startswith("grid-cols-") or c.startswith("is-grid-") or c in ("c-staircase-grid", "c-bento-grid"):
                        self._cur_slide["grid_cols"].append(c)

            raw_attr_blob = " ".join(f"{k}={v}" for k, v in attr_map.items() if k not in ("data-notes",))
            is_window_dot = tag_l == "circle" and attr_map.get("r", "") in ("3.2", "5", "5.5", "6")
            if tag_l == "defs":
                self._in_defs += 1
            if not is_window_dot and self._in_defs == 0 and tag_l != "marker":
                if ROSE_TOKEN_RE.search(raw_attr_blob):
                    self._cur_slide["rose_hits"] += 1
                    self._cur_slide["color_families"].add("rose")
                if AMBER_TOKEN_RE.search(raw_attr_blob):
                    self._cur_slide["amber_hits"] += 1
                    self._cur_slide["color_families"].add("amber")
                if INDIGO_TOKEN_RE.search(raw_attr_blob):
                    self._cur_slide["color_families"].add("indigo")
                if SECONDARY_TOKEN_RE.search(raw_attr_blob):
                    self._cur_slide["color_families"].add("secondary")
                if ACCENT_TOKEN_RE.search(raw_attr_blob):
                    self._cur_slide["color_families"].add("accent")

            bad_match = BANNED_CLASS_RE.search(cls_str)
            if bad_match:
                self.banned_classes.append((sid, bad_match.group(0)))

            for c in classes:
                self.used_slide_classes.append((sid, c))

            if "data-lucide" in attr_map:
                self.lucide_icons.append((sid, attr_map["data-lucide"].strip().lower()))

            if tag_l == "svg":
                self._in_svg += 1
                if self._in_svg == 1:
                    self._svg_container_px = self._current_container_width()
                    if self._inactive_tab_depth == 0:
                        self._cur_slide["svg_count"] += 1
                    vb_raw = attr_map.get("viewbox", "")
                    if vb_raw in ("0 0 680 56", "0 0 760 56"):
                        self._cur_slide["pulse_wave_like"] = True
                    nums = [float(x) for x in re.split(r"[\s,]+", vb_raw.strip()) if x]
                    if len(nums) == 4:
                        self._svg_viewbox = (nums[0], nums[1], nums[2], nums[3])

            if self._in_svg > 0:
                if tag_l == "text":
                    self._in_svg_text = True
                fw_val = attr_map.get("font-weight", "").strip()
                if self._svg_heavy_weight_depth > 0 or fw_val in ("800", "900", "black", "extrabold"):
                    self._svg_heavy_weight_depth += 1

                for paint_attr in ("fill", "stroke"):
                    pval = attr_map.get(paint_attr, "")
                    if SVG_GRADIENT_VAR_RE.search(pval) or "linear-gradient" in pval:
                        self.svg_invalid_fills.append((sid, f"{tag_l}[{paint_attr}={pval}]"))
                if "font-size" in attr_map:
                    raw_fs_str = attr_map["font-size"].strip().replace("px", "")
                    try:
                        fs_val = float(raw_fs_str)
                        if fs_val < 14.0:
                            self.svg_small_fonts.append((sid, f"raw={attr_map['font-size']} (<14px)"))
                        elif self._svg_viewbox and self._svg_viewbox[2] > 0:
                            eff_px = fs_val * (self._svg_container_px / self._svg_viewbox[2])
                            if eff_px < 15.0:
                                self.svg_effective_small_fonts.append(
                                    (sid, f"effective={eff_px:.1f}px (raw={fs_val}px in viewBox_w={self._svg_viewbox[2]:.0f}, container_w≈{self._svg_container_px:.0f}px)")
                                )
                    except ValueError:
                        pass
                if tag_l == "text" and self._svg_viewbox and "x" in attr_map and "y" in attr_map:
                    try:
                        tx, ty = float(attr_map["x"]), float(attr_map["y"])
                        vx, vy, vw, vh = self._svg_viewbox
                        if tx < vx - 20 or tx > vx + vw + 20 or ty < vy - 25 or ty > vy + vh + 25:
                            self.svg_oob_coords.append((sid, f"text({tx},{ty}) outside viewBox({vw}x{vh})"))
                    except ValueError:
                        pass

    def handle_endtag(self, tag: str) -> None:
        tag_l = tag.lower()
        if tag_l == "button" and self._button_stack:
            btn_rec = self._button_stack.pop()
            if not btn_rec["has_aria_name"] and btn_rec["visible_chars"] == 0:
                self.mwg_nameless_buttons.append((btn_rec["sid"], btn_rec["label_id"]))

        if tag_l not in VOID_HTML_TAGS and self._a11y_ancestors:
            self._a11y_ancestors.pop()

        if self._in_slide:
            if self._col_context_stack:
                self._col_context_stack.pop()
            if self._grid_cols_stack:
                self._grid_cols_stack.pop()
            if self._italic_depth > 0:
                self._italic_depth -= 1
            if self._bold_dom_depth > 0:
                self._bold_dom_depth -= 1
            if self._in_svg > 0 and self._svg_heavy_weight_depth > 0:
                self._svg_heavy_weight_depth -= 1
            if tag_l == "defs" and self._in_defs > 0:
                self._in_defs -= 1
            if tag_l == "text":
                self._in_svg_text = False
            if tag_l == "h1":
                self._in_h1 = False
            if self._inactive_tab_depth > 0:
                self._inactive_tab_depth -= 1
            if tag_l == "svg" and self._in_svg > 0:
                self._in_svg -= 1
                if self._in_svg == 0:
                    self._svg_viewbox = None
                    self._svg_heavy_weight_depth = 0
            elif tag_l == "section":
                self._slide_section_depth -= 1
                if self._slide_section_depth == 0:
                    if self._cur_slide is not None:
                        self.slides.append(self._cur_slide)
                    self._in_slide = False
                    self._cur_slide = None
                    self._inactive_tab_depth = 0
                    self._italic_depth = 0
                    self._bold_dom_depth = 0

    def handle_data(self, data: str) -> None:
        cleaned = data.strip()
        if cleaned and self._button_stack:
            aria_hidden_now = any(a["aria_hidden"] for a in self._a11y_ancestors)
            if not aria_hidden_now:
                self._button_stack[-1]["visible_chars"] += len(cleaned)

        if self._in_slide and self._cur_slide is not None:
            if not cleaned:
                return
            sid = self._cur_slide["id"] or f"slide#{len(self.slides)+1}"
            if self._in_svg > 0 and self._in_svg_text and GLYPH_ARROW_ONLY_RE.match(cleaned):
                self.svg_glyph_arrows.append((sid, cleaned))
            if self._italic_depth > 0 and CJK_CHAR_RE.search(cleaned):
                self.cjk_faux_italics.append((sid, cleaned[:24]))
            if self._in_svg > 0 and self._svg_heavy_weight_depth > 0 and CJK_CHAR_RE.search(cleaned):
                self.svg_cjk_heavy_weights.append((sid, cleaned[:24]))
            if self._in_h1:
                self._cur_slide["h1_chunks"].append(cleaned)
            if self._in_svg == 0 and self._inactive_tab_depth == 0:
                self._cur_slide["text_chunks"].append(cleaned)
                self._cur_slide["total_chars"] += len(cleaned)
                if self._bold_dom_depth > 0:
                    self._cur_slide["bold_chars"] += len(cleaned)


def classify_wave_mode(sl: dict[str, Any]) -> str:
    role = sl["role"]
    lyt = sl["layout"]
    if role in ("cover", "closing", "section") or lyt in ("hero", "section-divider"):
        return "STAGE"
    if role in ("reveal", "pivot", "breather") or lyt in ("reveal", "billboard", "focus"):
        return "REVEAL"
    if "live-demo" in sl["interactions"]:
        return "LIVE-DEMO"
    if role == "summary" or lyt == "bento-summary" or sl["bento_cells"] >= 4:
        return "BENTO"
    if "tabs" in sl["interactions"] or "stepper" in sl["interactions"]:
        return "INTERACT"
    if sl["has_case_card"] or sl["evidence"] == "required":
        return "PROOF"
    return "ARCH"


def evaluate_stage_wave_cadence(slides: list[dict[str, Any]]) -> tuple[list[str], int, list[str]]:
    """Evaluate Pillar 6: 5-8 Minute (300-480s) Wave Cadence & Anti-Flatline Cognitive Load."""
    notes: list[str] = []
    penalty = 0
    wave_trace: list[str] = []

    cum_sec = 0
    win_start = 0
    win_modes: set[str] = set()
    win_slides: list[str] = []
    heavy_arch_streak = 0

    for idx, sl in enumerate(slides, 1):
        dur = parse_mmss_seconds(sl["time"])
        mode = classify_wave_mode(sl)
        vis_chars = sum(len(t) for t in sl["text_chunks"])
        cum_sec += dur
        mm, ss = divmod(cum_sec, 60)
        wave_trace.append(f"P{idx:02d}({mm:02d}:{ss:02d}·{mode})")

        if mode == "ARCH" and vis_chars > 270:
            heavy_arch_streak += 1
            if heavy_arch_streak >= 6:
                penalty += 8
                notes.append(
                    f"[Keynote 波浪控场 -8] 连续 {heavy_arch_streak} 页停留在高文字密度理论/架构页（至 P{idx:02d}），缺乏实战演示、案例实证或金句呼吸切换。"
                )
                heavy_arch_streak = 0
        else:
            heavy_arch_streak = 0

        win_modes.add(mode)
        win_slides.append(f"P{idx:02d}")
        if cum_sec - win_start >= 360:
            if len(win_slides) >= 4 and len(win_modes) < 2:
                penalty += 6
                notes.append(
                    f"[Keynote 5-8分钟节律 -6] 时段 {win_start//60:02d}:00–{cum_sec//60:02d}:{cum_sec%60:02d} ({', '.join(win_slides)}) 叙事模式单一 ({sorted(win_modes)})；建议每 5–8 分钟穿插实战演示、标杆案例或 Bento 总览页。"
                )
            win_start = cum_sec
            win_modes.clear()
            win_slides.clear()

    return notes, min(14, penalty), wave_trace


def compute_dual_lens_scorecard(auditor: DeckASTAuditor, html_text: str) -> dict[str, Any]:
    slides = auditor.slides
    total = max(1, len(slides))
    body_slides = [
        (i, s) for i, s in enumerate(slides, 1)
        if s["role"] not in ("cover", "closing", "section")
    ]
    c_total = max(1, len(body_slides))

    consulting_score = 100
    keynote_score = 100
    consulting_notes: list[str] = []
    keynote_notes: list[str] = []

    colon_slides = []
    weak_verb_slides = []
    storyline: list[str] = []
    for idx, sl in body_slides:
        h1 = "".join(sl["h1_chunks"])
        is_pivot = (sl["role"] in PIVOT_ROLES) or (sl["layout"] in PIVOT_LAYOUTS)
        tag_prefix = f"{sl['layout']}·{sl['role']}" if is_pivot else sl["layout"]
        storyline.append(f"P{idx:02d} [{tag_prefix}] {h1}")
        if not is_pivot:
            if TOPIC_COLON_RE.search(h1):
                colon_slides.append(f"P{idx:02d}")
            if not CAUSAL_VERB_RE.search(h1):
                weak_verb_slides.append(f"P{idx:02d}")

    colon_ratio = len(colon_slides) / c_total
    if colon_ratio > 0.25:
        pen = min(22, int(colon_ratio * 35))
        consulting_score -= pen
        consulting_notes.append(
            f"[McKinsey 标题穿透力 -{pen}] {len(colon_slides)}/{c_total} 页常规正文标题仍为“短名词+冒号”标签 ({', '.join(colon_slides[:8])})。"
        )
    if len(weak_verb_slides) / c_total > 0.30:
        consulting_score -= 8
        consulting_notes.append(
            f"[McKinsey 因果动词密度 -8] 部分分析页标题缺少明确动作或结果谓语 ({', '.join(weak_verb_slides[:6])})。"
        )

    zero_svg_content = [
        f"P{i:02d}" for i, s in body_slides
        if s["svg_count"] == 0 and s["table_rows"] == 0 and s["bento_cells"] == 0
        and not s["interactions"] and s["layout"] not in PIVOT_LAYOUTS
    ]
    if len(zero_svg_content) > max(1, int(c_total * 0.15)):
        consulting_score -= 10
        consulting_notes.append(
            f"[Accenture 架构具象化 -10] 纯文字无图谱正文页偏多 ({', '.join(zero_svg_content[:6])})。"
        )

    live_demo_count = sum(1 for _, s in body_slides if "live-demo" in s["interactions"])
    tabs_count = sum(1 for _, s in body_slides if "tabs" in s["interactions"])
    if total >= 15 and live_demo_count == 0 and tabs_count == 0:
        consulting_score -= 5
        consulting_notes.append(
            "[PwC/Keynote 眼见为实演示 -5] 中大型演示未启用 [data-live-demo] 实战回放或 data-tabs 多视角切换。"
        )

    heavy_box_slides = []
    for i, s in body_slides:
        is_bento = s["role"] == "summary" or s["layout"] == "bento-summary"
        box_cap = 14 if is_bento else 7
        if s["boxed_cards"] > box_cap:
            heavy_box_slides.append(f"P{i:02d}({s['boxed_cards']}框)")

    open_canvas_total = sum(s["open_rows"] for _, s in body_slides)
    hammer_total = sum(s["hammers"] for s in slides)

    if len(heavy_box_slides) > int(c_total * 0.20):
        pen = min(18, len(heavy_box_slides) * 3)
        keynote_score -= pen
        keynote_notes.append(
            f"[Apple 留白与去套娃 -{pen}] {len(heavy_box_slides)} 页常规页存在容器拥挤 ({', '.join(heavy_box_slides[:6])})；常规页请用 .stage-open，总览拼图页请声明 data-layout='bento-summary'。"
        )
    if c_total >= 8 and open_canvas_total == 0:
        keynote_score -= 8
        keynote_notes.append(
            "[Apple 开放画布 -8] 全篇未使用任何无框开放原语 (.stage-open / .c-open-row / .c-muted-item)。"
        )
    if c_total >= 6 and hammer_total < max(2, c_total // 6):
        keynote_score -= 10
        keynote_notes.append(
            f"[Tesla 数字视觉锤 -10] 全篇仅检出 {hammer_total} 处巨幅视觉锚点。"
        )

    wave_notes, wave_pen, wave_trace = evaluate_stage_wave_cadence(slides)
    if wave_pen > 0:
        keynote_score -= wave_pen
        keynote_notes.extend(wave_notes)

    noisy_motion_slides = [f"P{i:02d}({s['flow_lines']}条)" for i, s in enumerate(slides, 1) if s["flow_lines"] > 4]
    if noisy_motion_slides:
        pen = min(10, len(noisy_motion_slides) * 4)
        keynote_score -= pen
        keynote_notes.append(
            f"[Apple/Fluent 动态克制 -{pen}] 单页并发超过 4 条虚线蠕动流光 ({', '.join(noisy_motion_slides[:5])})。"
        )
    if auditor.svg_glyph_arrows:
        keynote_score -= 5
        keynote_notes.append(
            f"[Apple/Accenture 矢量工艺 -5] SVG 内检出 {len(auditor.svg_glyph_arrows)} 处字符箭头 ('➔'/'→')，请改用 <defs><marker>。"
        )

    total_dom_chars = sum(s["total_chars"] for _, s in body_slides) or 1
    total_bold_chars = sum(s["bold_chars"] for _, s in body_slides)
    bold_ratio = total_bold_chars / total_dom_chars
    if bold_ratio > 0.72:
        keynote_score -= 8
        keynote_notes.append(
            f"[Apple/Fluent 字重反差 -8] 正文粗体字符占比高达 {bold_ratio:.0%} (>72%)。"
        )
    if auditor.svg_cjk_heavy_weights:
        keynote_score -= 6
        keynote_notes.append(
            f"[Apple/Fluent 防糊字 -6] SVG 内检出 {len(auditor.svg_cjk_heavy_weights)} 处 800/900 超重汉字字重。"
        )

    rainbow_slides = [
        f"P{i:02d}({'+'.join(sorted(s['color_families']))})"
        for i, s in body_slides
        if len(s["color_families"]) >= 4 and s["alert_level"] != "critical" and s["role"] != "summary"
    ]
    amber_heavy_slides = [f"P{i:02d}({s['amber_hits']})" for i, s in body_slides if s["amber_hits"] >= 5]
    if rainbow_slides:
        pen = min(10, len(rainbow_slides) * 4)
        keynote_score -= pen
        keynote_notes.append(
            f"[Fluent/Tesla 色彩熵超载 -{pen}] 单页混用 >=4 种彩色语义族 ({', '.join(rainbow_slides[:5])})。"
        )
    elif len(amber_heavy_slides) > max(1, total // 8):
        keynote_score -= 6
        keynote_notes.append(
            f"[Fluent 琥珀色收敛 -6] 多页高频把琥珀黄用于常规结构组件 ({', '.join(amber_heavy_slides[:5])})。"
        )

    rose_pages = [f"P{i:02d}({s['rose_hits']})" for i, s in enumerate(slides, 1) if s["rose_hits"] > 0]
    if total >= 6 and (len(rose_pages) / total) > 0.25:
        pen = min(16, int((len(rose_pages) / total) * 30))
        keynote_score -= pen
        keynote_notes.append(
            f"[Fluent 警戒色克制 -{pen}] 全篇 {len(rose_pages)}/{total} 页使用了玫瑰红 ({', '.join(rose_pages[:6])})。"
        )

    pulse_waves = sum(1 for s in slides if s["pulse_wave_like"])
    if pulse_waves > 3:
        keynote_score -= 8
        keynote_notes.append(
            f"[Keynote 舞台节律 -8] keynote_pulse_wave 心电脉冲线全篇重复出现 {pulse_waves} 次。"
        )

    has_hd_stage_bg = "data:image/" in html_text
    if not has_hd_stage_bg and total >= 10:
        keynote_notes.append(
            "[Keynote 首尾视觉提示] 当前首尾页仅使用纯 CSS 预设渐变；建议生成并内联 16:9 暗/亮双模专属背景图。"
        )

    consulting_score = max(0, consulting_score)
    keynote_score = max(0, keynote_score)
    overall = round(consulting_score * 0.5 + keynote_score * 0.5, 1)

    return {
        "overallScore": overall,
        "consultingPartnerScore": consulting_score,
        "keynoteDirectorScore": keynote_score,
        "consultingFindings": consulting_notes,
        "keynoteFindings": keynote_notes,
        "stageWaveRhythm": " -> ".join(wave_trace),
        "horizontalStoryline": storyline,
    }


def audit_html(html_path: Path, dual_audit: bool = False) -> dict[str, Any]:
    html_text = html_path.read_text(encoding="utf-8")
    valid_layouts = load_valid_layouts()
    valid_icons = load_valid_icons()
    defined_classes = load_defined_css_classes(html_text)
    allowed_structural = {
        "lucide", "is-active", "active", "is-spotlighted", "is-step-active", "has-spotlight", "is-stepping",
        "slide-num", "kpi-label", "kpi-value", "kpi-sub", "stat-name", "stat-val", "item-icon", "item-title",
        "item-desc", "lego-title", "lego-code", "intent-icon", "hospital-avatar", "hospital-info",
        "hospital-name", "hospital-scene", "hospital-result", "case-avatar", "case-info", "case-name",
        "case-scene", "case-result", "quote-text", "quote-author", "eyebrow-pill", "eyebrow-rule", "kicker-rule",
        "is-title-md", "is-title-lg", "is-cjk-hammer", "hammer-unit", "en-italic",
        "t-indigo", "swiss-left-indigo", "is-indigo", "stage-open", "surface-ghost",
        "c-sparkbar", "spark-track", "spark-fill", "c-harvey",
        "c-staircase-grid", "stair-step", "c-lever-stage", "c-z-stage",
        "is-grid-split", "is-grid-biostat", "is-grid-8-4",
        "grid-asymmetric-5-7", "grid-asymmetric-7-5", "grid-asymmetric-8-4", "is-print-clone",
        "slide-billboard", "c-billboard-hero", "c-hammer-mega",
        "c-multiplier-bar", "mult-row", "mult-meta", "mult-track", "mult-fill", "is-baseline", "is-hero",
        "c-live-demo", "c-demo-toolbar", "c-demo-dots", "c-demo-title", "c-demo-controls", "c-demo-clock",
        "c-demo-play-btn", "c-demo-stage", "c-demo-step", "is-demo-running", "is-demo-visible", "is-demo-current",
        "c-bento-grid", "bento-cell", "bento-4x2", "bento-5x2", "bento-6x2", "bento-6x1", "bento-4x1", "bento-3x1", "bento-8x1",
        "c-reveal-kicker", "layout-bento-summary", "layout-reveal", "layout-billboard",
        # v3.1 MWG classes
        "visually-hidden", "keynote-bg-stage", "notes-close-btn",
    }

    auditor = DeckASTAuditor()
    auditor.feed(html_text)

    errors: list[str] = []
    warnings: list[str] = []
    mwg_checks_passed = 0
    mwg_checks_total = 8

    if LAZY_PLACEHOLDER_RE.search(html_text):
        errors.append("Detected lazy truncation placeholder or TODO comment in HTML.")
    if not auditor.has_deck:
        errors.append("Missing required <main id='deck'> stage container.")
    if not auditor.has_hud:
        errors.append("Missing required <nav id='hud'> stage control bar.")
    if not auditor.has_notes_drawer:
        errors.append("Missing required <dialog id='notes-drawer' popover> teleprompter dialog.")

    # MWG 1.0 Deterministic Static Gates
    if auditor.has_color_scheme_meta:
        mwg_checks_passed += 1
    else:
        errors.append("[MWG-HTML-01] Missing <meta name='color-scheme' content='dark light'> in <head>.")

    if auditor.notes_drawer_is_popover_dialog:
        mwg_checks_passed += 1
    elif auditor.has_notes_drawer:
        warnings.append("[MWG-UI-01] #notes-drawer should use native Top-Layer <dialog popover='manual'> instead of legacy hidden element.")

    if not auditor.mwg_aria_hidden_focusables:
        mwg_checks_passed += 1
    else:
        errors.append(f"[MWG-A11Y-01] Focusable elements inside aria-hidden='true' without inert/hidden: {auditor.mwg_aria_hidden_focusables[:6]}")

    if not auditor.mwg_positive_tabindex:
        mwg_checks_passed += 1
    else:
        errors.append(f"[MWG-A11Y-02] Forbidden positive tabindex (>0) disrupts sequential focus order: {auditor.mwg_positive_tabindex[:6]}")

    if not auditor.mwg_nameless_buttons and not auditor.mwg_generic_aria_labels:
        mwg_checks_passed += 1
    else:
        if auditor.mwg_nameless_buttons:
            errors.append(f"[MWG-A11Y-03] Interactive <button> lacks accessible name (do not rely on title alone): {auditor.mwg_nameless_buttons[:6]}")
        if auditor.mwg_generic_aria_labels:
            warnings.append(f"[MWG-A11Y-03] aria-label/aria-labelledby on generic <div>/<span> without role: {auditor.mwg_generic_aria_labels[:6]}")

    if not auditor.mwg_missing_img_alt:
        mwg_checks_passed += 1
    else:
        errors.append(f"[MWG-A11Y-04] <img> missing mandatory alt attribute (use alt='' if decorative): {auditor.mwg_missing_img_alt[:6]}")

    if not auditor.mwg_tab_aria_controls:
        mwg_checks_passed += 1
    else:
        warnings.append(f"[MWG-UI-02] Tab ARIA violation (redundant aria-controls or aria-selected without tab role): {auditor.mwg_tab_aria_controls[:6]}")

    has_keyframes = "@keyframes" in html_text
    has_reduced_motion = "prefers-reduced-motion" in html_text
    if (not has_keyframes) or has_reduced_motion or ("core.css" in html_text):
        mwg_checks_passed += 1
    else:
        warnings.append("[MWG-MOTION-01] @keyframes animations detected without @media (prefers-reduced-motion) protection.")

    bundle_engine = html_path.parent / "assets/slide-engine.js"
    has_engine = ("__DECK_READY" in html_text) or (
        "slide-engine.js" in html_text and bundle_engine.is_file() and "__DECK_READY" in bundle_engine.read_text(encoding="utf-8")
    )
    if not has_engine:
        errors.append("Missing runtime QA hook window.__DECK_READY (slide-engine.js not injected).")

    if not auditor.slides:
        errors.append("Zero <section class='slide'> elements found.")
    if auditor.inline_events:
        errors.append(f"Forbidden inline event handlers found: {auditor.inline_events[:5]}")
    if auditor.banned_classes:
        errors.append(f"Hardcoded non-semantic color classes found: {auditor.banned_classes[:6]}")
    if auditor.hardcoded_colors:
        errors.append(f"Hardcoded hex/rgb/hsl color inside slides breaks Dark/Light switching (use var(--*) tokens): {auditor.hardcoded_colors[:6]}")
    if auditor.svg_invalid_fills:
        errors.append(f"Invalid CSS gradient variable used in SVG fill/stroke (causes #000 blackout): {auditor.svg_invalid_fills[:6]}")
    if auditor.svg_small_fonts:
        errors.append(f"SVG raw font-size below 14px stage floor found: {auditor.svg_small_fonts[:6]}")
    if auditor.svg_effective_small_fonts:
        warnings.append(f"SVG effective rendered font-size below 15.0px after viewBox scaling: {auditor.svg_effective_small_fonts[:6]}")
    if auditor.svg_glyph_arrows:
        warnings.append(f"SVG uses standalone Unicode glyph arrow instead of <defs><marker> vector arrowhead: {auditor.svg_glyph_arrows[:5]}")
    if auditor.cjk_faux_italics:
        warnings.append(f"Forbidden faux-italic applied to CJK ideographs: {auditor.cjk_faux_italics[:5]}")
    if auditor.svg_cjk_heavy_weights:
        warnings.append(f"SVG uses 800/900 heavy font-weight on CJK text (use <=700 to avoid ink-blur): {auditor.svg_cjk_heavy_weights[:6]}")
    if auditor.svg_oob_coords:
        warnings.append(f"SVG <text> coordinates near or outside viewBox: {auditor.svg_oob_coords[:5]}")

    unknown_icons = [(sid, ico) for sid, ico in auditor.lucide_icons if ico not in valid_icons]
    if unknown_icons:
        errors.append(f"Unregistered offline data-lucide icon names (will fallback): {unknown_icons}")

    undefined_cls = []
    for sid, cls_name in auditor.used_slide_classes:
        if cls_name not in defined_classes and cls_name not in allowed_structural:
            undefined_cls.append((sid, cls_name))
    if undefined_cls:
        warnings.append(f"Custom or undefined CSS classes inside slides (verify styling): {undefined_cls[:8]}")

    seen_ids: set[str] = set()
    prev_layout = ""
    content_slides_count = 0
    topic_colon_titles: list[str] = []
    rose_slides: list[str] = []
    fingerprints: list[tuple[int, str, tuple[Any, ...]]] = []

    for idx, sl in enumerate(auditor.slides, start=1):
        sid = sl["id"]
        if not sid or not SLIDE_ID_RE.match(sid):
            errors.append(f"Slide {idx} has missing or invalid data-slide-id={sid!r} (must be kebab-case).")
        elif sid in seen_ids:
            errors.append(f"Duplicate data-slide-id={sid!r} on Slide {idx}.")
        seen_ids.add(sid)

        lyt = sl["layout"]
        role = sl["role"]
        is_pivot = (role in PIVOT_ROLES) or (lyt in PIVOT_LAYOUTS)
        is_bento = (role == "summary") or (lyt == "bento-summary")

        if lyt not in valid_layouts:
            errors.append(f"Slide {idx} ({sid}) uses unregistered data-layout={lyt!r}.")
        if idx > 1 and lyt not in ("hero", "section-divider") and lyt == prev_layout:
            warnings.append(f"Slide {idx} ({sid}) repeats adjacent layout {lyt!r}; vary visual cadence.")
        prev_layout = lyt

        if sl["flow_lines"] > 4:
            warnings.append(
                f"Slide {idx} ({sid}) animates {sl['flow_lines']} .svg-flow-line paths simultaneously (>4 ceiling); use solid strokes + <marker> caps for structural pins."
            )

        h1_text = "".join(sl["h1_chunks"])
        if role in ("cover", "closing") and len(h1_text) > 14:
            narrow_used = set(sl["h1_classes"]) & NARROW_MAXW_CLASSES
            if narrow_used:
                warnings.append(
                    f"Slide {idx} ({sid}) cover/closing title ({len(h1_text)} chars) uses {sorted(narrow_used)} which forces awkward line-wrapping; use .is-single-line or .nowrap instead."
                )

        if role not in ("cover", "closing", "section"):
            content_slides_count += 1
            if len(h1_text) > 36:
                warnings.append(f"Slide {idx} ({sid}) Title is {len(h1_text)} chars (>36 ceiling for 40px single-line h1): {h1_text!r}")
            if not is_pivot and TOPIC_COLON_RE.search(h1_text):
                topic_colon_titles.append(f"P{idx:02d}:{sid}")

            box_ceiling = 14 if is_bento else (4 if lyt in ("billboard", "focus") else 8)
            if sl["boxed_cards"] > box_ceiling:
                warnings.append(
                    f"Slide {idx} ({sid}) has {sl['boxed_cards']} boxed containers (>{box_ceiling} ceiling for layout={lyt!r}); use .stage-open or set data-layout='bento-summary' for overview grids."
                )

            if not is_bento and len(sl["color_families"]) >= 4 and sl["alert_level"] != "critical":
                warnings.append(
                    f"Slide {idx} ({sid}) mixes {len(sl['color_families'])} chromatic accent families {sorted(sl['color_families'])}; use --accent-indigo for 3rd columns and reserve amber/rose for true awards/redlines."
                )

            fp = (tuple(sl["grid_cols"]), sl["boxed_cards"], sl["svg_count"])
            fingerprints.append((idx, sid, fp))
        else:
            fingerprints.append((idx, sid, ("STAGE", 0, 0)))

        if sl["rose_hits"] > 0:
            rose_slides.append(f"P{idx:02d}:{sid}({sl['rose_hits']})")
            if sl["rose_hits"] > 6 and sl["alert_level"] != "critical":
                warnings.append(
                    f"Slide {idx} ({sid}) uses {sl['rose_hits']} rose/red alert tokens; use neutral muted classes (.c-muted-item) for ordinary legacy comparisons."
                )

        visible_chars = sum(len(t) for t in sl["text_chunks"])
        char_ceiling = 460 if is_bento else (240 if lyt in ("billboard", "focus") else 380)
        if visible_chars > char_ceiling:
            warnings.append(f"Slide {idx} ({sid}) has high active visible text density ({visible_chars} chars > {char_ceiling} budget for {lyt!r}); move prose to data-notes.")
        if sl["table_rows"] > 8:
            warnings.append(f"Slide {idx} ({sid}) has {sl['table_rows']} table rows (>8 may overflow 1080px height).")

        if not sl["notes"].strip():
            warnings.append(f"Slide {idx} ({sid}) has empty data-notes speaker script.")
        if not sl["time"].strip():
            warnings.append(f"Slide {idx} ({sid}) is missing data-time target duration.")
        if sl["evidence"] == "required" and not sl["has_source_note"]:
            errors.append(f"Slide {idx} ({sid}) sets data-evidence='required' but lacks .source-note.")

    for i in range(len(fingerprints) - 2):
        _, sid1, fp1 = fingerprints[i]
        _, sid2, fp2 = fingerprints[i + 1]
        idx3, sid3, fp3 = fingerprints[i + 2]
        if fp1[0] != "STAGE" and fp1 == fp2 == fp3 and fp1[1] >= 6:
            warnings.append(
                f"Slides ending at Slide {idx3} ({sid1}, {sid2}, {sid3}) share identical DOM skeleton {fp1}; diversify domain visuals."
            )

    if content_slides_count >= 6 and (len(topic_colon_titles) / content_slides_count) > 0.35:
        warnings.append(
            f"High ratio of Topic-Label colon titles ({len(topic_colon_titles)}/{content_slides_count} > 35%): {topic_colon_titles[:6]}."
        )

    if len(auditor.slides) >= 6 and (len(rose_slides) / len(auditor.slides)) > 0.25:
        warnings.append(
            f"Deck-wide semantic rose/red quota exceeded ({len(rose_slides)}/{len(auditor.slides)} slides > 25%): {rose_slides[:6]}."
        )

    if auditor.slides:
        last_slide_text = " ".join(auditor.slides[-1]["text_chunks"])
        if CLICHE_CLOSING_RE.search(last_slide_text):
            errors.append("Closing slide contains cliché sign-off ('谢谢大家' / '感谢聆听'); use a strategic closing thesis instead.")

    res: dict[str, Any] = {
        "file": str(html_path),
        "slideCount": len(auditor.slides),
        "passed": len(errors) == 0,
        "mwgCompliance": {
            "passedGates": mwg_checks_passed,
            "totalGates": mwg_checks_total,
            "compliant": mwg_checks_passed == mwg_checks_total,
        },
        "errors": errors,
        "warnings": warnings,
    }
    if dual_audit:
        res["dualAudit"] = compute_dual_lens_scorecard(auditor, html_text)
    return res


def capture_browser_screenshots(html_path: Path, out_dir: Path, slide_indices: list[int]) -> tuple[list[str], str | None]:
    browser = shutil.which("chromium") or shutil.which("google-chrome")
    if not browser:
        return [], "Headless browser binary not found; skipped screenshot rendering."

    out_dir.mkdir(parents=True, exist_ok=True)
    saved: list[str] = []
    base_url = html_path.resolve().as_uri()
    env = dict(os.environ, HOME="/tmp")

    for idx in slide_indices:
        shot_file = out_dir / f"slide-{idx:02d}.png"
        cmd = [
            browser,
            "--headless=new",
            "--no-sandbox",
            "--disable-gpu",
            "--disable-dev-shm-usage",
            "--hide-scrollbars",
            "--window-size=1920,1080",
            f"--screenshot={shot_file}",
            f"{base_url}#slide-{idx}",
        ]
        try:
            res = subprocess.run(cmd, capture_output=True, text=True, timeout=6, env=env)
            if res.returncode == 0 and shot_file.is_file():
                saved.append(str(shot_file))
            else:
                return saved, "Container IPC/GPU restricts headless Chromium screenshots; static AST & MWG QA completed."
        except (subprocess.TimeoutExpired, OSError):
            return saved, "Container IPC restricts headless Chromium execution; static AST & MWG QA completed."

    return saved, None


def main() -> None:
    parser = argparse.ArgumentParser(description="Run static contract, MWG 1.0 Platform Gate & Six-Pillar Keynote × Consulting audit (v3.1).")
    parser.add_argument("html_file", help="Path to compiled HTML deck.")
    parser.add_argument("--dual-audit", action="store_true", help="Run McKinsey/Accenture/PwC × Apple/Microsoft/Tesla v3.1 cross-audit.")
    parser.add_argument("--report", help="Optional path to write JSON QA report.")
    parser.add_argument("--screenshots-dir", help="Optional directory to render 1920x1080 PNG screenshots via Chromium.")
    parser.add_argument("--slides", default="1,2", help="Comma-separated 1-based slide numbers for screenshots.")
    args = parser.parse_args()

    html_path = Path(args.html_file).resolve()
    result = audit_html(html_path, dual_audit=args.dual_audit)

    if args.screenshots_dir:
        indices = [int(x.strip()) for x in args.slides.split(",") if x.strip().isdigit()]
        shots, note = capture_browser_screenshots(html_path, Path(args.screenshots_dir).resolve(), indices)
        result["screenshots"] = shots
        if note:
            result["browserNote"] = note

    if args.report:
        rep_path = Path(args.report).resolve()
        rep_path.parent.mkdir(parents=True, exist_ok=True)
        rep_path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")

    status = "PASS" if result["passed"] else "FAIL"
    mwg = result["mwgCompliance"]
    mwg_status = "PASS" if mwg["compliant"] else "WARN"
    print(
        f"[QA {status}] {html_path.name} ({result['slideCount']} slides) | "
        f"Errors: {len(result['errors'])}, Warnings: {len(result['warnings'])} | "
        f"[MWG 1.0 {mwg_status}: {mwg['passedGates']}/{mwg['totalGates']} Gates]"
    )
    for err in result["errors"]:
        print(f"  [ERROR] {err}")
    for warn in result["warnings"]:
        print(f"  [WARN]  {warn}")

    if args.dual_audit and "dualAudit" in result:
        da = result["dualAudit"]
        print(
            f"[DUAL-LENS AUDIT] Overall: {da['overallScore']}/100 | "
            f"Consulting Partner (McKinsey/Accenture/PwC): {da['consultingPartnerScore']}/100 | "
            f"Keynote Director (Apple/MS/Tesla): {da['keynoteDirectorScore']}/100"
        )
        for fn in da["consultingFindings"]:
            print(f"  [CONSULTING] {fn}")
        for fn in da["keynoteFindings"]:
            print(f"  [KEYNOTE]    {fn}")
        if da.get("stageWaveRhythm"):
            print(f"  [STAGE WAVE RHYTHM] {da['stageWaveRhythm']}")
        print("  [HORIZONTAL STORYLINE CHECK]")
        for line in da["horizontalStoryline"]:
            print(f"    {line}")

    if result.get("screenshots"):
        print(f"  [SHOTS] Rendered {len(result['screenshots'])} screenshots -> {result['screenshots']}")
    elif result.get("browserNote"):
        print(f"  [INFO]  {result['browserNote']}")

    sys.exit(0 if result["passed"] else 1)


if __name__ == "__main__":
    main()
