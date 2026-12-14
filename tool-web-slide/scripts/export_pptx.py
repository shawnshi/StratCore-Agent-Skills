#!/usr/bin/env python3
"""
Dual-Stack Editable PPTX Bridge Exporter for tool-web-slide (v4.0).

Modularized entry point pairing:
- `scripts/js/dom_extract.js`: Live 1920x1080 Headless Chromium DOM-Geometry & Native SVG/Chart Extractor
- `scripts/_p2h_bridge.py` + `scripts/js/p2h_debox.js`: Isolated hybrid/`p2h` reverse-engineering & deboxer
- `scripts/js/pptx_render.js`: Node `pptxgenjs` OOXML builder executed directly without inline string duplication
- `scripts/_ooxml_theme.py`: Single-source OOXML 12-slot theme, font, group & geometry Linter
"""

from __future__ import annotations
import argparse
import base64
from html.parser import HTMLParser
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
from typing import Any

SKILL_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = Path(__file__).resolve().parent
SCRIPTS_JS_DIR = SCRIPTS_DIR / "js"
sys.path.insert(0, str(SCRIPTS_DIR))
import _cdp_host  # noqa: E402
import _deck_ir  # noqa: E402
from _ooxml_theme import OOXML_THEMES, apply_ooxml_postprocess, apply_ooxml_theme, lint_pptx_ooxml  # noqa: E402
from _p2h_bridge import (  # noqa: E402
    _CAPTURE_IFRAME_BG_JS,
    _HYBRID_EXTRACT_JS,
    _IframeSlideDetector,
    _RESTORE_IFRAME_BG_JS,
    _extract_hybrid_brand_palette,
    _lift_repeating_hybrid_chrome,
    extract_hybrid_dom_scene,
)
import build_standalone  # noqa: E402
import deck_text  # noqa: E402

THEME_CSS_FILES: dict[str, Path] = {
    "winning-clinical": SKILL_ROOT / "assets" / "winning.css",
    "magazine": SKILL_ROOT / "assets" / "magazine.css",
}

_PPTX_RENDER_JS_PATH = SCRIPTS_JS_DIR / "pptx_render.js"
_DOM_SNAPSHOT_JS = (SCRIPTS_JS_DIR / "dom_extract.js").read_text(encoding="utf-8")
NODE_BUILDER_JS = _PPTX_RENDER_JS_PATH.read_text(encoding="utf-8")


