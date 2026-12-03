#!/usr/bin/env python3
"""
Single-Source OOXML Theme Palette, Font Scheme & ColorMap Injector for tool-web-slide (v3.4).

- Eliminates dual-source palette drift by aligning 12-slot `OOXML_THEMES` directly with
  `assets/core.css`, `assets/winning.css`, and `assets/magazine.css`.
- Enforces Zip-Slip containment, XXE/DOCTYPE blocking (using `defusedxml.minidom` when available
  or a strict `_NoDTDExpatBuilder` fallback), `<a:ea>` font insertion/update, `<p:clrMap>` dark/light
  polarity alignment on `ppt/slideMasters/slideMaster1.xml`, and archive-wide `<a:srgbClr>` corruption scans.
"""

from __future__ import annotations
import json
import os
from pathlib import Path
import re
import shutil
import sys
import tempfile
from typing import Any
import zipfile

SLOT_ORDER = (
    "dk1",
    "lt1",
    "dk2",
    "lt2",
    "accent1",
    "accent2",
    "accent3",
    "accent4",
    "accent5",
    "accent6",
    "hlink",
    "folHlink",
)
HEX6_RE = re.compile(r"^[0-9A-Fa-f]{6}$")
BAD_SRGB_RE = re.compile(r'<a:srgbClr\b[^>]*\bval="((?![0-9A-Fa-f]{6}")[^"]*)"')
STORED_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".woff2"}

# 12-slot OOXML Theme Palettes aligned 1:1 with assets/{core,magazine,winning}.css
OOXML_THEMES: dict[tuple[str, str], dict[str, Any]] = {
    ("swiss", "dark"): {
        "name": "WebSlide Swiss Dark",
        "headFontFace": "Cambria",
        "bodyFontFace": "Calibri",
        "eaFontFace": "Microsoft YaHei",
        "isDark": True,
        "cardFill": "141720",
        "borderHex": "2A3142",
        "colors": {
            "dk1": "090A0E",
            "lt1": "F8FAFC",
            "dk2": "141720",
            "lt2": "94A3B8",
            "accent1": "38BDF8",
            "accent2": "93C5FD",
            "accent3": "A5B4FC",
            "accent4": "F59E0B",
            "accent5": "FB7185",
            "accent6": "2DD4BF",
            "hlink": "38BDF8",
            "folHlink": "93C5FD",
        },
    },
    ("swiss", "light"): {
        "name": "WebSlide Swiss Light",
        "headFontFace": "Cambria",
        "bodyFontFace": "Calibri",
        "eaFontFace": "Microsoft YaHei",
        "isDark": False,
        "cardFill": "FFFFFF",
        "borderHex": "CBD5E1",
        "colors": {
            "dk1": "0F172A",
            "lt1": "F3F4F6",
            "dk2": "475569",
            "lt2": "FFFFFF",
            "accent1": "002FA7",
            "accent2": "0369A1",
            "accent3": "3730A3",
            "accent4": "92400E",
            "accent5": "BE123C",
            "accent6": "0F766E",
            "hlink": "002FA7",
            "folHlink": "3730A3",
        },
    },
    ("winning-clinical", "dark"): {
        "name": "Winning Clinical Dark",
        "headFontFace": "Cambria",
        "bodyFontFace": "Calibri",
        "eaFontFace": "Microsoft YaHei",
        "isDark": True,
        "cardFill": "1E1E1E",
        "borderHex": "333333",
        "colors": {
            "dk1": "121212",
            "lt1": "E0E0E0",
            "dk2": "1E1E1E",
            "lt2": "A0AAB5",
            "accent1": "4DA3FF",
            "accent2": "67E8F9",
            "accent3": "ADB4FF",
            "accent4": "FCD34D",
            "accent5": "FDA4AF",
            "accent6": "6EE7B7",
            "hlink": "4DA3FF",
            "folHlink": "ADB4FF",
        },
    },
    ("winning-clinical", "light"): {
        "name": "Winning Clinical Light",
        "headFontFace": "Cambria",
        "bodyFontFace": "Calibri",
        "eaFontFace": "Microsoft YaHei",
        "isDark": False,
        "cardFill": "FFFFFF",
        "borderHex": "D1D9E0",
        "colors": {
            "dk1": "1A232C",
            "lt1": "F2F6FA",
            "dk2": "5C6B7A",
            "lt2": "FFFFFF",
            "accent1": "005EB8",
            "accent2": "006A85",
            "accent3": "2C2870",
            "accent4": "805500",
            "accent5": "B42318",
            "accent6": "006B45",
            "hlink": "005EB8",
            "folHlink": "2C2870",
        },
    },
    ("magazine", "dark"): {
        "name": "WebSlide Magazine Dark",
        "headFontFace": "Bookman Old Style",
        "bodyFontFace": "Calibri",
        "eaFontFace": "Microsoft YaHei",
        "isDark": True,
        "cardFill": "211D19",
        "borderHex": "3D3630",
        "colors": {
            "dk1": "151311",
            "lt1": "F5F1E8",
            "dk2": "211D19",
            "lt2": "A89E93",
            "accent1": "EC6E80",
            "accent2": "D4A373",
            "accent3": "A5B4FC",
            "accent4": "F59E0B",
            "accent5": "FB7185",
            "accent6": "84B59F",
            "hlink": "EC6E80",
            "folHlink": "D4A373",
        },
    },
    ("magazine", "light"): {
        "name": "WebSlide Magazine Light",
        "headFontFace": "Bookman Old Style",
        "bodyFontFace": "Calibri",
        "eaFontFace": "Microsoft YaHei",
        "isDark": False,
        "cardFill": "FAF7F0",
        "borderHex": "CFC5B6",
        "colors": {
            "dk1": "1C1A18",
            "lt1": "F5F1E8",
            "dk2": "685F55",
            "lt2": "FAF7F0",
            "accent1": "8A2D3C",
            "accent2": "6B4423",
            "accent3": "4338CA",
            "accent4": "92400E",
            "accent5": "BE123C",
            "accent6": "0F766E",
            "hlink": "8A2D3C",
            "folHlink": "6B4423",
        },
    },
}


