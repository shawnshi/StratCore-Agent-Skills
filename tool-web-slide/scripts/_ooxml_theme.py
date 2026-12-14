#!/usr/bin/env python3
"""
Single-Source OOXML Theme Palette, Font Scheme & ColorMap Injector for tool-web-slide (v4.0).

- Eliminates dual-source palette drift by aligning 12-slot `OOXML_THEMES` directly with
  `references/theme-tokens.json`, `assets/core.css`, `assets/winning.css`, and `assets/magazine.css`.
- Enforces Zip-Slip containment, XXE/DOCTYPE blocking (using `defusedxml.minidom` when available
  or a strict `_NoDTDExpatBuilder` fallback), `<a:ea>` font insertion/update, `<p:clrMap>` dark/light
  polarity alignment on `ppt/slideMasters/slideMaster1.xml`, and archive-wide `<a:srgbClr>` corruption scans.
"""

from __future__ import annotations
import json
import os
from pathlib import Path
import re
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
XML_CTRL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f\ufffe\uffff]")


def _sanitize_xml_text(val: Any) -> str:
    return XML_CTRL_RE.sub("", str(val or ""))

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


def _load_ooxml_themes() -> dict[tuple[str, str], dict[str, Any]]:
    tokens_path = Path(__file__).resolve().parent.parent / "references" / "theme-tokens.json"
    raw = json.loads(tokens_path.read_text(encoding="utf-8-sig"))
    out: dict[tuple[str, str], dict[str, Any]] = {}
    for theme_key, t_entry in raw.get("themes", {}).items():
        for mode_key, mode_spec in t_entry.get("modes", {}).items():
            norm_colors = validate_theme_dict(mode_spec)
            entry = {k: v for k, v in mode_spec.items() if k != "cssParity"}
            entry["colors"] = norm_colors
            out[(theme_key, mode_key)] = entry
    return out


# Single-source 12-slot OOXML Theme Palettes loaded from references/theme-tokens.json
OOXML_THEMES: dict[tuple[str, str], dict[str, Any]] = _load_ooxml_themes()


def parse_safe_ooxml_xml(raw_xml: bytes, part_name: str = "theme1.xml") -> Any:
    try:
        from defusedxml import minidom as defused_minidom  # type: ignore[import-not-found]
        return defused_minidom.parseString(raw_xml, forbid_dtd=True)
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


WSGRP_RE = re.compile(r"^wsgrp_([A-Za-z0-9_-]+)__(.*)$")
WSMETA_RE = re.compile(r"^wsmeta_(.+?)__(.*)$")
GRAD_SPEC_RE = re.compile(r"^([0-9A-Fa-f]{6})-([0-9A-Fa-f]{6})-(\d{1,3})$")
CPATH_SPEC_RE = re.compile(r"^(\d+),(\d+):([MLCQZ0-9,\-]+)$")


def _find_cnvpr(el: Any) -> Any | None:
    for nv_tag in ("p:nvSpPr", "p:nvPicPr", "p:nvCxnSpPr", "p:nvGrpSpPr"):
        nv_list = el.getElementsByTagName(nv_tag)
        if nv_list:
            cnv_list = nv_list[0].getElementsByTagName("p:cNvPr")
            if cnv_list:
                return cnv_list[0]
    return None


def _read_xfrm_box(el: Any) -> tuple[int, int, int, int] | None:
    sp_pr_list = [ch for ch in el.childNodes if getattr(ch, "nodeType", 0) == 1 and ch.tagName in ("p:spPr", "p:grpSpPr")]
    if not sp_pr_list:
        return None
    xfrm_list = sp_pr_list[0].getElementsByTagName("a:xfrm")
    if not xfrm_list:
        return None
    xfrm = xfrm_list[0]
    offs = xfrm.getElementsByTagName("a:off")
    exts = xfrm.getElementsByTagName("a:ext")
    if not offs or not exts:
        return None
    try:
        x = int(offs[0].getAttribute("x") or "0")
        y = int(offs[0].getAttribute("y") or "0")
        cx = int(exts[0].getAttribute("cx") or "0")
        cy = int(exts[0].getAttribute("cy") or "0")
        return (x, y, max(0, cx), max(0, cy))
    except ValueError:
        return None


