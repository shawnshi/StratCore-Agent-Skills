#!/usr/bin/env python3
"""
Zero-Token-Waste Deck Compiler for tool-web-slide (v3.2 Six-Pillar Keynote × Consulting × MWG 1.0 Edition).
Enhancements in v3.2:
1. 4-Tier Optical Width Calibration: distinguishes CJK ideographs (1.0), wide uppercase Latin M/W/% (0.86),
   standard uppercase A-Z (0.76), digits/lowercase (0.56), and narrow glyphs (0.34) with an 8% cross-OS font slack,
   scaling `.is-single-line` hero titles across 4 tiers (default -> .is-title-md -> .is-title-lg -> .is-title-xl).
2. Compile-Time Figure-Unit Non-Breaking Guard: binds separated numbers and adjacent units/quantifiers (e.g. `31.5 %`,
   `1,280 万`, `40 ms`, `Stage 7`) into `<span class="nowrap">...</span>` outside `<svg>`/`<script>`/`<style>`/`<h1>`
   so figures never split across two lines in narrow cards.
3. Reversible Project-Dir Stage Background Reloading: restores `stageBgs` from `deck.config.json` produced by
   `unpack_deck.py` for lossless `HTML -> unpack -> surgical slide edit -> standalone HTML` round-trips.
"""

from __future__ import annotations
import argparse
import base64
import hashlib
from html.parser import HTMLParser
import io
import json
import mimetypes
from pathlib import Path
import re
import shutil
import sys
from typing import Any

SKILL_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
import _cdp_host  # noqa: E402
import svg_charts  # noqa: E402
import unpack_deck  # noqa: E402

THEME_STYLESHEETS = {
    "swiss": ["assets/core.css"],
    "magazine": ["assets/core.css", "assets/magazine.css"],
    "winning-clinical": ["assets/core.css", "assets/winning.css"],
}

RUNTIME_SCRIPTS = [
    "assets/icon-runtime.js",
    "assets/slide-engine.js",
]

CHART_TAG_RE = re.compile(
    r'<script\s+[^>]*type=["\']application/json["\'][^>]*data-svg-chart[^>]*>(.*?)</script>',
    re.DOTALL | re.IGNORECASE,
)

LOCAL_SRC_RE = re.compile(r'((?:src|href)=)(["\'])(.*?)\2', re.DOTALL)
CSS_URL_RE = re.compile(r'(url\(\s*)(["\']?)([^"\')]+)\2(\s*\))')
CJK_RE = re.compile(r"[\u2E80-\u9FFF\uF900-\uFAFF\uFF00-\uFFEF]")
WIDE_UPPER_SET = set("MW@%&")
NARROW_ASCII_SET = set("IJLijlfrt1.,:;'/|()[] ")
SINGLE_LINE_H1_RE = re.compile(
    r'(<h1\b[^>]*class=(["\']))((?:(?!\2).)*?\bis-single-line\b(?:(?!\2).)*?)(\2[^>]*>)(.*?)(</h1>)',
    re.DOTALL | re.IGNORECASE,
)
HAMMER_TAG_RE = re.compile(
    r'(<(?:div|span)\b[^>]*class=(["\']))((?:(?!\2).)*?\b(?:c-hammer-mega|c-metric-hammer(?:-sm)?|kn-hammer(?:-sm)?)\b(?:(?!\2).)*?)(\2[^>]*>)(.*?)(</(?:div|span)>)',
    re.DOTALL | re.IGNORECASE,
)
SLIDE_LAYOUT_SYNC_RE = re.compile(r"<section\b([^>]*)>", re.IGNORECASE)
STRIP_INNER_TAGS_RE = re.compile(r"<[^>]+>")

# Matches separated figure + unit/quantifier pairs (e.g. `31.5 %`, `1,280 万`, `40 ms`, `Stage 7`)
FIGURE_UNIT_SPLIT_RE = re.compile(
    r"(?<![A-Za-z0-9_/-])"
    r"([+-]?\d{1,3}(?:,\d{3})*(?:\.\d+)?|\b(?:Stage|Level|Phase|Tier|Grade|EMRAM)\b)"
    r"([ \t]+)"
    r"(%|‰|bps|ms|s|sec|min|hr|h|d|wk|mo|yr|x|X|倍|万|亿|元|万元|亿元|秒|分钟|小时|天|个月|年|家|例|项|页|步|层|级|个|\d+\b)"
    r"(?![A-Za-z0-9_])"
)


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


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


