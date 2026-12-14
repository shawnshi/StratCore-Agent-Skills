#!/usr/bin/env python3
"""
Static Contract, Differential Baseline, Live DOM Bounding-Box Gate, MWG 1.0 & Six-Pillar Keynote Auditor (v4.0).
Enhancements in v3.2+ (Borrowing Anthropic `pptx` Anti-Fragile QA Engineering):
1. Self-Describing Fix Prescriptions (`Every failure names its fix`): every `[ERROR]` and `[WARN]` includes an
   actionable `-> Fix:` directive naming the exact CSS token, attribute, or source-fragment edit required.
2. Differential Baseline Auditing (`--baseline <orig.html>`): hashes per-slide fragments in an existing deck and
   suppresses pre-existing non-structural warnings on unchanged historical slides during surgical edits, while
   strictly enforcing MWG 1.0 structural gates and full QA on modified or newly added slides.
3. Live Headless DOM Bounding-Box & Hidden-Tab Probe (`--dom-probe`): opens a single persistent headless Chromium
   session (`--headless=new`), steps through every `.slide` (and clicks through `[data-tab-target]`
   panels), measuring real `scrollHeight > clientHeight` vertical clipping, `.canvas-card` vs `footer` collisions,
   and rendered `<h1>` line-wrap counts—plus clean HUD-free `1920x1080` PNG rendering (`--slides all`).
"""

from __future__ import annotations
import argparse
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import sys
from typing import Any

SKILL_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_JS_DIR = Path(__file__).resolve().parent / "js"
sys.path.insert(0, str(Path(__file__).resolve().parent))
import _cdp_host  # noqa: E402
import _deck_compile  # noqa: E402
import _deck_dom  # noqa: E402
import _deck_evidence  # noqa: E402

_DOM_PROBE_JS = (SCRIPTS_JS_DIR / "dom_probe.js").read_text(encoding="utf-8")

BANNED_CLASS_RE = re.compile(
    r"\b(?:text-white|text-black|bg-white|bg-black|text-slate-\d+|bg-slate-\d+|text-gray-\d+|bg-gray-\d+|border-slate-\d+)\b"
)
BANNED_CLASS_TOKEN_RE = re.compile(
    r"^(?:text-white|text-black|bg-white|bg-black|text-slate-\d+|bg-slate-\d+|text-gray-\d+|bg-gray-\d+|border-slate-\d+)$"
)
HARDCODED_COLOR_RE = re.compile(
    r"(?:#[0-9a-fA-F]{3,8}\b|\b(?:rgba?|hsla?|oklch|oklab|lch|lab|hwb|color)\s*\([^)]*\))",
    re.IGNORECASE,
)
NAMED_COLOR_RE = re.compile(
    r"\b(?:white|black|red|blue|green|yellow|gray|grey|orange|purple|pink|brown|cyan|magenta|silver|navy|teal|maroon|olive|lime|aqua|fuchsia|coral|crimson|gold|indigo|ivory|khaki|lavender|plum|salmon|sienna|tan|tomato|turquoise|violet|wheat)\b",
    re.IGNORECASE,
)
SVG_SAFE_PAINT_KEYWORDS = {"none", "currentcolor", "inherit", "transparent", "context-stroke", "context-fill", "initial", "unset"}
SKIP_NAMED_COLOR_CSS_PROPS = {"font-family", "font", "content", "grid-area", "grid-template-areas", "animation-name", "animation"}
SVG_FONT_UNIT_RE = re.compile(r"^\s*([\d.]+)\s*(px|pt|rem|em)?\s*$", re.IGNORECASE)
LAZY_PLACEHOLDER_RE = re.compile(r"(其余页面省略|同上省略|<!--\s*TODO|Slides?\s+\d+\s*-\s*\d+\s*omitted)", re.IGNORECASE)
CLICHE_CLOSING_RE = re.compile(r"(谢谢大家|感谢聆听|敬请批评指正|Thank\s+you\s+for\s+listening)", re.IGNORECASE)
SLIDE_ID_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
SVG_GRADIENT_VAR_RE = re.compile(r"var\(--surface-(?:card|elevated|highlight|subcard|legacy)-bg\)")
TOPIC_COLON_RE = re.compile(r"^[^：:]{2,9}[：:]")
EN_TOPIC_COLON_RE = re.compile(r"^[A-Za-z0-9 &/-]{2,24}:")
CAUSAL_VERB_RE = re.compile(
    r"(驱动|倒逼|压缩|阻断|跃升|跃迁|重构|打通|锚定|释放|消除|突破|穿透|拉升|压降|收敛|转化|构建|转向|延伸|延展|实现|杜绝|根治|摒弃|对齐|沉淀|加速|缩短|揭晓|回归|浓缩)"
)
EN_CAUSAL_VERB_RE = re.compile(
    r"\b(?:drives?|cuts?|reduces?|accelerates?|unlocks?|eliminates?|shifts?|replaces?|compresses?|lifts?|blocks?|enables?|delivers?|improves?|lowers?|raises?|scales?|unifies?|prevents?|captures?|outperforms?|doubles?|halves?|expands?|simplifies?|transforms?|closes?|bridges?|establishes?|streamlines?|validates?|protects?|automates?|boosts?|slashes?|grows?|increases?|decreases?|achieves?)\b",
    re.IGNORECASE,
)
HEADLINE_METRIC_RE = re.compile(
    r"(\d+(?:,\d{3})*(?:\.\d+)?)\s*(?:%|‰|x|X|倍|万|亿|亿元|万元|ms|s|min|hr|M|B|K|bps|家|例|天|个月)(?![A-Za-z0-9_])"
)
VAGUE_SOURCE_RE = re.compile(
    r"^(?:source\s*[:：]?\s*)?(?:来源\s*[:：]?\s*)?(?:内部估算|估算|tbd|todo|n/?a|待补|无)?$",
    re.IGNORECASE,
)
SOURCE_YEAR_RE = re.compile(r"\b(?:19|20)\d{2}\b")
VALID_DELIVERY_MODES = {"hybrid", "stage", "leave-behind", "editorial"}
VALID_SOURCE_TIERS = {"primary", "audited", "estimate", "illustrative"}
ROSE_TOKEN_RE = re.compile(r"(?:\bis-rose\b|\bt-rose\b|\bswiss-left-rose\b|\bis-critical\b|--accent-rose)")
AMBER_TOKEN_RE = re.compile(r"(?:\bis-amber\b|\bt-amber\b|\bswiss-left-amber\b|--accent-amber|\bc-journal-badge\b|\bc-award-banner\b)")
INDIGO_TOKEN_RE = re.compile(r"(?:\bis-indigo\b|\bt-indigo\b|\bswiss-left-indigo\b|--accent-indigo)")
SECONDARY_TOKEN_RE = re.compile(r"(?:\bis-secondary\b|\bt-accent-sec\b|\bswiss-left-sec\b|--accent-secondary)")
ACCENT_TOKEN_RE = re.compile(r"(?:\bis-accent\b|\bt-accent\b|\bswiss-left\b|var\(--accent\))")
GLYPH_ARROW_ONLY_RE = re.compile(r"^[\s➔→➡⟶▶▷►]+$")
GLYPH_ARROW_ANY_RE = re.compile(r"[➔→➡⟶]")
TIME_MMSS_RE = re.compile(r"^\d{2}:[0-5]\d$")

CJK_CHAR_RE = re.compile(r"[\u2E80-\u9FFF\uF900-\uFAFF]")
COL_SPAN_RE = re.compile(r"^col-span-(\d+)$")
GRID_COLS_RE = re.compile(r"^grid-cols-(\d+)$")
SLIDE_ID_TAG_RE = re.compile(r'data-slide-id=["\']([^"\']+)["\']')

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
    "kn-hammer", "kn-hammer-sm", "kn-quote-stage", "kn-sec-num", "hero-display", "c-kpi-value",
}
PIVOT_ROLES = {"pivot", "reveal", "breather", "summary", "exec-summary"}
PIVOT_LAYOUTS = {"focus", "reveal", "billboard", "bento-summary", "exec-summary", "full-bleed-media", "blackout-statement"}
NARROW_MAXW_CLASSES = {"max-w-2xl", "max-w-3xl", "max-w-4xl", "max-w-5xl"}
BOLD_UTILITY_CLASSES = {"font-bold", "font-extrabold", "font-black"}
VOID_HTML_TAGS = _deck_dom.VOID_HTML_TAGS

BANNED_CLASS_FIX_MAP = {
    "text-white": "t-primary",
    "text-black": "t-primary",
    "bg-white": "surface-card",
    "bg-black": "surface-card",
}


def suggest_color_token(raw_color: str, in_svg: bool = False) -> str:
    c = raw_color.strip().lower()
    if any(x in c for x in ("f43f5e", "fb7185", "ff8598", "b42318", "be123c", "ef4444", "dc2626", "e11d48")):
        return "var(--accent-rose)"
    if any(x in c for x in ("f59e0b", "ffc83d", "8a5300", "fbbf24", "b45309", "d97706", "eab308")):
        return "var(--accent-amber)"
    if any(x in c for x in ("6366f1", "818cf8", "a5b4fc", "a8a6ff", "483ce0", "4338ca", "3730a3")):
        return "var(--accent-indigo)"
    if any(x in c for x in ("38bdf8", "38e8ff", "0b57d0", "5ca8ff", "00668c", "002fa7", "0f766e", "005eb8", "00b5e2", "e05a6d", "2563eb")):
        return "var(--accent)"
    if any(x in c for x in ("94a3b8", "9eb3dc", "4b5c7b", "64748b", "475569", "9ca3af", "6b7280")):
        return "var(--text-muted)"
    if any(x in c for x in ("fff", "f8fafc", "f8faff", "f6f9fe", "f1f5f9", "0f172a", "0b162c", "080c1f", "101736", "1e293b", "000")):
        return "var(--svg-card) or var(--text-primary)" if in_svg else "var(--text-primary) or .surface-card"
    return "var(--accent), var(--accent-secondary), var(--svg-surface), or var(--text-muted)"


def parse_mmss_seconds(mmss: str) -> int:
    if not mmss:
        return 60
    parts = mmss.strip().split(":")
    if len(parts) == 2 and parts[0].isdigit() and parts[1].isdigit():
        return int(parts[0]) * 60 + int(parts[1])
    return 60


def _strip_balanced_funcs(expr: str, func_names: tuple[str, ...]) -> str:
    """Remove balanced `<func>(...)` calls (including nested parentheses) from CSS values."""
    low = expr.lower()
    out: list[str] = []
    i = 0
    n = len(expr)
    while i < n:
        matched_len = 0
        for fn in func_names:
            prefix = f"{fn}("
            if low.startswith(prefix, i) and (i == 0 or not (low[i - 1].isalnum() or low[i - 1] in ("-", "_"))):
                matched_len = len(prefix)
                break
        if matched_len:
            depth = 1
            j = i + matched_len
            while j < n and depth > 0:
                if expr[j] == "(":
                    depth += 1
                elif expr[j] == ")":
                    depth -= 1
                j += 1
            out.append(" ")
            i = j
        else:
            out.append(expr[i])
            i += 1
    return "".join(out)


def _find_hardcoded_color(expr: str, is_style: bool = False) -> str | None:
    if not expr:
        return None
    if not is_style:
        cleaned = _strip_balanced_funcs(expr, ("light-dark", "var", "url"))
        cleaned_s = cleaned.strip()
        if not cleaned_s or cleaned_s.lower() in SVG_SAFE_PAINT_KEYWORDS:
            return None
        m = HARDCODED_COLOR_RE.search(cleaned_s)
        if m:
            return m.group(0)
        m2 = NAMED_COLOR_RE.search(cleaned_s)
        if m2:
            return m2.group(0)
        return None

    for decl in expr.split(";"):
        if ":" not in decl:
            continue
        prop, val = decl.split(":", 1)
        prop_l = prop.strip().lower()
        if prop_l == "--pct" or not val.strip():
            continue
        cleaned_val = _strip_balanced_funcs(val, ("light-dark", "var", "url")).strip()
        if not cleaned_val:
            continue
        m = HARDCODED_COLOR_RE.search(cleaned_val)
        if m:
            return m.group(0)
        if prop_l not in SKIP_NAMED_COLOR_CSS_PROPS and not prop_l.startswith("--"):
            m2 = NAMED_COLOR_RE.search(cleaned_val)
            if m2:
                return m2.group(0)
    return None


def _parse_svg_font_size_px(raw_fs: str) -> float | None:
    m = SVG_FONT_UNIT_RE.match(raw_fs)
    if not m:
        return None
    val = float(m.group(1))
    unit = (m.group(2) or "px").lower()
    if unit == "pt":
        return val * (96.0 / 72.0)
    if unit in ("rem", "em"):
        return val * 16.0
    return val


def load_layout_metadata() -> dict[str, dict[str, Any]]:
    layouts_file = SKILL_ROOT / "references/layouts.json"
    data = json.loads(layouts_file.read_text(encoding="utf-8-sig"))
    return {item["id"]: item for item in data.get("layouts", []) if "id" in item}


def load_valid_layouts() -> set[str]:
    return set(load_layout_metadata().keys())


def _is_english_dominant(text: str) -> bool:
    latin = len(re.findall(r"[A-Za-z]", text))
    cjk = len(CJK_CHAR_RE.findall(text))
    return latin >= 8 and latin >= cjk


def _extract_headline_metrics(h1_text: str) -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []
    for m in HEADLINE_METRIC_RE.finditer(h1_text):
        norm = re.sub(r"[\s,]+", "", m.group(0))
        stem = m.group(1).replace(",", "")
        out.append((norm, stem))
    return out