class _SlideStructureParser(HTMLParser):
    """Extract structured cards, KPI hammers, footer org text, and visual flags per slide."""

    def __init__(self) -> None:
        super().__init__()
        self.footer_org = ""
        self.slide_extras: list[dict[str, Any]] = []
        self._in_slide = False
        self._slide_depth = 0
        self._in_footer = False
        self._skip_footer_right = 0
        self._cur: dict[str, Any] | None = None
        self._card_depth = 0
        self._card_chunks: list[str] = []
        self._hammer_depth = 0
        self._hammer_chunks: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        tag_l = tag.lower()
        is_void = tag_l in deck_text.VOID_HTML_TAGS
        amap = {k.lower(): (v or "") for k, v in attrs}
        classes = set(amap.get("class", "").split())

        if tag_l == "section" and "slide" in classes and "is-print-clone" not in classes and not self._in_slide:
            self._in_slide = True
            self._slide_depth = 1
            self._in_footer = False
            self._skip_footer_right = 0
            self._card_depth = 0
            self._card_chunks = []
            self._hammer_depth = 0
            self._hammer_chunks = []
            self._cur = {"cards": [], "hammers": [], "has_svg_or_demo": False}
            return
        elif tag_l == "section" and self._in_slide:
            self._slide_depth += 1

        if not self._in_slide or self._cur is None:
            return

        if tag_l == "svg" and "lucide" not in classes:
            vb = amap.get("viewbox", "")
            if vb not in ("0 0 680 56", "0 0 760 56"):
                self._cur["has_svg_or_demo"] = True
        if "data-live-demo" in amap or "c-live-demo" in classes:
            self._cur["has_svg_or_demo"] = True

        if tag_l == "footer":
            self._in_footer = True
            return
        if self._in_footer and ("source-note" in classes or "slide-num" in classes):
            if not is_void:
                self._skip_footer_right += 1
            return

        if is_void:
            return

        if self._hammer_depth > 0:
            self._hammer_depth += 1
        elif classes & {"c-hammer-mega", "c-metric-hammer", "c-metric-hammer-sm", "kpi-value", "c-kpi-value"}:
            self._hammer_depth = 1
            self._hammer_chunks = []

        if self._card_depth > 0:
            self._card_depth += 1
        elif (
            classes
            & {
                "surface-card",
                "surface-elevated",
                "surface-highlight",
                "bento-cell",
                "c-open-row",
                "c-case-card",
                "c-pitch-bad",
                "c-pitch-good",
                "c-staircase-col",
                "c-muted-item",
                "c-pillar",
                "c-proof-banner",
                "c-pathway-node",
                "pdca-step",
                "journey-stage",
            }
        ) and "eyebrow-pill" not in classes:
            self._card_depth = 1
            self._card_chunks = []

    def handle_endtag(self, tag: str) -> None:
        tag_l = tag.lower()
        if tag_l in deck_text.VOID_HTML_TAGS or not self._in_slide or self._cur is None:
            return
        if self._skip_footer_right > 0:
            self._skip_footer_right -= 1
            return
        if tag_l == "footer":
            self._in_footer = False
            return

        if self._hammer_depth > 0:
            self._hammer_depth -= 1
            if self._hammer_depth == 0:
                htxt = deck_text.clean_ws("".join(self._hammer_chunks))
                if htxt and htxt not in self._cur["hammers"]:
                    self._cur["hammers"].append(htxt)

        if self._card_depth > 0:
            self._card_depth -= 1
            if self._card_depth == 0:
                ctxt = deck_text.clean_ws(" ".join(self._card_chunks))
                if ctxt and len(ctxt) >= 4 and ctxt not in self._cur["cards"]:
                    self._cur["cards"].append(ctxt)

        if tag_l == "section":
            self._slide_depth -= 1
            if self._slide_depth == 0:
                self.slide_extras.append(self._cur)
                self._cur = None
                self._in_slide = False
                self._in_footer = False
                self._skip_footer_right = 0
                self._card_depth = 0
                self._hammer_depth = 0

    def handle_data(self, data: str) -> None:
        if not self._in_slide or self._cur is None:
            return
        cleaned = deck_text.clean_ws(data)
        if not cleaned:
            return
        if self._in_footer and self._skip_footer_right == 0 and not self.footer_org:
            self.footer_org = cleaned
        if self._hammer_depth > 0:
            self._hammer_chunks.append(cleaned + " ")
        if self._card_depth > 0:
            self._card_chunks.append(cleaned)


def _apply_live_theme_override(
    sess: _cdp_host.CDPSession,
    theme_override: str | None,
    mode_override: str | None,
) -> None:
    """Propagate --theme and --theme-mode overrides into the live headless browser DOM."""
    extra_css = ""
    if theme_override in THEME_CSS_FILES:
        css_path = THEME_CSS_FILES[theme_override]
        if css_path.is_file():
            extra_css = css_path.read_text(encoding="utf-8")

    js_fn = """
    async function(themeOverride, modeOverride, extraCss) {
      if (themeOverride) {
        if (extraCss) {
          let styleEl = document.getElementById('ws-export-theme-override');
          if (!styleEl) {
            styleEl = document.createElement('style');
            styleEl.id = 'ws-export-theme-override';
            document.head.appendChild(styleEl);
          }
          styleEl.textContent = extraCss;
        }
        document.documentElement.setAttribute('data-theme', themeOverride);
        if (document.body) document.body.setAttribute('data-theme', themeOverride);
      }
      if (modeOverride) {
        const resolved = modeOverride === 'system' ? 'dark' : modeOverride;
        if (typeof window.applyThemeMode === 'function') {
          window.applyThemeMode(resolved);
        } else {
          document.documentElement.setAttribute('data-theme-mode', resolved);
          if (document.body) {
            document.body.setAttribute('data-theme-mode', resolved);
            document.body.classList.toggle('light-theme', resolved === 'light');
          }
          const meta = document.querySelector('meta[name="color-scheme"]');
          if (meta) meta.setAttribute('content', resolved === 'light' ? 'light' : 'dark');
        }
      }
      await new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)));
    }
    """
    sess.eval_fn(js_fn, theme_override, mode_override, extra_css)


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