class _FigureUnitBinder(HTMLParser):
    """Safely wrap separated figure-unit pairs in `<span class="nowrap">` inside regular DOM text nodes."""

    SKIP_TAGS = {"script", "style", "svg", "code", "pre", "h1", "textarea"}
    VOID_TAGS = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source", "track", "wbr"}

    def __init__(self) -> None:
        super().__init__(convert_charrefs=False)
        self.out: list[str] = []
        self._skip_stack: list[str] = []
        self._nowrap_depth = 0
        self._tag_nowrap_flags: list[bool] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        raw = self.get_starttag_text() or f"<{tag}>"
        self.out.append(raw)
        tag_l = tag.lower()
        if tag_l in self.VOID_TAGS:
            return
        if tag_l in self.SKIP_TAGS or self._skip_stack:
            self._skip_stack.append(tag_l)
            self._tag_nowrap_flags.append(False)
            return
        cls_str = dict((k.lower(), v or "") for k, v in attrs).get("class", "")
        has_nw = "nowrap" in cls_str.split()
        self._tag_nowrap_flags.append(has_nw)
        if has_nw:
            self._nowrap_depth += 1

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.out.append(self.get_starttag_text() or f"<{tag}/>")

    def handle_endtag(self, tag: str) -> None:
        self.out.append(f"</{tag}>")
        tag_l = tag.lower()
        if tag_l in self.VOID_TAGS:
            return
        if self._skip_stack:
            self._skip_stack.pop()
        if self._tag_nowrap_flags:
            if self._tag_nowrap_flags.pop() and self._nowrap_depth > 0:
                self._nowrap_depth -= 1

    def handle_data(self, data: str) -> None:
        if self._skip_stack or self._nowrap_depth > 0 or not data.strip():
            self.out.append(data)
            return
        replaced = FIGURE_UNIT_SPLIT_RE.sub(r'<span class="nowrap">\1\2\3</span>', data)
        self.out.append(replaced)

    def handle_entityref(self, name: str) -> None:
        self.out.append(f"&{name};")

    def handle_charref(self, name: str) -> None:
        self.out.append(f"&#{name};")

    def handle_comment(self, data: str) -> None:
        self.out.append(f"<!--{data}-->")


def _sync_slide_layout_class(html_fragment: str) -> str:
    """Ensure `<section class="slide" data-layout="X">` carries `.layout-X` so CSS layout selectors always match."""
    def _sec_repl(m: re.Match[str]) -> str:
        attrs = m.group(1)
        cls_m = re.search(r'class=(["\'])(.*?)\1', attrs, re.IGNORECASE | re.DOTALL)
        lyt_m = re.search(r'data-layout=(["\'])(.*?)\1', attrs, re.IGNORECASE | re.DOTALL)
        if not cls_m or not lyt_m:
            return m.group(0)
        classes = cls_m.group(2).split()
        if "slide" not in classes:
            return m.group(0)
        lyt_cls = f"layout-{lyt_m.group(2).strip()}"
        if lyt_m.group(2).strip() and lyt_cls not in classes:
            classes.append(lyt_cls)
            q = cls_m.group(1)
            new_cls_attr = f"class={q}{' '.join(classes)}{q}"
            attrs = attrs[:cls_m.start()] + new_cls_attr + attrs[cls_m.end():]
        return f"<section{attrs}>"

    return SLIDE_LAYOUT_SYNC_RE.sub(_sec_repl, html_fragment, count=1)


def stamp_optical_typography_classes(html_fragment: str) -> str:
    """Stamp 4-tier length-adaptive hero title classes, CJK-safe hammer classes, layout classes, and figure-unit nowrap spans."""
    def _h1_repl(m: re.Match[str]) -> str:
        p1, _q, cls_str, p3, inner, p5 = m.groups()
        plain = STRIP_INNER_TAGS_RE.sub("", inner).strip()
        units = estimate_optical_units(plain)
        tokens = [c for c in cls_str.split() if c not in ("is-title-md", "is-title-lg", "is-title-xl")]
        if units > 26.0:
            tokens.append("is-title-xl")
        elif units > 21.0:
            tokens.append("is-title-lg")
        elif units > 16.0:
            tokens.append("is-title-md")
        return f"{p1}{' '.join(tokens)}{p3}{inner}{p5}"

    def _hammer_repl(m: re.Match[str]) -> str:
        p1, _q, cls_str, p3, inner, p5 = m.groups()
        direct_only = re.sub(r"<small\b[^>]*>.*?</small>", "", inner, flags=re.DOTALL | re.IGNORECASE)
        plain = STRIP_INNER_TAGS_RE.sub("", direct_only).strip()
        tokens = cls_str.split()
        if CJK_RE.search(plain) and "is-cjk-hammer" not in tokens:
            tokens.append("is-cjk-hammer")
        return f"{p1}{' '.join(tokens)}{p3}{inner}{p5}"

    out = _sync_slide_layout_class(html_fragment)
    out = SINGLE_LINE_H1_RE.sub(_h1_repl, out)
    out = HAMMER_TAG_RE.sub(_hammer_repl, out)
    binder = _FigureUnitBinder()
    binder.feed(out)
    return "".join(binder.out)