def _mode_budgets(dmode: str) -> dict[str, Any]:
    m = dmode if dmode in VALID_DELIVERY_MODES else "hybrid"
    if m == "stage":
        return {
            "mode": "stage",
            "box_content": 4, "box_bento": 9, "box_pivot": 3,
            "char_content": 180, "char_bento": 280, "char_pivot": 140,
            "exempt_action_title": True, "require_hammer": True, "weights": (0.3, 0.7),
        }
    if m == "leave-behind":
        return {
            "mode": "leave-behind",
            "box_content": 10, "box_bento": 14, "box_pivot": 4,
            "char_content": 520, "char_bento": 560, "char_pivot": 260,
            "exempt_action_title": False, "require_hammer": False, "weights": (0.7, 0.3),
        }
    if m == "editorial":
        return {
            "mode": "editorial",
            "box_content": 6, "box_bento": 14, "box_pivot": 4,
            "char_content": 420, "char_bento": 460, "char_pivot": 240,
            "exempt_action_title": True, "require_hammer": False, "weights": (0.25, 0.75),
        }
    return {
        "mode": "hybrid",
        "box_content": 8, "box_bento": 14, "box_pivot": 4,
        "char_content": 380, "char_bento": 460, "char_pivot": 240,
        "exempt_action_title": False, "require_hammer": True, "weights": (0.5, 0.5),
    }


def load_valid_icons() -> set[str]:
    icon_js = (SKILL_ROOT / "assets/icon-runtime.js").read_text(encoding="utf-8-sig")
    keys = re.findall(r"^\s*['\"]?([a-z0-9-]+)['\"]?\s*:\s*\[\[", icon_js, flags=re.MULTILINE)
    return set(keys)


def _strip_css_comments_and_strings(css_text: str) -> str:
    stripped = re.sub(r"/\*.*?\*/", "", css_text, flags=re.DOTALL)
    return re.sub(r"(?:'(?:\\.|[^'\\])*'|\"(?:\\.|[^\"\\])*\")", '""', stripped)


def _extract_css_selectors(css_text: str) -> str:
    """Drop leaf `{ declarations }` blocks while retaining at-rule headers and nested selectors."""
    cleaned = _strip_css_comments_and_strings(css_text)
    prev = None
    cur = cleaned
    leaf_re = re.compile(r"\{[^{}]*\}")
    while prev != cur:
        prev = cur
        cur = leaf_re.sub(" ", cur)
    return cur


class _LinkedCssParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.hrefs: list[str] = []
        self._styles: list[str] = []
        self._in_style = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        tag_l = tag.lower()
        attr_map = {k.lower(): (v or "") for k, v in attrs}
        if tag_l == "style":
            self._in_style = True
        elif tag_l == "link" and "stylesheet" in attr_map.get("rel", "").lower().split():
            href = attr_map.get("href", "").strip()
            if href:
                self.hrefs.append(href)

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() == "style":
            self._in_style = False

    def handle_data(self, data: str) -> None:
        if self._in_style:
            self._styles.append(data)


def load_defined_css_classes(html_text: str, base_dir: Path | None = None) -> set[str]:
    lp = _LinkedCssParser()
    lp.feed(html_text)
    css_sources: list[str] = list(lp._styles)
    loaded_paths: set[Path] = set()
    m_theme = re.search(r'<html\b[^>]*\bdata-theme=["\']([^"\']+)["\']', html_text, flags=re.IGNORECASE)
    active_theme = m_theme.group(1).strip().lower() if m_theme else ""
    theme_css_files = ["core.css"]
    if not active_theme or active_theme == "magazine" or "magazine.css" in html_text:
        theme_css_files.append("magazine.css")
    if not active_theme or active_theme == "winning-clinical" or "winning.css" in html_text:
        theme_css_files.append("winning.css")
    for css_name in theme_css_files:
        p = (SKILL_ROOT / "assets" / css_name).resolve()
        if p.is_file():
            loaded_paths.add(p)
            css_sources.append(p.read_text(encoding="utf-8-sig"))
    if base_dir is not None:
        base_real = base_dir.resolve()
        for href in lp.hrefs:
            clean_href = href.split("?", 1)[0].split("#", 1)[0].strip()
            if not clean_href or clean_href.startswith(("http://", "https://", "data:", "//")):
                continue
            cand = (base_real / clean_href).resolve()
            try:
                cand.relative_to(base_real)
            except ValueError:
                continue
            if cand.is_file() and cand not in loaded_paths:
                loaded_paths.add(cand)
                css_sources.append(cand.read_text(encoding="utf-8-sig", errors="replace"))
    joined = "\n".join(_extract_css_selectors(src) for src in css_sources)
    raw_classes = re.findall(r"\.((?:[a-zA-Z0-9_-]|\\.)+)", joined)
    return {c.replace("\\", "") for c in raw_classes}