def _inject_grad_fill_on_shape(dom: Any, sp_el: Any, c1: str, c2: str, angle_deg: int) -> bool:
    sp_pr_list = [ch for ch in sp_el.childNodes if getattr(ch, "nodeType", 0) == 1 and ch.tagName == "p:spPr"]
    if not sp_pr_list:
        return False
    sp_pr = sp_pr_list[0]
    grad = dom.createElement("a:gradFill")
    grad.setAttribute("flip", "none")
    grad.setAttribute("rotWithShape", "1")
    gs_lst = dom.createElement("a:gsLst")
    for pos_val, hex_val in (("0", c1.upper()), ("100000", c2.upper())):
        gs = dom.createElement("a:gs")
        gs.setAttribute("pos", pos_val)
        srgb = dom.createElement("a:srgbClr")
        srgb.setAttribute("val", hex_val)
        gs.appendChild(srgb)
        gs_lst.appendChild(gs)
    grad.appendChild(gs_lst)
    lin = dom.createElement("a:lin")
    lin.setAttribute("ang", str((int(angle_deg) % 360) * 60000))
    lin.setAttribute("scaled", "1")
    grad.appendChild(lin)

    competing_fills = ("a:solidFill", "a:noFill", "a:gradFill", "a:blipFill", "a:pattFill", "a:grpFill")
    post_fill_tags = ("a:ln", "a:effectLst", "a:effectDag", "a:scene3d", "a:sp3d", "a:extLst")
    for ch in list(sp_pr.childNodes):
        if getattr(ch, "nodeType", 0) == 1 and ch.tagName in competing_fills:
            sp_pr.removeChild(ch)
    anchor = None
    for ch in sp_pr.childNodes:
        if getattr(ch, "nodeType", 0) == 1 and ch.tagName in post_fill_tags:
            anchor = ch
            break
    if anchor is not None:
        sp_pr.insertBefore(grad, anchor)
    else:
        sp_pr.appendChild(grad)
    return True


def _inject_bullet_colors_on_shape(dom: Any, sp_el: Any, spec_str: str) -> bool:
    tx_bodies = [ch for ch in sp_el.childNodes if getattr(ch, "nodeType", 0) == 1 and ch.tagName == "p:txBody"]
    if not tx_bodies:
        return False
    paras = [ch for ch in tx_bodies[0].childNodes if getattr(ch, "nodeType", 0) == 1 and ch.tagName == "a:p"]
    modified = False
    for pair in spec_str.split(","):
        if ":" not in pair:
            continue
        idx_s, hex_s = pair.split(":", 1)
        if not (idx_s.isdigit() and HEX6_RE.match(hex_s)):
            continue
        p_idx = int(idx_s)
        if p_idx < 0 or p_idx >= len(paras):
            continue
        p_el = paras[p_idx]
        p_prs = [ch for ch in p_el.childNodes if getattr(ch, "nodeType", 0) == 1 and ch.tagName == "a:pPr"]
        if not p_prs:
            continue
        p_pr = p_prs[0]
        for ch in list(p_pr.childNodes):
            if getattr(ch, "nodeType", 0) == 1 and ch.tagName in ("a:buClr", "a:buClrTx"):
                p_pr.removeChild(ch)
        bu_clr = dom.createElement("a:buClr")
        srgb = dom.createElement("a:srgbClr")
        srgb.setAttribute("val", hex_s.upper())
        bu_clr.appendChild(srgb)
        anchor = None
        for ch in p_pr.childNodes:
            if getattr(ch, "nodeType", 0) == 1 and ch.tagName in (
                "a:buSzTx", "a:buSzPct", "a:buSzPts", "a:buFontTx", "a:buFont",
                "a:buNone", "a:buAutoNum", "a:buChar", "a:buBlip",
                "a:tabLst", "a:defRPr", "a:extLst",
            ):
                anchor = ch
                break
        if anchor is not None:
            p_pr.insertBefore(bu_clr, anchor)
        else:
            p_pr.appendChild(bu_clr)
        modified = True
    return modified