def encode_compressed_bg_uri(img_path: Path, quality: int = 82) -> str:
    """Compress 1920x1080 background image to WebP Data URI (falling back to progressive JPEG)."""
    try:
        from PIL import Image  # type: ignore

        with Image.open(img_path) as im:
            im = im.convert("RGB")
            if im.size != (1920, 1080):
                im = im.resize((1920, 1080), Image.Resampling.LANCZOS)
            try:
                buf = io.BytesIO()
                im.save(buf, format="WEBP", quality=quality, method=4)
                b64 = base64.b64encode(buf.getvalue()).decode("ascii")
                return f"data:image/webp;base64,{b64}"
            except Exception:
                buf = io.BytesIO()
                im.save(buf, format="JPEG", quality=80, optimize=True, progressive=True)
                b64 = base64.b64encode(buf.getvalue()).decode("ascii")
                return f"data:image/jpeg;base64,{b64}"
    except Exception:
        mime, _ = mimetypes.guess_type(str(img_path))
        mime = mime or "image/jpeg"
        b64 = base64.b64encode(img_path.read_bytes()).decode("ascii")
        return f"data:{mime};base64,{b64}"


def build_stage_bg_css(bg_map: dict[str, Path | None]) -> str:
    """Generate zero-specificity-conflict dual-theme background CSS via custom properties + legacy `.keynote-bg-dark/light` support."""
    rules: list[str] = []
    for role_key, dark_key, light_key in (
        ("cover", "cover_dark", "cover_light"),
        ("closing", "closing_dark", "closing_light"),
    ):
        dark_uri = encode_compressed_bg_uri(Path(bg_map[dark_key])) if bg_map.get(dark_key) and Path(bg_map[dark_key]).is_file() else None
        light_uri = encode_compressed_bg_uri(Path(bg_map[light_key])) if bg_map.get(light_key) and Path(bg_map[light_key]).is_file() else None
        var_name = f"--{role_key}-stage-bg"

        if dark_uri and light_uri:
            rules.append(f':root {{ {var_name}: url("{dark_uri}"); }}')
            rules.append(f':root[data-theme-mode="light"], :root:has(body.light-theme) {{ {var_name}: url("{light_uri}"); }}')
            rules.append(f'@media (prefers-color-scheme: light) {{ :root[data-theme-mode="system"] {{ {var_name}: url("{light_uri}"); }} }}')
            rules.append(f'.slide[data-page-role="{role_key}"] .keynote-bg-stage {{ background-image: var({var_name}) !important; opacity: 0.95; }}')
        elif dark_uri:
            rules.append(f'.slide[data-page-role="{role_key}"] .keynote-bg-stage {{ background-image: url("{dark_uri}") !important; opacity: 0.96; }}')
        elif light_uri:
            rules.append(f'.slide[data-page-role="{role_key}"] .keynote-bg-stage {{ background-image: url("{light_uri}") !important; opacity: 0.94; }}')

        if dark_uri:
            rules.append(f'.slide[data-page-role="{role_key}"] .keynote-bg-dark {{ background-image: url("{dark_uri}") !important; opacity: 0.96; }}')
        if light_uri:
            rules.append(f'.slide[data-page-role="{role_key}"] .keynote-bg-light {{ background-image: url("{light_uri}") !important; opacity: 0.94; }}')
    return "\n".join(rules)


def expand_embedded_charts(html_fragment: str) -> str:
    """Replace <script type="application/json" data-svg-chart>{...}</script> with compiled SVG."""
    def _repl(match: re.Match[str]) -> str:
        payload = json.loads(match.group(1).strip())
        return svg_charts.render_chart_spec(payload)

    return CHART_TAG_RE.sub(_repl, html_fragment)


def _resolve_contained_media(url: str, base_dir: Path, allowed_root: Path) -> Path | None:
    candidate = (base_dir / url).resolve()
    root_real = allowed_root.resolve()
    if not candidate.is_relative_to(root_real):
        raise ValueError(
            f"Blocked local media path traversal outside {root_real}: {url!r} -> {candidate}"
        )
    return candidate if candidate.is_file() else None


