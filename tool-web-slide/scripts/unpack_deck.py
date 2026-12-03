#!/usr/bin/env python3
"""
Reversible Deck Unpacker, Slide Duplicator & Orphan Cleaner for tool-web-slide (v3.2).
Counterpart to OOXML `unzip` + `add_slide.py` + `clean.py`:
1. Unpacks any compiled standalone `.html` deck into a modular project directory (`deck.config.json`,
   `src/slides/NN-<id>.html`, `src/media/<hash>.<ext>`, and optional `src/design-system.css`), enabling
   surgical single-slide edits without reading MB-scale Base64 payloads into LLM context.
2. `--duplicate`: clones an existing slide fragment with unique `data-slide-id` registration in `deck.config.json`.
3. `--clean`: removes orphaned slide fragments and unreferenced media files after structural edits.
"""

from __future__ import annotations
import argparse
import base64
import hashlib
import html
import json
from pathlib import Path
import re
import sys
from typing import Any

DATA_URI_RE = re.compile(
    r"data:(image/[a-zA-Z0-9.+-]+);base64,([A-Za-z0-9+/=\s]+)"
)
HTML_ATTR_RE = re.compile(r'([a-zA-Z0-9_-]+)=(["\'])(.*?)\2', re.DOTALL)
TITLE_RE = re.compile(r"<title[^>]*>(.*?)</title>", re.DOTALL | re.IGNORECASE)
STYLE_BLOCK_RE = re.compile(
    r'<style\s+[^>]*data-web-slide-asset=(["\'])(.*?)\1[^>]*>(.*?)</style>',
    re.DOTALL | re.IGNORECASE,
)
SLIDE_ID_ATTR_RE = re.compile(r'(data-slide-id=(["\']))(.*?)(\2)', re.DOTALL)

MIME_EXT_MAP = {
    "image/webp": ".webp",
    "image/png": ".png",
    "image/jpeg": ".jpg",
    "image/jpg": ".jpg",
    "image/svg+xml": ".svg",
    "image/gif": ".gif",
}

BUILTIN_STYLE_NAMES = {"core.css", "magazine.css", "winning.css", "stage-backgrounds.css"}


def extract_slide_sections(html_text: str) -> list[str]:
    """Balanced `<section class="slide">` extractor supporting nested `<section>` tags."""
    out: list[str] = []
    open_re = re.compile(r"<section\b[^>]*>", re.IGNORECASE)
    tag_re = re.compile(r"<(/?)section\b[^>]*>", re.IGNORECASE)
    pos = 0
    while True:
        m = open_re.search(html_text, pos)
        if not m:
            break
        opening_tag = m.group(0)
        cls_m = re.search(r'class=(["\'])(.*?)\1', opening_tag, re.IGNORECASE | re.DOTALL)
        classes = set(cls_m.group(2).split()) if cls_m else set()
        if "slide" not in classes or "is-print-clone" in classes:
            pos = m.end()
            continue

        depth = 1
        scan_pos = m.end()
        end_idx = len(html_text)
        while depth > 0:
            tm = tag_re.search(html_text, scan_pos)
            if not tm:
                break
            if tm.group(1) == "/":
                depth -= 1
            else:
                depth += 1
            scan_pos = tm.end()
            if depth == 0:
                end_idx = tm.end()
        out.append(html_text[m.start():end_idx])
        pos = end_idx
    return out


def save_data_uri_to_media(mime: str, b64_raw: str, media_dir: Path) -> Path:
    raw_bytes = base64.b64decode(re.sub(r"\s+", "", b64_raw))
    digest = hashlib.sha256(raw_bytes).hexdigest()[:12]
    ext = MIME_EXT_MAP.get(mime.lower(), ".bin")
    media_dir.mkdir(parents=True, exist_ok=True)
    target = media_dir / f"asset-{digest}{ext}"
    if not target.is_file():
        target.write_bytes(raw_bytes)
    return target


def externalize_data_uris(text: str, media_dir: Path, rel_prefix: str) -> str:
    def _repl(m: re.Match[str]) -> str:
        mime, b64_str = m.group(1), m.group(2)
        saved = save_data_uri_to_media(mime, b64_str, media_dir)
        return f"{rel_prefix}/{saved.name}"

    return DATA_URI_RE.sub(_repl, text)