def _inject_cust_geom_on_shape(
    dom: Any,
    sp_el: Any,
    cpath_spec: str,
    no_fill: bool = False,
    no_stroke: bool = False,
) -> bool:
    """Replace placeholder `<a:prstGeom>` with DrawingML `<a:custGeom>` in EMU coordinates."""
    m_cp = CPATH_SPEC_RE.match(cpath_spec)
    if not m_cp:
        return False
    sp_pr_list = [ch for ch in sp_el.childNodes if getattr(ch, "nodeType", 0) == 1 and ch.tagName == "p:spPr"]
    if not sp_pr_list:
        return False
    sp_pr = sp_pr_list[0]
    w_emu, h_emu, body = m_cp.group(1), m_cp.group(2), m_cp.group(3)
    tokens = re.findall(r"[MLCQZ]|-?\d+", body)
    if len(tokens) < 3:
        return False

    cust = dom.createElement("a:custGeom")
    for empty_tag in ("a:avLst", "a:gdLst", "a:ahLst", "a:cxnLst"):
        cust.appendChild(dom.createElement(empty_tag))
    rect_el = dom.createElement("a:rect")
    for attr_k, attr_v in (("l", "l"), ("t", "t"), ("r", "r"), ("b", "b")):
        rect_el.setAttribute(attr_k, attr_v)
    cust.appendChild(rect_el)

    path_lst = dom.createElement("a:pathLst")
    path_el = dom.createElement("a:path")
    path_el.setAttribute("w", w_emu)
    path_el.setAttribute("h", h_emu)
    if no_fill:
        path_el.setAttribute("fill", "none")
    if no_stroke:
        path_el.setAttribute("stroke", "0")

    def _make_pt(xv: str, yv: str) -> Any:
        pt = dom.createElement("a:pt")
        pt.setAttribute("x", str(max(0, int(xv))))
        pt.setAttribute("y", str(max(0, int(yv))))
        return pt

    idx = 0
    emitted = 0
    while idx < len(tokens):
        op = tokens[idx]
        idx += 1
        if op in ("M", "L"):
            if idx + 1 >= len(tokens):
                break
            cmd_el = dom.createElement("a:moveTo" if op == "M" else "a:lnTo")
            cmd_el.appendChild(_make_pt(tokens[idx], tokens[idx + 1]))
            idx += 2
            path_el.appendChild(cmd_el)
            emitted += 1
        elif op == "C":
            if idx + 5 >= len(tokens):
                break
            cmd_el = dom.createElement("a:cubicBezTo")
            cmd_el.appendChild(_make_pt(tokens[idx], tokens[idx + 1]))
            cmd_el.appendChild(_make_pt(tokens[idx + 2], tokens[idx + 3]))
            cmd_el.appendChild(_make_pt(tokens[idx + 4], tokens[idx + 5]))
            idx += 6
            path_el.appendChild(cmd_el)
            emitted += 1
        elif op == "Q":
            if idx + 3 >= len(tokens):
                break
            cmd_el = dom.createElement("a:quadBezTo")
            cmd_el.appendChild(_make_pt(tokens[idx], tokens[idx + 1]))
            cmd_el.appendChild(_make_pt(tokens[idx + 2], tokens[idx + 3]))
            idx += 4
            path_el.appendChild(cmd_el)
            emitted += 1
        elif op == "Z":
            path_el.appendChild(dom.createElement("a:close"))
            emitted += 1
        else:
            return False

    if emitted < 2:
        return False
    path_lst.appendChild(path_el)
    cust.appendChild(path_lst)

    prst_nodes = [ch for ch in sp_pr.childNodes if getattr(ch, "nodeType", 0) == 1 and ch.tagName in ("a:prstGeom", "a:custGeom")]
    if prst_nodes:
        sp_pr.insertBefore(cust, prst_nodes[0])
        for old_g in prst_nodes:
            sp_pr.removeChild(old_g)
    else:
        xfrms = [ch for ch in sp_pr.childNodes if getattr(ch, "nodeType", 0) == 1 and ch.tagName == "a:xfrm"]
        if xfrms and xfrms[0].nextSibling is not None:
            sp_pr.insertBefore(cust, xfrms[0].nextSibling)
        else:
            sp_pr.appendChild(cust)

    fill_tags = ("a:solidFill", "a:noFill", "a:gradFill", "a:blipFill", "a:pattFill", "a:grpFill")
    post_fill_tags = ("a:ln", "a:effectLst", "a:effectDag", "a:scene3d", "a:sp3d", "a:extLst")
    if no_fill:
        for ch in list(sp_pr.childNodes):
            if getattr(ch, "nodeType", 0) == 1 and ch.tagName in fill_tags:
                sp_pr.removeChild(ch)
        nf_el = dom.createElement("a:noFill")
        anchor = next((ch for ch in sp_pr.childNodes if getattr(ch, "nodeType", 0) == 1 and ch.tagName in post_fill_tags), None)
        if anchor is not None:
            sp_pr.insertBefore(nf_el, anchor)
        else:
            sp_pr.appendChild(nf_el)

    if no_stroke:
        for ch in list(sp_pr.childNodes):
            if getattr(ch, "nodeType", 0) == 1 and ch.tagName == "a:ln":
                sp_pr.removeChild(ch)
        ln_el = dom.createElement("a:ln")
        ln_el.appendChild(dom.createElement("a:noFill"))
        post_ln_tags = ("a:effectLst", "a:effectDag", "a:scene3d", "a:sp3d", "a:extLst")
        anchor_ln = next((ch for ch in sp_pr.childNodes if getattr(ch, "nodeType", 0) == 1 and ch.tagName in post_ln_tags), None)
        if anchor_ln is not None:
            sp_pr.insertBefore(ln_el, anchor_ln)
        else:
            sp_pr.appendChild(ln_el)

    return True