def inline_local_media(text: str, base_dir: Path, allowed_root: Path | None = None) -> str:
    """Convert relative image/media paths inside HTML src/href or CSS url(...) into Base64 data URIs with containment checks."""
    sandbox_root = allowed_root or base_dir

    def _attr_repl(match: re.Match[str]) -> str:
        attr_eq, quote, url = match.group(1), match.group(2), match.group(3).strip()
        if url.startswith(("http://", "https://", "data:", "blob:", "#", "mailto:")):
            return match.group(0)
        candidate = _resolve_contained_media(url, base_dir, sandbox_root)
        if candidate is None:
            return match.group(0)
        mime, _ = mimetypes.guess_type(str(candidate))
        mime = mime or "application/octet-stream"
        b64 = base64.b64encode(candidate.read_bytes()).decode("ascii")
        return f"{attr_eq}{quote}data:{mime};base64,{b64}{quote}"

    def _css_repl(match: re.Match[str]) -> str:
        prefix, quote, url, suffix = match.group(1), match.group(2), match.group(3).strip(), match.group(4)
        if url.startswith(("http://", "https://", "data:", "blob:", "#")):
            return match.group(0)
        candidate = _resolve_contained_media(url, base_dir, sandbox_root)
        if candidate is None:
            return match.group(0)
        return f"{prefix}{quote}{encode_compressed_bg_uri(candidate)}{quote}{suffix}"

    out = LOCAL_SRC_RE.sub(_attr_repl, text)
    return CSS_URL_RE.sub(_css_repl, out)


