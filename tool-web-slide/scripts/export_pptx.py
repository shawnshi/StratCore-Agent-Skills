#!/usr/bin/env python3
"""
Dual-Stack Editable PPTX Bridge Exporter for tool-web-slide (v3.4).

Bridges `deck.spec.json`, unpacked project directories, or compiled `tool-web-slide` HTML decks
into native, client-editable `.pptx` decks via:
1. Live Headless Chromium CDP DOM-Geometry Extraction (`layout_mode="dom"`, default):
   - Emulates `prefers-reduced-motion: reduce` and applies `--theme` / `--theme-mode` overrides
     directly inside the live browser DOM before awaiting dual animation frames (`goto_slide_sync`).
   - Captures exact 1920x1080 bounding boxes and computed semantic colors for native editable
     titles, eyebrow badges, unified rounded-rect cards (`addText(..., { shape: roundRect, fit: "shrink" })`),
     native tables (`addTable` with extracted column widths & spans), embedded `<img>` assets
     (transcoded via offscreen `<canvas>` to PNG Data URIs), multi-tab `[data-tabs]` expansions,
     and 2x high-DPI clipped PNG captures of complex `<svg>` / `.svg-stage` / `.c-live-demo` stages.
2. Hardened Template Fallback (`layout_mode="template"` or `--no-raster`):
   - Preserves zero-browser text-only export with cleaned Markdown prefixes, unified card shapes,
     Bento 3-4 column grids (up to 14 cells), non-mutually-exclusive table+card splits, and explicit
     capacity warnings (`[PPTX-WARN]`).
3. Single-Source OOXML Theme Injection (`_ooxml_theme.apply_ooxml_theme`):
   - Writes 12-slot `clrScheme`, `majorFont`/`minorFont` (with `<a:ea>`), and `<p:clrMap>` dark/light
     polarity directly in-process in Python with Zip-Slip, XXE, and `<a:srgbClr>` corruption guards.
"""

from __future__ import annotations
import argparse
import base64
from html.parser import HTMLParser
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from typing import Any

SKILL_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
import _cdp_host  # noqa: E402
from _ooxml_theme import OOXML_THEMES, apply_ooxml_theme  # noqa: E402
import build_standalone  # noqa: E402
import deck_text  # noqa: E402

THEME_CSS_FILES: dict[str, Path] = {
    "winning-clinical": SKILL_ROOT / "assets" / "winning.css",
    "magazine": SKILL_ROOT / "assets" / "magazine.css",
}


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
        elif classes & {"c-hammer-mega", "c-metric-hammer", "c-metric-hammer-sm", "kpi-value"}:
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


