#!/usr/bin/env python3
"""
Zero-Token-Waste Deck Compiler for tool-web-slide (v4.0 Six-Pillar Keynote × Consulting × MWG 1.0 Edition).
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
from urllib.parse import unquote

SKILL_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
import _cdp_host  # noqa: E402
import _deck_dom  # noqa: E402
import _deck_evidence  # noqa: E402
import _deck_ir  # noqa: E402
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
    r'<script\b(?=[^>]*(?:\btype="application/json"|\btype=\'application/json\'))(?=[^>]*\bdata-svg-chart\b)[^>]*>(.*?)</script>',
    re.DOTALL | re.IGNORECASE,
)

CSS_URL_RE = re.compile(r'(url\(\s*)(["\']?)([^"\')]+)\2(\s*\))', re.IGNORECASE)
CJK_RE = re.compile(r"[\u2E80-\u9FFF\uF900-\uFAFF\uFF00-\uFFEF]")
WIDE_UPPER_SET = set("MW@%&")
NARROW_ASCII_SET = set("IJLijlfrt1.,:;'/|()[] ")
SINGLE_LINE_H1_RE = re.compile(
    r'(<h1\b[^>]*class=(["\']))((?:(?!\2).)*?\bis-single-line\b(?:(?!\2).)*?)(\2[^>]*>)(.*?)(</h1>)',
    re.DOTALL | re.IGNORECASE,
)
HAMMER_DIV_OR_SPAN_RE = re.compile(
    r'(<(div|span)\b[^>]*class=(["\']))((?:(?!\3).)*?\b(?:c-hammer-mega|c-metric-hammer(?:-sm)?|kn-hammer(?:-sm)?)\b(?:(?!\3).)*?)(\3[^>]*>)',
    re.DOTALL | re.IGNORECASE,
)
SLIDE_OPEN_SCAN_RE = re.compile(r'<!--.*?-->|<section\b((?:[^>"\']|"[^"]*"|\'[^\']*\')*)>', re.DOTALL | re.IGNORECASE)
STRIP_INNER_TAGS_RE = re.compile(r"<[^>]+>")
_CLOSE_STYLE_RE = re.compile(r"</(style)\b", re.IGNORECASE)
_CLOSE_SCRIPT_RE = re.compile(r"</(script)\b", re.IGNORECASE)

# Matches separated figure + unit/quantifier pairs (e.g. `31.5 %`, `100 万元`, `2026 年`, `Stage 7`)
FIGURE_UNIT_SPLIT_RE = re.compile(
    r"(?<![A-Za-z0-9_/-])"
    r"(?:"
    r"([+-]?\d+(?:,\d{3})*(?:\.\d+)?)([ \t]+)(%|‰|bps|ms|sec|min|hr|wk|mo|yr|万元|亿元|分钟|小时|个月|秒|天|年|家|例|项|页|步|层|级|个|倍|万|亿|元|[shdxX])"
    r"|"
    r"(\b(?:Stage|Level|Phase|Tier|Grade|EMRAM|Step|Act)\b)([ \t]+)(\d+\b)"
    r")"
    r"(?![A-Za-z0-9_])"
)


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


estimate_optical_units = _deck_dom.estimate_optical_units


class _FigureUnitBinder(HTMLParser):
    """Safely wrap separated figure-unit pairs in `<span class="nowrap">` inside regular DOM text nodes."""

    SKIP_TAGS = {"script", "style", "svg", "code", "pre", "h1", "textarea", "option", "template"}
    VOID_TAGS = _deck_dom.VOID_HTML_TAGS

    def __init__(self) -> None:
        super().__init__(convert_charrefs=False)
        self.out: list[str] = []
        self._skip_stack: list[str] = []
        self._nowrap_depth = 0
        self._tag_nowrap_flags: list[tuple[str, bool]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        raw = self.get_starttag_text() or f"<{tag}>"
        self.out.append(raw)
        tag_l = tag.lower()
        if tag_l in self.VOID_TAGS:
            return
        if tag_l in self.SKIP_TAGS or self._skip_stack:
            self._skip_stack.append(tag_l)
            self._tag_nowrap_flags.append((tag_l, False))
            return
        cls_str = dict((k.lower(), v or "") for k, v in attrs).get("class", "")
        has_nw = "nowrap" in cls_str.split()
        self._tag_nowrap_flags.append((tag_l, has_nw))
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
            if tag_l in self._skip_stack:
                while self._skip_stack:
                    top = self._skip_stack.pop()
                    if top == tag_l:
                        break
            else:
                self._skip_stack.pop()
        if self._tag_nowrap_flags:
            if any(t == tag_l for t, _ in self._tag_nowrap_flags):
                while self._tag_nowrap_flags:
                    t_top, had_nw = self._tag_nowrap_flags.pop()
                    if had_nw and self._nowrap_depth > 0:
                        self._nowrap_depth -= 1
                    if t_top == tag_l:
                        break
            else:
                _, had_nw = self._tag_nowrap_flags.pop()
                if had_nw and self._nowrap_depth > 0:
                    self._nowrap_depth -= 1

    def handle_data(self, data: str) -> None:
        if self._skip_stack or self._nowrap_depth > 0 or not data.strip():
            self.out.append(data)
            return

        def _fmt_match(m: re.Match[str]) -> str:
            a = m.group(1) if m.group(1) is not None else m.group(4)
            sp = m.group(2) if m.group(2) is not None else m.group(5)
            b = m.group(3) if m.group(3) is not None else m.group(6)
            return f'<span class="nowrap">{a}{sp}{b}</span>'

        self.out.append(FIGURE_UNIT_SPLIT_RE.sub(_fmt_match, data))

    def handle_entityref(self, name: str) -> None:
        self.out.append(f"&{name};")

    def handle_charref(self, name: str) -> None:
        self.out.append(f"&#{name};")

    def handle_comment(self, data: str) -> None:
        self.out.append(f"<!--{data}-->")

    def handle_pi(self, data: str) -> None:
        self.out.append(f"<?{data}>")

    def handle_decl(self, decl: str) -> None:
        self.out.append(f"<!{decl}>")

    def unknown_decl(self, data: str) -> None:
        self.out.append(f"<![{data}]>")


def _sync_slide_layout_class(html_fragment: str) -> str:
    """Ensure `<section class="slide" data-layout="X">` carries `.layout-X` and no stale `layout-*` class."""
    for m in SLIDE_OPEN_SCAN_RE.finditer(html_fragment):
        if m.group(1) is None:
            continue
        attrs = m.group(1)
        cls_m = re.search(r'class=(["\'])(.*?)\1', attrs, re.IGNORECASE | re.DOTALL)
        lyt_m = re.search(r'data-layout=(["\'])(.*?)\1', attrs, re.IGNORECASE | re.DOTALL)
        if not cls_m or not lyt_m:
            continue
        classes = cls_m.group(2).split()
        if "slide" not in classes:
            continue
        lyt_val = lyt_m.group(2).strip()
        if not lyt_val:
            return html_fragment
        lyt_cls = f"layout-{lyt_val}"
        new_classes = [c for c in classes if not c.startswith("layout-")]
        new_classes.append(lyt_cls)
        if new_classes != classes:
            q = cls_m.group(1)
            new_cls_attr = f"class={q}{' '.join(new_classes)}{q}"
            new_attrs = attrs[:cls_m.start()] + new_cls_attr + attrs[cls_m.end():]
            return html_fragment[:m.start()] + f"<section{new_attrs}>" + html_fragment[m.end():]
        return html_fragment
    return html_fragment


def _stamp_cjk_hammer_classes(html_fragment: str) -> str:
    """Safely tag hammer elements containing CJK even when nested inline tags exist inside them."""
    out: list[str] = []
    pos = 0
    for m in HAMMER_DIV_OR_SPAN_RE.finditer(html_fragment):
        if m.start() < pos:
            continue
        tag_name = m.group(2).lower()
        tag_pair_re = re.compile(rf"<(/?){tag_name}\b(?:[^\"'>]|\"[^\"]*\"|'[^']*')*>", re.IGNORECASE)
        depth = 1
        inner_start = m.end()
        inner_end = len(html_fragment)
        for tm in tag_pair_re.finditer(html_fragment, inner_start):
            if tm.group(1) == "/":
                depth -= 1
            else:
                depth += 1
            if depth == 0:
                inner_end = tm.start()
                break
        inner = html_fragment[inner_start:inner_end]
        direct_only = re.sub(r"<small\b[^>]*>.*?</small>", "", inner, flags=re.DOTALL | re.IGNORECASE)
        plain = __import__("html").unescape(STRIP_INNER_TAGS_RE.sub("", direct_only)).strip()
        if CJK_RE.search(plain):
            cls_tokens = m.group(4).split()
            if "is-cjk-hammer" not in cls_tokens:
                cls_tokens.append("is-cjk-hammer")
                out.append(html_fragment[pos:m.start()])
                out.append(f"{m.group(1)}{' '.join(cls_tokens)}{m.group(5)}")
                pos = m.end()
    out.append(html_fragment[pos:])
    return "".join(out)


def stamp_optical_typography_classes(html_fragment: str) -> str:
    """Stamp 4-tier length-adaptive hero title classes, CJK-safe hammer classes, layout classes, and figure-unit nowrap spans."""
    import html as _html

    def _h1_repl(m: re.Match[str]) -> str:
        p1, _q, cls_str, p3, inner, p5 = m.groups()
        plain = _html.unescape(STRIP_INNER_TAGS_RE.sub("", inner)).strip()
        units = estimate_optical_units(plain)
        tokens = [c for c in cls_str.split() if c not in ("is-title-md", "is-title-lg", "is-title-xl")]
        if units > 26.0:
            tokens.append("is-title-xl")
        elif units > 21.0:
            tokens.append("is-title-lg")
        elif units > 16.0:
            tokens.append("is-title-md")
        return f"{p1}{' '.join(tokens)}{p3}{inner}{p5}"

    out = _sync_slide_layout_class(html_fragment)
    out = SINGLE_LINE_H1_RE.sub(_h1_repl, out)
    out = _stamp_cjk_hammer_classes(out)
    binder = _FigureUnitBinder()
    binder.feed(out)
    binder.close()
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
        mime = _guess_media_mime(img_path)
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
    """Replace <script type="application/json" data-svg-chart>{...}</script> with compiled SVG carrying Base64 spec metadata."""
    def _repl(match: re.Match[str]) -> str:
        raw_spec = match.group(1).strip()
        payload = json.loads(raw_spec)
        svg = svg_charts.render_chart_spec(payload)
        b64 = base64.urlsafe_b64encode(json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")).decode("ascii")
        if svg.startswith("<svg "):
            return f'<svg data-chart-b64="{b64}" ' + svg[5:]
        return svg

    return CHART_TAG_RE.sub(_repl, html_fragment)


_EXTRA_MIME_MAP = {
    ".woff2": "font/woff2",
    ".woff": "font/woff",
    ".ttf": "font/ttf",
    ".otf": "font/otf",
    ".svg": "image/svg+xml",
    ".webp": "image/webp",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".gif": "image/gif",
}


def _guess_media_mime(path_obj: Path) -> str:
    ext = path_obj.suffix.lower()
    if ext in _EXTRA_MIME_MAP:
        return _EXTRA_MIME_MAP[ext]
    mime, _ = mimetypes.guess_type(str(path_obj))
    return mime or "application/octet-stream"


def _resolve_contained_media(url: str, base_dir: Path, allowed_root: Path) -> Path | None:
    clean_url = unquote(url.split("#", 1)[0].split("?", 1)[0]).strip()
    if not clean_url:
        return None
    candidate = (base_dir / clean_url).resolve()
    root_real = allowed_root.resolve()
    if not candidate.is_relative_to(root_real):
        raise ValueError(
            f"Blocked local media path traversal outside {root_real}: {url!r} -> {candidate}"
        )
    return candidate if candidate.is_file() else None


def _encode_file_data_uri(candidate: Path) -> str:
    mime = _guess_media_mime(candidate)
    b64 = base64.b64encode(candidate.read_bytes()).decode("ascii")
    return f"data:{mime};base64,{b64}"


def _format_html_attr(name: str, val: str | None) -> str:
    if val is None:
        return name
    esc_val = val.replace("&", "&amp;").replace('"', "&quot;")
    return f'{name}="{esc_val}"'


class _MediaInlinerParser(HTMLParser):
    """Inline relative media URLs only in media attributes and inline styles, never inside prose/code/href."""

    MEDIA_ATTRS_BY_TAG = {
        "img": {"src"},
        "source": {"src"},
        "video": {"src", "poster"},
        "audio": {"src"},
        "track": {"src"},
        "embed": {"src"},
        "object": {"data"},
    }
    SKIP_TAGS = {"code", "pre", "script", "textarea"}
    VOID_TAGS = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source", "track", "wbr"}

    def __init__(self, base_dir: Path, sandbox_root: Path, css_repl_fn: Any) -> None:
        super().__init__(convert_charrefs=False)
        self.base_dir = base_dir
        self.sandbox_root = sandbox_root
        self.css_repl_fn = css_repl_fn
        self.out: list[str] = []
        self._skip_stack: list[str] = []

    def _rewrite_tag(self, tag: str, attrs: list[tuple[str, str | None]], self_closing: bool) -> str | None:
        tag_l = tag.lower()
        target_attrs = self.MEDIA_ATTRS_BY_TAG.get(tag_l, set())
        changed = False
        new_attrs: list[tuple[str, str | None]] = []
        for k, v in attrs:
            kl = k.lower()
            nv = v
            if v is not None:
                if kl in target_attrs:
                    u = v.strip()
                    if u and not u.startswith(("http://", "https://", "data:", "blob:", "#", "mailto:")):
                        cand = _resolve_contained_media(u, self.base_dir, self.sandbox_root)
                        if cand is not None:
                            nv = _encode_file_data_uri(cand)
                            changed = True
                elif kl == "style" and "url(" in v.lower():
                    rewritten_style = CSS_URL_RE.sub(self.css_repl_fn, v)
                    if rewritten_style != v:
                        nv = rewritten_style
                        changed = True
            new_attrs.append((k, nv))
        if not changed:
            return None
        attr_str = "".join(" " + _format_html_attr(k, v) for k, v in new_attrs)
        return f"<{tag}{attr_str}{' />' if self_closing else '>'}"

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        tag_l = tag.lower()
        if self._skip_stack:
            if tag_l not in self.VOID_TAGS:
                self._skip_stack.append(tag_l)
            self.out.append(self.get_starttag_text() or f"<{tag}>")
            return
        if tag_l in self.SKIP_TAGS:
            self._skip_stack.append(tag_l)
            self.out.append(self.get_starttag_text() or f"<{tag}>")
            return
        rewritten = self._rewrite_tag(tag, attrs, self_closing=False)
        self.out.append(rewritten if rewritten is not None else (self.get_starttag_text() or f"<{tag}>"))

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if self._skip_stack:
            self.out.append(self.get_starttag_text() or f"<{tag}/>")
            return
        rewritten = self._rewrite_tag(tag, attrs, self_closing=True)
        self.out.append(rewritten if rewritten is not None else (self.get_starttag_text() or f"<{tag}/>"))

    def handle_endtag(self, tag: str) -> None:
        tag_l = tag.lower()
        if self._skip_stack and tag_l not in self.VOID_TAGS:
            if tag_l in self._skip_stack:
                while self._skip_stack:
                    if self._skip_stack.pop() == tag_l:
                        break
            else:
                self._skip_stack.pop()
        self.out.append(f"</{tag}>")

    def handle_data(self, data: str) -> None:
        if self._skip_stack and self._skip_stack[-1] == "style" and "url(" in data.lower():
            self.out.append(CSS_URL_RE.sub(self.css_repl_fn, data))
        else:
            self.out.append(data)

    def handle_entityref(self, name: str) -> None:
        self.out.append(f"&{name};")

    def handle_charref(self, name: str) -> None:
        self.out.append(f"&#{name};")

    def handle_comment(self, data: str) -> None:
        self.out.append(f"<!--{data}-->")

    def handle_pi(self, data: str) -> None:
        self.out.append(f"<?{data}>")

    def handle_decl(self, decl: str) -> None:
        self.out.append(f"<!{decl}>")

    def unknown_decl(self, data: str) -> None:
        self.out.append(f"<![{data}]>")


def inline_local_media(text: str, base_dir: Path, allowed_root: Path | None = None, *, is_css: bool = False) -> str:
    """Convert relative image/media paths inside HTML media attrs or CSS url(...) into lossless Base64 data URIs."""
    sandbox_root = allowed_root or base_dir

    def _css_repl(match: re.Match[str]) -> str:
        prefix, quote, url, suffix = match.group(1), match.group(2), match.group(3).strip(), match.group(4)
        if not url or url.startswith(("http://", "https://", "data:", "blob:", "#")):
            return match.group(0)
        candidate = _resolve_contained_media(url, base_dir, sandbox_root)
        if candidate is None:
            return match.group(0)
        return f"{prefix}{quote}{_encode_file_data_uri(candidate)}{quote}{suffix}"

    if is_css:
        return CSS_URL_RE.sub(_css_repl, text)

    parser = _MediaInlinerParser(base_dir, sandbox_root, _css_repl)
    parser.feed(text)
    parser.close()
    return "".join(parser.out)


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
            chart_payload = slide_spec["chart"]
            svg_code = svg_charts.render_chart_spec(chart_payload)
            b64 = base64.urlsafe_b64encode(
                json.dumps(chart_payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
            ).decode("ascii")
            if svg_code.startswith("<svg "):
                svg_code = f'<svg data-chart-b64="{b64}" ' + svg_code[5:]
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


EMBED_FONT_MIME_MAP = {
    ".woff2": ("font/woff2", "woff2"),
    ".woff": ("font/woff", "woff"),
    ".ttf": ("font/ttf", "truetype"),
    ".otf": ("font/otf", "opentype"),
}


def _extract_heading_glyphs(slides_html: str) -> str:
    import html as _html
    chunks: list[str] = []
    for pat in (
        r"<h[12]\b[^>]*>(.*?)</h[12]>",
        r'class=["\'][^"\']*\b(?:stage-keynote-title|mag-title|c-hammer-mega|blackout-claim)\b[^"\']*["\'][^>]*>(.*?)</',
    ):
        for m in re.finditer(pat, slides_html, flags=re.DOTALL | re.IGNORECASE):
            chunks.append(_html.unescape(STRIP_INNER_TAGS_RE.sub("", m.group(1))))
    ascii_base = "".join(chr(c) for c in range(0x20, 0x7F))
    return "".join(sorted(set(ascii_base + "".join(chunks))))


def build_embedded_font_css(font_path: Path, family_name: str, slides_html: str) -> str:
    if not font_path.is_file():
        raise FileNotFoundError(f"Embedded heading font file not found: {font_path}")
    ext = font_path.suffix.lower()
    if ext not in EMBED_FONT_MIME_MAP:
        raise ValueError(f"Unsupported heading font format {ext!r} (expected .woff2, .woff, .ttf, or .otf).")
    safe_family = re.sub(r"[^A-Za-z0-9 _-]", "", family_name or "").strip() or "WebSlideDisplay"
    mime_type, css_fmt = EMBED_FONT_MIME_MAP[ext]
    font_bytes = font_path.read_bytes()

    try:
        from fontTools import subset as ft_subset  # type: ignore
        glyph_text = _extract_heading_glyphs(slides_html)
        font = ft_subset.load_font(str(font_path), ft_subset.Options())
        subsetter = ft_subset.Subsetter(ft_subset.Options())
        subsetter.populate(text=glyph_text)
        subsetter.subset(font)
        buf = io.BytesIO()
        try:
            font.flavor = "woff2"
            font.save(buf)
            mime_type, css_fmt = "font/woff2", "woff2"
        except Exception:
            buf = io.BytesIO()
            font.flavor = None if ext in (".ttf", ".otf") else ext.lstrip(".")
            font.save(buf)
        if buf.tell() > 0:
            font_bytes = buf.getvalue()
    except Exception:
        pass

    b64 = base64.b64encode(font_bytes).decode("ascii")
    return (
        f"@font-face {{\n"
        f"  font-family: '{safe_family}';\n"
        f"  src: url('data:{mime_type};base64,{b64}') format('{css_fmt}');\n"
        f"  font-weight: 100 900;\n"
        f"  font-style: normal;\n"
        f"  font-display: swap;\n"
        f"}}\n"
        f":root,\n"
        f":root[data-theme],\n"
        f"body[data-theme] {{\n"
        f"  --font-display: '{safe_family}', var(--font-serif);\n"
        f"  --font-editorial: '{safe_family}', var(--font-serif);\n"
        f"  --serif: '{safe_family}', 'Source Han Serif SC', 'Noto Serif SC', 'Songti SC', 'PingFang SC', 'Microsoft YaHei UI', sans-serif;\n"
        f"}}"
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

    spec_or_ir = getattr(args, "ir", None) or getattr(args, "spec", None)
    if spec_or_ir:
        spec_path = Path(spec_or_ir).resolve()
        base_dir = spec_path.parent
        cfg = _deck_ir.load_deck_ir_file(spec_path, allowed_root=base_dir)
        raw_slides = cfg.get("slides", [])
        org_footer = cfg.get("footer", cfg.get("title", "Strategic Presentation"))
        if _deck_ir.is_deck_ir(cfg) or getattr(args, "ir", None):
            ir_errors = _deck_ir.validate_deck_ir(cfg)
            if ir_errors:
                raise ValueError("Invalid DeckIR specification:\n  - " + "\n  - ".join(ir_errors))
            cfg = _deck_ir.expand_ir_pagination_and_storyline(cfg)
            slides_html_list = [stamp_optical_typography_classes(s) for s in _deck_ir.ir_to_html_slides(cfg)]
        else:
            slides_html_list = []
            for i, item in enumerate(raw_slides, start=1):
                if isinstance(item, str):
                    frag_path = _require_contained_file(item, base_dir, base_dir)
                    slides_html_list.append(stamp_optical_typography_classes(expand_embedded_charts(frag_path.read_text(encoding="utf-8-sig"))))
                else:
                    slides_html_list.append(stamp_optical_typography_classes(render_json_slide(item, i, len(raw_slides), org_footer)))
        cli_ds_css = Path(args.design_css).resolve() if args.design_css else None
        ds_css = cli_ds_css or (_require_contained_file(cfg["designSystemCss"], base_dir, base_dir) if cfg.get("designSystemCss") else None)
        cli_emb_font = Path(getattr(args, "embed_heading_font")).resolve() if getattr(args, "embed_heading_font", None) else None
        emb_font = cli_emb_font or (_require_contained_file(cfg["embedHeadingFont"], base_dir, base_dir) if cfg.get("embedHeadingFont") else None)
        emb_family = getattr(args, "embed_font_family", None) or cfg.get("embedFontFamily", "WebSlideDisplay")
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
            "deliveryMode": getattr(args, "delivery_mode", None) or cfg.get("deliveryMode", "hybrid"),
            "evidencePolicy": cfg.get("evidencePolicy", "advisory"),
            "offlineRequired": bool(cfg.get("offlineRequired", True)),
            "designSystemCss": ds_css,
            "designSystemCssAllowedRoot": (cli_ds_css.parent if cli_ds_css else base_dir),
            "embedHeadingFont": emb_font,
            "embedFontFamily": emb_family,
            "stageBgs": merge_stage_bgs(cli_bgs, cfg.get("stageBgs"), base_dir),
            "baseDir": base_dir,
            "allowedRoot": base_dir,
            "slides": slides_html_list,
            "governance": _deck_evidence.extract_governance_payload(cfg),
            "rawSpec": cfg,
        }

    if args.slides_html:
        frag_file = Path(args.slides_html).resolve()
        expanded_html = expand_embedded_charts(frag_file.read_text(encoding="utf-8-sig"))
        raw_sections = unpack_deck.extract_slide_sections(expanded_html)
        if not raw_sections:
            raise ValueError(f"No <section class='slide'> blocks found in {frag_file}")
        sections = [stamp_optical_typography_classes(sec) for sec in raw_sections]
        cli_ds_css = Path(args.design_css).resolve() if args.design_css else None
        cli_emb_font = Path(getattr(args, "embed_heading_font")).resolve() if getattr(args, "embed_heading_font", None) else None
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
            "deliveryMode": getattr(args, "delivery_mode", None) or "hybrid",
            "evidencePolicy": "advisory",
            "offlineRequired": True,
            "designSystemCss": cli_ds_css,
            "designSystemCssAllowedRoot": (cli_ds_css.parent if cli_ds_css else frag_file.parent),
            "embedHeadingFont": cli_emb_font,
            "embedFontFamily": getattr(args, "embed_font_family", None) or "WebSlideDisplay",
            "stageBgs": cli_bgs,
            "baseDir": frag_file.parent,
            "allowedRoot": frag_file.parent,
            "slides": sections,
        }

    if args.project_dir:
        proj = Path(args.project_dir).resolve()
        proj_real = proj.resolve()
        cfg_file = proj / "deck.config.json"
        cfg = json.loads(cfg_file.read_text(encoding="utf-8-sig"))
        slides_dir_rel = cfg.get("slides", {}).get("directory", "src/slides")
        slides_dir = (proj / slides_dir_rel).resolve()
        if not slides_dir.is_relative_to(proj_real):
            raise ValueError(f"Blocked slides.directory path traversal outside {proj_real}: {slides_dir_rel!r}")
        order = cfg.get("slides", {}).get("order") or sorted(p.name for p in slides_dir.glob("*.html"))
        sections = []
        for name in order:
            slide_file = _require_contained_file(name, slides_dir, proj_real)
            sections.append(stamp_optical_typography_classes(expand_embedded_charts(slide_file.read_text(encoding="utf-8-sig"))))
        ds_rel = cfg.get("designSystem", {}).get("stylesheet")
        cli_ds_css = Path(args.design_css).resolve() if args.design_css else None
        ds_css = cli_ds_css or (_require_contained_file(ds_rel, proj, proj_real) if ds_rel else None)
        cli_emb_font = Path(getattr(args, "embed_heading_font")).resolve() if getattr(args, "embed_heading_font", None) else None
        emb_font = cli_emb_font or (_require_contained_file(cfg["embedHeadingFont"], proj, proj_real) if cfg.get("embedHeadingFont") else None)
        emb_family = getattr(args, "embed_font_family", None) or cfg.get("embedFontFamily", "WebSlideDisplay")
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
            "deliveryMode": getattr(args, "delivery_mode", None) or cfg.get("deliveryMode", "hybrid"),
            "evidencePolicy": cfg.get("evidencePolicy", "advisory"),
            "offlineRequired": bool(cfg.get("offlineRequired", True)),
            "designSystemCss": ds_css,
            "designSystemCssAllowedRoot": (cli_ds_css.parent if cli_ds_css else proj_real),
            "embedHeadingFont": emb_font,
            "embedFontFamily": emb_family,
            "stageBgs": merge_stage_bgs(cli_bgs, cfg.get("stageBgs"), proj),
            "baseDir": slides_dir,
            "allowedRoot": proj,
            "slides": sections,
            "governance": cfg.get("governance") or _deck_evidence.extract_governance_payload(cfg),
            "rawSpec": cfg,
            "defaultMode": cfg.get("output", {}).get("mode", "standalone"),
            "defaultOutDir": proj / cfg.get("output", {}).get("dir", "dist"),
        }

    raise ValueError("Provide one of --spec, --slides-html, or --project-dir.")


def compile_deck(data: dict[str, Any], mode: str, out_path: Path, emit_manifest: bool = False) -> Path:
    theme = data["theme"]
    if theme not in THEME_STYLESHEETS:
        raise ValueError(f"Unsupported theme {theme!r}. Valid themes: {sorted(THEME_STYLESHEETS)}")

    skeleton = (SKILL_ROOT / "starter-components/index-skeleton.html").read_text(encoding="utf-8-sig")
    slide_count = len(data["slides"])
    if slide_count == 0:
        raise ValueError("Deck must contain at least 1 slide.")

    joined_slides = "\n\n    ".join(data["slides"])
    allowed_root = data.get("allowedRoot") or data["baseDir"]
    css_allowed_root = data.get("designSystemCssAllowedRoot") or allowed_root
    if mode == "standalone":
        joined_slides = inline_local_media(joined_slides, data["baseDir"], allowed_root)

    css_files = [SKILL_ROOT / rel for rel in THEME_STYLESHEETS[theme]]
    if data.get("designSystemCss") and Path(data["designSystemCss"]).is_file():
        css_files.append(Path(data["designSystemCss"]))
    js_files = [SKILL_ROOT / rel for rel in RUNTIME_SCRIPTS]

    bg_override_css = build_stage_bg_css(data.get("stageBgs") or {})
    font_override_css = ""
    if data.get("embedHeadingFont"):
        font_override_css = build_embedded_font_css(
            Path(data["embedHeadingFont"]),
            data.get("embedFontFamily", "WebSlideDisplay"),
            joined_slides,
        )
    theme_mode = data.get("themeMode", "dark")
    bundled_extra_files: dict[str, Path] = {}

    if mode == "standalone":
        style_parts = []
        for p in css_files:
            css_txt = p.read_text(encoding="utf-8-sig")
            if p == data.get("designSystemCss"):
                css_txt = inline_local_media(css_txt, p.parent, css_allowed_root, is_css=True)
            css_txt = _CLOSE_STYLE_RE.sub(r"<\/\1", css_txt)
            style_parts.append(f'<style data-web-slide-asset="{svg_charts.esc(p.name)}">\n{css_txt}\n  </style>')
        if bg_override_css:
            style_parts.append(f'<style data-web-slide-asset="stage-backgrounds.css">\n{_CLOSE_STYLE_RE.sub(r"<\\/\1", bg_override_css)}\n  </style>')
        if font_override_css:
            style_parts.append(f'<style data-web-slide-asset="embedded-heading-font.css">\n{_CLOSE_STYLE_RE.sub(r"<\\/\1", font_override_css)}\n  </style>')
        styles_block = "\n  ".join(style_parts)
        scripts_block = "\n  ".join(
            f'<script data-web-slide-asset="{svg_charts.esc(p.name)}">\n{_CLOSE_SCRIPT_RE.sub(r"<\\/\1", p.read_text(encoding="utf-8-sig"))}\n  </script>'
            for p in js_files
        )
    else:
        out_dir = out_path.parent if out_path.suffix.lower() in (".html", ".htm") else out_path
        assets_out = out_dir / "assets"
        media_out = assets_out / "media"
        assets_out.mkdir(parents=True, exist_ok=True)
        seen_names: set[str] = set()

        def _unique_asset_name(src_p: Path) -> str:
            cand = src_p.name
            if cand not in seen_names:
                seen_names.add(cand)
                return cand
            stem, suf = src_p.stem, src_p.suffix
            seq = 2
            while f"custom-{stem}-{seq}{suf}" in seen_names:
                seq += 1
            unique_nm = f"custom-{stem}-{seq}{suf}"
            seen_names.add(unique_nm)
            return unique_nm

        # Copy referenced local media for bundle mode so relative ../media/... does not 404
        def _copy_bundle_media(url: str, base_d: Path, root_d: Path) -> str | None:
            cand = _resolve_contained_media(url, base_d, root_d)
            if cand is None:
                return None
            media_out.mkdir(parents=True, exist_ok=True)
            dest_name = cand.name
            dest_p = media_out / dest_name
            if dest_p.exists() and dest_p.read_bytes() != cand.read_bytes():
                dest_name = f"{hashlib.sha256(cand.read_bytes()).hexdigest()[:8]}-{cand.name}"
                dest_p = media_out / dest_name
            if not dest_p.exists():
                shutil.copy2(cand, dest_p)
            bundled_extra_files[f"assets/media/{dest_name}"] = dest_p
            return f"assets/media/{dest_name}"

        def _rewrite_slide_media_for_bundle(html_blob: str) -> str:
            def _b_css(m: re.Match[str]) -> str:
                u = m.group(3).strip()
                if not u or u.startswith(("http://", "https://", "data:", "blob:", "#")):
                    return m.group(0)
                rel_new = _copy_bundle_media(u, data["baseDir"], allowed_root)
                return f"{m.group(1)}{m.group(2)}{rel_new}{m.group(2)}{m.group(4)}" if rel_new else m.group(0)

            def _b_src(m: re.Match[str]) -> str:
                u = m.group(3).strip()
                if not u or u.startswith(("http://", "https://", "data:", "blob:", "#")):
                    return m.group(0)
                rel_new = _copy_bundle_media(u, data["baseDir"], allowed_root)
                return f"{m.group(1)}{m.group(2)}{rel_new}{m.group(2)}" if rel_new else m.group(0)

            out_b = re.sub(r'(\b(?:src|poster)=)(["\'])([^"\']+)\2', _b_src, html_blob, flags=re.IGNORECASE)
            return CSS_URL_RE.sub(_b_css, out_b)

        joined_slides = _rewrite_slide_media_for_bundle(joined_slides)
        style_tags = []
        for p in css_files:
            dest_name = _unique_asset_name(p)
            dest_p = assets_out / dest_name
            shutil.copy2(p, dest_p)
            bundled_extra_files[f"assets/{dest_name}"] = dest_p
            style_tags.append(f'<link rel="stylesheet" href="assets/{dest_name}" data-web-slide-asset="{svg_charts.esc(dest_name)}">')
        if bg_override_css:
            style_tags.append(f'<style data-web-slide-asset="stage-backgrounds.css">\n{_CLOSE_STYLE_RE.sub(r"<\\/\1", bg_override_css)}\n  </style>')
        if font_override_css:
            style_tags.append(f'<style data-web-slide-asset="embedded-heading-font.css">\n{_CLOSE_STYLE_RE.sub(r"<\\/\1", font_override_css)}\n  </style>')
        script_tags = []
        for p in js_files:
            dest_name = _unique_asset_name(p)
            dest_p = assets_out / dest_name
            shutil.copy2(p, dest_p)
            bundled_extra_files[f"assets/{dest_name}"] = dest_p
            script_tags.append(f'<script src="assets/{dest_name}" data-web-slide-asset="{svg_charts.esc(dest_name)}"></script>')
        styles_block = "\n  ".join(style_tags)
        scripts_block = "\n  ".join(script_tags)

    gov_payload = data.get("governance")
    if isinstance(gov_payload, dict) and gov_payload:
        gov_json = _CLOSE_SCRIPT_RE.sub(r"<\\/\1", json.dumps(gov_payload, ensure_ascii=False))
        scripts_block = f'{scripts_block}\n  <script type="application/json" id="ws-deck-governance">{gov_json}</script>'

    replacements = {
        "{{LANG}}": svg_charts.esc(data["lang"]),
        "{{THEME}}": svg_charts.esc(theme),
        "{{THEME_MODE}}": svg_charts.esc(theme_mode),
        "{{ASPECT}}": svg_charts.esc(data["aspect"]),
        "{{DECK_WIDTH}}": str(data["width"]),
        "{{DECK_HEIGHT}}": str(data["height"]),
        "{{TARGET_BROWSER}}": svg_charts.esc(data["targetBrowser"]),
        "{{TARGET_OS}}": svg_charts.esc(data["targetOs"]),
        "{{DELIVERY_PROFILE}}": svg_charts.esc(data["deliveryProfile"]),
        "{{DELIVERY_MODE}}": svg_charts.esc(data.get("deliveryMode", "hybrid")),
        "{{EVIDENCE_POLICY}}": svg_charts.esc(data["evidencePolicy"]),
        "{{OFFLINE_REQUIRED}}": "true" if data["offlineRequired"] else "false",
        "{{TITLE}}": svg_charts.esc(data["title"]),
        "{{SLIDE_COUNT}}": f"{slide_count:02d}",
        "<!-- WEB_SLIDE_STYLES -->": styles_block,
        "<!-- WEB_SLIDE_SLIDES -->": joined_slides,
        "<!-- WEB_SLIDE_SCRIPTS -->": scripts_block,
    }

    skeleton_pre = skeleton
    if theme_mode == "light":
        skeleton_pre = re.sub(
            r'(<body\b[^>]*class=(["\']))((?:(?!\2).)*?)(\2)',
            lambda m: f"{m.group(1)}{m.group(3)} light-theme{m.group(4)}" if "light-theme" not in m.group(3).split() else m.group(0),
            skeleton_pre,
            count=1,
            flags=re.IGNORECASE | re.DOTALL,
        )
        skeleton_pre = re.sub(
            r'<meta\s+name=(["\'])color-scheme\1\s+content=(["\'])[^"\']*\2',
            '<meta name="color-scheme" content="light dark"',
            skeleton_pre,
            count=1,
            flags=re.IGNORECASE,
        )
    elif theme_mode == "dark":
        skeleton_pre = re.sub(
            r'<meta\s+name=(["\'])color-scheme\1\s+content=(["\'])[^"\']*\2',
            '<meta name="color-scheme" content="dark light"',
            skeleton_pre,
            count=1,
            flags=re.IGNORECASE,
        )

    token_re = re.compile("|".join(re.escape(k) for k in replacements))
    final_html = token_re.sub(lambda m: replacements[m.group(0)], skeleton_pre)

    if mode == "standalone":
        html_file = out_path if out_path.suffix.lower() in (".html", ".htm") else (out_path / "index.html")
    else:
        out_dir = out_path.parent if out_path.suffix.lower() in (".html", ".htm") else out_path
        html_file = out_dir / "index.html"

    html_file.parent.mkdir(parents=True, exist_ok=True)
    html_bytes = final_html.encode("utf-8")
    html_file.write_bytes(html_bytes)

    if emit_manifest or mode == "bundle":
        slide_ids = [m.group(2) for m in re.finditer(r'data-slide-id=(["\'])(.*?)\1', joined_slides)]
        manifest_files = {
            html_file.name: {
                "bytes": len(html_bytes),
                "sha256": sha256_bytes(html_bytes),
            }
        }
        for rel_asset, asset_p in bundled_extra_files.items():
            if asset_p.is_file():
                ab = asset_p.read_bytes()
                manifest_files[rel_asset] = {"bytes": len(ab), "sha256": sha256_bytes(ab)}
        manifest = {
            "schemaVersion": "3.2.0",
            "generator": "tool-web-slide/build_standalone.py",
            "baselineTarget": "widely-available",
            "mode": mode,
            "theme": theme,
            "themeMode": theme_mode,
            "deliveryMode": data.get("deliveryMode", "hybrid"),
            "aspect": data["aspect"],
            "slideCount": slide_count,
            "slideIds": slide_ids,
            "target": {
                "browser": data["targetBrowser"],
                "os": data["targetOs"],
                "viewport": {"width": data["width"], "height": data["height"]},
            },
            "files": manifest_files,
        }
        (html_file.parent / "delivery-manifest.json").write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
        )

    return html_file


def main() -> None:
    parser = argparse.ArgumentParser(description="Compile slide fragments or JSON specs into a Standalone HTML Deck (v3.2 MWG).")
    parser.add_argument("--spec", help="Path to deck JSON specification file.")
    parser.add_argument("--ir", help="Path to canonical DeckIR v4.0 JSON file.")
    parser.add_argument("--slides-html", help="Path to HTML file containing <section class='slide'> blocks.")
    parser.add_argument("--project-dir", help="Path to project directory containing deck.config.json.")
    parser.add_argument("--title", default="Presentation Deck", help="Deck <title> when using --slides-html.")
    parser.add_argument("--lang", default="zh-CN", help="Document language attribute.")
    parser.add_argument("--theme", default="swiss", choices=["swiss", "magazine", "winning-clinical"])
    parser.add_argument("--theme-mode", default="dark", choices=["dark", "light", "system"])
    parser.add_argument(
        "--delivery-mode",
        default=None,
        choices=["hybrid", "stage", "leave-behind", "editorial"],
        help="Delivery mode controlling dual-audit weights & density budgets (default: hybrid).",
    )
    parser.add_argument("--design-css", help="Optional custom CSS override file.")
    parser.add_argument("--embed-heading-font", help="Optional local .woff2/.woff/.ttf/.otf font file embedded (auto-subset when fontTools is available) for cross-OS heading parity.")
    parser.add_argument("--embed-font-family", default="WebSlideDisplay", help="CSS font-family name for --embed-heading-font (default: WebSlideDisplay).")
    parser.add_argument("--cover-bg-dark", help="Optional 16:9 cover dark-mode background image (WebP compressed & inlined).")
    parser.add_argument("--cover-bg-light", help="Optional 16:9 cover light-mode background image (WebP compressed & inlined).")
    parser.add_argument("--closing-bg-dark", help="Optional 16:9 closing dark-mode background image (WebP compressed & inlined).")
    parser.add_argument("--closing-bg-light", help="Optional 16:9 closing light-mode background image (WebP compressed & inlined).")
    parser.add_argument("--mode", default=None, choices=["standalone", "bundle"], help="Output mode (defaults to deck.config.json output.mode or standalone).")
    parser.add_argument("--out", required=True, help="Output .html file path (standalone) or directory path (bundle).")
    parser.add_argument("--manifest", action="store_true", help="Also emit delivery-manifest.json alongside output.")
    parser.add_argument(
        "--emit-sources-xlsx",
        nargs="?",
        const="auto",
        default=None,
        help="Optional output .xlsx path (or flag without value for <stem>-sources.xlsx) to emit the live-formula evidence workbook.",
    )
    args = parser.parse_args()

    _cdp_host.configure_utf8_stdio()
    inputs = load_build_inputs(args)
    mode = args.mode or inputs.get("defaultMode", "standalone")
    out_file = compile_deck(inputs, mode=mode, out_path=Path(args.out).resolve(), emit_manifest=args.manifest)
    print(f"[OK] Built {mode} deck ({len(inputs['slides'])} slides) -> {out_file}")
    if args.emit_sources_xlsx:
        import export_sources_xlsx  # noqa: E402
        xlsx_target = (
            out_file.with_name(f"{out_file.stem}-sources.xlsx")
            if args.emit_sources_xlsx == "auto"
            else Path(args.emit_sources_xlsx).resolve()
        )
        export_sources_xlsx.export_sources_workbook(out_file, xlsx_target)
        print(f"[OK] Emitted live-formula evidence workbook -> {xlsx_target}")


if __name__ == "__main__":
    main()