def render_json_slide(slide_spec: dict[str, Any], index: int, total: int, org_footer: str) -> str:
    """Compile a structured JSON slide entry when using JSON deck spec input."""
    sid = slide_spec.get("id") or f"slide-{index:02d}"
    role = slide_spec.get("pageRole") or slide_spec.get("role") or ("cover" if index == 1 else "content")
    default_layout = "section-divider" if role == "section" else ("hero" if role in ("cover", "closing") else "split")
    layout = slide_spec.get("layout", default_layout)
    evidence = slide_spec.get("evidence", "none" if role in ("cover", "section", "closing") else "advisory")
    chapter = slide_spec.get("chapter", "")
    target_time = slide_spec.get("time", "01:00")
    notes = slide_spec.get("notes", "")
    modifiers = slide_spec.get("modifiers", "")
    mod_attr = f' data-modifiers="{svg_charts.esc(modifiers)}"' if modifiers else ""

    if "html" in slide_spec:
        inner = expand_embedded_charts(slide_spec["html"])
        if slide_spec.get("rawSection"):
            return inner
    elif layout == "section-divider":
        sec_num = slide_spec.get("sectionNum", f"{index:02d}")
        eyebrow = slide_spec.get("eyebrow", chapter)
        title = slide_spec.get("title", "")
        question = slide_spec.get("subtitle", "")
        preset = slide_spec.get("bgPreset", "topo")
        inner = f"""
  <div class="keynote-bg-layer keynote-bg-stage bg-preset-{svg_charts.esc(preset)}"></div>
  <div class="keynote-bg-overlay"></div>
  <div class="relative z-10 flex-1 grid grid-cols-12 gap-8 items-center px-6">
    <div class="col-span-5 flex flex-col items-start text-left">
      <div class="c-sec-numeral" aria-hidden="true">{svg_charts.esc(sec_num)}</div>
      <div class="eyebrow-pill inline-flex items-center gap-2 px-3 py-1 rounded-full surface-elevated t-accent font-semibold mt-2">
        <span>{svg_charts.esc(eyebrow)}</span>
      </div>
      <h1 class="stage-keynote-title t-primary mt-3">{svg_charts.esc(title)}</h1>
    </div>
    <div class="col-span-7 surface-highlight p-8 flex flex-col justify-between">
      <div class="text-xs font-mono font-semibold t-accent uppercase tracking-widest">CORE QUESTION · 核心破题拷问</div>
      <p class="font-editorial text-2xl font-bold t-primary leading-relaxed my-4">{svg_charts.esc(question)}</p>
    </div>
  </div>
  <footer class="relative z-10 shrink-0 flex items-center justify-between pt-2.5 border-t text-xs t-muted">
    <div class="t-secondary">{svg_charts.esc(org_footer)}</div>
    <span class="slide-num font-semibold tabular-nums t-secondary">{index:02d} / {total:02d}</span>
  </footer>"""
    elif layout == "hero":
        eyebrow = slide_spec.get("eyebrow", "")
        title = slide_spec.get("title", "")
        subtitle = slide_spec.get("subtitle", "")
        preset = slide_spec.get("bgPreset", "aurora")
        wave_svg = svg_charts.keynote_pulse_wave()
        sub_html = f'<p class="text-xl t-secondary font-medium mt-4 max-w-4xl text-center">{svg_charts.esc(subtitle)}</p>' if subtitle else ""
        eyebrow_html = (
            f'<div class="eyebrow-pill inline-flex items-center gap-2 px-4 py-1.5 rounded-full surface-elevated t-accent font-semibold mb-4">'
            f'<span>{svg_charts.esc(eyebrow)}</span></div>'
            if eyebrow else ""
        )
        inner = f"""
  <div class="keynote-bg-layer keynote-bg-stage bg-preset-{svg_charts.esc(preset)}"></div>
  <div class="keynote-bg-overlay"></div>
  <div class="relative z-10 flex-1 flex flex-col items-center justify-center text-center px-4">
    {eyebrow_html}
    <h1 class="stage-keynote-title is-single-line t-primary">{svg_charts.esc(title)}</h1>
    <div class="my-3">{wave_svg}</div>
    {sub_html}
  </div>
  <footer class="relative z-10 shrink-0 flex items-center justify-between pt-2.5 border-t text-xs t-muted">
    <div class="t-secondary">{svg_charts.esc(org_footer)}</div>
    <span class="slide-num font-semibold tabular-nums t-secondary">{index:02d} / {total:02d}</span>
  </footer>"""
    else:
        eyebrow = slide_spec.get("eyebrow", chapter)
        title = slide_spec.get("title", "")
        body_html = expand_embedded_charts(slide_spec.get("bodyHtml", ""))
        if "chart" in slide_spec and not body_html:
            svg_code = svg_charts.render_chart_spec(slide_spec["chart"])
            body_html = f'<div class="stage-open flex-1 min-h-0 flex flex-col"><div class="svg-stage">{svg_code}</div></div>'
        source_text = slide_spec.get("source", "")
        source_date = slide_spec.get("sourceDate", "")
        source_html = (
            f'<span class="source-note" data-source="{svg_charts.esc(source_text)}" data-source-date="{svg_charts.esc(source_date)}">'
            f'Source: {svg_charts.esc(source_text)}{(" · " + svg_charts.esc(source_date)) if source_date else ""}</span>'
            if source_text else ""
        )
        inner = f"""
  <header class="shrink-0">
    <div class="eyebrow-pill inline-flex items-center gap-2 px-3 py-1 rounded-full surface-elevated t-accent font-semibold">
      <span>{svg_charts.esc(eyebrow)}</span>
    </div>
    <h1 class="t-primary">{svg_charts.esc(title)}</h1>
  </header>
  <div class="canvas-card layout-{svg_charts.esc(layout)} flex-1 min-h-0">
    {body_html}
  </div>
  <footer class="shrink-0 flex items-center justify-between pt-2.5 border-t text-xs t-muted">
    <div class="t-secondary">{svg_charts.esc(org_footer)}</div>
    <div class="flex items-center gap-4 tabular-nums">
      {source_html}
      <span class="slide-num font-semibold t-secondary">{index:02d} / {total:02d}</span>
    </div>
  </footer>"""

    return (
        f'<section class="slide layout-{svg_charts.esc(layout)}" '
        f'data-slide-id="{svg_charts.esc(sid)}" '
        f'data-layout="{svg_charts.esc(layout)}" '
        f'data-page-role="{svg_charts.esc(role)}" '
        f'data-evidence="{svg_charts.esc(evidence)}" '
        f'data-chapter="{svg_charts.esc(chapter)}" '
        f'data-time="{svg_charts.esc(target_time)}" '
        f'data-notes="{svg_charts.esc(notes)}"{mod_attr}>'
        f'{inner}\n</section>'
    )


def _require_contained_file(rel_path: str, base_dir: Path, allowed_root: Path) -> Path:
    resolved = _resolve_contained_media(rel_path, base_dir, allowed_root)
    if resolved is None:
        raise FileNotFoundError(f"Referenced project file not found: {rel_path!r} (under {base_dir})")
    return resolved


def merge_stage_bgs(cli_bgs: dict[str, Path | None], cfg_bgs: dict[str, str] | None, root_dir: Path) -> dict[str, Path | None]:
    merged = dict(cli_bgs)
    if cfg_bgs:
        for k, rel in cfg_bgs.items():
            if not merged.get(k) and rel:
                p = _resolve_contained_media(rel, root_dir, root_dir)
                if p is not None:
                    merged[k] = p
    return merged