def _enforce_nofill_nostroke_on_shape(dom: Any, sp_el: Any, no_fill: bool, no_stroke: bool) -> bool:
    if not (no_fill or no_stroke):
        return False
    sp_pr_list = [ch for ch in sp_el.childNodes if getattr(ch, "nodeType", 0) == 1 and ch.tagName == "p:spPr"]
    if not sp_pr_list:
        return False
    sp_pr = sp_pr_list[0]
    fill_tags = ("a:solidFill", "a:noFill", "a:gradFill", "a:blipFill", "a:pattFill", "a:grpFill")
    post_fill_tags = ("a:ln", "a:effectLst", "a:effectDag", "a:scene3d", "a:sp3d", "a:extLst")
    if no_fill:
        for ch in list(sp_pr.childNodes):
            if getattr(ch, "nodeType", 0) == 1 and ch.tagName in fill_tags:
                sp_pr.removeChild(ch)
        nf_el = dom.createElement("a:noFill")
        anchor = next((ch for ch in sp_pr.childNodes if getattr(ch, "nodeType", 0) == 1 and ch.tagName in post_fill_tags), None)
        if anchor is not None:
            sp_pr.insertBefore(nf_el, anchor)
        else:
            sp_pr.appendChild(nf_el)
    if no_stroke:
        for ch in list(sp_pr.childNodes):
            if getattr(ch, "nodeType", 0) == 1 and ch.tagName == "a:ln":
                sp_pr.removeChild(ch)
        ln_el = dom.createElement("a:ln")
        ln_el.appendChild(dom.createElement("a:noFill"))
        post_ln_tags = ("a:effectLst", "a:effectDag", "a:scene3d", "a:sp3d", "a:extLst")
        anchor_ln = next((ch for ch in sp_pr.childNodes if getattr(ch, "nodeType", 0) == 1 and ch.tagName in post_ln_tags), None)
        if anchor_ln is not None:
            sp_pr.insertBefore(ln_el, anchor_ln)
        else:
            sp_pr.appendChild(ln_el)
    return True


def _parse_shape_directives(raw_name: str) -> tuple[dict[str, str], str]:
    """Parse `wsmeta_k=v;k2=v2__CleanName` or legacy `wsgrp_<gid>__CleanName` directives."""
    m_meta = WSMETA_RE.match(raw_name)
    if m_meta:
        directives: dict[str, str] = {}
        for token in m_meta.group(1).split(";"):
            if "=" in token:
                k, v = token.split("=", 1)
                directives[k.strip()] = v.strip()
        return directives, (m_meta.group(2) or "Item")
    m_grp = WSGRP_RE.match(raw_name)
    if m_grp:
        return {"grp": m_grp.group(1)}, (m_grp.group(2) or "Item")
    return {}, raw_name