def _clamp_clip(rect: dict[str, Any], max_w: float = 1920.0, max_h: float = 1080.0) -> dict[str, float] | None:
    raw_x = float(rect["x"])
    raw_y = float(rect["y"])
    raw_w = float(rect["w"])
    raw_h = float(rect["h"])
    if raw_x < 0.0:
        raw_w += raw_x
        raw_x = 0.0
    if raw_y < 0.0:
        raw_h += raw_y
        raw_y = 0.0
    x = min(max_w, raw_x)
    y = min(max_h, raw_y)
    w = min(max_w - x, raw_w)
    h = min(max_h - y, raw_h)
    if w < 2.0 or h < 2.0:
        return None
    return {"x": x, "y": y, "width": w, "height": h, "scale": 1}


def rasterize_slide_visuals(
    html_path: Path,
    slide_indices_0: list[int],
    browser_override: str | None = None,
    theme_override: str | None = None,
    mode_override: str | None = None,
) -> dict[int, dict[str, Any]]:
    """Capture 2x high-DPI PNG crops of primary `<svg>` or `.c-live-demo` elements per slide via zero-dependency CDP."""
    visuals: dict[int, dict[str, Any]] = {}
    if not slide_indices_0:
        return visuals

    deck_w, deck_h = _detect_deck_viewport(html_path)
    try:
        with _cdp_host.CDPSession(width=deck_w, height=deck_h, scale=2.0, browser_bin=browser_override) as sess:
            sess.set_reduced_motion(True)
            if mode_override in ("dark", "light"):
                sess.set_color_scheme(mode_override)
            mounted = sess.load_html_file(html_path)
            if mounted == 0:
                raise RuntimeError("Zero slides mounted in live headless browser DOM.")
            sess.eval_js(
                "(() => {"
                "document.documentElement.style.setProperty('--deck-scale', '1');"
                "const hud = document.getElementById('hud'); if (hud) hud.style.visibility = 'hidden';"
                "document.querySelectorAll('.nav-zone').forEach(z => z.style.visibility = 'hidden');"
                "})();"
            )
            if theme_override or mode_override:
                _apply_live_theme_override(sess, theme_override, mode_override)

            rect_fn = """
            function(idx, maxW, maxH) {
              const sel = document.querySelector('#deck > section.slide') ? '#deck > section.slide:not(.is-print-clone)' : '.slide:not(.is-print-clone)';
              const sl = document.querySelectorAll(sel)[idx];
              if (!sl) return null;
              const target = sl.querySelector('.c-live-demo, .svg-stage, .canvas-card svg:not(.lucide)');
              if (!target) return null;
              const r = target.getBoundingClientRect();
              if (r.width < 80 || r.height < 50) return null;
              const x = Math.max(0, r.left - 8);
              const y = Math.max(0, r.top - 8);
              const w = Math.min(maxW - x, r.width + 16);
              const h = Math.min(maxH - y, r.height + 16);
              return { x, y, w, h };
            }
            """
            for idx in slide_indices_0:
                sess.goto_slide_sync(idx)
                rect = sess.eval_fn(rect_fn, idx, deck_w, deck_h)
                if not isinstance(rect, dict):
                    continue
                clip = _clamp_clip(rect, float(deck_w), float(deck_h))
                if clip is None:
                    continue
                png_bytes = sess.capture_png(clip=clip)
                b64 = base64.b64encode(png_bytes).decode("ascii")
                visuals[idx] = {
                    "dataUri": f"image/png;base64,{b64}",
                    "aspect": max(0.25, clip["width"] / max(1.0, clip["height"])),
                }
    except Exception as exc:
        raise RuntimeError(
            f"[PPTX-RASTER-ERROR] Headless Chromium/Edge 2x rasterization failed ({type(exc).__name__}: {exc}) "
            f"-> Fix: verify Chrome/Edge installation, or pass --no-raster if text-only PPTX export is intended."
        ) from exc
    return visuals