def load_build_inputs(args: argparse.Namespace) -> dict[str, Any]:
    """Load deck metadata and slide sections from --spec JSON, --slides-html, or --project-dir."""
    cli_bgs: dict[str, Path | None] = {
        "cover_dark": Path(args.cover_bg_dark).resolve() if getattr(args, "cover_bg_dark", None) else None,
        "cover_light": Path(args.cover_bg_light).resolve() if getattr(args, "cover_bg_light", None) else None,
        "closing_dark": Path(args.closing_bg_dark).resolve() if getattr(args, "closing_bg_dark", None) else None,
        "closing_light": Path(args.closing_bg_light).resolve() if getattr(args, "closing_bg_light", None) else None,
    }

    if args.spec:
        spec_path = Path(args.spec).resolve()
        cfg = json.loads(spec_path.read_text(encoding="utf-8"))
        base_dir = spec_path.parent
        raw_slides = cfg.get("slides", [])
        org_footer = cfg.get("footer", cfg.get("title", "Strategic Presentation"))
        slides_html_list = []
        for i, item in enumerate(raw_slides, start=1):
            if isinstance(item, str):
                frag_path = _require_contained_file(item, base_dir, base_dir)
                slides_html_list.append(stamp_optical_typography_classes(expand_embedded_charts(frag_path.read_text(encoding="utf-8"))))
            else:
                slides_html_list.append(stamp_optical_typography_classes(render_json_slide(item, i, len(raw_slides), org_footer)))
        return {
            "title": cfg.get("title", "Presentation Deck"),
            "lang": cfg.get("lang", "zh-CN"),
            "theme": cfg.get("theme", "swiss"),
            "themeMode": cfg.get("themeMode", "dark"),
            "aspect": cfg.get("aspect", "16:9"),
            "width": int(cfg.get("width", 1920)),
            "height": int(cfg.get("height", 1080)),
            "targetBrowser": cfg.get("targetBrowser", "chromium"),
            "targetOs": cfg.get("targetOs", "current"),
            "deliveryProfile": cfg.get("deliveryProfile", "standard-client"),
            "evidencePolicy": cfg.get("evidencePolicy", "advisory"),
            "offlineRequired": bool(cfg.get("offlineRequired", True)),
            "designSystemCss": (
                Path(args.design_css).resolve()
                if args.design_css
                else (_require_contained_file(cfg["designSystemCss"], base_dir, base_dir) if cfg.get("designSystemCss") else None)
            ),
            "stageBgs": merge_stage_bgs(cli_bgs, cfg.get("stageBgs"), base_dir),
            "baseDir": base_dir,
            "allowedRoot": base_dir,
            "slides": slides_html_list,
        }

    if args.slides_html:
        frag_file = Path(args.slides_html).resolve()
        expanded_html = expand_embedded_charts(frag_file.read_text(encoding="utf-8"))
        raw_sections = unpack_deck.extract_slide_sections(expanded_html)
        if not raw_sections:
            raise ValueError(f"No <section class='slide'> blocks found in {frag_file}")
        sections = [stamp_optical_typography_classes(sec) for sec in raw_sections]
        return {
            "title": args.title or "Presentation Deck",
            "lang": args.lang,
            "theme": args.theme,
            "themeMode": args.theme_mode,
            "aspect": "16:9",
            "width": 1920,
            "height": 1080,
            "targetBrowser": "chromium",
            "targetOs": "current",
            "deliveryProfile": "standard-client",
            "evidencePolicy": "advisory",
            "offlineRequired": True,
            "designSystemCss": Path(args.design_css).resolve() if args.design_css else None,
            "stageBgs": cli_bgs,
            "baseDir": frag_file.parent,
            "allowedRoot": frag_file.parent,
            "slides": sections,
        }

    if args.project_dir:
        proj = Path(args.project_dir).resolve()
        proj_real = proj.resolve()
        cfg_file = proj / "deck.config.json"
        cfg = json.loads(cfg_file.read_text(encoding="utf-8"))
        slides_dir_rel = cfg.get("slides", {}).get("directory", "src/slides")
        slides_dir = (proj / slides_dir_rel).resolve()
        if not slides_dir.is_relative_to(proj_real):
            raise ValueError(f"Blocked slides.directory path traversal outside {proj_real}: {slides_dir_rel!r}")
        order = cfg.get("slides", {}).get("order") or sorted(p.name for p in slides_dir.glob("*.html"))
        sections = []
        for name in order:
            slide_file = _require_contained_file(name, slides_dir, proj_real)
            sections.append(stamp_optical_typography_classes(expand_embedded_charts(slide_file.read_text(encoding="utf-8"))))
        ds_rel = cfg.get("designSystem", {}).get("stylesheet")
        return {
            "title": cfg.get("title", "Presentation Deck"),
            "lang": cfg.get("lang", "zh-CN"),
            "theme": cfg.get("theme", "swiss"),
            "themeMode": cfg.get("themeMode", "dark"),
            "aspect": cfg.get("aspect", "16:9"),
            "width": int(cfg.get("target", {}).get("viewport", {}).get("width", 1920)),
            "height": int(cfg.get("target", {}).get("viewport", {}).get("height", 1080)),
            "targetBrowser": cfg.get("target", {}).get("browser", "chromium"),
            "targetOs": cfg.get("target", {}).get("os", "current"),
            "deliveryProfile": cfg.get("deliveryProfile", "standard-client"),
            "evidencePolicy": cfg.get("evidencePolicy", "advisory"),
            "offlineRequired": bool(cfg.get("offlineRequired", True)),
            "designSystemCss": (
                Path(args.design_css).resolve()
                if args.design_css
                else (_require_contained_file(ds_rel, proj, proj_real) if ds_rel else None)
            ),
            "stageBgs": merge_stage_bgs(cli_bgs, cfg.get("stageBgs"), proj),
            "baseDir": slides_dir,
            "allowedRoot": proj,
            "slides": sections,
            "defaultMode": cfg.get("output", {}).get("mode", "standalone"),
            "defaultOutDir": proj / cfg.get("output", {}).get("dir", "dist"),
        }

    raise ValueError("Provide one of --spec, --slides-html, or --project-dir.")


