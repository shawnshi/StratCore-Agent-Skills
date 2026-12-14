#!/usr/bin/env python3
"""
Isolated Hybrid / `p2h` HTML Reverse-Engineering & Auto-Debox Bridge for tool-web-slide (v4.0).

Separates unstructured third-party / bespoke HTML reverse-extraction (`p2h_debox.js`,
iframe capture, Scheme 1B raster card deboxing, chrome master lifting, and brand palette
clustering) from the deterministic `tool-web-slide` exporter.
"""

from __future__ import annotations
import base64
from html.parser import HTMLParser
from pathlib import Path
import re
import sys
import tempfile
from typing import Any
import urllib.parse

SCRIPTS_DIR = Path(__file__).resolve().parent
SCRIPTS_JS_DIR = SCRIPTS_DIR / "js"
sys.path.insert(0, str(SCRIPTS_DIR))
import _cdp_host  # noqa: E402
import deck_text  # noqa: E402

_HYBRID_EXTRACT_JS = (SCRIPTS_JS_DIR / "p2h_debox.js").read_text(encoding="utf-8")

_CAPTURE_IFRAME_BG_JS = """
async function() {
  const slideEl = document.querySelector('section.slide');
  if (!slideEl) return false;
  Array.from(slideEl.children).forEach(k => {
    k.dataset.prevVis = k.style.visibility || '';
    k.style.visibility = 'hidden';
  });
  await new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)));
  return true;
}
"""

_RESTORE_IFRAME_BG_JS = """
async function() {
  const slideEl = document.querySelector('section.slide');
  if (!slideEl) return;
  Array.from(slideEl.children).forEach(k => {
    k.style.visibility = k.dataset.prevVis || '';
    delete k.dataset.prevVis;
  });
  await new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)));
}
"""


class _IframeSlideDetector(HTMLParser):
    """Locate `<section class="slide">` entries containing `data:text/html;...base64,...` iframes."""

    def __init__(self) -> None:
        super().__init__()
        self._in_overview = 0
        self._in_slide = False
        self._slide_depth = 0
        self._slide_idx = -1
        self.iframe_html_by_idx: dict[int, str] = {}

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        tag_l = tag.lower()
        is_void = tag_l in deck_text.VOID_HTML_TAGS
        amap = {k.lower(): (v or "") for k, v in attrs}
        classes = set(amap.get("class", "").split())
        el_id = amap.get("id", "")

        if not is_void and (el_id in ("overview", "overviewGrid") or "overview-thumb" in classes):
            self._in_overview += 1
            return
        if self._in_overview > 0:
            if not is_void:
                self._in_overview += 1
            return

        if tag_l == "section" and "slide" in classes and "is-print-clone" not in classes and not self._in_slide:
            self._in_slide = True
            self._slide_depth = 1
            self._slide_idx += 1
            return
        elif tag_l == "section" and self._in_slide and not is_void:
            self._slide_depth += 1

        if self._in_slide and tag_l == "iframe":
            srcdoc = amap.get("srcdoc")
            if srcdoc:
                self.iframe_html_by_idx[self._slide_idx] = srcdoc
                return
            src = amap.get("src", "")
            if src.startswith("data:text/html") and "," in src:
                header, payload = src.split(",", 1)
                if ";base64" in header.lower():
                    try:
                        decoded = base64.b64decode(payload).decode("utf-8", errors="replace")
                        self.iframe_html_by_idx[self._slide_idx] = decoded
                    except Exception:
                        pass
                else:
                    try:
                        self.iframe_html_by_idx[self._slide_idx] = urllib.parse.unquote(payload)
                    except Exception:
                        pass

    def handle_endtag(self, tag: str) -> None:
        tag_l = tag.lower()
        if tag_l in deck_text.VOID_HTML_TAGS:
            return
        if self._in_overview > 0:
            self._in_overview -= 1
            return
        if self._in_slide and tag_l == "section":
            self._slide_depth -= 1
            if self._slide_depth == 0:
                self._in_slide = False


def _detect_viewport(html_path: Path) -> tuple[int, int]:
    try:
        head = html_path.read_text(encoding="utf-8-sig", errors="replace")[:32768]
    except OSError:
        return 1920, 1080
    mw = re.search(r'\bdata-deck-width=["\'](\d+)["\']', head, re.IGNORECASE)
    mh = re.search(r'\bdata-deck-height=["\'](\d+)["\']', head, re.IGNORECASE)
    w = int(mw.group(1)) if mw else 1920
    h = int(mh.group(1)) if mh else 1080
    return max(640, min(7680, w)), max(480, min(4320, h))