def extract_dom_scene(
    html_path: Path,
    theme_key: str,
    mode_key: str,
    browser_override: str | None = None,
) -> dict[str, Any]:
    """Extract live 1920x1080 DOM geometry, styled runs, tables, PNG images, and 2x visual captures for themed decks."""
    slides_out: list[dict[str, Any]] = []
    deck_title = ""
    footer_org = ""
    live_palette: dict[str, str] = {}
    deck_w, deck_h = _detect_deck_viewport(html_path)

    try:
        with _cdp_host.CDPSession(width=deck_w, height=deck_h, scale=2.0, browser_bin=browser_override) as sess:
            sess.set_reduced_motion(True)
            sess.set_color_scheme(mode_key)
            total = sess.load_html_file(html_path)
            if total == 0:
                raise RuntimeError("Zero slides mounted in live headless browser DOM.")

            sess.eval_js(
                "(() => {"
                "document.documentElement.style.setProperty('--deck-scale', '1');"
                "const hud = document.getElementById('hud'); if (hud) hud.style.visibility = 'hidden';"
                "document.querySelectorAll('.nav-zone').forEach(z => z.style.visibility = 'hidden');"
                "})();"
            )
            _apply_live_theme_override(sess, theme_key, mode_key)
            deck_title = str(sess.eval_js("document.title || ''") or "").strip()
            raw_palette = sess.eval_js(
                """(() => {
                  const vars = {
                    accent1: '--accent',
                    accent2: '--accent-secondary',
                    accent3: '--accent-indigo',
                    accent4: '--accent-amber',
                    accent5: '--accent-rose',
                  };
                  const probe = document.createElement('div');
                  probe.style.cssText = 'position:absolute;left:-9999px;top:-9999px;width:1px;height:1px;visibility:hidden;pointer-events:none;';
                  document.body.appendChild(probe);
                  const out = {};
                  for (const [slot, vname] of Object.entries(vars)) {
                    probe.style.color = '';
                    probe.style.color = `var(${vname})`;
                    const cs = getComputedStyle(probe).color || '';
                    const m = cs.match(/rgba?\\(\\s*([\\d.]+)[,\\s]+([\\d.]+)[,\\s]+([\\d.]+)/i);
                    if (m) {
                      const hex = [m[1], m[2], m[3]].map(v => Math.max(0, Math.min(255, Math.round(Number(v)))).toString(16).padStart(2, '0')).join('').toUpperCase();
                      out[slot] = hex;
                    }
                  }
                  probe.remove();
                  return out;
                })()"""
            )
            if isinstance(raw_palette, dict):
                for slot, hval in raw_palette.items():
                    hstr = str(hval or "").strip().upper()
                    if re.fullmatch(r"[0-9A-F]{6}", hstr):
                        live_palette[str(slot)] = hstr

            for idx in range(total):
                sess.goto_slide_sync(idx)
                tab_count = int(
                    sess.eval_fn(
                        "function(i){ const sel=document.querySelector('#deck > section.slide')?'#deck > section.slide:not(.is-print-clone)':'.slide:not(.is-print-clone)'; const sl=document.querySelectorAll(sel)[i]; "
                        "const root=sl?sl.querySelector('[data-tabs]'):null; "
                        "return root?root.querySelectorAll('[data-tab-target]').length:0; }",
                        idx,
                    )
                    or 0
                )

                tab_iterations = range(tab_count) if tab_count >= 2 else [0]
                for t_idx in tab_iterations:
                    if tab_count >= 2:
                        sess.eval_fn(
                            """
                            async function(i, ti) {
                              const sel = document.querySelector('#deck > section.slide') ? '#deck > section.slide:not(.is-print-clone)' : '.slide:not(.is-print-clone)';
                              const sl = document.querySelectorAll(sel)[i];
                              const btns = sl ? sl.querySelectorAll('[data-tab-target]') : [];
                              if (btns[ti]) btns[ti].click();
                              await new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)));
                            }
                            """,
                            idx,
                            t_idx,
                        )
                    snap = sess.eval_fn(_DOM_SNAPSHOT_JS, idx, t_idx)
                    if not isinstance(snap, dict):
                        continue
                    if not footer_org and snap.get("footerOrg"):
                        footer_org = str(snap["footerOrg"])

                    for elem in snap.get("elements", []):
                        if elem.get("kind") == "raster":
                            clip = _clamp_clip(elem, float(deck_w), float(deck_h))
                            if clip is None:
                                elem["kind"] = "skip"
                                continue
                            png_bytes = sess.capture_png(clip=clip)
                            elem["dataUri"] = f"image/png;base64,{base64.b64encode(png_bytes).decode('ascii')}"
                    snap["elements"] = [e for e in snap.get("elements", []) if e.get("kind") != "skip"]
                    if tab_count >= 2:
                        snap["notes"] = (snap.get("notes") or "").strip()
                        snap["id"] = f"{snap.get('id')}-tab{t_idx + 1}"
                    slides_out.append(snap)

                if tab_count >= 2:
                    sess.eval_fn(
                        "function(i){ const sel=document.querySelector('#deck > section.slide')?'#deck > section.slide:not(.is-print-clone)':'.slide:not(.is-print-clone)'; const sl=document.querySelectorAll(sel)[i]; "
                        "const b=sl?sl.querySelector('[data-tab-target]'):null; if(b) b.click(); }",
                        idx,
                    )
    except Exception as exc:
        raise RuntimeError(
            f"[PPTX-DOM-ERROR] Live CDP DOM extraction failed ({type(exc).__name__}: {exc}) "
            f"-> Fix: verify Chrome/Edge installation, or pass --layout-mode template / --no-raster."
        ) from exc

    distinct_footers = {
        str(s.get("footerOrg") or "").strip()
        for s in slides_out
        if str(s.get("footerOrg") or "").strip()
        and str(s.get("role") or "") not in ("cover", "closing", "section")
        and str(s.get("layout") or "") not in ("hero", "section-divider")
    }
    return {
        "deckTitle": deck_title or "Strategic Presentation",
        "footerOrg": footer_org or deck_title or "Strategic Advisory",
        "stageWidth": deck_w,
        "stageHeight": deck_h,
        "livePalette": live_palette,
        "perSlideFooter": len(distinct_footers) > 1,
        "slides": slides_out,
    }