def compile_deck(data: dict[str, Any], mode: str, out_path: Path, emit_manifest: bool = False) -> Path:
    theme = data["theme"]
    if theme not in THEME_STYLESHEETS:
        raise ValueError(f"Unsupported theme {theme!r}. Valid themes: {sorted(THEME_STYLESHEETS)}")

    skeleton = (SKILL_ROOT / "starter-components/index-skeleton.html").read_text(encoding="utf-8")
    slide_count = len(data["slides"])
    if slide_count == 0:
        raise ValueError("Deck must contain at least 1 slide.")

    joined_slides = "\n\n    ".join(data["slides"])
    allowed_root = data.get("allowedRoot") or data["baseDir"]
    if mode == "standalone":
        joined_slides = inline_local_media(joined_slides, data["baseDir"], allowed_root)

    css_files = [SKILL_ROOT / rel for rel in THEME_STYLESHEETS[theme]]
    if data.get("designSystemCss") and Path(data["designSystemCss"]).is_file():
        css_files.append(Path(data["designSystemCss"]))
    js_files = [SKILL_ROOT / rel for rel in RUNTIME_SCRIPTS]

    bg_override_css = build_stage_bg_css(data.get("stageBgs") or {})
    theme_mode = data.get("themeMode", "dark")

    if mode == "standalone":
        style_parts = []
        for p in css_files:
            css_txt = p.read_text(encoding="utf-8").replace("</style", "<\\/style")
            if p == data.get("designSystemCss"):
                css_txt = inline_local_media(css_txt, p.parent, allowed_root)
            style_parts.append(f'<style data-web-slide-asset="{p.name}">\n{css_txt}\n  </style>')
        if bg_override_css:
            style_parts.append(f'<style data-web-slide-asset="stage-backgrounds.css">\n{bg_override_css}\n  </style>')
        styles_block = "\n  ".join(style_parts)
        scripts_block = "\n  ".join(
            f'<script data-web-slide-asset="{p.name}">\n{p.read_text(encoding="utf-8").replace("</script", "<\\/script")}\n  </script>'
            for p in js_files
        )
    else:
        out_dir = out_path if out_path.suffix == "" else out_path.parent
        assets_out = out_dir / "assets"
        assets_out.mkdir(parents=True, exist_ok=True)
        style_tags = []
        for p in css_files:
            shutil.copy2(p, assets_out / p.name)
            style_tags.append(f'<link rel="stylesheet" href="assets/{p.name}" data-web-slide-asset="{p.name}">')
        if bg_override_css:
            style_tags.append(f'<style data-web-slide-asset="stage-backgrounds.css">\n{bg_override_css}\n  </style>')
        script_tags = []
        for p in js_files:
            shutil.copy2(p, assets_out / p.name)
            script_tags.append(f'<script src="assets/{p.name}" data-web-slide-asset="{p.name}"></script>')
        styles_block = "\n  ".join(style_tags)
        scripts_block = "\n  ".join(script_tags)

    replacements = {
        "{{LANG}}": data["lang"],
        "{{THEME}}": theme,
        "{{THEME_MODE}}": theme_mode,
        "{{ASPECT}}": data["aspect"],
        "{{DECK_WIDTH}}": str(data["width"]),
        "{{DECK_HEIGHT}}": str(data["height"]),
        "{{TARGET_BROWSER}}": data["targetBrowser"],
        "{{TARGET_OS}}": data["targetOs"],
        "{{DELIVERY_PROFILE}}": data["deliveryProfile"],
        "{{EVIDENCE_POLICY}}": data["evidencePolicy"],
        "{{OFFLINE_REQUIRED}}": "true" if data["offlineRequired"] else "false",
        "{{TITLE}}": svg_charts.esc(data["title"]),
        "{{SLIDE_COUNT}}": f"{slide_count:02d}",
        "<!-- WEB_SLIDE_STYLES -->": styles_block,
        "<!-- WEB_SLIDE_SLIDES -->": joined_slides,
        "<!-- WEB_SLIDE_SCRIPTS -->": scripts_block,
    }

    skeleton_pre = skeleton
    if theme_mode == "light":
        skeleton_pre = skeleton_pre.replace('<body class="canvas-mode">', '<body class="canvas-mode light-theme">', 1)
        skeleton_pre = skeleton_pre.replace('<meta name="color-scheme" content="dark light">', '<meta name="color-scheme" content="light dark">', 1)

    token_re = re.compile("|".join(re.escape(k) for k in replacements))
    final_html = token_re.sub(lambda m: replacements[m.group(0)], skeleton_pre)

    if mode == "standalone":
        html_file = out_path if out_path.suffix.lower() == ".html" else (out_path / "index.html")
    else:
        out_dir = out_path if out_path.suffix == "" else out_path.parent
        html_file = out_dir / "index.html"

    html_file.parent.mkdir(parents=True, exist_ok=True)
    html_bytes = final_html.encode("utf-8")
    html_file.write_bytes(html_bytes)

    if emit_manifest or mode == "bundle":
        slide_ids = [m.group(2) for m in re.finditer(r'data-slide-id=(["\'])(.*?)\1', joined_slides)]
        manifest = {
            "schemaVersion": "3.2.0",
            "generator": "tool-web-slide/build_standalone.py",
            "baselineTarget": "widely-available",
            "mode": mode,
            "theme": theme,
            "themeMode": theme_mode,
            "aspect": data["aspect"],
            "slideCount": slide_count,
            "slideIds": slide_ids,
            "target": {
                "browser": data["targetBrowser"],
                "os": data["targetOs"],
                "viewport": {"width": data["width"], "height": data["height"]},
            },
            "files": {
                html_file.name: {
                    "bytes": len(html_bytes),
                    "sha256": sha256_bytes(html_bytes),
                }
            },
        }
        (html_file.parent / "delivery-manifest.json").write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
        )

    return html_file