def parse_stage_backgrounds_css(css_text: str, media_dir: Path, proj_dir: Path) -> dict[str, str]:
    stage_bgs: dict[str, str] = {}
    dark_cover = re.search(r":root\s*\{\s*--cover-stage-bg:\s*url\([\"']?(data:[^\"')]+)[\"']?\)", css_text)
    light_cover = re.search(
        r':root\[data-theme-mode="light"\][^{]*\{\s*--cover-stage-bg:\s*url\(["\']?(data:[^"\')]+)["\']?\)',
        css_text,
    )
    single_cover_dark = re.search(
        r'\.slide\[data-page-role="cover"\]\s+\.keynote-bg-dark\s*\{\s*background-image:\s*url\(["\']?(data:[^"\')]+)["\']?\)',
        css_text,
    )
    single_cover_light = re.search(
        r'\.slide\[data-page-role="cover"\]\s+\.keynote-bg-light\s*\{\s*background-image:\s*url\(["\']?(data:[^"\')]+)["\']?\)',
        css_text,
    )
    dark_closing = re.search(r":root\s*\{\s*--closing-stage-bg:\s*url\([\"']?(data:[^\"')]+)[\"']?\)", css_text)
    light_closing = re.search(
        r':root\[data-theme-mode="light"\][^{]*\{\s*--closing-stage-bg:\s*url\(["\']?(data:[^"\')]+)["\']?\)',
        css_text,
    )
    single_closing_dark = re.search(
        r'\.slide\[data-page-role="closing"\]\s+\.keynote-bg-dark\s*\{\s*background-image:\s*url\(["\']?(data:[^"\')]+)["\']?\)',
        css_text,
    )
    single_closing_light = re.search(
        r'\.slide\[data-page-role="closing"\]\s+\.keynote-bg-light\s*\{\s*background-image:\s*url\(["\']?(data:[^"\')]+)["\']?\)',
        css_text,
    )

    candidates = {
        "cover_dark": dark_cover or single_cover_dark,
        "cover_light": light_cover or single_cover_light,
        "closing_dark": dark_closing or single_closing_dark,
        "closing_light": light_closing or single_closing_light,
    }
    for key, match in candidates.items():
        if match:
            dm = DATA_URI_RE.match(match.group(1).strip())
            if dm:
                p = save_data_uri_to_media(dm.group(1), dm.group(2), media_dir)
                stage_bgs[key] = str(p.relative_to(proj_dir).as_posix())
    return stage_bgs