extract_slide_hashes = _deck_dom.extract_slide_hashes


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
        self._in_style_depth = 0
        self._in_script_depth = 0
        self._svg_transform_depth = 0
        self._svg_stack: list[dict[str, Any]] = []
        self._el_stack: list[dict[str, Any]] = []
        self._italic_stack: list[bool] = []
        self._bold_stack: list[bool] = []
        self._svg_heavy_stack: list[bool] = []
        self._inactive_tab_depth = 0
        self._nav_chrome_depth = 0
        self._svg_viewbox: tuple[float, float, float, float] | None = None
        self._svg_container_px: float = 1700.0
        self._col_context_stack: list[tuple[str, float]] = []
        self._grid_cols_stack: list[dict[str, Any]] = []
        self._italic_depth = 0
        self._svg_heavy_weight_depth = 0
        self._bold_dom_depth = 0
        self.delivery_mode: str = "hybrid"
        self.theme: str = ""
        self._source_note_stack: list[int] = []
        self._cur_slide: dict[str, Any] | None = None
        self._svg_ids_seen: set[str] = set()

        # MWG 1.0 Platform & Accessibility AST State
        self.has_deck = False
        self.has_hud = False
        self.has_notes_drawer = False
        self.notes_drawer_is_popover_dialog = False
        self._a11y_ancestors: list[dict[str, Any]] = []
        self._button_stack: list[dict[str, Any]] = []
        self.has_color_scheme_meta = False
        self.mwg_aria_hidden_focusables: list[tuple[str, str]] = []
        self.mwg_positive_tabindex: list[tuple[str, str]] = []
        self.mwg_nameless_buttons: list[tuple[str, str]] = []
        self.mwg_generic_aria_labels: list[tuple[str, str]] = []
        self.mwg_missing_img_alt: list[tuple[str, str]] = []
        self.mwg_tab_aria_controls: list[tuple[str, str]] = []
        self.tables_missing_th_scope: list[tuple[str, str]] = []

        self.lucide_icons: list[tuple[str, str]] = []
        self.inline_events: list[tuple[str, str]] = []
        self.svg_small_fonts: list[tuple[str, str]] = []
        self.svg_effective_small_fonts: list[tuple[str, str]] = []
        self.svg_cjk_heavy_weights: list[tuple[str, str]] = []
        self.svg_glyph_arrows: list[tuple[str, str]] = []
        self.svg_duplicate_ids: list[tuple[str, str]] = []
        self.cjk_faux_italics: list[tuple[str, str]] = []
        self.hardcoded_colors: list[tuple[str, str, str]] = []
        self.svg_invalid_fills: list[tuple[str, str]] = []
        self.svg_oob_coords: list[tuple[str, str]] = []
        self.banned_classes: list[tuple[str, str]] = []
        self.used_slide_classes: list[tuple[str, str]] = []

    def _current_container_width(self) -> float:
        if self._col_context_stack:
            return self._col_context_stack[-1][1]
        if self._grid_cols_stack:
            gcols = int(self._grid_cols_stack[-1]["cols"])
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

        if tag_l in ("html", "body"):
            dm = attr_map.get("data-delivery-mode", "").strip().lower()
            if dm in VALID_DELIVERY_MODES:
                self.delivery_mode = dm
            th = attr_map.get("data-theme", "").strip().lower()
            if th:
                self.theme = th

        if tag_l == "meta" and attr_map.get("name", "").lower() == "color-scheme" and attr_map.get("content", "").strip():
            self.has_color_scheme_meta = True

        if el_id == "deck":
            self.has_deck = True
        elif el_id == "hud":
            self.has_hud = True
        elif el_id == "notes-drawer":
            self.has_notes_drawer = True
            if tag_l == "dialog" and attr_map.get("popover", "").strip().lower() == "manual":
                self.notes_drawer_is_popover_dialog = True

        if "tabindex" in attr_map:
            try:
                ti_val = int(attr_map["tabindex"].strip())
                if ti_val > 0:
                    self.mwg_positive_tabindex.append((sid_ctx, f"{tag_l}[tabindex={ti_val}]"))
            except ValueError:
                ti_val = None
        else:
            ti_val = None

        if self._in_svg == 0 and tag_l in ("div", "span"):
            if (attr_map.get("aria-label", "").strip() or attr_map.get("aria-labelledby", "").strip()) and not attr_map.get("role", "").strip():
                self.mwg_generic_aria_labels.append((sid_ctx, f"{tag_l}#{el_id}" if el_id else f"{tag_l}.{'.'.join(classes[:2])}"))

        if tag_l == "img" and "alt" not in {k.lower() for k, _ in attrs}:
            self.mwg_missing_img_alt.append((sid_ctx, attr_map.get("src", "img")[:40]))

        if tag_l == "th" and self._in_slide:
            scope_val = attr_map.get("scope", "").strip().lower()
            if scope_val not in ("col", "row", "colgroup", "rowgroup"):
                self.tables_missing_th_scope.append((sid_ctx, f"th#{el_id}" if el_id else "th"))

        if "data-tab-target" in attr_map and "aria-controls" in attr_map:
            self.mwg_tab_aria_controls.append((sid_ctx, f"{tag_l}[data-tab-target={attr_map['data-tab-target']}]"))
        if "aria-selected" in attr_map and "data-tab-target" not in attr_map and attr_map.get("role", "").lower() not in ("tab", "option", "gridcell", "row", "treeitem"):
            self.mwg_tab_aria_controls.append((sid_ctx, f"{tag_l}[aria-selected-without-role]"))

        this_aria_hidden = attr_map.get("aria-hidden", "").strip().lower() == "true"
        this_inert_or_hidden = ("inert" in attr_map) or ("hidden" in attr_map) or ("hidden" in classes)
        if tag_l == "img" and self._button_stack:
            alt_txt = attr_map.get("alt", "").strip()
            btn_depth = self._button_stack[-1]["ancestor_depth"]
            ancestors_hidden = any(a["aria_hidden"] or a["inert_or_hidden"] for a in self._a11y_ancestors[btn_depth:])
            if alt_txt and not this_aria_hidden and not this_inert_or_hidden and not ancestors_hidden:
                self._button_stack[-1]["visible_chars"] += len(alt_txt)

        is_void = tag_l in VOID_HTML_TAGS
        frame: dict[str, Any] | None = None
        if not is_void:
            frame = {
                "tag": tag_l,
                "pushed_a11y": True,
                "pushed_button": False,
                "pushed_col": False,
                "pushed_grid": False,
                "pushed_italic": False,
                "pushed_bold": False,
                "pushed_svg_heavy": False,
                "entered_svg": False,
                "entered_defs": False,
                "entered_transform": False,
                "entered_inactive_tab": False,
                "entered_nav_chrome": False,
                "entered_h1": False,
                "pushed_source_note": False,
                "entered_svg_text": False,
                "entered_style": False,
                "entered_script": False,
                "entered_slide_section": False,
            }
            self._a11y_ancestors.append({
                "tag": tag_l,
                "aria_hidden": this_aria_hidden,
                "inert_or_hidden": this_inert_or_hidden,
            })

        is_hidden_input = tag_l == "input" and attr_map.get("type", "").strip().lower() == "hidden"
        is_native_focusable = (
            (tag_l in ("button", "input", "select", "textarea", "summary") and "disabled" not in attr_map and not is_hidden_input)
            or (tag_l == "a" and "href" in attr_map)
            or (ti_val is not None and ti_val >= 0)
        )
        if is_native_focusable and ti_val != -1 and not this_inert_or_hidden:
            if this_aria_hidden or self._is_inside_aria_hidden_without_inert():
                self.mwg_aria_hidden_focusables.append((sid_ctx, f"{tag_l}#{el_id}" if el_id else tag_l))

        if tag_l == "button" and frame is not None:
            has_aria_name = bool(attr_map.get("aria-label", "").strip() or attr_map.get("aria-labelledby", "").strip())
            self._button_stack.append({
                "sid": sid_ctx,
                "label_id": f"button#{el_id}" if el_id else f"button.{'.'.join(classes[:2])}",
                "has_aria_name": has_aria_name,
                "visible_chars": 0,
                "ancestor_depth": len(self._a11y_ancestors),
            })
            frame["pushed_button"] = True

        if frame is not None:
            if tag_l == "style":
                self._in_style_depth += 1
                frame["entered_style"] = True
            elif tag_l == "script":
                self._in_script_depth += 1
                frame["entered_script"] = True

        for k in attr_map:
            if k.startswith("on"):
                self.inline_events.append((sid_ctx, f"{tag_l}[{k}]"))

        if tag_l == "section" and "slide" in classes and "is-print-clone" not in classes and not self._in_slide:
            self._in_slide = True
            self._slide_section_depth = 1
            if frame is not None:
                frame["entered_slide_section"] = True
            self._col_context_stack.clear()
            self._grid_cols_stack.clear()
            self._italic_stack.clear()
            self._bold_stack.clear()
            self._source_note_stack.clear()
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
                "body_text_chunks": [],
                "svg_text_chunks": [],
                "source_notes": [],
                "has_img": False,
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
                "stair_steps": 0,
                "svg_mark_nums": set(),
                "body_mark_nums": set(),
                "slide_status": attr_map.get("data-slide-status", "filled"),
                "part": attr_map.get("data-part", ""),
            }
        elif tag_l == "section" and self._in_slide and frame is not None:
            self._slide_section_depth += 1
            frame["entered_slide_section"] = True

        if self._in_slide and self._cur_slide is not None:
            sid = self._cur_slide["id"] or f"slide#{len(self.slides)+1}"

            if style_str:
                raw_c = _find_hardcoded_color(style_str, is_style=True)
                if raw_c:
                    self.hardcoded_colors.append((sid, f"{tag_l}[style={raw_c}]", suggest_color_token(raw_c, self._in_svg > 0)))
            for p_attr in ("fill", "stroke", "stop-color", "color"):
                pval = attr_map.get(p_attr, "").strip()
                if pval:
                    raw_c2 = _find_hardcoded_color(pval, is_style=False)
                    if raw_c2:
                        self.hardcoded_colors.append((sid, f"{tag_l}[{p_attr}={pval}]", suggest_color_token(raw_c2, self._in_svg > 0)))

            if not is_void:
                pushed_col = False
                parent_grid = self._grid_cols_stack[-1] if self._grid_cols_stack else None
                asym_child_frac: float | None = None
                if parent_grid and parent_grid["is_grid"]:
                    parent_grid["child_count"] += 1
                    c_idx = parent_grid["child_count"]
                    asym = parent_grid["asym"]
                    if asym == "5-7":
                        asym_child_frac = (5.0 / 12.0) if c_idx == 1 else (7.0 / 12.0)
                    elif asym == "7-5":
                        asym_child_frac = (7.0 / 12.0) if c_idx == 1 else (5.0 / 12.0)
                    elif asym == "8-4":
                        asym_child_frac = (8.0 / 12.0) if c_idx == 1 else (4.0 / 12.0)

                bento_span_map = {
                    "bento-3x1": 3, "bento-4x1": 4, "bento-4x2": 4,
                    "bento-5x2": 5, "bento-6x1": 6, "bento-6x2": 6, "bento-8x1": 8,
                }
                if "scene-media" in classes:
                    self._col_context_stack.append((tag_l, 1740.0 * (7.0 / 12.0) - 44.0))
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
                            parent_cols = int(parent_grid["cols"]) if parent_grid else 12
                            frac = min(1.0, sp / max(1, parent_cols))
                            self._col_context_stack.append((tag_l, 1740.0 * frac - 44.0))
                            pushed_col = True
                            break
                if not pushed_col and asym_child_frac is not None:
                    self._col_context_stack.append((tag_l, 1740.0 * asym_child_frac - 44.0))
                    pushed_col = True
                if not pushed_col and self._col_context_stack:
                    self._col_context_stack.append((tag_l, self._col_context_stack[-1][1]))
                    pushed_col = True
                if frame is not None and pushed_col:
                    frame["pushed_col"] = True

                pushed_grid = False
                if "layout-tri-terminal" in classes or "layout-tri-grid" in classes:
                    self._grid_cols_stack.append({"tag": tag_l, "cols": 3, "is_grid": True, "asym": None, "child_count": 0})
                    pushed_grid = True
                elif "c-bento-grid" in classes:
                    self._grid_cols_stack.append({"tag": tag_l, "cols": 12, "is_grid": True, "asym": None, "child_count": 0})
                    pushed_grid = True
                elif any(c in ("is-grid-split", "grid-asymmetric-5-7") for c in classes):
                    self._grid_cols_stack.append({"tag": tag_l, "cols": 2, "is_grid": True, "asym": "5-7", "child_count": 0})
                    pushed_grid = True
                elif any(c in ("is-grid-biostat", "grid-asymmetric-7-5", "grid-2-7-5") for c in classes):
                    self._grid_cols_stack.append({"tag": tag_l, "cols": 2, "is_grid": True, "asym": "7-5", "child_count": 0})
                    pushed_grid = True
                elif any(c in ("is-grid-8-4", "grid-asymmetric-8-4", "grid-2-8-4") for c in classes):
                    self._grid_cols_stack.append({"tag": tag_l, "cols": 2, "is_grid": True, "asym": "8-4", "child_count": 0})
                    pushed_grid = True
                elif "c-staircase-grid" in classes:
                    self._grid_cols_stack.append({"tag": tag_l, "cols": 4, "is_grid": True, "asym": None, "child_count": 0})
                    pushed_grid = True
                else:
                    for c in classes:
                        m_gc = GRID_COLS_RE.match(c)
                        if m_gc:
                            self._grid_cols_stack.append({"tag": tag_l, "cols": int(m_gc.group(1)), "is_grid": True, "asym": None, "child_count": 0})
                            pushed_grid = True
                            break
                if not pushed_grid and "canvas-card" in classes and self._cur_slide["layout"] in ("split", "hero-split"):
                    self._grid_cols_stack.append({"tag": tag_l, "cols": 2, "is_grid": True, "asym": "5-7", "child_count": 0})
                    pushed_grid = True
                if not pushed_grid and self._grid_cols_stack:
                    self._grid_cols_stack.append({"tag": tag_l, "cols": self._grid_cols_stack[-1]["cols"], "is_grid": False, "asym": None, "child_count": 0})
                    pushed_grid = True
                if frame is not None and pushed_grid:
                    frame["pushed_grid"] = True

            if tag_l == "h1":
                self._in_h1 = True
                if frame is not None:
                    frame["entered_h1"] = True
                self._cur_slide["h1_classes"].extend(classes)

            if "eyebrow-pill" in classes:
                self._cur_slide["eyebrow_pills"] += 1
            if "eyebrow-rule" in classes or "kicker-rule" in classes or "c-reveal-kicker" in classes:
                self._cur_slide["kicker_rules"] += 1
            if "svg-flow-line" in classes and self._inactive_tab_depth == 0:
                self._cur_slide["flow_lines"] += 1
            if "c-case-card" in classes or "c-hospital-card" in classes:
                self._cur_slide["has_case_card"] = True

            if not is_void and frame is not None:
                style_compact = style_str.replace(" ", "").lower()
                is_italic_reset = (
                    ("not-italic" in classes)
                    or ("font-style:normal" in style_compact)
                    or (attr_map.get("font-style", "").strip().lower() == "normal")
                )
                is_italic_here = (
                    (tag_l in ("em", "i") and "not-italic" not in classes and "en-italic" not in classes and "data-lucide" not in attr_map)
                    or ("italic" in classes and "not-italic" not in classes)
                    or ("font-style:italic" in style_compact)
                    or (attr_map.get("font-style", "").strip().lower() == "italic")
                )
                prev_italic = self._italic_stack[-1] if self._italic_stack else False
                cur_italic = False if is_italic_reset else (is_italic_here or prev_italic)
                self._italic_stack.append(cur_italic)
                frame["pushed_italic"] = True
                self._italic_depth = 1 if cur_italic else 0

                is_bold_reset = (
                    ("font-normal" in classes)
                    or ("font-light" in classes)
                    or ("font-medium" in classes)
                    or bool(re.search(r"font-weight\s*:\s*(?:normal|light|lighter|[1-5]00)\b", style_str, re.IGNORECASE))
                )
                is_bold_here = (
                    any(c in BOLD_UTILITY_CLASSES for c in classes)
                    or tag_l in ("h1", "h2", "h3", "strong", "b", "th")
                    or bool(re.search(r"font-weight\s*:\s*(?:bold|bolder|[6-9]00)\b", style_str, re.IGNORECASE))
                )
                prev_bold = self._bold_stack[-1] if self._bold_stack else False
                cur_bold = False if is_bold_reset else (is_bold_here or prev_bold)
                self._bold_stack.append(cur_bold)
                frame["pushed_bold"] = True
                self._bold_dom_depth = 1 if cur_bold else 0

                if self._inactive_tab_depth > 0 or ("c-tab-panel" in classes and "is-active" not in classes):
                    self._inactive_tab_depth += 1
                    frame["entered_inactive_tab"] = True
                if self._nav_chrome_depth > 0 or "c-section-tracker" in classes:
                    self._nav_chrome_depth += 1
                    frame["entered_nav_chrome"] = True

            if tag_l == "img" and self._inactive_tab_depth == 0:
                self._cur_slide["has_img"] = True

            if "source-note" in classes:
                self._cur_slide["has_source_note"] = True
                if not is_void and frame is not None:
                    self._cur_slide["source_notes"].append({
                        "text_chunks": [],
                        "tier": attr_map.get("data-source-tier", "").strip().lower(),
                        "source": attr_map.get("data-source", "").strip(),
                        "date": attr_map.get("data-source-date", "").strip(),
                    })
                    self._source_note_stack.append(len(self._cur_slide["source_notes"]) - 1)
                    frame["pushed_source_note"] = True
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
            if "data-mark-n" in attr_map and attr_map["data-mark-n"].strip().isdigit() and self._inactive_tab_depth == 0:
                mk_n = int(attr_map["data-mark-n"].strip())
                if self._in_svg > 0:
                    self._cur_slide["svg_mark_nums"].add(mk_n)
                else:
                    self._cur_slide["body_mark_nums"].add(mk_n)

            if self._inactive_tab_depth == 0 and tag_l != "header":
                if "stair-step" in classes:
                    self._cur_slide["stair_steps"] += 1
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

            paint_blob = " ".join([
                " ".join(classes),
                style_str,
                attr_map.get("fill", ""),
                attr_map.get("stroke", ""),
                attr_map.get("stop-color", ""),
                attr_map.get("color", ""),
            ])
            is_window_dot = tag_l == "circle" and attr_map.get("r", "") in ("3.2", "5", "5.5", "6")
            if tag_l == "defs" and not is_void:
                self._in_defs += 1
                if frame is not None:
                    frame["entered_defs"] = True
            if not is_window_dot and self._in_defs == 0 and tag_l != "marker":
                if ROSE_TOKEN_RE.search(paint_blob):
                    self._cur_slide["rose_hits"] += 1
                    self._cur_slide["color_families"].add("rose")
                if AMBER_TOKEN_RE.search(paint_blob):
                    self._cur_slide["amber_hits"] += 1
                    self._cur_slide["color_families"].add("amber")
                if INDIGO_TOKEN_RE.search(paint_blob):
                    self._cur_slide["color_families"].add("indigo")
                if SECONDARY_TOKEN_RE.search(paint_blob):
                    self._cur_slide["color_families"].add("secondary")
                if ACCENT_TOKEN_RE.search(paint_blob):
                    self._cur_slide["color_families"].add("accent")

            for c in classes:
                if BANNED_CLASS_TOKEN_RE.match(c):
                    self.banned_classes.append((sid, c))
                self.used_slide_classes.append((sid, c))

            if "data-lucide" in attr_map:
                self.lucide_icons.append((sid, attr_map["data-lucide"].strip().lower()))

            if tag_l == "svg" and not is_void:
                self._in_svg += 1
                if frame is not None:
                    frame["entered_svg"] = True
                if len(self._svg_stack) == 0:
                    self._svg_container_px = self._current_container_width()
                    if self._inactive_tab_depth == 0:
                        self._cur_slide["svg_count"] += 1
                    if attr_map.get("viewbox", "") in ("0 0 680 56", "0 0 760 56"):
                        self._cur_slide["pulse_wave_like"] = True
                vb_raw = attr_map.get("viewbox", "")
                parent_vb = self._svg_stack[-1]["viewbox"] if self._svg_stack else None
                cur_vb = parent_vb
                try:
                    nums = [float(x) for x in re.split(r"[\s,]+", vb_raw.strip()) if x]
                except ValueError:
                    nums = []
                if len(nums) == 4:
                    cur_vb = (nums[0], nums[1], nums[2], nums[3])
                self._svg_stack.append({
                    "viewbox": cur_vb,
                    "container_px": self._svg_stack[-1]["container_px"] if self._svg_stack else self._svg_container_px,
                })
                self._svg_viewbox = cur_vb

            if self._in_svg > 0:
                if el_id:
                    if el_id in self._svg_ids_seen:
                        self.svg_duplicate_ids.append((sid, el_id))
                    self._svg_ids_seen.add(el_id)

                if not is_void and "transform" in attr_map and attr_map["transform"].strip():
                    self._svg_transform_depth += 1
                    if frame is not None:
                        frame["entered_transform"] = True

                if tag_l == "text" and not is_void:
                    self._in_svg_text = True
                    if frame is not None:
                        frame["entered_svg_text"] = True
                fw_val = attr_map.get("font-weight", "").strip().lower()
                if not fw_val and style_str:
                    m_fw = re.search(r"font-weight\s*:\s*([a-zA-Z0-9]+)", style_str, flags=re.IGNORECASE)
                    if m_fw:
                        fw_val = m_fw.group(1).strip().lower()
                if not is_void and frame is not None:
                    prev_svg_heavy = self._svg_heavy_stack[-1] if self._svg_heavy_stack else False
                    if fw_val in ("800", "900", "black", "extrabold"):
                        cur_svg_heavy = True
                    elif fw_val in ("normal", "bold", "100", "200", "300", "400", "500", "600", "700"):
                        cur_svg_heavy = False
                    else:
                        cur_svg_heavy = prev_svg_heavy
                    self._svg_heavy_stack.append(cur_svg_heavy)
                    frame["pushed_svg_heavy"] = True
                    self._svg_heavy_weight_depth = 1 if cur_svg_heavy else 0

                for paint_attr in ("fill", "stroke"):
                    pval = attr_map.get(paint_attr, "")
                    if SVG_GRADIENT_VAR_RE.search(pval) or "linear-gradient" in pval:
                        self.svg_invalid_fills.append((sid, f"{tag_l}[{paint_attr}={pval}]"))
                if style_str and (SVG_GRADIENT_VAR_RE.search(style_str) or re.search(r"(?:fill|stroke)\s*:\s*linear-gradient", style_str, flags=re.IGNORECASE)):
                    self.svg_invalid_fills.append((sid, f"{tag_l}[style-gradient]"))

                raw_fs_attr = attr_map.get("font-size", "").strip()
                if not raw_fs_attr and style_str:
                    m_fs = re.search(r"font-size\s*:\s*([\d.]+(?:px|pt|rem|em)?)", style_str, flags=re.IGNORECASE)
                    if m_fs:
                        raw_fs_attr = m_fs.group(1)
                if raw_fs_attr:
                    fs_val = _parse_svg_font_size_px(raw_fs_attr)
                    if fs_val is not None:
                        if fs_val < 14.0:
                            self.svg_small_fonts.append((sid, f"raw={raw_fs_attr} (<14px)"))
                        elif self._svg_viewbox and self._svg_viewbox[2] > 0 and self._svg_viewbox[3] > 0:
                            w_scale = self._svg_container_px / self._svg_viewbox[2]
                            h_scale = 820.0 / self._svg_viewbox[3]
                            scale = min(w_scale, h_scale)
                            eff_px = fs_val * scale
                            if eff_px < 15.0:
                                min_raw = int((15.2 / max(0.01, scale)) + 0.99)
                                self.svg_effective_small_fonts.append(
                                    (sid, f"effective={eff_px:.1f}px (raw={fs_val:.1f}px in viewBox={self._svg_viewbox[2]:.0f}x{self._svg_viewbox[3]:.0f}, container_w≈{self._svg_container_px:.0f}px; set font-size>={min_raw})")
                                )
                has_local_transform = "transform" in attr_map and bool(attr_map["transform"].strip())
                if tag_l == "text" and self._svg_viewbox and self._svg_transform_depth == 0 and not has_local_transform and "x" in attr_map and "y" in attr_map:
                    try:
                        tx, ty = float(attr_map["x"]), float(attr_map["y"])
                        vx, vy, vw, vh = self._svg_viewbox
                        if tx < vx - 20 or tx > vx + vw + 20 or ty < vy - 25 or ty > vy + vh + 25:
                            self.svg_oob_coords.append((sid, f"text({tx},{ty}) outside viewBox({vw}x{vh})"))
                    except ValueError:
                        pass

        if frame is not None:
            self._el_stack.append(frame)

    def _unwind_frame(self, frame: dict[str, Any]) -> None:
        if frame.get("pushed_button") and self._button_stack:
            btn_rec = self._button_stack.pop()
            if not btn_rec["has_aria_name"] and btn_rec["visible_chars"] == 0:
                self.mwg_nameless_buttons.append((btn_rec["sid"], btn_rec["label_id"]))
        if frame.get("pushed_a11y") and self._a11y_ancestors:
            self._a11y_ancestors.pop()
        if frame.get("entered_style") and self._in_style_depth > 0:
            self._in_style_depth -= 1
        if frame.get("entered_script") and self._in_script_depth > 0:
            self._in_script_depth -= 1
        if frame.get("pushed_col") and self._col_context_stack:
            self._col_context_stack.pop()
        if frame.get("pushed_grid") and self._grid_cols_stack:
            self._grid_cols_stack.pop()
        if frame.get("pushed_italic") and self._italic_stack:
            self._italic_stack.pop()
            self._italic_depth = 1 if (self._italic_stack and self._italic_stack[-1]) else 0
        if frame.get("pushed_bold") and self._bold_stack:
            self._bold_stack.pop()
            self._bold_dom_depth = 1 if (self._bold_stack and self._bold_stack[-1]) else 0
        if frame.get("pushed_svg_heavy") and self._svg_heavy_stack:
            self._svg_heavy_stack.pop()
            self._svg_heavy_weight_depth = 1 if (self._svg_heavy_stack and self._svg_heavy_stack[-1]) else 0
        if frame.get("entered_defs") and self._in_defs > 0:
            self._in_defs -= 1
        if frame.get("entered_transform") and self._svg_transform_depth > 0:
            self._svg_transform_depth -= 1
        if frame.get("entered_svg_text"):
            self._in_svg_text = False
        if frame.get("entered_h1"):
            self._in_h1 = False
        if frame.get("pushed_source_note") and self._source_note_stack:
            self._source_note_stack.pop()
        if frame.get("entered_inactive_tab") and self._inactive_tab_depth > 0:
            self._inactive_tab_depth -= 1
        if frame.get("entered_nav_chrome") and self._nav_chrome_depth > 0:
            self._nav_chrome_depth -= 1
        if frame.get("entered_svg") and self._in_svg > 0:
            self._in_svg -= 1
            if self._svg_stack:
                self._svg_stack.pop()
            self._svg_viewbox = self._svg_stack[-1]["viewbox"] if self._svg_stack else None
            if self._in_svg == 0:
                self._svg_heavy_stack.clear()
                self._svg_heavy_weight_depth = 0
                self._svg_transform_depth = 0
        if frame.get("entered_slide_section") and self._slide_section_depth > 0:
            self._slide_section_depth -= 1
            if self._slide_section_depth == 0:
                if self._cur_slide is not None:
                    self.slides.append(self._cur_slide)
                self._in_slide = False
                self._cur_slide = None
                self._inactive_tab_depth = 0
                self._nav_chrome_depth = 0
                self._italic_depth = 0
                self._bold_dom_depth = 0
                self._italic_stack.clear()
                self._bold_stack.clear()
                self._source_note_stack.clear()
                self._col_context_stack.clear()
                self._grid_cols_stack.clear()

    def handle_endtag(self, tag: str) -> None:
        tag_l = tag.lower()
        if tag_l in VOID_HTML_TAGS:
            return
        match_idx = -1
        for i in range(len(self._el_stack) - 1, -1, -1):
            if self._el_stack[i]["tag"] == tag_l:
                match_idx = i
                break
        if match_idx == -1:
            return
        while len(self._el_stack) > match_idx:
            self._unwind_frame(self._el_stack.pop())

    def handle_data(self, data: str) -> None:
        if self._in_style_depth > 0 or self._in_script_depth > 0:
            return
        cleaned = data.strip()
        if cleaned and self._button_stack:
            btn_depth = self._button_stack[-1]["ancestor_depth"]
            hidden_now = any(a["aria_hidden"] or a["inert_or_hidden"] for a in self._a11y_ancestors[btn_depth:])
            if not hidden_now:
                self._button_stack[-1]["visible_chars"] += len(cleaned)

        if self._in_slide and self._cur_slide is not None:
            if not cleaned:
                return
            sid = self._cur_slide["id"] or f"slide#{len(self.slides)+1}"
            if self._in_svg > 0 and self._in_svg_text and (GLYPH_ARROW_ONLY_RE.match(cleaned) or GLYPH_ARROW_ANY_RE.search(cleaned)):
                self.svg_glyph_arrows.append((sid, cleaned))
            if self._italic_depth > 0 and CJK_CHAR_RE.search(cleaned):
                self.cjk_faux_italics.append((sid, cleaned[:24]))
            if self._in_svg > 0 and self._svg_heavy_weight_depth > 0 and CJK_CHAR_RE.search(cleaned):
                self.svg_cjk_heavy_weights.append((sid, cleaned[:24]))
            if self._in_h1:
                self._cur_slide["h1_chunks"].append(cleaned)
            if self._in_svg > 0 and self._in_svg_text and self._inactive_tab_depth == 0:
                self._cur_slide["svg_text_chunks"].append(cleaned)
            if self._in_svg == 0 and self._source_note_stack:
                sn_idx = self._source_note_stack[-1]
                if 0 <= sn_idx < len(self._cur_slide["source_notes"]):
                    self._cur_slide["source_notes"][sn_idx]["text_chunks"].append(cleaned)
            if self._in_svg == 0 and self._inactive_tab_depth == 0 and self._nav_chrome_depth == 0:
                self._cur_slide["text_chunks"].append(cleaned)
                if not self._in_h1:
                    self._cur_slide["body_text_chunks"].append(cleaned)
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
                    f"[Keynote 波浪控场 -8] 连续 {heavy_arch_streak} 页停留在高文字密度理论/架构页（至 P{idx:02d}） -> Fix: 在中间穿插 [data-live-demo]、.c-case-card 实证页或 data-page-role='pivot' 宣言页。"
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
                    f"[Keynote 5-8分钟节律 -6] 时段 {win_start//60:02d}:{win_start%60:02d}–{cum_sec//60:02d}:{cum_sec%60:02d} ({', '.join(win_slides)}) 叙事模式单一 ({sorted(win_modes)}) -> Fix: 每 5-8 分钟切换 LIVE-DEMO / PROOF / BENTO / REVEAL 模式。"
                )
            win_start = cum_sec
            win_modes.clear()
            win_slides.clear()

    return notes, min(14, penalty), wave_trace