def _build_node_env() -> tuple[str, dict[str, str]]:
    node_bin = shutil.which("node")
    if not node_bin:
        raise RuntimeError("[PPTX-ENV-ERROR] Node.js ('node') binary not found in PATH.")

    env = dict(os.environ)
    candidates: list[str] = []
    for candidate_dir in (SKILL_ROOT / "node_modules", Path.cwd() / "node_modules"):
        if candidate_dir.is_dir():
            candidates.append(str(candidate_dir.resolve()))
    existing_np = env.get("NODE_PATH", "")
    if existing_np:
        candidates.extend(p for p in existing_np.split(os.pathsep) if p)
    npm_bin = shutil.which("npm")
    if npm_bin:
        try:
            npm_res = subprocess.run([npm_bin, "root", "-g"], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=8)
            if npm_res.returncode == 0 and npm_res.stdout.strip():
                g_root = Path(npm_res.stdout.strip())
                if g_root.is_dir():
                    candidates.append(str(g_root.resolve()))
        except Exception:
            pass
    if candidates:
        deduped = list(dict.fromkeys(candidates))
        env["NODE_PATH"] = os.pathsep.join(deduped)
    return node_bin, env


def export_to_pptx(
    input_path: Path,
    out_pptx: Path,
    theme_override: str | None = None,
    mode_override: str | None = None,
    no_raster: bool = False,
    browser_override: str | None = None,
    layout_mode: str = "dom",
    no_debox: bool = False,
) -> Path:
    node_bin, node_env = _build_node_env()
    try:
        probe_pkg = subprocess.run(
            [node_bin, "-e", "require.resolve('pptxgenjs')"],
            env=node_env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=15,
        )
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError(
            "[PPTX-TIMEOUT-ERROR] Timed out probing Node 'pptxgenjs' dependency after 15s."
        ) from exc
    if probe_pkg.returncode != 0:
        raise RuntimeError(
            "[PPTX-DEP-ERROR] Node package 'pptxgenjs' is not installed in NODE_PATH "
            "-> Fix: run 'npm --prefix C:/Users/shich/.gemini/config/skills/tool-web-slide install' before running export_pptx.py."
        )

    effective_layout_mode = "ir" if layout_mode == "ir" else ("template" if no_raster else layout_mode)

    with tempfile.TemporaryDirectory() as tmpdir:
        tmp_path = Path(tmpdir)
        if effective_layout_mode == "ir":
            if input_path.suffix.lower() != ".json":
                raise ValueError("--layout-mode ir requires a DeckIR/spec .json input file.")
            raw_spec = _deck_ir.load_deck_ir_file(input_path, allowed_root=input_path.parent)
            if _deck_ir.is_deck_ir(raw_spec):
                ir_errs = _deck_ir.validate_deck_ir(raw_spec)
                if ir_errs:
                    raise ValueError("Invalid DeckIR:\n  - " + "\n  - ".join(ir_errs))
            norm_ir = _deck_ir.expand_ir_pagination_and_storyline(_deck_ir.normalize_spec_to_ir(raw_spec))
            theme_key = theme_override or str(norm_ir.get("theme") or "swiss")
            mode_key = mode_override or str(norm_ir.get("themeMode") or "dark")
            if mode_key == "system":
                mode_key = "dark"
            theme_spec = OOXML_THEMES.get((theme_key, mode_key), OOXML_THEMES[("swiss", "dark")])
            payload = _deck_ir.ir_to_pptx_payload(norm_ir, theme_spec, base_dir=input_path.parent)
            use_hybrid_pipeline = False
            hybrid_brand_palette = None
            hybrid_is_dark = False
            ext = None
        else:
            if input_path.suffix.lower() == ".json":
                ns = argparse.Namespace(
                    spec=str(input_path),
                    slides_html=None,
                    project_dir=None,
                    title="Presentation Deck",
                    lang="zh-CN",
                    theme=theme_override or "swiss",
                    theme_mode=mode_override or "dark",
                    design_css=None,
                    cover_bg_dark=None,
                    cover_bg_light=None,
                    closing_bg_dark=None,
                    closing_bg_light=None,
                )
                inputs = build_standalone.load_build_inputs(ns)
                if theme_override:
                    inputs["theme"] = theme_override
                if mode_override:
                    inputs["themeMode"] = mode_override
                html_file = build_standalone.compile_deck(inputs, mode="standalone", out_path=tmp_path / "compiled.html")
            elif input_path.is_dir():
                ns = argparse.Namespace(
                    spec=None,
                    slides_html=None,
                    project_dir=str(input_path),
                    title="Presentation Deck",
                    lang="zh-CN",
                    theme=theme_override or "swiss",
                    theme_mode=mode_override or "dark",
                    design_css=None,
                    cover_bg_dark=None,
                    cover_bg_light=None,
                    closing_bg_dark=None,
                    closing_bg_light=None,
                )
                inputs = build_standalone.load_build_inputs(ns)
                if theme_override:
                    inputs["theme"] = theme_override
                if mode_override:
                    inputs["themeMode"] = mode_override
                html_file = build_standalone.compile_deck(inputs, mode="standalone", out_path=tmp_path / "compiled.html")
            else:
                html_file = input_path

            ext = deck_text.extract_deck(html_file)
            is_themed_deck = bool(theme_override or ("data-theme" in ext.deck_attrs))
            theme_key = theme_override or ext.deck_attrs.get("data-theme", "swiss")
            mode_key = mode_override or ext.deck_attrs.get("data-theme-mode", "dark")
            if mode_key == "system":
                mode_key = "dark"
            theme_spec = OOXML_THEMES.get((theme_key, mode_key), OOXML_THEMES[("swiss", "dark")])

            use_hybrid_pipeline = (effective_layout_mode == "dom") and not is_themed_deck
            hybrid_brand_palette: dict[str, str] | None = None
            hybrid_is_dark = False

            if use_hybrid_pipeline:
                scene = extract_hybrid_dom_scene(
                    html_file,
                    enable_debox=not no_debox,
                    browser_override=browser_override,
                )
                dark_slides = 0
                bg_counts: dict[str, int] = {}
                for s in scene["slides"]:
                    bgh = str(s.get("bgColor") or "FFFFFF").upper()
                    if len(bgh) == 6:
                        bg_counts[bgh] = bg_counts.get(bgh, 0) + 1
                        r, g, b = int(bgh[0:2], 16), int(bgh[2:4], 16), int(bgh[4:6], 16)
                        if (0.299 * r + 0.587 * g + 0.114 * b) < 100:
                            dark_slides += 1
                hybrid_is_dark = bool(scene["slides"]) and (dark_slides * 2 > len(scene["slides"]))
                dom_bg = max(bg_counts, key=bg_counts.get) if bg_counts else "FFFFFF"
                payload = {
                    "mode": "hybrid_dom",
                    "title": deck_text.clean_ws(ext.deck_title) or scene["deckTitle"],
                    "stageWidth": scene.get("stageWidth", 1920),
                    "stageHeight": scene.get("stageHeight", 1080),
                    "hybridMasterBg": dom_bg,
                    "slides": scene["slides"],
                    "masterChromeItems": scene.get("masterChromeItems", []),
                }
                hybrid_brand_palette = scene.get("brandPalette")
            elif effective_layout_mode == "dom":
                hybrid_brand_palette = None
                scene = extract_dom_scene(html_file, theme_key=theme_key, mode_key=mode_key, browser_override=browser_override)
                if theme_override is None and isinstance(scene.get("livePalette"), dict) and scene["livePalette"]:
                    theme_spec = dict(theme_spec)
                    merged_colors = dict(theme_spec.get("colors", {}))
                    for slot in ("accent1", "accent2", "accent3", "accent4", "accent5"):
                        hval = scene["livePalette"].get(slot)
                        if isinstance(hval, str) and re.fullmatch(r"[0-9A-F]{6}", hval):
                            merged_colors[slot] = hval
                            if slot == "accent1":
                                merged_colors["hlink"] = hval
                            elif slot == "accent2":
                                merged_colors["folHlink"] = hval
                    theme_spec["colors"] = merged_colors
                payload = {
                    "mode": "dom",
                    "title": deck_text.clean_ws(ext.deck_title) or scene["deckTitle"],
                    "footerOrg": scene["footerOrg"],
                    "perSlideFooter": bool(scene.get("perSlideFooter")),
                    "stageWidth": scene.get("stageWidth", 1920),
                    "stageHeight": scene.get("stageHeight", 1080),
                    "themeSpec": theme_spec,
                    "slides": scene["slides"],
                }
            else:
                sp = _SlideStructureParser()
                sp.feed(html_file.read_text(encoding="utf-8-sig"))
                visual_indices = []
                for idx, extra in enumerate(sp.slide_extras):
                    if extra.get("has_svg_or_demo") and not no_raster:
                        visual_indices.append(idx)

                visual_map = (
                    rasterize_slide_visuals(
                        html_file,
                        visual_indices,
                        browser_override=browser_override,
                        theme_override=theme_key,
                        mode_override=mode_key,
                    )
                    if visual_indices
                    else {}
                )

                slides_payload = []
                for idx, sl in enumerate(ext.slides):
                    extra = sp.slide_extras[idx] if idx < len(sp.slide_extras) else {"cards": [], "hammers": []}
                    entry = dict(sl)
                    entry["cards"] = extra.get("cards", [])
                    entry["hammers"] = extra.get("hammers", [])
                    entry["visual"] = visual_map.get(idx)
                    slides_payload.append(entry)

                payload = {
                    "mode": "template",
                    "title": deck_text.clean_ws(ext.deck_title) or "Strategic Presentation",
                    "footerOrg": sp.footer_org or deck_text.clean_ws(ext.deck_title) or "Strategic Advisory",
                    "themeSpec": theme_spec,
                    "slides": slides_payload,
                }

        payload_json = tmp_path / "pptx_payload.json"
        payload_json.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")

        out_pptx.parent.mkdir(parents=True, exist_ok=True)
        resolved_out = out_pptx.resolve()
        try:
            res = subprocess.run(
                [node_bin, str(_PPTX_RENDER_JS_PATH), str(payload_json), str(resolved_out)],
                env=node_env,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=120,
            )
        except subprocess.TimeoutExpired as exc:
            raise RuntimeError("[PPTX-TIMEOUT-ERROR] pptx_render.js exceeded 120s timeout.") from exc
        if res.returncode != 0:
            raise RuntimeError(f"PPTX bridge build failed:\n{res.stderr or res.stdout}")
        if res.stderr and res.stderr.strip():
            sys.stderr.write(res.stderr)

        if use_hybrid_pipeline:
            apply_ooxml_postprocess(
                resolved_out,
                theme_colors=hybrid_brand_palette,
                theme_name=(deck_text.clean_ws(ext.deck_title) or "Brand Palette")[:48],
                is_dark=hybrid_is_dark,
            )
        else:
            apply_ooxml_theme(resolved_out, theme_spec)

        lint_report = lint_pptx_ooxml(resolved_out)
        for warn_msg in lint_report.get("warnings", []):
            sys.stderr.write(f"[PPTX-LINT-WARN] {warn_msg}\n")

    return out_pptx.resolve()