def unpack_html_deck(html_path: Path, out_dir: Path) -> dict[str, Any]:
    html_text = html_path.read_text(encoding="utf-8")
    out_dir.mkdir(parents=True, exist_ok=True)
    slides_dir = out_dir / "src" / "slides"
    media_dir = out_dir / "src" / "media"
    slides_dir.mkdir(parents=True, exist_ok=True)

    html_tag_m = re.search(r"<html\b([^>]*)>", html_text, re.IGNORECASE)
    root_attrs = {k: html.unescape(v) for k, _q, v in HTML_ATTR_RE.findall(html_tag_m.group(1))} if html_tag_m else {}
    title_m = TITLE_RE.search(html_text)
    title_raw = title_m.group(1).strip() if title_m else "Presentation Deck"
    title = html.unescape(title_raw)

    stage_bgs: dict[str, str] = {}
    custom_css_rel: str | None = None
    for _q, asset_name, css_body in STYLE_BLOCK_RE.findall(html_text):
        if asset_name == "stage-backgrounds.css":
            stage_bgs.update(parse_stage_backgrounds_css(css_body, media_dir, out_dir))
        elif asset_name not in BUILTIN_STYLE_NAMES:
            safe_asset = Path(asset_name).name
            cleaned_css = externalize_data_uris(css_body.strip(), media_dir, "media")
            css_file = out_dir / "src" / safe_asset
            css_file.write_text(cleaned_css + "\n", encoding="utf-8")
            custom_css_rel = f"src/{safe_asset}"

    raw_sections = extract_slide_sections(html_text)
    if not raw_sections:
        raise ValueError(f"No <section class='slide'> elements found in {html_path}")

    order: list[str] = []
    for idx, sec in enumerate(raw_sections, start=1):
        sid_m = SLIDE_ID_ATTR_RE.search(sec)
        sid = sid_m.group(3) if sid_m else f"slide-{idx:02d}"
        safe_sid = re.sub(r"[^a-z0-9-]+", "-", sid.lower()).strip("-") or f"slide-{idx:02d}"
        fname = f"{idx:02d}-{safe_sid}.html"
        cleaned_sec = externalize_data_uris(sec, media_dir, "../media")
        (slides_dir / fname).write_text(cleaned_sec + "\n", encoding="utf-8")
        order.append(fname)

    config: dict[str, Any] = {
        "schemaVersion": "3.2.0",
        "title": title,
        "lang": root_attrs.get("lang", "zh-CN"),
        "theme": root_attrs.get("data-theme", "swiss"),
        "themeMode": root_attrs.get("data-theme-mode", "dark"),
        "aspect": root_attrs.get("data-aspect", "16:9"),
        "deliveryProfile": root_attrs.get("data-delivery-profile", "standard-client"),
        "evidencePolicy": root_attrs.get("data-evidence-policy", "advisory"),
        "offlineRequired": root_attrs.get("data-offline-required", "true").lower() == "true",
        "target": {
            "browser": root_attrs.get("data-target-browser", "chromium"),
            "os": root_attrs.get("data-target-os", "current"),
            "viewport": {
                "width": int(root_attrs.get("data-deck-width", "1920")),
                "height": int(root_attrs.get("data-deck-height", "1080")),
            },
        },
        "slides": {
            "directory": "src/slides",
            "order": order,
        },
        "output": {
            "mode": "standalone",
            "dir": "dist",
        },
    }
    if custom_css_rel:
        config["designSystem"] = {"stylesheet": custom_css_rel}
    if stage_bgs:
        config["stageBgs"] = stage_bgs

    (out_dir / "deck.config.json").write_text(
        json.dumps(config, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return config


def renumber_slide_footers(proj_dir: Path, config: dict[str, Any]) -> None:
    slides_dir = proj_dir / config.get("slides", {}).get("directory", "src/slides")
    order: list[str] = config.get("slides", {}).get("order", [])
    total = len(order)
    num_re = re.compile(r'(<span\b[^>]*class=["\'][^"\']*\bslide-num\b[^"\']*["\'][^>]*>)(.*?)(</span>)', re.IGNORECASE)
    for idx, fname in enumerate(order, start=1):
        p = slides_dir / fname
        if not p.is_file():
            continue
        txt = p.read_text(encoding="utf-8")
        updated = num_re.sub(rf"\g<1>{idx:02d} / {total:02d}\g<3>", txt)
        if updated != txt:
            p.write_text(updated, encoding="utf-8")


def duplicate_slide(proj_dir: Path, source_ref: str, new_id: str | None, after_ref: str | None) -> Path:
    cfg_path = proj_dir / "deck.config.json"
    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    slides_dir = proj_dir / cfg.get("slides", {}).get("directory", "src/slides")
    order: list[str] = cfg.get("slides", {}).get("order", [])

    def _resolve_entry(ref: str) -> str:
        if ref in order:
            return ref
        for item in order:
            p = slides_dir / item
            if p.stem == ref or item.endswith(f"-{ref}.html"):
                return item
            if p.is_file():
                m = SLIDE_ID_ATTR_RE.search(p.read_text(encoding="utf-8"))
                if m and m.group(3) == ref:
                    return item
        raise ValueError(f"Slide reference {ref!r} not found in deck.config.json slides.order")

    src_fname = _resolve_entry(source_ref)
    src_text = (slides_dir / src_fname).read_text(encoding="utf-8")
    existing_ids = set()
    for item in order:
        p = slides_dir / item
        if p.is_file():
            m = SLIDE_ID_ATTR_RE.search(p.read_text(encoding="utf-8"))
            if m:
                existing_ids.add(m.group(3))

    orig_id_m = SLIDE_ID_ATTR_RE.search(src_text)
    base_id = new_id or f"{orig_id_m.group(3) if orig_id_m else 'slide'}-copy"
    base_id = re.sub(r"[^a-z0-9-]+", "-", base_id.lower()).strip("-")
    final_id = base_id
    seq = 2
    while final_id in existing_ids:
        final_id = f"{base_id}-{seq}"
        seq += 1

    cloned_text = SLIDE_ID_ATTR_RE.sub(rf"\g<1>{final_id}\g<4>", src_text, count=1)
    insert_Target = _resolve_entry(after_ref) if after_ref else src_fname
    insert_idx = order.index(insert_Target) + 1
    new_fname = f"copy-{final_id}.html"
    new_path = slides_dir / new_fname
    new_path.write_text(cloned_text, encoding="utf-8")

    order.insert(insert_idx, new_fname)
    cfg["slides"]["order"] = order
    cfg_path.write_text(json.dumps(cfg, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    renumber_slide_footers(proj_dir, cfg)
    return new_path


def clean_orphans(proj_dir: Path) -> dict[str, list[str]]:
    cfg_path = proj_dir / "deck.config.json"
    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    slides_dir = proj_dir / cfg.get("slides", {}).get("directory", "src/slides")
    media_dir = proj_dir / "src" / "media"
    order_set = set(cfg.get("slides", {}).get("order", []))

    removed_slides: list[str] = []
    active_blobs: list[str] = []
    for f in sorted(slides_dir.glob("*.html")):
        if f.name not in order_set:
            f.unlink()
            removed_slides.append(f.name)
        else:
            active_blobs.append(f.read_text(encoding="utf-8"))

    ds_rel = cfg.get("designSystem", {}).get("stylesheet")
    if ds_rel and (proj_dir / ds_rel).is_file():
        active_blobs.append((proj_dir / ds_rel).read_text(encoding="utf-8"))

    stage_bg_names = {Path(v).name for v in (cfg.get("stageBgs") or {}).values() if v}
    joined_active = "\n".join(active_blobs)

    removed_media: list[str] = []
    if media_dir.is_dir():
        for mf in sorted(media_dir.iterdir()):
            if not mf.is_file():
                continue
            if mf.name not in stage_bg_names and mf.name not in joined_active:
                mf.unlink()
                removed_media.append(mf.name)

    renumber_slide_footers(proj_dir, cfg)
    return {"removedSlides": removed_slides, "removedMedia": removed_media}


def main() -> None:
    parser = argparse.ArgumentParser(description="Unpack standalone Web-Slide HTML decks, duplicate slides, or clean orphans.")
    parser.add_argument("input_path", nargs="?", help="Standalone HTML file to unpack, or project_dir when using --duplicate / --clean-only.")
    parser.add_argument("-o", "--out-dir", help="Target directory when unpacking a compiled .html deck.")
    parser.add_argument("--duplicate", metavar="SLIDE_REF", help="Duplicate a slide (by filename or data-slide-id) inside project_dir.")
    parser.add_argument("--new-id", help="Explicit kebab-case data-slide-id for the duplicated slide.")
    parser.add_argument("--after", help="Insert duplicated slide after this slide filename or data-slide-id.")
    parser.add_argument("--clean-only", action="store_true", help="Remove unreferenced slide files and media assets in project_dir.")
    args = parser.parse_args()

    if not args.input_path:
        parser.error("input_path is required.")

    target = Path(args.input_path).resolve()
    if args.duplicate:
        created = duplicate_slide(target, args.duplicate, args.new_id, args.after)
        print(f"[OK] Duplicated slide -> {created.relative_to(target)}")
        return

    if args.clean_only:
        res = clean_orphans(target)
        print(
            f"[OK] Cleaned project {target.name}: removed {len(res['removedSlides'])} orphan slide(s), "
            f"{len(res['removedMedia'])} orphan media file(s)."
        )
        return

    out_dir = Path(args.out_dir).resolve() if args.out_dir else target.with_suffix(".unpacked")
    cfg = unpack_html_deck(target, out_dir)
    media_count = len(list((out_dir / "src" / "media").glob("*"))) if (out_dir / "src" / "media").is_dir() else 0
    print(
        f"[OK] Unpacked {target.name} -> {out_dir} "
        f"({len(cfg['slides']['order'])} slide fragments, {media_count} extracted media assets)"
    )


if __name__ == "__main__":
    main()