def compute_dual_lens_scorecard(auditor: DeckASTAuditor, html_text: str) -> dict[str, Any]:
    slides = auditor.slides
    dmode = auditor.delivery_mode if auditor.delivery_mode in VALID_DELIVERY_MODES else "hybrid"
    budgets = _mode_budgets(dmode)
    layout_meta = load_layout_metadata()
    diag = {
        "englishTitles": 0,
        "reconciledMetricSlides": 0,
        "unreconciledMetricSlides": 0,
        "archetypeStreaks": 0,
    }

    if not slides:
        return {
            "overallScore": 0.0,
            "consultingPartnerScore": 0,
            "keynoteDirectorScore": 0,
            "deliveryMode": dmode,
            "consultingFindings": ["[ZERO-SLIDES] 未检测到任何 <section class='slide'> 页面。"],
            "keynoteFindings": ["[ZERO-SLIDES] 无法评估舞台节奏与开放画布。"],
            "stageWaveRhythm": "",
            "horizontalStoryline": [],
            "storylineDiagnostics": diag,
        }

    total = len(slides)
    body_slides = [
        (i, s) for i, s in enumerate(slides, 1)
        if s["role"] not in ("cover", "closing", "section")
    ]
    has_body = len(body_slides) > 0
    c_total = len(body_slides) if has_body else 1

    consulting_score = 100
    keynote_score = 100
    consulting_notes: list[str] = []
    keynote_notes: list[str] = []

    colon_slides = []
    weak_verb_slides = []
    unreconciled_slides = []
    storyline: list[str] = []
    arch_run: list[str] = []
    prev_arch = ""
    for idx, sl in body_slides:
        h1 = "".join(sl["h1_chunks"])
        is_pivot = (sl["role"] in PIVOT_ROLES) or (sl["layout"] in PIVOT_LAYOUTS)
        tag_prefix = f"{sl['layout']}·{sl['role']}" if is_pivot else sl["layout"]
        storyline.append(f"P{idx:02d} [{tag_prefix}] {h1}")

        cur_arch = layout_meta.get(sl["layout"], {}).get("visualArchetype", sl["layout"])
        if cur_arch == prev_arch and cur_arch:
            arch_run.append(f"P{idx:02d}")
            if len(arch_run) == 3:
                diag["archetypeStreaks"] += 1
        else:
            prev_arch = cur_arch
            arch_run = [f"P{idx:02d}"]

        is_en = _is_english_dominant(h1)
        if is_en:
            diag["englishTitles"] += 1
        if not is_pivot and not budgets["exempt_action_title"]:
            if is_en:
                if EN_TOPIC_COLON_RE.search(h1):
                    colon_slides.append(f"P{idx:02d}")
                if not EN_CAUSAL_VERB_RE.search(h1):
                    weak_verb_slides.append(f"P{idx:02d}")
            else:
                if TOPIC_COLON_RE.search(h1):
                    colon_slides.append(f"P{idx:02d}")
                if not CAUSAL_VERB_RE.search(h1):
                    weak_verb_slides.append(f"P{idx:02d}")

        h_metrics = _extract_headline_metrics(h1)
        body_svg = " ".join(sl.get("body_text_chunks", []) + sl.get("svg_text_chunks", []))
        if h_metrics and body_svg.strip() and not sl.get("has_img") and sl.get("slide_status") != "ghost":
            unrec = _deck_evidence.extract_unreconciled_headline_metrics(h1, body_svg)
            if not unrec:
                diag["reconciledMetricSlides"] += 1
            else:
                diag["unreconciledMetricSlides"] += 1
                unreconciled_slides.append(f"P{idx:02d}")

    if has_body:
        colon_ratio = len(colon_slides) / c_total
        if colon_ratio > 0.25:
            pen = min(22, int(colon_ratio * 35))
            consulting_score -= pen
            consulting_notes.append(
                f"[McKinsey 标题穿透力 -{pen}] {len(colon_slides)}/{c_total} 页常规标题为“短名词+冒号” ({', '.join(colon_slides[:8])}) -> Fix: 改写为因果判断句，或为戏剧转折页声明 data-page-role='pivot'。"
            )
        if len(weak_verb_slides) / c_total > 0.30:
            consulting_score -= 8
            consulting_notes.append(
                f"[McKinsey 因果动词密度 -8] 部分分析页标题缺少明确动作谓语 ({', '.join(weak_verb_slides[:6])}) -> Fix: 嵌入因果/动作动词（中文如重构/压降/打通，英文如 cuts/drives/scales）。"
            )
        if unreconciled_slides:
            pen = min(10, len(unreconciled_slides) * 4)
            consulting_score -= pen
            consulting_notes.append(
                f"[PwC/McKinsey 标题口径对账 -{pen}] 标题数字未在当页正文或 SVG 数据中复现 ({', '.join(unreconciled_slides[:6])}) -> Fix: 在正文指标或图表中显式落盘对应数值以消除口号悬空。"
            )
        if diag["archetypeStreaks"] > 0:
            pen = min(8, diag["archetypeStreaks"] * 4)
            consulting_score -= pen
            consulting_notes.append(
                f"[Accenture 视觉骨架同构 -{pen}] 检出 {diag['archetypeStreaks']} 组连续 3 页共用同一视觉原型 (visualArchetype) -> Fix: 跨原型交替排布（图表/流程/矩阵/表格）。"
            )

        zero_svg_content = [
            f"P{i:02d}" for i, s in body_slides
            if s["svg_count"] == 0 and s["table_rows"] == 0 and s["bento_cells"] == 0
            and not s["interactions"] and s["layout"] not in PIVOT_LAYOUTS
        ]
        if dmode != "editorial" and len(zero_svg_content) > max(1, int(c_total * 0.15)):
            consulting_score -= 10
            consulting_notes.append(
                f"[Accenture 架构具象化 -10] 纯文字无图谱正文页偏多 ({', '.join(zero_svg_content[:6])}) -> Fix: 嵌入 data-svg-chart 参数化图谱、表格或交互控件。"
            )

        live_demo_count = sum(1 for _, s in body_slides if "live-demo" in s["interactions"])
        tabs_count = sum(1 for _, s in body_slides if "tabs" in s["interactions"])
        if dmode in ("hybrid", "stage") and total >= 15 and live_demo_count == 0 and tabs_count == 0:
            consulting_score -= 5
            consulting_notes.append(
                "[PwC/Keynote 眼见为实演示 -5] 中大型演示未启用 [data-live-demo] 或 data-tabs -> Fix: 至少在核心业务流页加入 1 处声明式回放或选项卡。"
            )

        heavy_box_slides = []
        for i, s in body_slides:
            is_bento = s["role"] == "summary" or s["layout"] == "bento-summary"
            is_piv = s["role"] in ("breather", "pivot") or s["layout"] in ("billboard", "focus")
            box_cap = budgets["box_bento"] if is_bento else (budgets["box_pivot"] if is_piv else budgets["box_content"])
            if s["boxed_cards"] > box_cap:
                heavy_box_slides.append(f"P{i:02d}({s['boxed_cards']}框)")

        open_canvas_total = sum(s["open_rows"] for _, s in body_slides)
        hammer_total = sum(s["hammers"] for s in slides)

        if len(heavy_box_slides) > int(c_total * 0.20):
            pen = min(18, len(heavy_box_slides) * 3)
            keynote_score -= pen
            keynote_notes.append(
                f"[Apple 留白与去套娃 -{pen}] {len(heavy_box_slides)} 页常规页容器拥挤 ({', '.join(heavy_box_slides[:6])}) -> Fix: 改用无框 .stage-open / .c-open-row，或将总览页设为 data-layout='bento-summary'。"
            )
        if dmode != "leave-behind" and c_total >= 8 and open_canvas_total == 0:
            keynote_score -= 8
            keynote_notes.append(
                "[Apple 开放画布 -8] 全篇未使用无框开放原语 -> Fix: 在图表或对比行使用 .stage-open / .c-open-row / .c-muted-item。"
            )
        hammer_min_slides = 8 if dmode == "stage" else 6
        if budgets["require_hammer"] and c_total >= hammer_min_slides and hammer_total < max(2, c_total // 6):
            keynote_score -= 10
            keynote_notes.append(
                f"[Tesla 数字视觉锤 -10] 全篇仅检出 {hammer_total} 处巨幅视觉锚点 -> Fix: 在关键指标页使用 .c-hammer-mega 或 .c-metric-hammer。"
            )
    else:
        for idx, sl in enumerate(slides, 1):
            h1 = "".join(sl["h1_chunks"])
            storyline.append(f"P{idx:02d} [{sl['layout']}·{sl['role']}] {h1}")

    wave_notes, wave_pen, wave_trace = evaluate_stage_wave_cadence(slides)
    if wave_pen > 0:
        keynote_score -= wave_pen
        keynote_notes.extend(wave_notes)

    noisy_motion_slides = [f"P{i:02d}({s['flow_lines']}条)" for i, s in enumerate(slides, 1) if s["flow_lines"] > 4]
    if noisy_motion_slides:
        pen = min(10, len(noisy_motion_slides) * 4)
        keynote_score -= pen
        keynote_notes.append(
            f"[Apple/Fluent 动态克制 -{pen}] 单页并发超过 4 条虚线流光 ({', '.join(noisy_motion_slides[:5])}) -> Fix: 次要连接线改用实线 stroke + marker 箭头。"
        )
    if auditor.svg_glyph_arrows:
        keynote_score -= 5
        keynote_notes.append(
            f"[Apple/Accenture 矢量工艺 -5] SVG 内检出 {len(auditor.svg_glyph_arrows)} 处字符箭头 -> Fix: 改用 <defs><marker> 矢量箭头。"
        )

    if has_body:
        total_dom_chars = sum(s["total_chars"] for _, s in body_slides) or 1
        total_bold_chars = sum(s["bold_chars"] for _, s in body_slides)
        bold_ratio = total_bold_chars / total_dom_chars
        if bold_ratio > 0.72:
            keynote_score -= 8
            keynote_notes.append(
                f"[Apple/Fluent 字重反差 -8] 正文粗体字符占比 {bold_ratio:.0%} (>72%) -> Fix: 说明段落改用 font-normal / t-secondary，仅对核心标签加粗。"
            )
    if auditor.svg_cjk_heavy_weights:
        keynote_score -= 6
        keynote_notes.append(
            f"[Apple/Fluent 防糊字 -6] SVG 内检出 {len(auditor.svg_cjk_heavy_weights)} 处 800/900 超重汉字字重 -> Fix: 将 SVG 汉字 font-weight 降至 600 或 700。"
        )

    if has_body:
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
                f"[Fluent/Tesla 色彩熵超载 -{pen}] 单页混用 >=4 种彩色语义族 ({', '.join(rainbow_slides[:5])}) -> Fix: 收敛至主色 --accent + 辅色 --accent-indigo，保留玫瑰红/琥珀黄给真实红线告警。"
            )
        elif len(amber_heavy_slides) > max(1, total // 8):
            keynote_score -= 6
            keynote_notes.append(
                f"[Fluent 琥珀色收敛 -6] 多页高频使用琥珀黄 ({', '.join(amber_heavy_slides[:5])}) -> Fix: 常规第 3 列改用 --accent-indigo / .t-indigo。"
            )

    rose_pages = [f"P{i:02d}({s['rose_hits']})" for i, s in enumerate(slides, 1) if s["rose_hits"] > 0]
    if total >= 6 and (len(rose_pages) / total) > 0.25:
        pen = min(16, int((len(rose_pages) / total) * 30))
        keynote_score -= pen
        keynote_notes.append(
            f"[Fluent 警戒色克制 -{pen}] 全篇 {len(rose_pages)}/{total} 页使用玫瑰红 ({', '.join(rose_pages[:6])}) -> Fix: 历史旧方案对比改用中性灰 .c-muted-item。"
        )

    pulse_waves = sum(1 for s in slides if s["pulse_wave_like"])
    if pulse_waves > 3:
        keynote_score -= 8
        keynote_notes.append(
            f"[Keynote 舞台节律 -8] keynote_pulse_wave 重复出现 {pulse_waves} 次 -> Fix: 仅在首尾 hero 页保留脉冲波。"
        )

    has_hd_stage_bg = "data:image/" in html_text
    if not has_hd_stage_bg and total >= 10:
        keynote_notes.append(
            "[Keynote 首尾视觉提示] 首尾页仅使用纯 CSS 渐变 -> Fix: 建议通过 --cover-bg-dark/--cover-bg-light 注入 16:9 双模背景图。"
        )

    consulting_score = max(0, consulting_score)
    keynote_score = max(0, keynote_score)
    w_con, w_key = budgets["weights"]
    overall = round(consulting_score * w_con + keynote_score * w_key, 1)

    return {
        "overallScore": overall,
        "consultingPartnerScore": consulting_score,
        "keynoteDirectorScore": keynote_score,
        "deliveryMode": dmode,
        "consultingFindings": consulting_notes,
        "keynoteFindings": keynote_notes,
        "stageWaveRhythm": " -> ".join(wave_trace),
        "horizontalStoryline": storyline,
        "storylineDiagnostics": diag,
    }


def _collect_audit_records_internal(
    auditor: DeckASTAuditor,
    html_text: str,
    base_dir: Path | None = None,
) -> tuple[
    list[tuple[Any, str | None, str]],
    list[tuple[Any, str | None, str]],
    dict[str, bool],
    int,
]:
    """Return `(scoped_errors, scoped_warnings, mwg_gate_base_pass, mwg_total)`."""
    layout_meta = load_layout_metadata()
    valid_layouts = set(layout_meta.keys())
    budgets = _mode_budgets(auditor.delivery_mode)
    dmode = budgets["mode"]
    valid_icons = load_valid_icons()
    defined_classes = load_defined_css_classes(html_text, base_dir=base_dir)
    allowed_structural = {
        "lucide", "is-active", "active", "is-spotlighted", "is-step-active", "has-spotlight", "is-stepping",
        "has-steps", "is-step-pending", "is-step-revealed", "is-step-current",
        "slide-num", "kpi-label", "kpi-value", "kpi-sub", "stat-name", "stat-val", "item-icon", "item-title",
        "item-desc", "lego-title", "lego-code", "intent-icon", "hospital-avatar", "hospital-info",
        "hospital-name", "hospital-scene", "hospital-result", "case-avatar", "case-info", "case-name",
        "case-scene", "case-result", "quote-text", "quote-author", "eyebrow-pill", "eyebrow-rule", "kicker-rule",
        "is-title-md", "is-title-lg", "is-title-xl", "is-cjk-hammer", "hammer-unit", "en-italic", "nowrap",
        "t-indigo", "swiss-left-indigo", "is-indigo", "stage-open", "surface-ghost",
        "c-sparkbar", "spark-track", "spark-fill", "c-harvey", "c-assumption-strip",
        "c-staircase-grid", "stair-step", "c-lever-stage", "c-z-stage",
        "is-grid-split", "is-grid-biostat", "is-grid-8-4",
        "grid-asymmetric-5-7", "grid-asymmetric-7-5", "grid-asymmetric-8-4", "is-print-clone",
        "slide-billboard", "c-billboard-hero", "c-hammer-mega",
        "c-multiplier-bar", "mult-row", "mult-meta", "mult-track", "mult-fill", "is-baseline", "is-hero",
        "c-live-demo", "c-demo-toolbar", "c-demo-dots", "c-demo-title", "c-demo-controls", "c-demo-clock",
        "c-demo-play-btn", "c-demo-stage", "c-demo-step", "is-demo-running", "is-demo-visible", "is-demo-current",
        "c-bento-grid", "bento-cell", "bento-4x2", "bento-5x2", "bento-6x2", "bento-6x1", "bento-4x1", "bento-3x1", "bento-8x1",
        "c-reveal-kicker", "layout-bento-summary", "layout-reveal", "layout-billboard",
        "layout-full-bleed-media", "layout-split-photo-bleed", "layout-blackout-statement",
        "bleed-media-layer", "bleed-scrim-bottom", "bleed-caption-panel",
        "split-bleed-visual", "split-bleed-copy", "blackout-claim",
        "visually-hidden", "keynote-bg-stage", "notes-close-btn",
        "c-data-needed-sticker", "c-ghost-wireframe", "c-placeholder-pill",
        "c-status-chip", "is-pass", "is-watch", "is-fail",
        "c-basis-strip", "c-equation-row", "c-eq-card", "is-result", "c-eq-op",
        "c-from-to-grid", "c-mark-badge",
        "layout-bar-table", "layout-dumbbell-gap", "layout-estimate-model",
    }
    gov_meta = _deck_evidence.extract_governance_from_html(html_text)
    is_compile_deck = bool(gov_meta and gov_meta.get("compile"))

    errors: list[tuple[Any, str | None, str]] = []
    warnings: list[tuple[Any, str | None, str]] = []
    mwg_gates: dict[str, bool] = {
        "MWG-HTML-01": False,
        "MWG-UI-01": False,
        "MWG-A11Y-01": False,
        "MWG-A11Y-02": False,
        "MWG-A11Y-03": False,
        "MWG-A11Y-04": False,
        "MWG-UI-02": False,
        "MWG-MOTION-01": False,
    }
    mwg_checks_total = len(mwg_gates)

    if LAZY_PLACEHOLDER_RE.search(html_text):
        errors.append((None, None, "Detected lazy truncation placeholder or TODO comment in HTML -> Fix: write all slides completely in source fragments and recompile."))
    if not auditor.has_deck:
        errors.append((None, None, "Missing required <main id='deck'> stage container -> Fix: compile via scripts/build_standalone.py instead of hand-writing full HTML."))
    if not auditor.has_hud:
        errors.append((None, None, "Missing required <nav id='hud'> stage control bar -> Fix: compile via scripts/build_standalone.py."))
    if not auditor.has_notes_drawer:
        errors.append((None, None, "Missing required <dialog id='notes-drawer' popover> teleprompter dialog -> Fix: compile via scripts/build_standalone.py."))

    # MWG 1.0 Structural Gates
    if auditor.has_color_scheme_meta:
        mwg_gates["MWG-HTML-01"] = True
    else:
        errors.append((None, "MWG-HTML-01", "[MWG-HTML-01] Missing <meta name='color-scheme' content='dark light'> in <head> -> Fix: recompile with build_standalone.py."))

    if auditor.notes_drawer_is_popover_dialog:
        mwg_gates["MWG-UI-01"] = True
    elif auditor.has_notes_drawer:
        warnings.append((None, "MWG-UI-01", "[MWG-UI-01] #notes-drawer should use native Top-Layer <dialog popover='manual'> -> Fix: rebuild from starter-components/index-skeleton.html."))

    if not auditor.mwg_aria_hidden_focusables:
        mwg_gates["MWG-A11Y-01"] = True
    else:
        for sid, item in auditor.mwg_aria_hidden_focusables:
            errors.append((sid if sid != "global" else None, "MWG-A11Y-01", f"[MWG-A11Y-01] Focusable element inside aria-hidden='true' without inert/hidden ({sid}: {item}) -> Fix: remove aria-hidden='true' or use inert on inactive containers."))

    if not auditor.mwg_positive_tabindex:
        mwg_gates["MWG-A11Y-02"] = True
    else:
        for sid, item in auditor.mwg_positive_tabindex:
            errors.append((sid if sid != "global" else None, "MWG-A11Y-02", f"[MWG-A11Y-02] Forbidden positive tabindex (>0) ({sid}: {item}) -> Fix: use tabindex='0' or native <button> DOM order."))

    if not auditor.mwg_nameless_buttons and not auditor.mwg_generic_aria_labels:
        mwg_gates["MWG-A11Y-03"] = True
    else:
        for sid, item in auditor.mwg_nameless_buttons:
            errors.append((sid if sid != "global" else None, "MWG-A11Y-03", f"[MWG-A11Y-03] <button> lacks accessible name ({sid}: {item}) -> Fix: add explicit aria-label='...' (title alone is insufficient)."))
        for sid, item in auditor.mwg_generic_aria_labels:
            warnings.append((sid if sid != "global" else None, "MWG-A11Y-03", f"[MWG-A11Y-03] aria-label on generic <div>/<span> without role ({sid}: {item}) -> Fix: remove aria-label or add semantic role='region'/'img'."))

    if not auditor.mwg_missing_img_alt:
        mwg_gates["MWG-A11Y-04"] = True
    else:
        for sid, item in auditor.mwg_missing_img_alt:
            errors.append((sid if sid != "global" else None, "MWG-A11Y-04", f"[MWG-A11Y-04] <img> missing mandatory alt attribute ({sid}: {item}) -> Fix: add descriptive alt='...' or alt='' for decorative graphics."))

    if not auditor.mwg_tab_aria_controls:
        mwg_gates["MWG-UI-02"] = True
    else:
        for sid, item in auditor.mwg_tab_aria_controls:
            warnings.append((sid if sid != "global" else None, "MWG-UI-02", f"[MWG-UI-02] Tab ARIA violation ({sid}: {item}) -> Fix: omit aria-controls on [data-tab-target] buttons; slide-engine.js wires ARIA automatically."))

    non_core_css = "\n".join(
        re.sub(r"/\*.*?\*/", "", m.group(2), flags=re.DOTALL)
        for m in re.finditer(r"<style\b([^>]*)>(.*?)</style>", html_text, flags=re.DOTALL | re.IGNORECASE)
        if 'data-web-slide-asset="core.css"' not in m.group(1) and "data-web-slide-asset='core.css'" not in m.group(1)
    )
    has_custom_keyframes = "@keyframes" in non_core_css
    has_custom_reduced_motion = "prefers-reduced-motion" in non_core_css
    if (not has_custom_keyframes) or has_custom_reduced_motion:
        mwg_gates["MWG-MOTION-01"] = True
    else:
        warnings.append((None, "MWG-MOTION-01", "[MWG-MOTION-01] @keyframes animations detected without @media (prefers-reduced-motion) protection -> Fix: wrap custom animations in @media (prefers-reduced-motion: no-preference)."))

    for sid, item in auditor.tables_missing_th_scope:
        warnings.append((sid if sid != "global" else None, None, f"[MWG-A11Y-TABLE] <th> missing explicit scope attribute ({sid}: {item}) -> Fix: add scope='col' or scope='row' on every <th>."))

    if not auditor.slides:
        errors.append((None, None, "Zero <section class='slide'> elements found -> Fix: wrap each slide in <section class='slide' data-slide-id='...' data-layout='...'>."))
    for sid, item in auditor.inline_events:
        errors.append((sid if sid != "global" else None, None, f"Forbidden inline event handler ({sid}: {item}) -> Fix: remove on* attributes; use declarative [data-tabs], [data-stepper], or [data-live-demo]."))
    for sid, bcls in auditor.banned_classes:
        repl = BANNED_CLASS_FIX_MAP.get(bcls, "t-primary / t-secondary / surface-card / border")
        errors.append((sid, None, f"Hardcoded non-semantic utility class ({sid}: {bcls!r}) -> Fix: replace {bcls!r} with semantic class {repl} in source fragment."))
    for sid, expr, tok_hint in auditor.hardcoded_colors:
        errors.append((sid, None, f"Hardcoded color breaks Dark/Light switching ({sid}: {expr}) -> Fix: replace literal color with {tok_hint} in source fragment and recompile."))
    for sid, expr in auditor.svg_invalid_fills:
        errors.append((sid, None, f"Invalid CSS gradient variable in SVG paint ({sid}: {expr}) causes #000 blackout -> Fix: replace with solid SVG token var(--svg-card), var(--svg-elevated), or var(--svg-surface)."))
    for sid, dup_id in auditor.svg_duplicate_ids:
        errors.append((sid if sid != "global" else None, None, f"[SVG-DUP-ID] Duplicate SVG element id={dup_id!r} ({sid}) causes cross-chart marker/gradient collisions -> Fix: assign unique id suffix per chart instance."))
    for sid, expr in auditor.svg_small_fonts:
        errors.append((sid, None, f"SVG raw font-size below 14px stage floor ({sid}: {expr}) -> Fix: increase SVG <text font-size> to >=15."))
    for sid, expr in auditor.svg_effective_small_fonts:
        warnings.append((sid, None, f"SVG effective rendered font-size below 15.0px after viewBox scaling ({sid}: {expr}) -> Fix: enlarge font-size or narrow SVG viewBox width."))
    for sid, expr in auditor.svg_glyph_arrows:
        warnings.append((sid, None, f"SVG uses Unicode glyph arrow ({sid}: {expr!r}) -> Fix: draw <line>/<path> with marker-end='url(#arrow-<unique-id>)' instead of text glyphs."))
    for sid, expr in auditor.cjk_faux_italics:
        warnings.append((sid, None, f"Forbidden faux-italic on CJK characters ({sid}: {expr!r}) -> Fix: remove .italic / font-style:italic from Chinese text; use .en-italic only on Latin spans."))
    for sid, expr in auditor.svg_cjk_heavy_weights:
        warnings.append((sid, None, f"SVG uses 800/900 heavy font-weight on CJK text ({sid}: {expr!r}) -> Fix: cap SVG CJK font-weight at 600 or 700."))
    for sid, expr in auditor.svg_oob_coords:
        warnings.append((sid, None, f"SVG <text> near or outside viewBox ({sid}: {expr}) -> Fix: expand viewBox height/width or pull text x/y inward by >=16px."))

    unknown_icons = [(sid, ico) for sid, ico in auditor.lucide_icons if ico not in valid_icons]
    for sid, ico in unknown_icons:
        errors.append((sid, None, f"Unregistered offline data-lucide icon ({sid}: {ico!r}) -> Fix: pick a registered icon key from assets/icon-runtime.js."))

    seen_undef: set[tuple[str, str]] = set()
    for sid, cls_name in auditor.used_slide_classes:
        if cls_name not in defined_classes and cls_name not in allowed_structural and (sid, cls_name) not in seen_undef:
            seen_undef.add((sid, cls_name))
            warnings.append((sid, None, f"Undefined CSS class ({sid}: {cls_name!r}) -> Fix: check spelling against assets/core.css or define in --design-css."))

    seen_ids: set[str] = set()
    prev_layout = ""
    prev_sid = ""
    arch_streak: list[tuple[int, str, str]] = []
    content_slides_count = 0
    topic_colon_titles: list[str] = []
    rose_slides: list[str] = []
    fingerprints: list[tuple[int, str, tuple[Any, ...]]] = []
    body_title_seq: list[tuple[int, str, str]] = []

    for idx, sl in enumerate(auditor.slides, start=1):
        sid = sl["id"]
        if not sid or not SLIDE_ID_RE.match(sid):
            errors.append((None, None, f"Slide {idx} has missing or invalid data-slide-id={sid!r} -> Fix: set unique kebab-case data-slide-id='topic-claim'."))
        elif sid in seen_ids:
            errors.append((None, None, f"Duplicate data-slide-id={sid!r} on Slide {idx} -> Fix: assign distinct kebab-case IDs per slide."))
        seen_ids.add(sid)

        lyt = sl["layout"]
        role = sl["role"]
        is_pivot = (role in PIVOT_ROLES) or (lyt in PIVOT_LAYOUTS)
        is_bento = (role == "summary") or (lyt == "bento-summary")

        is_continuation_part = bool(sl.get("part") and not str(sl.get("part")).startswith("1/"))
        if lyt not in valid_layouts:
            errors.append((sid, None, f"Slide {idx} ({sid}) uses unregistered data-layout={lyt!r} -> Fix: choose a valid layout ID from references/layouts.json."))
        if idx > 1 and lyt not in ("hero", "section-divider") and lyt == prev_layout and not is_continuation_part:
            involved_adj = tuple(x for x in (prev_sid, sid) if x) or sid
            warnings.append((involved_adj, None, f"Slide {idx} ({sid}) repeats adjacent layout {lyt!r} -> Fix: alternate layout archetype on Slide {idx} (e.g. split vs bimodal-swimlane vs table1-scorecard)."))
        prev_layout = lyt
        prev_sid = sid

        if sl["flow_lines"] > 4:
            warnings.append((
                sid, None,
                f"Slide {idx} ({sid}) animates {sl['flow_lines']} .svg-flow-line paths (>4 ceiling) -> Fix: remove .svg-flow-line from secondary edges and use static strokes.",
            ))

        h1_text = "".join(sl["h1_chunks"])
        if role in ("cover", "closing") and len(h1_text) > 14:
            narrow_used = set(sl["h1_classes"]) & NARROW_MAXW_CLASSES
            if narrow_used:
                warnings.append((
                    sid, None,
                    f"Slide {idx} ({sid}) cover/closing title ({len(h1_text)} chars) uses {sorted(narrow_used)} -> Fix: replace max-w-* with .is-single-line.",
                ))

        if role not in ("cover", "closing", "section"):
            content_slides_count += 1
            cur_arch = layout_meta.get(lyt, {}).get("visualArchetype", lyt)
            if is_continuation_part:
                pass
            elif arch_streak and arch_streak[-1][2] == cur_arch:
                arch_streak.append((idx, sid, cur_arch))
                if len(arch_streak) >= 3:
                    trip_ids = tuple(x[1] for x in arch_streak[-3:] if x[1]) or sid
                    warnings.append((
                        trip_ids, None,
                        f"Slides {', '.join(f'Slide {x[0]}({x[1]})' for x in arch_streak[-3:])} share 3 consecutive layouts of visualArchetype={cur_arch!r} -> Fix: break visual silhouette monotony using another archetype (chart-full / diagram-flow / table-scorecard).",
                    ))
            else:
                arch_streak = [(idx, sid, cur_arch)]

            is_en_title = _is_english_dominant(h1_text)
            if not budgets["exempt_action_title"]:
                max_h1 = 95 if is_en_title else 36
                min_h1 = 30 if is_en_title else 20
                if len(h1_text) > max_h1:
                    warnings.append((sid, None, f"Slide {idx} ({sid}) Title is {len(h1_text)} chars (>{max_h1} ceiling): {h1_text!r} -> Fix: tighten <h1> so it fits within 1-2 lines."))
                elif 0 < len(h1_text) < min_h1 and not is_pivot and not is_bento:
                    warnings.append((sid, None, f"Slide {idx} ({sid}) Title is {len(h1_text)} chars (<{min_h1} Action Title floor): {h1_text!r} -> Fix: expand <h1> into a causal claim, or set data-page-role='pivot' (or use data-delivery-mode='stage'|'editorial')."))
                if not is_pivot:
                    colon_hit = EN_TOPIC_COLON_RE.search(h1_text) if is_en_title else TOPIC_COLON_RE.search(h1_text)
                    if colon_hit:
                        topic_colon_titles.append(f"P{idx:02d}:{sid}")
            elif len(h1_text) > (75 if is_en_title else 36):
                ceiling_stage = 75 if is_en_title else 36
                warnings.append((sid, None, f"Slide {idx} ({sid}) Title is {len(h1_text)} chars (>{ceiling_stage} stage/editorial ceiling): {h1_text!r} -> Fix: tighten <h1> for billboard legibility."))

            is_multi_part = bool(sl.get("part"))
            h_metrics = _extract_headline_metrics(h1_text)
            body_plus_svg = " ".join(sl.get("body_text_chunks", []) + sl.get("svg_text_chunks", []))
            if h_metrics and body_plus_svg.strip() and not sl.get("has_img") and sl.get("slide_status") != "ghost" and not is_multi_part:
                missing_figures = _deck_evidence.extract_unreconciled_headline_metrics(h1_text, body_plus_svg)
                if missing_figures:
                    warnings.append((
                        sid, None,
                        f"[Data-Reconcile] Slide {idx} ({sid}) headline cites {missing_figures} not found in slide body or SVG data -> Fix: surface every headline figure in slide body/chart so headline and data reconcile.",
                    ))

            body_title_seq.append((idx, sid, h1_text))
            cand_counts = [
                c for c in (
                    sl["boxed_cards"],
                    sl["bento_cells"],
                    sl["stair_steps"],
                    max(0, sl["table_rows"] - 1) if sl["table_rows"] > 1 else 0,
                    sl["open_rows"],
                )
                if c >= 2
            ]
            if sl["svg_count"] == 0 and cand_counts and not is_multi_part:
                cnt_warn = _deck_evidence.check_title_count_mismatch(h1_text, cand_counts)
                if cnt_warn:
                    warnings.append((sid, None, f"Slide {idx} ({sid}) {cnt_warn}"))

            if lyt in ("split", "biostat-split") and sl["svg_count"] > 0:
                prose_only = " ".join(sl.get("body_text_chunks", []))
                svg_only = " ".join(sl.get("svg_text_chunks", []))
                echo_warn = _deck_evidence.check_split_chart_number_echo(prose_only, svg_only)
                if echo_warn:
                    warnings.append((sid, None, f"Slide {idx} ({sid}) {echo_warn}"))

            if sl["svg_mark_nums"] and sl["body_mark_nums"] and sl["svg_mark_nums"] != sl["body_mark_nums"]:
                warnings.append((
                    sid, None,
                    f"[Chart-Marks] Slide {idx} ({sid}) SVG marks {sorted(sl['svg_mark_nums'])} do not match sidebar numbered badges {sorted(sl['body_mark_nums'])} -> Fix: align chart marks[].n 1:1 with numbered sidebar bullets.",
                ))

            box_ceiling = (
                budgets["box_bento"] if is_bento
                else (budgets["box_pivot"] if (lyt in ("billboard", "focus") or role in ("breather", "pivot")) else budgets["box_content"])
            )
            if sl["boxed_cards"] > box_ceiling:
                warnings.append((
                    sid, None,
                    f"Slide {idx} ({sid}) has {sl['boxed_cards']} boxed containers (>{box_ceiling} ceiling for {lyt!r} in mode={dmode!r}) -> Fix: replace nested .surface-card wrappers with .stage-open / .c-open-row, or set data-layout='bento-summary'.",
                ))

            if not is_bento and len(sl["color_families"]) >= 4 and sl["alert_level"] != "critical":
                warnings.append((
                    sid, None,
                    f"Slide {idx} ({sid}) mixes {len(sl['color_families'])} accent color families {sorted(sl['color_families'])} -> Fix: restrict to --accent + --accent-indigo; drop decorative amber/rose.",
                ))

            fp = (tuple(sl["grid_cols"]), sl["boxed_cards"], sl["svg_count"])
            fingerprints.append((idx, sid, fp))
        else:
            arch_streak = []
            if role == "section" and sl["boxed_cards"] > 3:
                warnings.append((sid, None, f"Slide {idx} ({sid}) section divider has {sl['boxed_cards']} boxed containers (>3 ceiling) -> Fix: keep <=3 containers on data-page-role='section'."))
            fingerprints.append((idx, sid, ("STAGE", 0, 0)))

        if sl["rose_hits"] > 0:
            rose_slides.append(f"P{idx:02d}:{sid}({sl['rose_hits']})")
            if sl["rose_hits"] > 6 and sl["alert_level"] != "critical":
                warnings.append((
                    sid, None,
                    f"Slide {idx} ({sid}) uses {sl['rose_hits']} rose alert tokens -> Fix: replace non-critical legacy items with neutral .c-muted-item.",
                ))

        visible_chars = sum(len(t) for t in sl["text_chunks"])
        if role in ("cover", "closing"):
            char_ceiling = 180
        elif role == "section":
            char_ceiling = 220
        elif is_bento:
            char_ceiling = budgets["char_bento"]
        elif lyt in ("billboard", "focus") or role in ("breather", "pivot"):
            char_ceiling = budgets["char_pivot"]
        else:
            char_ceiling = budgets["char_content"]
        if visible_chars > char_ceiling:
            char_fix = (
                "split into a (1/2) continuation slide or convert dense prose into a table / [data-tabs] without dropping critical qualifiers."
                if is_compile_deck
                else "move detailed prose into data-notes speaker script."
            )
            warnings.append((sid, None, f"Slide {idx} ({sid}) visible text is {visible_chars} chars (>{char_ceiling} budget for role={role!r}/layout={lyt!r}/mode={dmode!r}) -> Fix: {char_fix}"))
        if sl["table_rows"] > 8:
            warnings.append((sid, None, f"Slide {idx} ({sid}) has {sl['table_rows']} table rows (>8 ceiling) -> Fix: condense into top 6-8 rows or split across data-tabs."))

        if not sl["notes"].strip():
            warnings.append((sid, None, f"Slide {idx} ({sid}) has empty data-notes -> Fix: populate data-notes='...' with concise verbatim speaker talking points."))
        raw_time = sl["time"].strip()
        if not raw_time:
            warnings.append((sid, None, f"Slide {idx} ({sid}) is missing data-time -> Fix: add data-time='01:00' (MM:SS) on <section class='slide'>."))
        elif not TIME_MMSS_RE.match(raw_time):
            warnings.append((sid, None, f"Slide {idx} ({sid}) has invalid data-time={raw_time!r} -> Fix: format data-time strictly as MM:SS (e.g. '01:30')."))
        if sl["evidence"] == "required":
            if not sl["has_source_note"]:
                errors.append((sid, None, f"Slide {idx} ({sid}) sets data-evidence='required' without .source-note -> Fix: add <span class='source-note'>Source: ...</span> inside <footer>."))
            elif sl["source_notes"]:
                sn_texts = [(" ".join(sn["text_chunks"]).strip() or sn["source"]).strip() for sn in sl["source_notes"]]
                if all(VAGUE_SOURCE_RE.match(t) for t in sn_texts):
                    warnings.append((
                        sid, None,
                        f"[Evidence-Quality] Slide {idx} ({sid}) .source-note attribution is vague/empty ({sn_texts[0]!r}) -> Fix: cite named primary agency, audited report locator, or mark uncertain figures as placeholder.",
                    ))
                if dmode == "leave-behind":
                    has_tier_or_year = any(
                        (sn["tier"] in VALID_SOURCE_TIERS) or bool(sn["date"]) or bool(SOURCE_YEAR_RE.search(" ".join(sn["text_chunks"]) + " " + sn["source"]))
                        for sn in sl["source_notes"]
                    )
                    if not has_tier_or_year:
                        warnings.append((
                            sid, None,
                            f"[Leave-Behind-Rigor] Slide {idx} ({sid}) .source-note lacks year/data-source-date or data-source-tier='primary|audited|estimate|illustrative' -> Fix: add explicit source date or data-source-tier.",
                        ))

    for i in range(len(fingerprints) - 2):
        _, sid1, fp1 = fingerprints[i]
        _, sid2, fp2 = fingerprints[i + 1]
        idx3, sid3, fp3 = fingerprints[i + 2]
        if fp1[0] != "STAGE" and fp1 == fp2 == fp3 and fp1[1] >= 6:
            involved_triple = tuple(x for x in (sid1, sid2, sid3) if x) or sid3
            warnings.append((
                involved_triple, None,
                f"Slides ending at Slide {idx3} ({sid1}, {sid2}, {sid3}) share identical DOM skeleton {fp1} -> Fix: convert one slide to an SVG chart, table scorecard, or .stage-open layout.",
            ))

    if content_slides_count >= 6 and (len(topic_colon_titles) / content_slides_count) > 0.35:
        warnings.append((
            None, None,
            f"High ratio of Topic-Label colon titles ({len(topic_colon_titles)}/{content_slides_count} > 35%): {topic_colon_titles[:6]} -> Fix: rewrite colon labels into causal conclusions.",
        ))

    if len(auditor.slides) >= 6 and (len(rose_slides) / len(auditor.slides)) > 0.25:
        warnings.append((
            None, None,
            f"Deck-wide semantic rose/red quota exceeded ({len(rose_slides)}/{len(auditor.slides)} > 25%): {rose_slides[:6]} -> Fix: reserve rose tokens for <=25% true bottleneck/risk slides.",
        ))

    if auditor.slides:
        last_sid = auditor.slides[-1]["id"]
        last_slide_text = " ".join(auditor.slides[-1]["text_chunks"])
        if CLICHE_CLOSING_RE.search(last_slide_text):
            errors.append((last_sid, None, "Closing slide contains cliché sign-off ('谢谢大家' / '感谢聆听') -> Fix: replace with a forward-looking strategic thesis and concrete next step."))

    for trip_ids, streak_msg in _deck_evidence.detect_title_template_streaks(body_title_seq):
        warnings.append((trip_ids or None, None, streak_msg))

    if gov_meta:
        active_sids = [sl["id"] for sl in auditor.slides if sl.get("id")]
        slide_roles_map: dict[str, str] = {sl["id"]: sl["role"] for sl in auditor.slides if sl.get("id")}
        for sm in gov_meta.get("slideMeta") or []:
            if isinstance(sm, dict) and sm.get("id") in slide_roles_map and sm.get("role") == "backup":
                slide_roles_map[str(sm["id"])] = "backup"
        ev_errs, ev_warns = _deck_evidence.audit_governance_evidence(gov_meta, active_sids)
        cp_errs, cp_warns = _deck_compile.audit_compile_and_decision(gov_meta, slide_roles_map, dmode)
        for esid, emsg in ev_errs + cp_errs:
            errors.append((esid, None, emsg))
        for wsid, wmsg in ev_warns + cp_warns:
            warnings.append((wsid, None, wmsg))

    return errors, warnings, mwg_gates, mwg_checks_total


def _collect_slide_scoped_records(auditor: DeckASTAuditor, html_text: str) -> tuple[list[tuple[str | None, str]], list[tuple[str | None, str]], int, int]:
    """Return `(scoped_errors, scoped_warnings, mwg_passed, mwg_total)` where tuple[0] is `slide_id` (or `None` for global/structural)."""
    errs, warns, mwg_gates, mwg_total = _collect_audit_records_internal(auditor, html_text)
    scoped_errs = [(sid if not isinstance(sid, tuple) else sid[-1], msg) for sid, _, msg in errs]
    scoped_warns = [(sid if not isinstance(sid, tuple) else sid[-1], msg) for sid, _, msg in warns]
    mwg_passed = sum(1 for ok in mwg_gates.values() if ok)
    return scoped_errs, scoped_warns, mwg_passed, mwg_total


def _parse_slide_spec_checked(slide_spec: str, total_slides: int) -> tuple[set[int], list[str]]:
    spec_s = slide_spec.strip().lower()
    if spec_s in ("all", "*"):
        return set(range(1, total_slides + 1)), []
    wanted: set[int] = set()
    invalid: list[str] = []
    for part in spec_s.split(","):
        tok = part.strip()
        if not tok:
            continue
        if "-" in tok:
            bounds = tok.split("-", 1)
            if bounds[0].strip().isdigit() and bounds[1].strip().isdigit():
                lo, hi = int(bounds[0].strip()), int(bounds[1].strip())
                a, b = min(lo, hi), max(lo, hi)
                if b < 1 or a > total_slides:
                    invalid.append(tok)
                else:
                    for s_num in range(max(1, a), min(total_slides, b) + 1):
                        wanted.add(s_num)
            else:
                invalid.append(tok)
        elif tok.isdigit():
            val = int(tok)
            if 1 <= val <= total_slides:
                wanted.add(val)
            else:
                invalid.append(tok)
        else:
            invalid.append(tok)
    return wanted, invalid


def parse_slide_spec(slide_spec: str, total_slides: int) -> set[int]:
    wanted, _ = _parse_slide_spec_checked(slide_spec, total_slides)
    return wanted


def _detect_deck_viewport(html_path: Path) -> tuple[int, int]:
    try:
        head = html_path.read_text(encoding="utf-8-sig", errors="replace")[:32768]
    except OSError:
        return 1920, 1080
    mw = re.search(r'\bdata-deck-width=["\'](\d+)["\']', head, re.IGNORECASE)
    mh = re.search(r'\bdata-deck-height=["\'](\d+)["\']', head, re.IGNORECASE)
    w = int(mw.group(1)) if mw else 1920
    h = int(mh.group(1)) if mh else 1080
    return max(640, min(7680, w)), max(480, min(4320, h))


def run_live_dom_probe_and_screenshots(
    html_path: Path,
    run_probe: bool,
    screenshots_dir: Path | None = None,
    slide_spec: str = "all",
    browser_override: str | None = None,
) -> dict[str, Any]:
    """Single-session zero-dependency CDP headless Chromium/Edge DOM geometry probe + PNG renderer."""
    out: dict[str, Any] = {
        "executed": False,
        "overflowErrors": [],
        "geometryWarnings": [],
        "screenshots": [],
        "invalidSlideTokens": [],
        "note": None,
        "runtimeError": None,
    }

    deck_w, deck_h = _detect_deck_viewport(html_path)
    probe_fn = _DOM_PROBE_JS

    try:
        with _cdp_host.CDPSession(width=deck_w, height=deck_h, scale=1.0, browser_bin=browser_override) as sess:
            total_slides = sess.load_html_file(html_path)
            if total_slides == 0:
                out["runtimeError"] = "Zero slides mounted in live headless browser DOM."
                out["note"] = out["runtimeError"]
                return out

            sess.set_reduced_motion(True)
            sess.eval_js(
                "document.documentElement.style.setProperty('--deck-scale', '1');"
                "if (typeof __revealAnimatedContent === 'function') { __revealAnimatedContent(); }"
            )

            wanted_shots: set[int] = set()
            if screenshots_dir is not None:
                screenshots_dir.mkdir(parents=True, exist_ok=True)
                wanted_shots, invalid_toks = _parse_slide_spec_checked(slide_spec, total_slides)
                out["invalidSlideTokens"] = invalid_toks

            out["executed"] = True
            for idx in range(total_slides):
                if run_probe:
                    nav_ok = sess.goto_slide_sync(idx)
                    if not nav_ok:
                        out["overflowErrors"].append(f"Slide {idx+1:02d} failed to activate cleanly during CDP goto_slide_sync.")
                        continue
                    res = sess.eval_fn(probe_fn, idx)
                    if isinstance(res, dict):
                        out["overflowErrors"].extend(res.get("issues", []))
                        out["geometryWarnings"].extend(res.get("warns", []))

                slide_num = idx + 1
                if screenshots_dir is not None and slide_num in wanted_shots:
                    sess.goto_slide_sync(idx)
                    sess.eval_js(
                        "(() => {"
                        "const hud = document.getElementById('hud');"
                        "if (hud) hud.style.visibility = 'hidden';"
                        "document.querySelectorAll('.nav-zone').forEach(z => z.style.visibility = 'hidden');"
                        "})();"
                    )
                    pad_w = 3 if total_slides >= 100 else 2
                    shot_file = screenshots_dir / f"slide-{slide_num:0{pad_w}d}.png"
                    png_bytes = sess.capture_png()
                    shot_file.write_bytes(png_bytes)
                    out["screenshots"].append(str(shot_file))
                    sess.eval_js(
                        "(() => {"
                        "const hud = document.getElementById('hud'); if (hud) hud.style.visibility = '';"
                        "document.querySelectorAll('.nav-zone').forEach(z => z.style.visibility = '');"
                        "})();"
                    )
    except Exception as exc:
        out["runtimeError"] = f"{type(exc).__name__}: {exc}"
        out["note"] = f"Live Chromium CDP session failed ({out['runtimeError']})."
    return out


def audit_html(
    html_path: Path,
    dual_audit: bool = False,
    baseline_path: Path | None = None,
    dom_probe: bool = False,
    screenshots_dir: Path | None = None,
    slide_spec: str = "all",
    strict: bool = False,
    browser_override: str | None = None,
) -> dict[str, Any]:
    html_text = html_path.read_text(encoding="utf-8-sig")
    auditor = DeckASTAuditor()
    auditor.feed(html_text)

    bundle_engine = html_path.parent / "assets/slide-engine.js"
    has_engine = ("__DECK_READY" in html_text) or (
        "slide-engine.js" in html_text and bundle_engine.is_file() and "__DECK_READY" in bundle_engine.read_text(encoding="utf-8-sig")
    )

    scoped_errors, scoped_warnings, mwg_base_gates, mwg_total = _collect_audit_records_internal(
        auditor, html_text, base_dir=html_path.parent
    )
    if not has_engine:
        scoped_errors.insert(0, (None, None, "Missing runtime QA hook window.__DECK_READY -> Fix: compile via scripts/build_standalone.py so slide-engine.js is injected."))

    suppressed_warnings = 0
    unchanged_sids: set[str] = set()
    baseline_meta: dict[str, Any] | None = None
    if baseline_path is not None:
        if not baseline_path.is_file():
            scoped_errors.insert(0, (None, None, f"[BASELINE-ERROR] Baseline file not found: {baseline_path} -> Fix: pass an existing baseline HTML file or omit --baseline."))
            baseline_meta = {
                "enabled": False,
                "unchangedSlides": 0,
                "suppressedWarnings": 0,
                "error": f"Baseline file not found: {baseline_path}",
            }
        else:
            base_text = baseline_path.read_text(encoding="utf-8-sig")
            base_hashes = extract_slide_hashes(base_text)
            curr_hashes = extract_slide_hashes(html_text)
            unchanged_sids = {sid for sid, h in curr_hashes.items() if base_hashes.get(sid) == h}

            base_auditor = DeckASTAuditor()
            base_auditor.feed(base_text)
            _, base_scoped_warns, _, _ = _collect_audit_records_internal(
                base_auditor, base_text, base_dir=baseline_path.parent
            )
            norm_re = re.compile(r"\bSlide \d+\b")
            base_global_warn_sigs = {norm_re.sub("Slide *", msg) for sid, _, msg in base_scoped_warns if sid is None}

            filtered_warnings: list[tuple[Any, str | None, str]] = []
            for sid_or_tuple, gate_id, msg in scoped_warnings:
                if isinstance(sid_or_tuple, tuple):
                    if all(s in unchanged_sids for s in sid_or_tuple):
                        suppressed_warnings += 1
                    else:
                        filtered_warnings.append((sid_or_tuple, gate_id, msg))
                elif sid_or_tuple is not None and sid_or_tuple in unchanged_sids:
                    suppressed_warnings += 1
                elif sid_or_tuple is None and norm_re.sub("Slide *", msg) in base_global_warn_sigs and unchanged_sids:
                    suppressed_warnings += 1
                else:
                    filtered_warnings.append((sid_or_tuple, gate_id, msg))
            scoped_warnings = filtered_warnings
            baseline_meta = {
                "enabled": True,
                "unchangedSlides": len(unchanged_sids),
                "suppressedWarnings": suppressed_warnings,
            }

    failed_gates: set[str] = {g for g, ok in mwg_base_gates.items() if not ok}
    if baseline_path is not None and baseline_path.is_file():
        active_gate_failures = {g for _, g, _ in scoped_errors if g} | {g for _, g, _ in scoped_warnings if g}
        if not auditor.notes_drawer_is_popover_dialog:
            active_gate_failures.add("MWG-UI-01")
        failed_gates = active_gate_failures
    mwg_passed = max(0, mwg_total - len(failed_gates))

    errors = [msg for _, _, msg in scoped_errors]
    warnings = [msg for _, _, msg in scoped_warnings]

    dom_res: dict[str, Any] | None = None
    if dom_probe or screenshots_dir is not None:
        dom_res = run_live_dom_probe_and_screenshots(
            html_path,
            run_probe=dom_probe,
            screenshots_dir=screenshots_dir,
            slide_spec=slide_spec,
            browser_override=browser_override,
        )
        if dom_probe and dom_res.get("overflowErrors"):
            for err_msg in dom_res["overflowErrors"]:
                errors.append(f"[DOM-BOX] {err_msg}")
        if dom_probe and dom_res.get("geometryWarnings"):
            for warn_msg in dom_res["geometryWarnings"]:
                m_sid = re.search(r"\(([a-z0-9-]+)\)", warn_msg)
                if m_sid and m_sid.group(1) in unchanged_sids:
                    suppressed_warnings += 1
                    if baseline_meta is not None:
                        baseline_meta["suppressedWarnings"] = suppressed_warnings
                else:
                    warnings.append(f"[DOM-BOX] {warn_msg}")
        for tok in dom_res.get("invalidSlideTokens", []):
            warnings.append(f"[SHOT-SPEC] Slide selection token {tok!r} is invalid or out of range (1..{len(auditor.slides)}).")
        if not dom_res["executed"] or dom_res.get("runtimeError"):
            err_detail = dom_res.get("runtimeError") or dom_res.get("note") or "Headless browser unavailable"
            errors.append(
                f"[DOM-PROBE-ERROR] Requested live DOM probe / screenshot capture failed ({err_detail}) -> Fix: verify Chrome/Edge installation or set CHROME_BIN."
            )

    dual_data: dict[str, Any] | None = compute_dual_lens_scorecard(auditor, html_text) if dual_audit else None

    if strict:
        if warnings:
            errors.append(f"[STRICT-GATE] {len(warnings)} warning(s) remain unresolved under --strict mode -> Fix: resolve all [WARN] items above.")
        if mwg_passed < mwg_total:
            errors.append(f"[STRICT-GATE] MWG 1.0 gates incomplete ({mwg_passed}/{mwg_total}, failed: {sorted(failed_gates)}) -> Fix: pass all 8 MWG 1.0 gates.")
        if dual_data is not None and dual_data["overallScore"] < 90.0:
            errors.append(f"[STRICT-GATE] Dual-lens Overall Score {dual_data['overallScore']}/100 (<90.0 threshold) -> Fix: address [CONSULTING] and [KEYNOTE] findings.")

    res: dict[str, Any] = {
        "schemaVersion": "3.3.0",
        "file": str(html_path),
        "slideCount": len(auditor.slides),
        "passed": len(errors) == 0,
        "strictMode": strict,
        "mwgCompliance": {
            "passedGates": mwg_passed,
            "totalGates": mwg_total,
            "compliant": mwg_passed == mwg_total,
        },
        "baseline": baseline_meta,
        "domProbeExecuted": bool(dom_res and dom_res["executed"]),
        "errors": errors,
        "warnings": warnings,
    }
    if dom_res:
        if dom_res.get("screenshots"):
            res["screenshots"] = dom_res["screenshots"]
        if dom_res.get("note"):
            res["browserNote"] = dom_res["note"]
    if dual_data is not None:
        res["dualAudit"] = dual_data
    return res


def main() -> None:
    _cdp_host.configure_utf8_stdio()
    parser = argparse.ArgumentParser(description="Run static contract, --baseline diff, --dom-probe geometry, MWG 1.0 & Six-Pillar audit (v3.3).")
    parser.add_argument("html_file", help="Path to compiled HTML deck.")
    parser.add_argument("--dual-audit", action="store_true", help="Run McKinsey/Accenture/PwC × Apple/Microsoft/Tesla cross-audit.")
    parser.add_argument("--baseline", help="Original HTML deck path for differential auditing (suppresses pre-existing warnings on unchanged slides).")
    parser.add_argument("--dom-probe", action="store_true", help="Measure real 1920x1080 DOM scrollHeight clipping, footer collisions & tab panels in headless Chromium/Edge.")
    parser.add_argument("--strict", action="store_true", help="Fail non-zero if any warnings remain, MWG < 8/8, or --dual-audit score < 90.")
    parser.add_argument("--report", help="Optional path to write JSON QA report.")
    parser.add_argument("--screenshots-dir", help="Optional directory to render unobstructed 1920x1080 PNG slide images for Subagent Visual QA.")
    parser.add_argument("--slides", default="all", help="Comma/range 1-based slide numbers (e.g. '1-3,5') or 'all' (default: all).")
    args = parser.parse_args()

    html_path = Path(args.html_file).resolve()
    baseline_path = Path(args.baseline).resolve() if args.baseline else None
    shots_dir = Path(args.screenshots_dir).resolve() if args.screenshots_dir else None

    if not html_path.is_file():
        err_msg = f"[INPUT-ERROR] HTML deck file not found: {html_path} -> Fix: pass an existing compiled HTML file."
        if args.report:
            try:
                rep_path = Path(args.report).resolve()
                rep_path.parent.mkdir(parents=True, exist_ok=True)
                rep_path.write_text(json.dumps({
                    "schemaVersion": "3.3.0",
                    "file": str(html_path),
                    "slideCount": 0,
                    "passed": False,
                    "strictMode": args.strict,
                    "mwgCompliance": {"passedGates": 0, "totalGates": 8, "compliant": False},
                    "errors": [err_msg],
                    "warnings": [],
                }, ensure_ascii=False, indent=2), encoding="utf-8")
            except OSError as exc:
                print(f"[REPORT-ERROR] Failed to write report {args.report}: {exc}", file=sys.stderr)
        print(f"[QA FAIL] {html_path.name} (0 slides) | Errors: 1, Warnings: 0")
        print(f"  [ERROR] {err_msg}")
        sys.exit(1)

    result = audit_html(
        html_path,
        dual_audit=args.dual_audit,
        baseline_path=baseline_path,
        dom_probe=args.dom_probe,
        screenshots_dir=shots_dir,
        slide_spec=args.slides,
        strict=args.strict,
    )

    if args.report:
        try:
            rep_path = Path(args.report).resolve()
            rep_path.parent.mkdir(parents=True, exist_ok=True)
            rep_path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        except OSError as exc:
            print(f"[REPORT-ERROR] Failed to write JSON QA report to {args.report}: {exc}", file=sys.stderr)
            sys.exit(1)

    status = "PASS" if result["passed"] else "FAIL"
    mwg = result["mwgCompliance"]
    mwg_status = "PASS" if mwg["compliant"] else "WARN"
    dom_tag = " | [DOM-PROBE: ON]" if result["domProbeExecuted"] else ""
    base_info = result.get("baseline")
    base_tag = (
        f" | [BASELINE: {base_info['unchangedSlides']} unchanged, {base_info['suppressedWarnings']} pre-existing suppressed]"
        if (base_info and base_info.get("enabled")) else ""
    )
    print(
        f"[QA {status}] {html_path.name} ({result['slideCount']} slides) | "
        f"Errors: {len(result['errors'])}, Warnings: {len(result['warnings'])} | "
        f"[MWG 1.0 {mwg_status}: {mwg['passedGates']}/{mwg['totalGates']} Gates]{dom_tag}{base_tag}"
    )
    for err in result["errors"]:
        print(f"  [ERROR] {err}")
    for warn in result["warnings"]:
        print(f"  [WARN]  {warn}")

    if args.dual_audit and "dualAudit" in result:
        da = result["dualAudit"]
        sd = da.get("storylineDiagnostics") or {}
        print(
            f"[DUAL-LENS AUDIT] Overall: {da['overallScore']}/100 (mode={da.get('deliveryMode', 'hybrid')}) | "
            f"Consulting Partner (McKinsey/Accenture/PwC): {da['consultingPartnerScore']}/100 | "
            f"Keynote Director (Apple/MS/Tesla): {da['keynoteDirectorScore']}/100"
        )
        print(
            f"  [GATE 0 MODE/STORYLINE] en_titles={sd.get('englishTitles', 0)} | "
            f"metrics_reconciled={sd.get('reconciledMetricSlides', 0)}/{sd.get('reconciledMetricSlides', 0) + sd.get('unreconciledMetricSlides', 0)} | "
            f"archetype_streaks={sd.get('archetypeStreaks', 0)}"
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
        print(f"  [SHOTS] Rendered {len(result['screenshots'])} unobstructed 1920x1080 PNG slide(s) -> {shots_dir}")
    elif result.get("browserNote"):
        print(f"  [INFO]  {result['browserNote']}")

    sys.exit(0 if result["passed"] else 1)


if __name__ == "__main__":
    main()