def validate_theme_dict(theme: dict[str, Any]) -> dict[str, str]:
    if not isinstance(theme, dict):
        raise ValueError("THEME must be a dict with { name, headFontFace, bodyFontFace, colors }.")
    colors = theme.get("colors")
    if not isinstance(colors, dict):
        raise ValueError("THEME.colors is required.")
    normalized: dict[str, str] = {}
    for slot in SLOT_ORDER:
        val = str(colors.get(slot, "")).strip()
        if not HEX6_RE.match(val):
            raise ValueError(
                f"Invalid hex color for THEME.colors.{slot}={colors.get(slot)!r}. "
                "Pass 6-digit hex without '#' (e.g. '005EB8')."
            )
        normalized[slot] = val.upper()
    return normalized


def parse_safe_ooxml_xml(raw_xml: bytes, part_name: str = "theme1.xml") -> Any:
    try:
        from defusedxml import minidom as defused_minidom  # type: ignore[import-not-found]
        return defused_minidom.parseString(raw_xml)
    except ImportError:
        from xml.dom import expatbuilder

        class _NoDTDExpatBuilder(expatbuilder.ExpatBuilderNS):
            def install(self, parser: Any) -> None:
                super().install(parser)

                def _forbid(*_args: Any, **_kwargs: Any) -> None:
                    raise RuntimeError(f"Refusing XML with DOCTYPE/ENTITY declarations in {part_name}")

                parser.StartDoctypeDeclHandler = _forbid
                parser.EntityDeclHandler = _forbid
                parser.UnparsedEntityDeclHandler = _forbid
                parser.NotationDeclHandler = _forbid
                parser.ExternalEntityRefHandler = _forbid

        return _NoDTDExpatBuilder().parseString(raw_xml)


def _update_font_group(dom: Any, group_el: Any, latin_face: str, ea_face: str) -> None:
    latin_nodes = group_el.getElementsByTagName("a:latin")
    latin_el = latin_nodes[0] if latin_nodes else None
    if latin_el is not None:
        latin_el.setAttribute("typeface", latin_face)

    ea_nodes = group_el.getElementsByTagName("a:ea")
    if ea_nodes:
        ea_nodes[0].setAttribute("typeface", ea_face)
    else:
        ea_el = dom.createElement("a:ea")
        ea_el.setAttribute("typeface", ea_face)
        if latin_el is not None:
            group_el.insertBefore(ea_el, latin_el.nextSibling)
        elif group_el.firstChild is not None:
            group_el.insertBefore(ea_el, group_el.firstChild)
        else:
            group_el.appendChild(ea_el)

    for font_el in group_el.getElementsByTagName("a:font"):
        if font_el.getAttribute("script") == "Hans":
            font_el.setAttribute("typeface", ea_face)