def group_tagged_slide_shapes(dom: Any) -> bool:
    """Apply `wsmeta_` (`grad`, `buclr`, `grp`) and `wsgrp_` directives, wrapping contiguous grouped shapes into `<p:grpSp>`."""
    sp_trees = dom.getElementsByTagName("p:spTree")
    if not sp_trees:
        return False
    sp_tree = sp_trees[0]

    max_id = 100
    for cnv in dom.getElementsByTagName("p:cNvPr"):
        try:
            max_id = max(max_id, int(cnv.getAttribute("id") or "0"))
        except ValueError:
            pass

    direct_elements = [ch for ch in sp_tree.childNodes if getattr(ch, "nodeType", 0) == 1]
    groups_by_id: dict[str, list[Any]] = {}
    mutated = False

    for ch in direct_elements:
        gid: str | None = None
        if ch.tagName in ("p:sp", "p:pic", "p:cxnSp"):
            cnv = _find_cnvpr(ch)
            if cnv is not None:
                raw_name = cnv.getAttribute("name") or ""
                directives, clean_name = _parse_shape_directives(raw_name)
                if directives:
                    cnv.setAttribute("name", clean_name)
                    mutated = True
                    if ch.tagName == "p:sp":
                        nf_flag = directives.get("nofill") == "1"
                        ns_flag = directives.get("nostroke") == "1"
                        if "cpath" in directives:
                            _inject_cust_geom_on_shape(
                                dom,
                                ch,
                                directives["cpath"],
                                no_fill=nf_flag,
                                no_stroke=ns_flag,
                            )
                        elif nf_flag or ns_flag:
                            _enforce_nofill_nostroke_on_shape(dom, ch, nf_flag, ns_flag)
                        if "grad" in directives:
                            gm = GRAD_SPEC_RE.match(directives["grad"])
                            if gm:
                                _inject_grad_fill_on_shape(dom, ch, gm.group(1), gm.group(2), int(gm.group(3)))
                        if "buclr" in directives:
                            _inject_bullet_colors_on_shape(dom, ch, directives["buclr"])
                    gid = directives.get("grp")
        if gid is not None:
            groups_by_id.setdefault(gid, []).append(ch)

    if not mutated and not groups_by_id:
        return False

    for gid, members in groups_by_id.items():
        if len(members) < 2:
            continue
        boxes = [b for b in (_read_xfrm_box(m) for m in members) if b is not None]
        if not boxes:
            continue
        gx = min(b[0] for b in boxes)
        gy = min(b[1] for b in boxes)
        gcx = max(1, max(b[0] + b[2] for b in boxes) - gx)
        gcy = max(1, max(b[1] + b[3] for b in boxes) - gy)

        max_id += 1
        grp = dom.createElement("p:grpSp")

        nv_grp = dom.createElement("p:nvGrpSpPr")
        cnv_pr = dom.createElement("p:cNvPr")
        cnv_pr.setAttribute("id", str(max_id))
        cnv_pr.setAttribute("name", f"CardGroup {gid}")
        nv_grp.appendChild(cnv_pr)
        nv_grp.appendChild(dom.createElement("p:cNvGrpSpPr"))
        nv_grp.appendChild(dom.createElement("p:nvPr"))
        grp.appendChild(nv_grp)

        grp_pr = dom.createElement("p:grpSpPr")
        xfrm = dom.createElement("a:xfrm")
        for tag, xv, yv in (("a:off", gx, gy), ("a:ext", gcx, gcy), ("a:chOff", gx, gy), ("a:chExt", gcx, gcy)):
            node = dom.createElement(tag)
            if tag.lower().endswith("off"):
                node.setAttribute("x", str(xv))
                node.setAttribute("y", str(yv))
            else:
                node.setAttribute("cx", str(xv))
                node.setAttribute("cy", str(yv))
            xfrm.appendChild(node)
        grp_pr.appendChild(xfrm)
        grp.appendChild(grp_pr)

        sp_tree.insertBefore(grp, members[0])
        for m in members:
            sp_tree.removeChild(m)
            grp.appendChild(m)

    return True


def _postprocess_waterfall_charts(real_tmp: str) -> None:
    """Turn `_base_pos` / `_base_neg` stacked waterfall helper series into true `<a:noFill/>` transparent bases."""
    charts_dir = os.path.join(real_tmp, "ppt", "charts")
    if not os.path.isdir(charts_dir):
        return
    for fname in sorted(os.listdir(charts_dir)):
        if not (fname.startswith("chart") and fname.lower().endswith(".xml")):
            continue
        c_path = os.path.join(charts_dir, fname)
        with open(c_path, "rb") as cf:
            c_raw = cf.read()
        if b"_base_" not in c_raw:
            continue
        c_dom = parse_safe_ooxml_xml(c_raw, f"ppt/charts/{fname}")
        changed = False
        for ser_el in c_dom.getElementsByTagName("c:ser"):
            tx_vals = [
                (v.firstChild.nodeValue or "")
                for tx in ser_el.getElementsByTagName("c:tx")
                for v in tx.getElementsByTagName("c:v")
                if v.firstChild
            ]
            is_base = any(t.startswith("_base_") for t in tx_vals)
            # Prevent PowerPoint from auto-inverting negative waterfall series fills
            if not ser_el.getElementsByTagName("c:invertIfNegative"):
                inv_el = c_dom.createElement("c:invertIfNegative")
                inv_el.setAttribute("val", "0")
                ser_el.appendChild(inv_el)
                changed = True
            if not is_base:
                continue
            for old_sp in [ch for ch in ser_el.childNodes if getattr(ch, "nodeType", 0) == 1 and ch.tagName == "c:spPr"]:
                ser_el.removeChild(old_sp)
            sp_pr = c_dom.createElement("c:spPr")
            sp_pr.appendChild(c_dom.createElement("a:noFill"))
            ln_el = c_dom.createElement("a:ln")
            ln_el.appendChild(c_dom.createElement("a:noFill"))
            sp_pr.appendChild(ln_el)
            ser_el.appendChild(sp_pr)
            changed = True
        if changed:
            with open(c_path, "wb") as cf:
                cf.write(c_dom.toxml(encoding="utf-8"))