def main() -> None:
    parser = argparse.ArgumentParser(description="Compile slide fragments or JSON specs into a Standalone HTML Deck (v3.2 MWG).")
    parser.add_argument("--spec", help="Path to deck JSON specification file.")
    parser.add_argument("--slides-html", help="Path to HTML file containing <section class='slide'> blocks.")
    parser.add_argument("--project-dir", help="Path to project directory containing deck.config.json.")
    parser.add_argument("--title", default="Presentation Deck", help="Deck <title> when using --slides-html.")
    parser.add_argument("--lang", default="zh-CN", help="Document language attribute.")
    parser.add_argument("--theme", default="swiss", choices=["swiss", "magazine", "winning-clinical"])
    parser.add_argument("--theme-mode", default="dark", choices=["dark", "light", "system"])
    parser.add_argument("--design-css", help="Optional custom CSS override file.")
    parser.add_argument("--cover-bg-dark", help="Optional 16:9 cover dark-mode background image (WebP compressed & inlined).")
    parser.add_argument("--cover-bg-light", help="Optional 16:9 cover light-mode background image (WebP compressed & inlined).")
    parser.add_argument("--closing-bg-dark", help="Optional 16:9 closing dark-mode background image (WebP compressed & inlined).")
    parser.add_argument("--closing-bg-light", help="Optional 16:9 closing light-mode background image (WebP compressed & inlined).")
    parser.add_argument("--mode", default=None, choices=["standalone", "bundle"], help="Output mode (defaults to deck.config.json output.mode or standalone).")
    parser.add_argument("--out", required=True, help="Output .html file path (standalone) or directory path (bundle).")
    parser.add_argument("--manifest", action="store_true", help="Also emit delivery-manifest.json alongside output.")
    args = parser.parse_args()

    _cdp_host.configure_utf8_stdio()
    inputs = load_build_inputs(args)
    mode = args.mode or inputs.get("defaultMode", "standalone")
    out_file = compile_deck(inputs, mode=mode, out_path=Path(args.out).resolve(), emit_manifest=args.manifest)
    print(f"[OK] Built {mode} deck ({len(inputs['slides'])} slides) -> {out_file}")


if __name__ == "__main__":
    main()