def apply_ooxml_theme(pptx_path: Path | str, theme: dict[str, Any]) -> Path:
    """Safely inject OOXML color scheme, font scheme, and slideMaster clrMap into a `.pptx` file."""
    abs_pptx = Path(pptx_path).resolve()
    if not abs_pptx.is_file():
        raise FileNotFoundError(f"PPTX file not found: {abs_pptx}")

    colors = validate_theme_dict(theme)
    theme_name = str(theme.get("name") or "WebSlideTheme")
    head_font = str(theme.get("headFontFace") or "Cambria")
    body_font = str(theme.get("bodyFontFace") or "Calibri")
    ea_font = str(theme.get("eaFontFace") or "Microsoft YaHei")
    is_dark = bool(theme.get("isDark", False))

    with tempfile.TemporaryDirectory() as tmpdir:
        real_tmp = os.path.realpath(tmpdir)
        with zipfile.ZipFile(abs_pptx, "r") as zin:
            for member in zin.infolist():
                dest = os.path.realpath(os.path.join(real_tmp, member.filename))
                try:
                    common = os.path.commonpath([real_tmp, dest])
                except ValueError as exc:
                    raise RuntimeError(f"Blocked unsafe zip entry path traversal: {member.filename!r}") from exc
                if common != real_tmp:
                    raise RuntimeError(f"Blocked unsafe zip entry path traversal: {member.filename!r}")
            zin.extractall(real_tmp)

        theme_xml_path = os.path.join(real_tmp, "ppt", "theme", "theme1.xml")
        if not os.path.isfile(theme_xml_path):
            raise RuntimeError("ppt/theme/theme1.xml missing inside archive")

        with open(theme_xml_path, "rb") as f:
            raw_xml = f.read()
        dom = parse_safe_ooxml_xml(raw_xml, "ppt/theme/theme1.xml")

        root = dom.documentElement
        if root.hasAttribute("name") or theme_name:
            root.setAttribute("name", theme_name)

        clr_schemes = dom.getElementsByTagName("a:clrScheme")
        if clr_schemes:
            cs = clr_schemes[0]
            cs.setAttribute("name", theme_name)
            for slot in SLOT_ORDER:
                nodes = cs.getElementsByTagName("a:" + slot)
                if not nodes:
                    continue
                slot_el = nodes[0]
                while slot_el.firstChild:
                    slot_el.removeChild(slot_el.firstChild)
                srgb = dom.createElement("a:srgbClr")
                srgb.setAttribute("val", colors[slot])
                slot_el.appendChild(srgb)

        font_schemes = dom.getElementsByTagName("a:fontScheme")
        if font_schemes:
            fs_el = font_schemes[0]
            fs_el.setAttribute("name", theme_name)
            for tag_name, latin_face in (("a:majorFont", head_font), ("a:minorFont", body_font)):
                grp = fs_el.getElementsByTagName(tag_name)
                if grp:
                    _update_font_group(dom, grp[0], latin_face, ea_font)

        with open(theme_xml_path, "wb") as f:
            f.write(dom.toxml(encoding="utf-8"))

        master_xml_path = os.path.join(real_tmp, "ppt", "slideMasters", "slideMaster1.xml")
        if os.path.isfile(master_xml_path):
            with open(master_xml_path, "rb") as mf:
                master_raw = mf.read()
            m_dom = parse_safe_ooxml_xml(master_raw, "ppt/slideMasters/slideMaster1.xml")
            clr_maps = m_dom.getElementsByTagName("p:clrMap")
            if clr_maps:
                cmap = clr_maps[0]
                if is_dark:
                    cmap.setAttribute("bg1", "dk1")
                    cmap.setAttribute("tx1", "lt1")
                    cmap.setAttribute("bg2", "dk2")
                    cmap.setAttribute("tx2", "lt2")
                else:
                    cmap.setAttribute("bg1", "lt1")
                    cmap.setAttribute("tx1", "dk1")
                    cmap.setAttribute("bg2", "lt2")
                    cmap.setAttribute("tx2", "dk2")
                with open(master_xml_path, "wb") as mf:
                    mf.write(m_dom.toxml(encoding="utf-8"))

        # Archive-wide guard against leaked SchemeColor strings inside hex-only <a:srgbClr> nodes
        for folder, _, files in os.walk(real_tmp):
            for fname in files:
                if not fname.lower().endswith(".xml"):
                    continue
                full_p = os.path.join(folder, fname)
                rel_p = os.path.relpath(full_p, real_tmp).replace(os.sep, "/")
                xml_txt = Path(full_p).read_text(encoding="utf-8", errors="replace")
                bad = BAD_SRGB_RE.search(xml_txt)
                if bad:
                    raise RuntimeError(
                        f"OOXML corruption guard blocked non-6-hex <a:srgbClr val={bad.group(1)!r}> in {rel_p}"
                    )

        tmp_out = abs_pptx.with_suffix(abs_pptx.suffix + ".tmp")
        with zipfile.ZipFile(tmp_out, "w") as zout:
            for folder, _, files in os.walk(real_tmp):
                for file in sorted(files):
                    full_p = os.path.join(folder, file)
                    rel_p = os.path.relpath(full_p, real_tmp).replace(os.sep, "/")
                    compress = zipfile.ZIP_STORED if Path(file).suffix.lower() in STORED_SUFFIXES else zipfile.ZIP_DEFLATED
                    zout.write(full_p, rel_p, compress_type=compress)
        shutil.move(str(tmp_out), str(abs_pptx))

    return abs_pptx


def main() -> None:
    if len(sys.argv) < 3:
        print("Usage: python _ooxml_theme.py <deck.pptx> <theme_json_or_file>", file=sys.stderr)
        sys.exit(1)
    pptx_arg = Path(sys.argv[1])
    raw_theme = sys.argv[2]
    if os.path.isfile(raw_theme):
        theme_obj = json.loads(Path(raw_theme).read_text(encoding="utf-8"))
    else:
        theme_obj = json.loads(raw_theme)
    out = apply_ooxml_theme(pptx_arg, theme_obj)
    print(f"[OK] Applied OOXML theme '{theme_obj.get('name', 'Custom')}' -> {out}")


if __name__ == "__main__":
    main()