def _process_slides_and_guard_srgb(real_tmp: str) -> None:
    _postprocess_waterfall_charts(real_tmp)
    slides_dir = os.path.join(real_tmp, "ppt", "slides")
    if os.path.isdir(slides_dir):
        for fname in sorted(os.listdir(slides_dir)):
            if not (fname.startswith("slide") and fname.lower().endswith(".xml")):
                continue
            s_path = os.path.join(slides_dir, fname)
            with open(s_path, "rb") as sf:
                s_raw = sf.read()
            if b"wsgrp_" in s_raw or b"wsmeta_" in s_raw:
                s_dom = parse_safe_ooxml_xml(s_raw, f"ppt/slides/{fname}")
                if group_tagged_slide_shapes(s_dom):
                    with open(s_path, "wb") as sf:
                        sf.write(s_dom.toxml(encoding="utf-8"))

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


def _read_grp_xfrm(grp_el: Any) -> tuple[int, int, int, int, int, int, int, int] | None:
    pr_list = [ch for ch in grp_el.childNodes if getattr(ch, "nodeType", 0) == 1 and ch.tagName == "p:grpSpPr"]
    if not pr_list:
        return None
    xfrm_list = pr_list[0].getElementsByTagName("a:xfrm")
    if not xfrm_list:
        return None
    xf = xfrm_list[0]
    offs = xf.getElementsByTagName("a:off")
    exts = xf.getElementsByTagName("a:ext")
    choffs = xf.getElementsByTagName("a:chOff")
    chexts = xf.getElementsByTagName("a:chExt")
    if not offs or not exts:
        return None
    try:
        gx = int(offs[0].getAttribute("x") or "0")
        gy = int(offs[0].getAttribute("y") or "0")
        gcx = int(exts[0].getAttribute("cx") or "0")
        gcy = int(exts[0].getAttribute("cy") or "0")
        chx = int(choffs[0].getAttribute("x") or "0") if choffs else gx
        chy = int(choffs[0].getAttribute("y") or "0") if choffs else gy
        chcx = int(chexts[0].getAttribute("cx") or "0") if chexts else gcx
        chcy = int(chexts[0].getAttribute("cy") or "0") if chexts else gcy
        return (gx, gy, gcx, gcy, chx, chy, chcx, chcy)
    except ValueError:
        return None


def _collect_transformed_text_boxes(
    container: Any,
    ox: float = 0.0,
    oy: float = 0.0,
    sx: float = 1.0,
    sy: float = 1.0,
    out: list[tuple[int, int, int, int, str, bool]] | None = None,
) -> list[tuple[int, int, int, int, str, bool]]:
    if out is None:
        out = []
    for ch in container.childNodes:
        if getattr(ch, "nodeType", 0) != 1:
            continue
        if ch.tagName == "p:grpSp":
            gxf = _read_grp_xfrm(ch)
            if gxf and gxf[6] > 0 and gxf[7] > 0:
                gx, gy, gcx, gcy, chx, chy, chcx, chcy = gxf
                rx = gcx / chcx
                ry = gcy / chcy
                nox = ox + (gx - chx * rx) * sx
                noy = oy + (gy - chy * ry) * sy
                _collect_transformed_text_boxes(ch, nox, noy, sx * rx, sy * ry, out)
            else:
                _collect_transformed_text_boxes(ch, ox, oy, sx, sy, out)
        elif ch.tagName == "p:sp":
            t_txt = "".join(
                (tn.firstChild.nodeValue or "") for tn in ch.getElementsByTagName("a:t") if tn.firstChild
            ).strip()
            if not t_txt:
                continue
            box = _read_xfrm_box(ch)
            if not box or box[2] <= 0 or box[3] <= 0:
                continue
            sp_pr_list = [c for c in ch.childNodes if getattr(c, "nodeType", 0) == 1 and c.tagName == "p:spPr"]
            has_fill = False
            if sp_pr_list:
                has_fill = any(
                    getattr(c, "nodeType", 0) == 1 and c.tagName in ("a:solidFill", "a:gradFill")
                    for c in sp_pr_list[0].childNodes
                )
            tx = int(round(ox + box[0] * sx))
            ty = int(round(oy + box[1] * sy))
            tw = int(round(box[2] * sx))
            th = int(round(box[3] * sy))
            out.append((tx, ty, max(1, tw), max(1, th), t_txt[:24], has_fill))
    return out