def _lift_repeating_hybrid_chrome(slides: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Detect identical top/bottom header & footer chrome items across >=50% (>=3) of slides and lift them to a shared SlideLayout."""
    if len(slides) < 4:
        return []
    threshold = max(3, len(slides) // 2)

    def _chrome_sig(it: dict[str, Any]) -> str | None:
        if it.get("groupId") or it.get("gradSpec"):
            return None
        kind = it.get("kind")
        if kind not in ("image", "shape"):
            return None
        y = float(it.get("y") or 0.0)
        h = float(it.get("h") or 0.0)
        if not ((y < 96.0 and h <= 96.0) or (y > 975.0 and h <= 96.0)):
            return None
        geom = f"{kind}:{round(float(it.get('x') or 0))}:{round(y)}:{round(float(it.get('w') or 0))}:{round(h)}"
        if kind == "image":
            uri = str(it.get("dataUri") or "")
            if not uri:
                return None
            return f"{geom}:u{len(uri)}:{uri[:48]}:{uri[-32:]}"
        return (
            f"{geom}:f={it.get('fillColor')}:fa={round(float(it.get('fillAlpha', 1.0)), 2)}"
            f":b={it.get('borderColor')}:bw={round(float(it.get('borderWidthPx') or 0), 1)}:ba={round(float(it.get('borderAlpha', 1.0)), 2)}"
            f":r={round(float(it.get('radiusPx') or 0))}"
        )

    sig_counts: dict[str, int] = {}
    sig_exemplar: dict[str, dict[str, Any]] = {}
    for sl in slides:
        seen_in_slide: set[str] = set()
        for it in sl.get("items", []):
            sig = _chrome_sig(it)
            if sig and sig not in seen_in_slide:
                seen_in_slide.add(sig)
                sig_counts[sig] = sig_counts.get(sig, 0) + 1
                if sig not in sig_exemplar:
                    sig_exemplar[sig] = dict(it)

    shared_sigs = {sig for sig, cnt in sig_counts.items() if cnt >= threshold}
    if not shared_sigs:
        return []

    lifted_sigs: set[str] = set()
    for sl in slides:
        if sl.get("bgImage"):
            continue
        present = {_chrome_sig(it) for it in sl.get("items", [])}
        if not shared_sigs.issubset(present):
            continue
        blocked = False
        for it in sl.get("items", []):
            if _chrome_sig(it) in shared_sigs:
                continue
            if it.get("kind") == "image":
                iy = float(it.get("y") or 0.0)
                ih = float(it.get("h") or 0.0)
                if iy < 85.0 or (iy + ih) > 995.0:
                    blocked = True
                    break
        if not blocked:
            sl["useChromeMaster"] = True
            sl["items"] = [it for it in sl.get("items", []) if _chrome_sig(it) not in shared_sigs]
            lifted_sigs.update(shared_sigs)

    if not lifted_sigs:
        return []
    return [sig_exemplar[s] for s in sorted(lifted_sigs)]


def _extract_hybrid_brand_palette(slides: list[dict[str, Any]]) -> dict[str, str]:
    """Cluster literal RGB colors from a hybrid deck into a valid 12-slot OOXML `clrScheme` palette."""
    dark_text_w: dict[str, float] = {}
    muted_text_w: dict[str, float] = {}
    light_surf_w: dict[str, float] = {}
    accent_w: dict[str, float] = {}

    def _rgb(h: str) -> tuple[int, int, int]:
        return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)

    def _lum_sat(h: str) -> tuple[float, float]:
        r, g, b = _rgb(h)
        mx, mn = max(r, g, b) / 255.0, min(r, g, b) / 255.0
        lum = (0.299 * r + 0.587 * g + 0.114 * b) / 255.0
        sat = 0.0 if mx <= 0.001 else (mx - mn) / mx
        return lum, sat

    def _record_hex(h: str | None, weight: float, is_text: bool) -> None:
        if not h or len(h) != 6 or not re.fullmatch(r"[0-9A-Fa-f]{6}", h):
            return
        hu = h.upper()
        lum, sat = _lum_sat(hu)
        if sat >= 0.24 and 0.08 <= lum <= 0.85:
            accent_w[hu] = accent_w.get(hu, 0.0) + weight * (1.0 + sat)
        elif is_text:
            if lum <= 0.28:
                dark_text_w[hu] = dark_text_w.get(hu, 0.0) + weight
            elif lum <= 0.68:
                muted_text_w[hu] = muted_text_w.get(hu, 0.0) + weight
        else:
            if 0.86 <= lum <= 0.992 and hu != "FFFFFF":
                light_surf_w[hu] = light_surf_w.get(hu, 0.0) + weight

    for sl in slides:
        for it in sl.get("items", []):
            area = max(10.0, float(it.get("w") or 10) * float(it.get("h") or 10)) / 1000.0
            _record_hex(it.get("fillColor"), area, False)
            _record_hex(it.get("borderColor"), area * 0.4, False)
            for p in it.get("paragraphs", []) or []:
                for r in p.get("runs", []) or []:
                    _record_hex(r.get("color"), max(1.0, len(str(r.get("text") or ""))), True)

    dk1 = max(dark_text_w, key=dark_text_w.get) if dark_text_w else "222222"
    dk2 = max(muted_text_w, key=muted_text_w.get) if muted_text_w else "595959"
    lt1 = "FFFFFF"
    lt2 = max(light_surf_w, key=light_surf_w.get) if light_surf_w else "F5F5F5"

    chosen_accents: list[str] = []
    for cand, _w in sorted(accent_w.items(), key=lambda kv: kv[1], reverse=True):
        cr, cg, cb = _rgb(cand)
        if all(
            ((cr - _rgb(prev)[0]) ** 2 + (cg - _rgb(prev)[1]) ** 2 + (cb - _rgb(prev)[2]) ** 2) ** 0.5 >= 24.0
            for prev in chosen_accents
        ):
            chosen_accents.append(cand)
            if len(chosen_accents) == 6:
                break

    fallback_accents = ["A31517", "005EB8", "D97706", "0F766E", "4338CA", "64748B"]
    for fb in fallback_accents:
        if len(chosen_accents) >= 6:
            break
        if fb not in chosen_accents:
            chosen_accents.append(fb)

    return {
        "dk1": dk1,
        "lt1": lt1,
        "dk2": dk2,
        "lt2": lt2,
        "accent1": chosen_accents[0],
        "accent2": chosen_accents[1],
        "accent3": chosen_accents[2],
        "accent4": chosen_accents[3],
        "accent5": chosen_accents[4],
        "accent6": chosen_accents[5],
        "hlink": chosen_accents[0],
        "folHlink": chosen_accents[1],
    }


def extract_hybrid_dom_scene(
    html_path: Path,
    enable_debox: bool = True,
    browser_override: str | None = None,
) -> dict[str, Any]:
    """Extract literal-color hybrid/`p2h` HTML slides with run stitching, shape unification, Scheme 1B Auto-Deboxing, and master chrome lifting."""
    raw_html = html_path.read_text(encoding="utf-8", errors="replace")
    iframe_detector = _IframeSlideDetector()
    iframe_detector.feed(raw_html)
    iframe_map = iframe_detector.iframe_html_by_idx

    slides_by_idx: dict[int, dict[str, Any]] = {}
    deck_title = ""
    deck_w, deck_h = _detect_viewport(html_path)

    try:
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_path = Path(tmpdir)
            with _cdp_host.CDPSession(width=deck_w, height=deck_h, scale=2.0, browser_bin=browser_override) as sess:
                sess.set_reduced_motion(True)
                mounted = sess.load_html_file(html_path)
                if mounted == 0:
                    raise RuntimeError("Zero slides mounted in live headless browser DOM.")
                deck_title = str(sess.eval_js("document.title || ''") or "").strip()
                total = int(
                    sess.eval_js(
                        "(document.querySelector('#deck > section.slide') "
                        "? document.querySelectorAll('#deck > section.slide').length "
                        ": document.querySelectorAll('section.slide:not(.is-print-clone)').length)"
                    )
                    or 0
                )

                for idx in range(total):
                    if idx in iframe_map:
                        continue
                    scene = sess.eval_fn(_HYBRID_EXTRACT_JS, idx, False, bool(enable_debox))
                    if isinstance(scene, dict):
                        slides_by_idx[idx] = scene

                for idx, inner_html in sorted(iframe_map.items()):
                    iframe_file = tmp_path / f"iframe_slide_{idx}.html"
                    iframe_file.write_text(inner_html, encoding="utf-8")
                    sess.load_html_file(iframe_file)
                    scene = sess.eval_fn(_HYBRID_EXTRACT_JS, 0, True, bool(enable_debox))
                    if isinstance(scene, dict):
                        sess.eval_fn(_CAPTURE_IFRAME_BG_JS)
                        bg_png = sess.capture_png({"x": 0, "y": 0, "width": deck_w, "height": deck_h, "scale": 1})
                        sess.eval_fn(_RESTORE_IFRAME_BG_JS)
                        raw_bg_uri = "data:image/png;base64," + base64.b64encode(bg_png).decode("ascii")
                        comp_bg_uri = sess.eval_fn(
                            """
                            async function(uri, dw, dh) {
                              return await new Promise((resolve) => {
                                const im = new Image();
                                im.onload = () => {
                                  const c = document.createElement('canvas');
                                  c.width = im.naturalWidth || dw;
                                  c.height = im.naturalHeight || dh;
                                  c.getContext('2d').drawImage(im, 0, 0);
                                  resolve(c.toDataURL('image/jpeg', 0.90));
                                };
                                im.onerror = () => resolve(uri);
                                im.src = uri;
                              });
                            }
                            """,
                            raw_bg_uri, deck_w, deck_h,
                        )
                        scene["bgImage"] = str(comp_bg_uri or raw_bg_uri)
                        slides_by_idx[idx] = scene
    except Exception as exc:
        raise RuntimeError(
            f"[PPTX-DOM-ERROR] Hybrid CDP DOM extraction failed ({type(exc).__name__}: {exc}) "
            f"-> Fix: verify Chrome/Edge installation, or pass --layout-mode template / --no-raster."
        ) from exc

    ordered_slides = [slides_by_idx[k] for k in sorted(slides_by_idx.keys())]
    master_chrome = _lift_repeating_hybrid_chrome(ordered_slides)
    brand_palette = _extract_hybrid_brand_palette(ordered_slides)
    return {
        "deckTitle": deck_title or "Strategic Presentation",
        "stageWidth": deck_w,
        "stageHeight": deck_h,
        "slides": ordered_slides,
        "masterChromeItems": master_chrome,
        "brandPalette": brand_palette,
    }