def main() -> None:
    _cdp_host.configure_utf8_stdio()
    parser = argparse.ArgumentParser(
        description="Export a Web-Slide JSON spec, unpacked project dir, compiled HTML deck, or hybrid HTML deck to an editable .pptx file."
    )
    parser.add_argument("input_source", help="Path to compiled deck.html, deck.spec.json, or unpacked project directory.")
    parser.add_argument("-o", "--out", required=True, help="Output .pptx file path.")
    parser.add_argument("--theme", choices=["swiss", "magazine", "winning-clinical"], help="Optional theme override.")
    parser.add_argument("--theme-mode", choices=["dark", "light"], help="Optional dark/light mode override for exported slides.")
    parser.add_argument(
        "--layout-mode",
        choices=["dom", "template", "ir"],
        default="dom",
        help="Layout extraction strategy: 'dom' (default CDP), 'template' (8-slot wireframe), or 'ir' (zero-browser DeckIR).",
    )
    parser.add_argument("--no-raster", action="store_true", help="Skip headless Chromium 2x rasterization (forces template mode).")
    parser.add_argument("--no-debox", action="store_true", help="Disable Scheme 1B raster card/pill auto-deboxing and inpainting on hybrid decks.")
    args = parser.parse_args()

    out_file = export_to_pptx(
        Path(args.input_source).resolve(),
        Path(args.out).resolve(),
        theme_override=args.theme,
        mode_override=args.theme_mode,
        no_raster=args.no_raster,
        layout_mode=args.layout_mode,
        no_debox=args.no_debox,
    )
    print(f"[OK] Exported editable PowerPoint deck -> {out_file}")


if __name__ == "__main__":
    main()