def lint_pptx_ooxml(pptx_path: Path | str) -> dict[str, Any]:
    """Post-export static OOXML geometry & media linter (detects text collisions, micro-shape sprawl, and oversized media)."""
    abs_pptx = Path(pptx_path).resolve()
    warnings: list[str] = []
    total_media_bytes = 0
    slide_count = 0

    with zipfile.ZipFile(abs_pptx, "r") as zf:
        for info in zf.infolist():
            if info.filename.startswith("ppt/media/"):
                total_media_bytes += info.file_size
                if info.file_size > 1_500_000:
                    warnings.append(
                        f"[MEDIA-SIZE] {info.filename} is {info.file_size:,}B (>1.5MB) -> Fix: crop active ROI or JPEG-compress opaque rasters."
                    )

        slide_names = sorted(
            [n for n in zf.namelist() if re.match(r"^ppt/slides/slide\d+\.xml$", n)],
            key=lambda s: int(re.search(r"(\d+)", s).group(1)),  # type: ignore[union-attr]
        )
        slide_count = len(slide_names)

        for s_idx, s_name in enumerate(slide_names, 1):
            dom = parse_safe_ooxml_xml(zf.read(s_name), s_name)
            sp_trees = dom.getElementsByTagName("p:spTree")
            if not sp_trees:
                continue
            sp_tree = sp_trees[0]

            # 1. Check ungrouped micro-shapes on root spTree
            tiny_ungrouped = 0
            for ch in sp_tree.childNodes:
                if getattr(ch, "nodeType", 0) != 1 or ch.tagName != "p:sp":
                    continue
                t_txt = "".join(
                    (tn.firstChild.nodeValue or "") for tn in ch.getElementsByTagName("a:t") if tn.firstChild
                ).strip()
                if t_txt:
                    continue
                box = _read_xfrm_box(ch)
                if box and box[2] <= 160000 and box[3] <= 160000:
                    tiny_ungrouped += 1
            if tiny_ungrouped > 20:
                warnings.append(
                    f"[MICRO-SPRAWL] Slide {s_idx} has {tiny_ungrouped} ungrouped tiny shapes (<=25px) -> Fix: cluster into <p:grpSp>."
                )

            # 2. Check text-vs-text AABB collisions (including unfilled-over-filled text and <p:grpSp> transforms)
            text_boxes = _collect_transformed_text_boxes(sp_tree)

            for i in range(len(text_boxes)):
                x1, y1, w1, h1, t1, _f1 = text_boxes[i]
                for j in range(i + 1, len(text_boxes)):
                    x2, y2, w2, h2, t2, _f2 = text_boxes[j]
                    ix = min(x1 + w1, x2 + w2) - max(x1, x2)
                    iy = min(y1 + h1, y2 + h2) - max(y1, y2)
                    if ix <= 25400 or iy <= 25400:  # ignore <= 4px grazing touch
                        continue
                    inter = ix * iy
                    min_area = max(1, min(w1 * h1, w2 * h2))
                    if inter / min_area > 0.38:
                        warnings.append(
                            f"[TEXT-COLLISION] Slide {s_idx}: {t1!r} overlaps {t2!r} ({inter / min_area:.0%})"
                        )

    return {
        "slides": slide_count,
        "total_media_bytes": total_media_bytes,
        "warnings": warnings,
        "clean": len(warnings) == 0,
    }


def _write_archive_atomically(real_tmp: str, abs_pptx: Path) -> None:
    fd, tmp_name = tempfile.mkstemp(dir=str(abs_pptx.parent), prefix=abs_pptx.stem + ".", suffix=".tmp.pptx")
    os.close(fd)
    try:
        with zipfile.ZipFile(tmp_name, "w") as zout:
            for folder, _, files in os.walk(real_tmp):
                for file in sorted(files):
                    full_p = os.path.join(folder, file)
                    rel_p = os.path.relpath(full_p, real_tmp).replace(os.sep, "/")
                    compress = zipfile.ZIP_STORED if Path(file).suffix.lower() in STORED_SUFFIXES else zipfile.ZIP_DEFLATED
                    zout.write(full_p, rel_p, compress_type=compress)
        os.replace(tmp_name, str(abs_pptx))
    except BaseException:
        try:
            if os.path.exists(tmp_name):
                os.unlink(tmp_name)
        except OSError:
            pass
        raise