def _clamp_clip(rect: dict[str, Any]) -> dict[str, float] | None:
    x = max(0.0, float(rect["x"]))
    y = max(0.0, float(rect["y"]))
    w = min(1920.0 - x, float(rect["w"]))
    h = min(1080.0 - y, float(rect["h"]))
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

    try:
        with _cdp_host.CDPSession(width=1920, height=1080, scale=2.0, browser_bin=browser_override) as sess:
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
            function(idx) {
              const sl = document.querySelectorAll('.slide:not(.is-print-clone)')[idx];
              if (!sl) return null;
              const target = sl.querySelector('.c-live-demo, .svg-stage, .canvas-card svg:not(.lucide)');
              if (!target) return null;
              const r = target.getBoundingClientRect();
              if (r.width < 80 || r.height < 50) return null;
              const x = Math.max(0, r.left - 8);
              const y = Math.max(0, r.top - 8);
              const w = Math.min(1920 - x, r.width + 16);
              const h = Math.min(1080 - y, r.height + 16);
              return { x, y, w, h };
            }
            """
            for idx in slide_indices_0:
                sess.goto_slide_sync(idx)
                rect = sess.eval_fn(rect_fn, idx)
                if not isinstance(rect, dict):
                    continue
                clip = _clamp_clip(rect)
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


_DOM_SNAPSHOT_JS = r"""
async function(idx, tabIndex) {
  const slides = Array.from(document.querySelectorAll('.slide:not(.is-print-clone)'));
  const sl = slides[idx];
  if (!sl) return null;

  function parseRgb(str) {
    if (!str) return null;
    const m = str.match(/rgba?\(\s*([\d.]+)\s*[,\s]\s*([\d.]+)\s*[,\s]\s*([\d.]+)(?:\s*[,/]\s*([\d.]+))?\)/i);
    if (!m) return null;
    return { r: Number(m[1]), g: Number(m[2]), b: Number(m[3]), a: m[4] !== undefined ? Number(m[4]) : 1 };
  }

  function colorDist(a, b) {
    if (!a || !b) return 9999;
    return Math.hypot(a.r - b.r, a.g - b.g, a.b - b.b);
  }

  // Build dynamic token RGB reference table from live computed CSS tokens
  const probe = document.createElement('div');
  probe.style.cssText = 'position:absolute;left:-9999px;top:-9999px;width:1px;height:1px;visibility:hidden;pointer-events:none;';
  document.body.appendChild(probe);
  function resolveTokenRgb(varName) {
    probe.style.color = '';
    probe.style.color = `var(${varName})`;
    const c = parseRgb(getComputedStyle(probe).color);
    return c;
  }
  const tokenRefs = {
    tx1: resolveTokenRgb('--text-primary'),
    tx2: resolveTokenRgb('--text-muted') || resolveTokenRgb('--text-secondary'),
    bg1: resolveTokenRgb('--bg-primary'),
    bg2: resolveTokenRgb('--svg-card') || resolveTokenRgb('--bg-secondary'),
    accent1: resolveTokenRgb('--accent'),
    accent2: resolveTokenRgb('--accent-secondary'),
    accent3: resolveTokenRgb('--accent-indigo'),
    accent4: resolveTokenRgb('--accent-amber'),
    accent5: resolveTokenRgb('--accent-rose'),
  };
  probe.remove();

  function classifyColor(el, rgb, fallbackRole) {
    const cls = el && el.classList ? el.classList : null;
    if (cls) {
      if (cls.contains('t-accent') || cls.contains('c-metric-hammer') || cls.contains('c-metric-hammer-sm') || cls.contains('c-hammer-mega') || cls.contains('kpi-value')) return 'accent1';
      if (cls.contains('t-indigo')) return 'accent3';
      if (cls.contains('t-amber') || cls.contains('is-amber')) return 'accent4';
      if (cls.contains('t-rose') || cls.contains('is-rose')) return 'accent5';
      if (cls.contains('t-muted')) return 'tx2';
      if (cls.contains('t-secondary') || cls.contains('t-primary')) return 'tx1';
    }
    if (!rgb || rgb.a < 0.05) return fallbackRole;
    let bestRole = fallbackRole;
    let bestDist = 72;
    for (const [role, ref] of Object.entries(tokenRefs)) {
      if (!ref) continue;
      const d = colorDist(rgb, ref);
      if (d < bestDist) {
        bestDist = d;
        bestRole = role;
      }
    }
    return bestRole;
  }

  function isVisible(el) {
    if (!el || el.nodeType !== 1) return false;
    if (el.hasAttribute('hidden') || el.inert) return false;
    const cs = getComputedStyle(el);
    if (cs.display === 'none' || cs.visibility === 'hidden' || parseFloat(cs.opacity) < 0.05) return false;
    const r = el.getBoundingClientRect();
    return r.width >= 2 && r.height >= 2;
  }

  const STRUCTURAL_SELECTOR = '.slide, .canvas-card, .stage-open, header, footer, main, .c-header, .meta-row, .is-grid-split, .is-grid-biostat, .c-bento-grid, .c-staircase-grid, .space-y-2, .space-y-3, .space-y-4, .flex, .grid, .c-tabs-bar, .c-tab-panels, .c-tab-panel';
  const CARD_CLASSES = new Set([
    'surface-card', 'surface-elevated', 'surface-highlight', 'bento-cell',
    'c-case-card', 'c-open-row', 'c-pitch-bad', 'c-pitch-good',
    'c-staircase-col', 'c-muted-item', 'eyebrow-pill', 'c-badge',
    'c-reveal-kicker', 'callout', 'c-demo-step'
  ]);
  const ATOMIC_VISUAL_SELECTOR = '.c-live-demo, .svg-stage, svg:not(.lucide)';
  const SKIP_TAGS = new Set(['SCRIPT', 'STYLE', 'NOSCRIPT', 'TEMPLATE', 'FOOTER']);

  function hasCardClass(el) {
    if (!el.classList) return false;
    for (const c of el.classList) {
      if (CARD_CLASSES.has(c)) return true;
    }
    return false;
  }

  function hasVisibleChrome(el) {
    if (hasCardClass(el)) return true;
    if (el.matches(STRUCTURAL_SELECTOR)) return false;
    const cs = getComputedStyle(el);
    const bg = parseRgb(cs.backgroundColor);
    const hasBg = bg && bg.a > 0.06 && colorDist(bg, tokenRefs.bg1) > 10;
    const hasGrad = cs.backgroundImage && cs.backgroundImage !== 'none' && cs.backgroundImage.includes('gradient');
    const bw = Math.max(
      parseFloat(cs.borderTopWidth) || 0,
      parseFloat(cs.borderRightWidth) || 0,
      parseFloat(cs.borderBottomWidth) || 0,
      parseFloat(cs.borderLeftWidth) || 0
    );
    const bc = parseRgb(cs.borderTopColor || cs.borderColor);
    const hasBorder = bw >= 0.8 && bc && bc.a > 0.08;
    return Boolean(hasBg || hasGrad || hasBorder);
  }

  function hasComplexDescendants(el) {
    for (const desc of el.querySelectorAll('*')) {
      if (!isVisible(desc)) continue;
      if (desc.matches(ATOMIC_VISUAL_SELECTOR) || desc.tagName === 'TABLE' || desc.tagName === 'IMG') {
        if (desc.tagName.toLowerCase() === 'svg') {
          const sr = desc.getBoundingClientRect();
          if (sr.width < 60 || sr.height < 40) continue;
        }
        return true;
      }
      if (hasCardClass(desc)) return true;
    }
    return false;
  }

  function hasDirectText(el) {
    for (const n of el.childNodes) {
      if (n.nodeType === 3 && n.nodeValue && n.nodeValue.trim().length > 0) return true;
    }
    return false;
  }

  const BLOCK_TAGS = new Set(['H1', 'H2', 'H3', 'H4', 'H5', 'H6', 'P', 'LI', 'BLOCKQUOTE', 'DIV', 'SECTION']);
  function isLeafTextElement(el) {
    if (el.matches('h1, h2, h3, h4, h5, h6, p, li, blockquote, .eyebrow-rule, .kicker-rule, .c-sec-numeral, .c-hammer-mega, .c-metric-hammer, .c-metric-hammer-sm, .kpi-value, .kpi-label, .kpi-sub, .c-quote-monument')) {
      return !hasComplexDescendants(el);
    }
    if (!hasDirectText(el)) return false;
    for (const ch of el.children) {
      if (BLOCK_TAGS.has(ch.tagName) || ch.matches(ATOMIC_VISUAL_SELECTOR) || ch.tagName === 'TABLE' || ch.tagName === 'IMG') {
        return false;
      }
    }
    return true;
  }

  function collectRuns(rootEl, defaultColorRole) {
    const runs = [];
    const blockBreakTags = new Set(['H1', 'H2', 'H3', 'H4', 'H5', 'H6', 'P', 'LI', 'DIV', 'BR']);

    function pushText(txt, styleEl, isBullet) {
      const cleaned = txt.replace(/[ \t\r\n]+/g, ' ');
      if (!cleaned.trim()) return;
      const cs = getComputedStyle(styleEl);
      const fw = parseInt(cs.fontWeight, 10) || 400;
      const fsPx = parseFloat(cs.fontSize) || 18;
      const rgb = parseRgb(cs.color);
      const cRole = classifyColor(styleEl, rgb, defaultColorRole);
      const align = cs.textAlign === 'center' ? 'center' : (cs.textAlign === 'right' || cs.textAlign === 'end') ? 'right' : 'left';
      runs.push({
        text: cleaned,
        bold: fw >= 600,
        fontSizePx: fsPx,
        colorRole: cRole,
        bullet: Boolean(isBullet),
        align,
        breakAfter: false,
      });
    }

    function markBreak() {
      if (runs.length > 0) {
        runs[runs.length - 1].breakAfter = true;
      }
    }

    function visit(node, inLi) {
      if (node.nodeType === 3) {
        pushText(node.nodeValue || '', node.parentElement || rootEl, inLi);
        return;
      }
      if (node.nodeType !== 1 || !isVisible(node)) return;
      const tag = node.tagName;
      if (tag === 'BR') {
        markBreak();
        return;
      }
      if (tag === 'SVG' || node.classList.contains('visually-hidden')) return;
      const isBlk = blockBreakTags.has(tag) || (node.classList && (
        node.classList.contains('item-title') || node.classList.contains('item-desc') ||
        node.classList.contains('case-name') || node.classList.contains('case-scene') || node.classList.contains('case-result') ||
        node.classList.contains('kpi-value') || node.classList.contains('kpi-label') || node.classList.contains('kpi-sub')
      ));
      const nextLi = inLi || tag === 'LI';
      const beforeLen = runs.length;
      for (const ch of node.childNodes) {
        visit(ch, nextLi);
      }
      if (isBlk && runs.length > beforeLen) {
        markBreak();
      }
    }

    visit(rootEl, rootEl.tagName === 'LI');
    if (runs.length > 0) {
      runs[runs.length - 1].breakAfter = false;
      runs[0].text = runs[0].text.replace(/^\s+/, '');
      runs[runs.length - 1].text = runs[runs.length - 1].text.replace(/\s+$/, '');
    }
    return runs.filter(r => r.text.trim().length > 0);
  }

  async function imageToPngDataUri(imgEl) {
    try {
      const nw = imgEl.naturalWidth || 1;
      const nh = imgEl.naturalHeight || 1;
      const scale = Math.min(1, 2400 / Math.max(nw, nh));
      const cw = Math.max(1, Math.round(nw * scale));
      const ch = Math.max(1, Math.round(nh * scale));
      const canvas = document.createElement('canvas');
      canvas.width = cw;
      canvas.height = ch;
      const ctx = canvas.getContext('2d');
      ctx.drawImage(imgEl, 0, 0, cw, ch);
      return canvas.toDataURL('image/png');
    } catch (_) {
      return null;
    }
  }

  async function extractBgStageUri() {
    const layers = Array.from(sl.querySelectorAll('.keynote-bg-stage, .keynote-bg-dark, .keynote-bg-light'));
    for (const layer of layers) {
      const cs = getComputedStyle(layer);
      if (parseFloat(cs.opacity) < 0.05) continue;
      const bgImg = cs.backgroundImage || '';
      const m = bgImg.match(/url\(["']?(data:image\/[^"')]+)["']?\)/i);
      if (!m) continue;
      const rawUri = m[1];
      if (rawUri.startsWith('data:image/png;')) return rawUri;
      const pngUri = await new Promise((resolve) => {
        const im = new Image();
        im.onload = () => {
          try {
            const c = document.createElement('canvas');
            c.width = Math.min(1920, im.naturalWidth || 1920);
            c.height = Math.min(1080, im.naturalHeight || 1080);
            c.getContext('2d').drawImage(im, 0, 0, c.width, c.height);
            resolve(c.toDataURL('image/png'));
          } catch (_) { resolve(null); }
        };
        im.onerror = () => resolve(null);
        im.src = rawUri;
      });
      if (pngUri) return pngUri;
    }
    return null;
  }

  function cardRoles(el) {
    const cls = el.classList;
    const isHighlight = cls.contains('surface-highlight') || cls.contains('is-hero') || cls.contains('c-pitch-good') || cls.contains('c-reveal-kicker') || cls.contains('is-accent');
    const isRose = cls.contains('is-rose') || cls.contains('c-pitch-bad');
    const isAmber = cls.contains('is-amber');
    const isIndigo = cls.contains('is-indigo');
    let borderRole = 'tx2';
    if (isRose) borderRole = 'accent5';
    else if (isAmber) borderRole = 'accent4';
    else if (isIndigo) borderRole = 'accent3';
    else if (isHighlight) borderRole = 'accent1';
    return {
      fillRole: 'bg2',
      borderRole,
      isHighlight: Boolean(isHighlight || isRose || isAmber || isIndigo),
    };
  }

  const elements = [];
  let rasterSeq = 0;

  async function walk(el) {
    if (!isVisible(el) || SKIP_TAGS.has(el.tagName)) return;
    if (el.classList && (el.classList.contains('slide-num') || el.classList.contains('visually-hidden') || el.classList.contains('keynote-bg-layer') || el.classList.contains('keynote-bg-overlay'))) {
      return;
    }
    // Skip inactive tab buttons? Keep tab buttons as subtle pills or skip? Keep active/visible UI, skip hidden panels (already caught by isVisible)
    const r = el.getBoundingClientRect();

    // 1. Atomic visual region (.c-live-demo, .svg-stage, or chart <svg>)
    const tagL = el.tagName.toLowerCase();
    const isChartSvg = tagL === 'svg' && !el.classList.contains('lucide') && r.width >= 60 && r.height >= 40;
    if (el.matches('.c-live-demo, .svg-stage') || isChartSvg) {
      const x = Math.max(0, r.left - 4);
      const y = Math.max(0, r.top - 4);
      const w = Math.min(1920 - x, r.width + 8);
      const h = Math.min(1080 - y, r.height + 8);
      if (w >= 20 && h >= 20) {
        const cid = `raster_${idx}_${tabIndex}_${rasterSeq++}`;
        elements.push({ kind: 'raster', captureId: cid, x, y, w, h });
      }
      return;
    }

    // 2. Native Table
    if (el.tagName === 'TABLE') {
      const rows = [];
      let colWidths = [];
      const trs = Array.from(el.querySelectorAll('tr')).filter(isVisible);
      for (let rIdx = 0; rIdx < trs.length; rIdx++) {
        const tr = trs[rIdx];
        const cells = Array.from(tr.children).filter(c => (c.tagName === 'TH' || c.tagName === 'TD') && isVisible(c));
        if (rIdx === 0 && cells.length > 0) {
          colWidths = cells.map(c => Math.max(24, c.getBoundingClientRect().width));
        }
        const rowData = cells.map(c => {
          const ccs = getComputedStyle(c);
          const isHdr = c.tagName === 'TH' || Boolean(tr.closest('thead'));
          const cRgb = parseRgb(ccs.color);
          const role = isHdr ? 'accent1' : classifyColor(c, cRgb, 'tx1');
          const align = ccs.textAlign === 'center' ? 'center' : (ccs.textAlign === 'right' || ccs.textAlign === 'end') ? 'right' : 'left';
          return {
            text: (c.textContent || '').replace(/[ \t\r\n]+/g, ' ').trim(),
            isHeader: isHdr,
            align,
            colspan: parseInt(c.getAttribute('colspan') || '1', 10) || 1,
            rowspan: parseInt(c.getAttribute('rowspan') || '1', 10) || 1,
            colorRole: role,
          };
        });
        if (rowData.length > 0) rows.push(rowData);
      }
      if (rows.length > 0) {
        elements.push({ kind: 'table', x: r.left, y: r.top, w: r.width, h: r.height, colWidths, rows });
      }
      return;
    }

    // 3. Embedded <img>
    if (el.tagName === 'IMG') {
      if (r.width >= 16 && r.height >= 16 && el.complete && el.naturalWidth > 0) {
        const pngUri = await imageToPngDataUri(el);
        if (pngUri) {
          elements.push({ kind: 'image', x: r.left, y: r.top, w: r.width, h: r.height, dataUri: pngUri });
        } else {
          const cid = `raster_${idx}_${tabIndex}_${rasterSeq++}`;
          elements.push({ kind: 'raster', captureId: cid, x: Math.max(0, r.left), y: Math.max(0, r.top), w: Math.min(1920 - Math.max(0, r.left), r.width), h: Math.min(1080 - Math.max(0, r.top), r.height) });
        }
      }
      return;
    }

    // 4. Styled Card or Panel
    if (hasVisibleChrome(el)) {
      const cs = getComputedStyle(el);
      const radiusPx = parseFloat(cs.borderTopLeftRadius) || 10;
      const roles = cardRoles(el);
      if (!hasComplexDescendants(el)) {
        const runs = collectRuns(el, roles.isHighlight && (el.classList.contains('eyebrow-pill') || el.classList.contains('c-badge')) ? 'accent1' : 'tx1');
        if (runs.length > 0) {
          const padTop = parseFloat(cs.paddingTop) || 10;
          const padRight = parseFloat(cs.paddingRight) || 14;
          const padBottom = parseFloat(cs.paddingBottom) || 10;
          const padLeft = parseFloat(cs.paddingLeft) || 14;
          const isPill = el.classList.contains('eyebrow-pill') || el.classList.contains('c-badge') || el.classList.contains('c-reveal-kicker');
          elements.push({
            kind: 'card_text',
            x: r.left, y: r.top, w: r.width, h: r.height,
            radiusPx,
            fillRole: roles.fillRole,
            borderRole: roles.borderRole,
            isHighlight: roles.isHighlight,
            valign: isPill ? 'middle' : 'top',
            padPx: [padTop, padRight, padBottom, padLeft],
            runs,
          });
          return;
        }
      }
      elements.push({
        kind: 'panel',
        x: r.left, y: r.top, w: r.width, h: r.height,
        radiusPx,
        fillRole: roles.fillRole,
        borderRole: roles.borderRole,
        isHighlight: roles.isHighlight,
      });
      for (const ch of el.children) {
        await walk(ch);
      }
      return;
    }

    // 5. Leaf Text Block
    if (isLeafTextElement(el)) {
      const runs = collectRuns(el, 'tx1');
      if (runs.length > 0) {
        const cs = getComputedStyle(el);
        const align = cs.textAlign === 'center' ? 'center' : (cs.textAlign === 'right' || cs.textAlign === 'end') ? 'right' : 'left';
        const isHeading = /^H[1-3]$/.test(el.tagName) || el.classList.contains('stage-keynote-title');
        elements.push({
          kind: 'text',
          x: r.left, y: r.top, w: r.width, h: r.height,
          align,
          valign: isHeading && align === 'center' ? 'middle' : 'top',
          isHeading,
          runs,
        });
      }
      return;
    }

    // 6. Structural container -> recurse
    for (const ch of el.children) {
      await walk(ch);
    }
  }

  for (const ch of sl.children) {
    await walk(ch);
  }

  const bgImage = await extractBgStageUri();
  const sourceEl = sl.querySelector('footer .source-note');
  const sourceText = sourceEl ? (sourceEl.textContent || '').replace(/\s+/g, ' ').trim() : '';
  let footerOrg = '';
  const footer = sl.querySelector('footer');
  if (footer) {
    for (const ch of footer.querySelectorAll('*')) {
      if (ch.closest('.source-note, .slide-num')) continue;
      if (ch.children.length === 0) {
        const t = (ch.textContent || '').replace(/\s+/g, ' ').trim();
        if (t) { footerOrg = t; break; }
      }
    }
  }

  return {
    id: sl.getAttribute('data-slide-id') || `slide-${idx + 1}`,
    layout: sl.getAttribute('data-layout') || 'split',
    role: sl.getAttribute('data-page-role') || 'content',
    chapter: sl.getAttribute('data-chapter') || 'Main',
    notes: sl.getAttribute('data-notes') || '',
    sourceText,
    footerOrg,
    bgImage,
    elements,
  };
}
"""


def extract_dom_scene(
    html_path: Path,
    theme_key: str,
    mode_key: str,
    browser_override: str | None = None,
) -> dict[str, Any]:
    """Extract live 1920x1080 DOM geometry, styled runs, tables, PNG images, and 2x visual captures."""
    slides_out: list[dict[str, Any]] = []
    deck_title = ""
    footer_org = ""

    try:
        with _cdp_host.CDPSession(width=1920, height=1080, scale=2.0, browser_bin=browser_override) as sess:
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

            for idx in range(total):
                sess.goto_slide_sync(idx)
                tab_count = int(
                    sess.eval_fn(
                        "function(i){ const sl=document.querySelectorAll('.slide:not(.is-print-clone)')[i]; "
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
                              const sl = document.querySelectorAll('.slide:not(.is-print-clone)')[i];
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
                            clip = _clamp_clip(elem)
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
                        "function(i){ const sl=document.querySelectorAll('.slide:not(.is-print-clone)')[i]; "
                        "const b=sl?sl.querySelector('[data-tab-target]'):null; if(b) b.click(); }",
                        idx,
                    )
    except Exception as exc:
        raise RuntimeError(
            f"[PPTX-DOM-ERROR] Live CDP DOM extraction failed ({type(exc).__name__}: {exc}) "
            f"-> Fix: verify Chrome/Edge installation, or pass --layout-mode template / --no-raster."
        ) from exc

    return {
        "deckTitle": deck_title or "Strategic Presentation",
        "footerOrg": footer_org or deck_title or "Strategic Advisory",
        "slides": slides_out,
    }


NODE_BUILDER_JS = r"""
const fs = require("fs");
const PptxGenJS = require("pptxgenjs");