def _update_slide_master_clrmap(real_tmp: str, is_dark: bool) -> None:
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


def apply_ooxml_postprocess(
    pptx_path: Path | str,
    ea_font: str = "Microsoft YaHei",
    latin_font: str = "Arial",
    theme_colors: dict[str, str] | None = None,
    theme_name: str | None = None,
    is_dark: bool = False,
) -> Path:
    """Apply `<a:ea>` font binding, optional auto-extracted brand palette, `wsmeta_` (`gradFill`/`buClr`/`grpSp`), and `<a:srgbClr>` guard."""
    abs_pptx = Path(pptx_path).resolve()
    if not abs_pptx.is_file():
        raise FileNotFoundError(f"PPTX file not found: {abs_pptx}")

    ea_font = _sanitize_xml_text(ea_font) or "Microsoft YaHei"
    latin_font = _sanitize_xml_text(latin_font) or "Arial"
    clean_theme_name = _sanitize_xml_text(theme_name) if theme_name else None

    normalized_palette: dict[str, str] | None = None
    if theme_colors:
        normalized_palette = validate_theme_dict({"colors": theme_colors})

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
        if os.path.isfile(theme_xml_path):
            with open(theme_xml_path, "rb") as f:
                dom = parse_safe_ooxml_xml(f.read(), "ppt/theme/theme1.xml")
            if clean_theme_name:
                dom.documentElement.setAttribute("name", clean_theme_name)
            if normalized_palette:
                clr_schemes = dom.getElementsByTagName("a:clrScheme")
                if clr_schemes:
                    cs = clr_schemes[0]
                    if clean_theme_name:
                        cs.setAttribute("name", clean_theme_name)
                    for slot in SLOT_ORDER:
                        nodes = cs.getElementsByTagName("a:" + slot)
                        if not nodes:
                            continue
                        slot_el = nodes[0]
                        while slot_el.firstChild:
                            slot_el.removeChild(slot_el.firstChild)
                        srgb = dom.createElement("a:srgbClr")
                        srgb.setAttribute("val", normalized_palette[slot])
                        slot_el.appendChild(srgb)
            font_schemes = dom.getElementsByTagName("a:fontScheme")
            if font_schemes:
                fs_el = font_schemes[0]
                for tag_name in ("a:majorFont", "a:minorFont"):
                    grp = fs_el.getElementsByTagName(tag_name)
                    if grp:
                        _update_font_group(dom, grp[0], latin_font, ea_font)
            with open(theme_xml_path, "wb") as f:
                f.write(dom.toxml(encoding="utf-8"))

        _update_slide_master_clrmap(real_tmp, is_dark)
        _process_slides_and_guard_srgb(real_tmp)
        _write_archive_atomically(real_tmp, abs_pptx)

    return abs_pptx


def apply_ooxml_theme(pptx_path: Path | str, theme: dict[str, Any]) -> Path:
    """Safely inject OOXML color scheme, font scheme, and slideMaster clrMap into a `.pptx` file."""
    abs_pptx = Path(pptx_path).resolve()
    if not abs_pptx.is_file():
        raise FileNotFoundError(f"PPTX file not found: {abs_pptx}")

    colors = validate_theme_dict(theme)
    theme_name = _sanitize_xml_text(theme.get("name") or "WebSlideTheme") or "WebSlideTheme"
    head_font = _sanitize_xml_text(theme.get("headFontFace") or "Cambria") or "Cambria"
    body_font = _sanitize_xml_text(theme.get("bodyFontFace") or "Calibri") or "Calibri"
    ea_font = _sanitize_xml_text(theme.get("eaFontFace") or "Microsoft YaHei") or "Microsoft YaHei"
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

        _update_slide_master_clrmap(real_tmp, is_dark)
        _process_slides_and_guard_srgb(real_tmp)
        _write_archive_atomically(real_tmp, abs_pptx)

    return abs_pptx


def _configure_utf8_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        reconf = getattr(stream, "reconfigure", None)
        if callable(reconf):
            try:
                reconf(encoding="utf-8")
            except Exception:
                pass


def main() -> None:
    _configure_utf8_stdio()
    if len(sys.argv) >= 3 and sys.argv[1] == "--lint":
        report = lint_pptx_ooxml(Path(sys.argv[2]))
        print(json.dumps(report, ensure_ascii=False, indent=2))
        sys.exit(0 if report["clean"] else 2)
    if len(sys.argv) < 3:
        print("Usage: python _ooxml_theme.py <deck.pptx> <theme_json_or_file> | --lint <deck.pptx>", file=sys.stderr)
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