const PX_TO_IN = 13.333333 / 1920.0;
const PX_TO_PT = 0.5;
const STAGE_W_IN = 13.333333;
const STAGE_H_IN = 7.5;

function xmlSafe(str) {
  return String(str || "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&apos;");
}

function clampRect(xIn, yIn, wIn, hIn) {
  const x = Math.max(0, Math.min(STAGE_W_IN - 0.08, xIn));
  const y = Math.max(0, Math.min(STAGE_H_IN - 0.08, yIn));
  const w = Math.max(0.08, Math.min(STAGE_W_IN - x, wIn));
  const h = Math.max(0.08, Math.min(STAGE_H_IN - y, hIn));
  return { x, y, w, h };
}

function resolveSchemeColor(C, role) {
  switch (role) {
    case "bg1": return C.background1;
    case "bg2": return C.background2;
    case "tx1": return C.text1;
    case "tx2": return C.text2;
    case "accent1": return C.accent1;
    case "accent2": return C.accent2;
    case "accent3": return C.accent3;
    case "accent4": return C.accent4;
    case "accent5": return C.accent5;
    case "accent6": return C.accent6;
    default: return C.text1;
  }
}

function cleanFallbackText(txt) {
  return String(txt || "").replace(/^-\s*/, "").replace(/^#{1,6}\s+/, "");
}

function renderDomSlide(pres, slide, sl, C, theme) {
  if (sl.bgImage) {
    slide.addImage({ data: sl.bgImage, x: 0, y: 0, w: STAGE_W_IN, h: STAGE_H_IN });
    slide.addShape(pres.ShapeType.rect, {
      x: 0, y: 0, w: STAGE_W_IN, h: STAGE_H_IN,
      fill: { color: C.background1, transparency: 40 },
      line: { color: C.background1, width: 0, transparency: 100 },
    });
  }

  for (const el of sl.elements || []) {
    const r = clampRect(el.x * PX_TO_IN, el.y * PX_TO_IN, el.w * PX_TO_IN, el.h * PX_TO_IN);
    const radiusIn = Math.min(0.28, Math.max(0.04, (el.radiusPx || 10) * PX_TO_IN));

    if (el.kind === "panel") {
      slide.addShape(pres.ShapeType.roundRect, {
        x: r.x, y: r.y, w: r.w, h: r.h,
        rectRadius: radiusIn,
        fill: { color: resolveSchemeColor(C, el.fillRole || "bg2") },
        line: {
          color: resolveSchemeColor(C, el.borderRole || "tx2"),
          width: el.isHighlight ? 1.25 : 0.75,
        },
      });
    } else if (el.kind === "card_text") {
      const pad = (el.padPx || [10, 14, 10, 14]).map(v => Math.max(2, Math.round(v * PX_TO_PT)));
      const textRuns = (el.runs || []).map((run) => ({
        text: run.text,
        options: {
          bold: Boolean(run.bold),
          fontSize: Math.max(9.5, Math.min(48, (run.fontSizePx || 18) * PX_TO_PT)),
          color: resolveSchemeColor(C, run.colorRole || "tx1"),
          bullet: run.bullet ? true : undefined,
          breakLine: Boolean(run.breakAfter),
          align: run.align || "left",
        },
      }));
      if (textRuns.length > 0) {
        slide.addText(textRuns, {
          shape: pres.ShapeType.roundRect,
          x: r.x, y: r.y, w: r.w, h: r.h,
          rectRadius: radiusIn,
          fill: { color: resolveSchemeColor(C, el.fillRole || "bg2") },
          line: {
            color: resolveSchemeColor(C, el.borderRole || "tx2"),
            width: el.isHighlight ? 1.25 : 0.75,
          },
          margin: [pad[0], pad[1], pad[2], pad[3]],
          valign: el.valign || "top",
          fit: "shrink",
        });
      }
    } else if (el.kind === "text") {
      const textRuns = (el.runs || []).map((run) => {
        const opts = {
          bold: Boolean(run.bold),
          fontSize: Math.max(9.5, Math.min(64, (run.fontSizePx || 20) * PX_TO_PT)),
          color: resolveSchemeColor(C, run.colorRole || "tx1"),
          bullet: run.bullet ? true : undefined,
          breakLine: Boolean(run.breakAfter),
          align: run.align || el.align || "left",
        };
        if (el.isHeading) opts.fontFace = "+mj-lt";
        return { text: run.text, options: opts };
      });
      if (textRuns.length > 0) {
        slide.addText(textRuns, {
          x: r.x, y: r.y, w: r.w, h: r.h,
          margin: 0,
          isTextBox: true,
          align: el.align || "left",
          valign: el.valign || "top",
          fit: "shrink",
        });
      }
    } else if (el.kind === "table" && el.rows && el.rows.length > 0) {
      const pptRows = el.rows.map((row) =>
        row.map((cell) => {
          const cellOpts = {
            bold: Boolean(cell.isHeader),
            fontSize: cell.isHeader ? 12 : 11,
            color: resolveSchemeColor(C, cell.colorRole || (cell.isHeader ? "accent1" : "tx1")),
            fill: { color: cell.isHeader ? C.background2 : C.background1 },
            border: { pt: 0.5, color: C.text2 },
            align: cell.align || "left",
            valign: "middle",
          };
          if (cell.colspan > 1) cellOpts.colspan = cell.colspan;
          if (cell.rowspan > 1) cellOpts.rowspan = cell.rowspan;
          return { text: cell.text, options: cellOpts };
        })
      );
      const tblOpts = { x: r.x, y: r.y, w: r.w, autoPage: false };
      if (el.colWidths && el.colWidths.length > 0) {
        const sumPx = el.colWidths.reduce((a, b) => a + b, 0);
        if (sumPx > 0) {
          tblOpts.colW = el.colWidths.map(cw => Math.max(0.4, (cw / sumPx) * r.w));
        }
      }
      slide.addTable(pptRows, tblOpts);
    } else if ((el.kind === "image" || el.kind === "raster") && el.dataUri) {
      slide.addImage({ data: el.dataUri, x: r.x, y: r.y, w: r.w, h: r.h });
    }
  }

  if (sl.sourceText) {
    slide.addText(sl.sourceText, {
      x: 5.5, y: 6.72, w: 7.2, h: 0.24,
      fontSize: 9.5, align: "right", color: C.text2, margin: 0, isTextBox: true, fit: "shrink",
    });
  }
}

function renderTemplateSlide(pres, slide, sl, C, i, payloadTitle) {
  const eyebrowText = (sl.eyebrows && sl.eyebrows[0]) ? sl.eyebrows[0] : sl.chapter;

  if (sl.role === "cover" || sl.role === "closing" || sl.layout === "hero") {
    if (eyebrowText) {
      slide.addText(eyebrowText, {
        shape: pres.ShapeType.roundRect,
        x: 4.4, y: 2.05, w: 4.53, h: 0.38, rectRadius: 0.18,
        fill: { color: C.background2 }, line: { color: C.accent1, width: 1 },
        fontSize: 11, bold: true, align: "center", valign: "middle",
        color: C.accent1, margin: 0, fit: "shrink", objectName: `eyebrow-pill-${i}`,
      });
    }
    slide.addText(cleanFallbackText(sl.title || payloadTitle), {
      x: 0.9, y: 2.68, w: 11.53, h: 1.45,
      fontSize: 34, bold: true, align: "center", valign: "middle",
      fontFace: "+mj-lt", color: C.text1, margin: 0, isTextBox: true, fit: "shrink",
    });
    const sub = (sl.blocks && sl.blocks[0]) ? cleanFallbackText(sl.blocks[0]) : "";
    if (sub) {
      slide.addText(sub, {
        x: 1.5, y: 4.35, w: 10.33, h: 0.95,
        fontSize: 16, align: "center", valign: "top",
        color: C.text2, margin: 0, isTextBox: true, fit: "shrink",
      });
    }
    return;
  }

  if (sl.role === "section" || sl.layout === "section-divider") {
    slide.addText(String(sl.number).padStart(2, "0"), {
      x: 0.65, y: 1.55, w: 2.4, h: 1.2,
      fontSize: 56, bold: true, color: C.accent1, margin: 0, isTextBox: true,
    });
    slide.addText(cleanFallbackText(sl.title || sl.chapter), {
      x: 0.65, y: 2.85, w: 5.0, h: 1.6,
      fontSize: 28, bold: true, fontFace: "+mj-lt", color: C.text1, margin: 0, isTextBox: true, fit: "shrink",
    });
    const coreQ = (sl.blocks && sl.blocks.length) ? sl.blocks.map(cleanFallbackText).join("\n\n") : "";
    if (coreQ) {
      slide.addText(coreQ, {
        shape: pres.ShapeType.roundRect,
        x: 6.0, y: 1.85, w: 6.7, h: 3.6, rectRadius: 0.12,
        fill: { color: C.background2 }, line: { color: C.accent1, width: 1.25 },
        fontSize: 18, bold: true, valign: "middle", color: C.text1, margin: [16, 20, 16, 20], fit: "shrink",
      });
    }
    return;
  }

  if (eyebrowText) {
    slide.addText(eyebrowText.toUpperCase(), {
      x: 0.6, y: 0.42, w: 8.5, h: 0.28,
      fontSize: 10.5, bold: true, color: C.accent1, margin: 0, isTextBox: true,
    });
  }
  slide.addText(cleanFallbackText(sl.title || "").replace(/[.。]+$/, ""), {
    x: 0.6, y: 0.72, w: 12.1, h: 0.78,
    fontSize: 22, bold: true, fontFace: "+mj-lt", color: C.text1, valign: "top", margin: 0, isTextBox: true, fit: "shrink",
  });

  const contentTop = 1.66;
  const contentH = 5.02;
  const hasVisual = Boolean(sl.visual && sl.visual.dataUri);
  const hasTable = Boolean(sl.tables && sl.tables.length > 0 && sl.tables[0].length > 0);
  const cards = (sl.cards && sl.cards.length > 0) ? sl.cards : (sl.blocks || []);

  if (hasVisual && (cards.length > 0 || hasTable)) {
    const leftW = 4.85;
    const rightX = 5.75;
    const rightW = 6.95;
    if (hasTable) {
      const tbl = sl.tables[0].slice(0, 9);
      if (sl.tables[0].length > 9) console.error(`[PPTX-WARN] Slide ${sl.number} table truncated from ${sl.tables[0].length} to 9 rows.`);
      const pptRows = tbl.map((row, rIdx) =>
        row.map((cell) => ({
          text: cell,
          options: {
            bold: rIdx === 0, fontSize: rIdx === 0 ? 11.5 : 10.5,
            color: rIdx === 0 ? C.accent1 : C.text1,
            fill: { color: rIdx === 0 ? C.background2 : C.background1 },
            border: { pt: 0.5, color: C.text2 }, valign: "middle",
          },
        }))
      );
      slide.addTable(pptRows, { x: 0.6, y: contentTop, w: leftW, autoPage: false });
    } else {
      const shownCards = cards.slice(0, 4);
      if (cards.length > 4) console.error(`[PPTX-WARN] Slide ${sl.number} split cards truncated from ${cards.length} to 4.`);
      const gap = 0.18;
      const cardH = (contentH - gap * (shownCards.length - 1)) / shownCards.length;
      for (let c = 0; c < shownCards.length; c++) {
        const cy = contentTop + c * (cardH + gap);
        slide.addText(cleanFallbackText(shownCards[c]), {
          shape: pres.ShapeType.roundRect,
          x: 0.6, y: cy, w: leftW, h: cardH, rectRadius: 0.1,
          fill: { color: C.background2 }, line: { color: C.text2, width: 0.75 },
          fontSize: 13.5, color: C.text1, valign: "middle", margin: [8, 12, 8, 12], fit: "shrink",
        });
      }
    }
    const aspect = sl.visual.aspect || 1.6;
    let imgW = rightW;
    let imgH = imgW / aspect;
    if (imgH > contentH) { imgH = contentH; imgW = imgH * aspect; }
    slide.addImage({
      data: sl.visual.dataUri,
      x: rightX + (rightW - imgW) / 2,
      y: contentTop + (contentH - imgH) / 2,
      w: imgW, h: imgH,
    });
  } else if (hasVisual) {
    const aspect = sl.visual.aspect || 1.75;
    let imgW = 12.1;
    let imgH = imgW / aspect;
    if (imgH > contentH) { imgH = contentH; imgW = imgH * aspect; }
    slide.addImage({
      data: sl.visual.dataUri,
      x: 0.6 + (12.1 - imgW) / 2,
      y: contentTop + (contentH - imgH) / 2,
      w: imgW, h: imgH,
    });
  } else if (hasTable && sl.hammers && sl.hammers.length > 0) {
    // Non-mutually-exclusive Table + KPI Hammer split
    slide.addText(sl.hammers[0], {
      shape: pres.ShapeType.roundRect,
      x: 0.6, y: contentTop, w: 3.2, h: contentH, rectRadius: 0.12,
      fill: { color: C.background2 }, line: { color: C.accent1, width: 1.25 },
      fontSize: 44, bold: true, color: C.accent1, align: "center", valign: "middle", margin: [10, 10, 10, 10], fit: "shrink",
    });
    const tbl = sl.tables[0].slice(0, 9);
    const pptRows = tbl.map((row, rIdx) =>
      row.map((cell) => ({
        text: cell,
        options: {
          bold: rIdx === 0, fontSize: rIdx === 0 ? 12 : 11,
          color: rIdx === 0 ? C.accent1 : C.text1,
          fill: { color: rIdx === 0 ? C.background2 : C.background1 },
          border: { pt: 0.5, color: C.text2 }, valign: "middle",
        },
      }))
    );
    slide.addTable(pptRows, { x: 4.05, y: contentTop, w: 8.65, autoPage: false });
  } else if (hasTable) {
    const tbl = sl.tables[0].slice(0, 10);
    if (sl.tables[0].length > 10) console.error(`[PPTX-WARN] Slide ${sl.number} table truncated from ${sl.tables[0].length} to 10 rows.`);
    const pptRows = tbl.map((row, rIdx) =>
      row.map((cell) => ({
        text: cell,
        options: {
          bold: rIdx === 0, fontSize: rIdx === 0 ? 12.5 : 11.5,
          color: rIdx === 0 ? C.accent1 : C.text1,
          fill: { color: rIdx === 0 ? C.background2 : C.background1 },
          border: { pt: 0.5, color: C.text2 }, valign: "middle",
        },
      }))
    );
    slide.addTable(pptRows, { x: 0.6, y: contentTop, w: 12.1, autoPage: false });
  } else if (sl.hammers && sl.hammers.length > 0 && cards.length <= 3) {
    slide.addText(sl.hammers[0], {
      shape: pres.ShapeType.roundRect,
      x: 0.6, y: contentTop, w: 5.2, h: contentH, rectRadius: 0.14,
      fill: { color: C.background2 }, line: { color: C.accent1, width: 1.25 },
      fontSize: 56, bold: true, color: C.accent1, align: "center", valign: "middle", margin: [12, 16, 12, 16], fit: "shrink",
    });
    if (cards.length > 0) {
      const bulletItems = cards.map((txt, idx) => ({
        text: cleanFallbackText(txt),
        options: { bullet: true, breakLine: idx < cards.length - 1, paraSpaceAfter: 10 },
      }));
      slide.addText(bulletItems, {
        x: 6.2, y: contentTop + 0.3, w: 6.5, h: contentH - 0.6,
        fontSize: 15, color: C.text1, valign: "top", margin: 0, isTextBox: true, fit: "shrink",
      });
    }
  } else if (cards.length >= 2) {
    const cap = sl.layout === "bento-summary" || sl.role === "summary" ? 14 : 9;
    const shown = cards.slice(0, cap);
    if (cards.length > cap) console.error(`[PPTX-WARN] Slide ${sl.number} cards truncated from ${cards.length} to ${cap}.`);
    const cols = shown.length > 9 ? 4 : (shown.length === 3 || shown.length >= 5 ? 3 : 2);
    const rows = Math.ceil(shown.length / cols);
    const gx = 0.2, gy = 0.18;
    const cw = (12.1 - gx * (cols - 1)) / cols;
    const ch = (contentH - gy * (rows - 1)) / rows;
    for (let idx = 0; idx < shown.length; idx++) {
      const r = Math.floor(idx / cols);
      const c = idx % cols;
      const x = 0.6 + c * (cw + gx);
      const y = contentTop + r * (ch + gy);
      slide.addText(cleanFallbackText(shown[idx]), {
        shape: pres.ShapeType.roundRect,
        x, y, w: cw, h: ch, rectRadius: 0.08,
        fill: { color: C.background2 }, line: { color: C.text2, width: 0.75 },
        fontSize: shown.length > 6 ? 11.5 : 13.5, color: C.text1, valign: "top", margin: [8, 10, 8, 10], fit: "shrink",
      });
    }
  } else if (sl.blocks && sl.blocks.length > 0) {
    const items = sl.blocks.slice(0, 8).map((b, idx, arr) => ({
      text: cleanFallbackText(b),
      options: { bullet: true, breakLine: idx < arr.length - 1, paraSpaceAfter: 10 },
    }));
    slide.addText(items, {
      x: 0.6, y: contentTop, w: 12.1, h: contentH,
      fontSize: 15, color: C.text1, valign: "top", margin: 0, isTextBox: true, fit: "shrink",
    });
  }

  if (sl.sources && sl.sources.length > 0) {
    slide.addText(sl.sources[0], {
      x: 5.5, y: 6.72, w: 7.2, h: 0.24,
      fontSize: 9.5, align: "right", color: C.text2, margin: 0, isTextBox: true, fit: "shrink",
    });
  }
}

async function buildPptx(payloadPath, outPath) {
  const payload = JSON.parse(fs.readFileSync(payloadPath, "utf-8"));
  const theme = payload.themeSpec;
  const pres = new PptxGenJS();

  pres.layout = "LAYOUT_WIDE";
  pres.title = payload.title || "Strategic Presentation";
  pres.company = xmlSafe(payload.footerOrg || "Strategic Advisory");
  pres.theme = {
    headFontFace: theme.headFontFace,
    bodyFontFace: theme.bodyFontFace,
  };

  const C = pres.SchemeColor;

  pres.defineSlideMaster({
    title: "WS_STAGE",
    background: { color: C.background1 },
  });

  pres.defineSlideMaster({
    title: "WS_CONTENT",
    background: { color: C.background1 },
    objects: [
      {
        text: {
          text: payload.footerOrg || payload.title || "",
          options: {
            x: 0.6, y: 7.02, w: 9.2, h: 0.3,
            fontSize: 9.5, color: C.text2, margin: 0, isTextBox: true,
          },
        },
      },
    ],
    slideNumber: { x: 11.9, y: 7.02, w: 0.85, h: 0.3, fontSize: 9.5, color: C.text2 },
  });

  let currentChapter = null;
  let currentSectionTitle = null;
  const seenSections = new Set();

  for (let i = 0; i < payload.slides.length; i++) {
    const sl = payload.slides[i];
    const chap = (sl.chapter || "Main").trim() || "Main";
    if (chap !== currentChapter) {
      let secTitle = chap;
      if (seenSections.has(secTitle)) {
        let n = 2;
        while (seenSections.has(`${chap} (${n})`)) n++;
        secTitle = `${chap} (${n})`;
      }
      seenSections.add(secTitle);
      pres.addSection({ title: secTitle });
      currentChapter = chap;
      currentSectionTitle = secTitle;
    }

    const isStage = ["cover", "closing", "section"].includes(sl.role) || ["hero", "section-divider"].includes(sl.layout);
    const slide = pres.addSlide({
      masterName: isStage ? "WS_STAGE" : "WS_CONTENT",
      sectionTitle: currentSectionTitle,
    });

    if (sl.notes) {
      slide.addNotes(sl.notes);
    }

    if (payload.mode === "dom") {
      renderDomSlide(pres, slide, sl, C, theme);
    } else {
      renderTemplateSlide(pres, slide, sl, C, i, payload.title);
    }
  }

  await pres.writeFile({ fileName: outPath });
}

buildPptx(process.argv[2], process.argv[3]).catch((err) => {
  console.error(err);
  process.exit(1);
});
"""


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
            npm_res = subprocess.run([npm_bin, "root", "-g"], capture_output=True, text=True, timeout=8)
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
) -> Path:
    node_bin, node_env = _build_node_env()
    probe_pkg = subprocess.run(
        [node_bin, "-e", "require.resolve('pptxgenjs')"],
        env=node_env,
        capture_output=True,
        text=True,
    )
    if probe_pkg.returncode != 0:
        raise RuntimeError(
            "[PPTX-DEP-ERROR] Node package 'pptxgenjs' is not installed in NODE_PATH "
            "-> Fix: run 'npm --prefix C:/Users/shich/.gemini/config/skills/tool-web-slide install' before running export_pptx.py."
        )

    effective_layout_mode = "template" if no_raster else layout_mode

    with tempfile.TemporaryDirectory() as tmpdir:
        tmp_path = Path(tmpdir)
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
        theme_key = theme_override or ext.deck_attrs.get("data-theme", "swiss")
        mode_key = mode_override or ext.deck_attrs.get("data-theme-mode", "dark")
        if mode_key == "system":
            mode_key = "dark"
        theme_spec = OOXML_THEMES.get((theme_key, mode_key), OOXML_THEMES[("swiss", "dark")])

        if effective_layout_mode == "dom":
            scene = extract_dom_scene(html_file, theme_key=theme_key, mode_key=mode_key, browser_override=browser_override)
            payload = {
                "mode": "dom",
                "title": deck_text.clean_ws(ext.deck_title) or scene["deckTitle"],
                "footerOrg": scene["footerOrg"],
                "themeSpec": theme_spec,
                "slides": scene["slides"],
            }
        else:
            sp = _SlideStructureParser()
            sp.feed(html_file.read_text(encoding="utf-8"))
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
        builder_js = tmp_path / "run_pptxgen.js"
        payload_json.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        builder_js.write_text(NODE_BUILDER_JS, encoding="utf-8")

        out_pptx.parent.mkdir(parents=True, exist_ok=True)
        resolved_out = out_pptx.resolve()
        res = subprocess.run(
            [node_bin, str(builder_js), str(payload_json), str(resolved_out)],
            env=node_env,
            capture_output=True,
            text=True,
        )
        if res.returncode != 0:
            raise RuntimeError(f"PPTX bridge build failed:\n{res.stderr or res.stdout}")
        if res.stderr and res.stderr.strip():
            sys.stderr.write(res.stderr)

        apply_ooxml_theme(resolved_out, theme_spec)

    return out_pptx.resolve()


def main() -> None:
    _cdp_host.configure_utf8_stdio()
    parser = argparse.ArgumentParser(
        description="Export a Web-Slide JSON spec, unpacked project dir, or compiled HTML deck to an editable .pptx file."
    )
    parser.add_argument("input_source", help="Path to compiled deck.html, deck.spec.json, or unpacked project directory.")
    parser.add_argument("-o", "--out", required=True, help="Output .pptx file path.")
    parser.add_argument("--theme", choices=["swiss", "magazine", "winning-clinical"], help="Optional theme override.")
    parser.add_argument("--theme-mode", choices=["dark", "light"], help="Optional dark/light mode override for exported slides.")
    parser.add_argument(
        "--layout-mode",
        choices=["dom", "template"],
        default="dom",
        help="Layout extraction strategy: 'dom' (default, live CDP 1:1 DOM-geometry) or 'template' (8-slot wireframe).",
    )
    parser.add_argument("--no-raster", action="store_true", help="Skip headless Chromium 2x rasterization (forces template mode).")
    args = parser.parse_args()

    out_file = export_to_pptx(
        Path(args.input_source).resolve(),
        Path(args.out).resolve(),
        theme_override=args.theme,
        mode_override=args.theme_mode,
        no_raster=args.no_raster,
        layout_mode=args.layout_mode,
    )
    print(f"[OK] Exported editable PowerPoint deck -> {out_file}")


if __name__ == "__main__":
    main()
