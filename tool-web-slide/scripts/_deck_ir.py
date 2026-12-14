#!/usr/bin/env python3
"""
Canonical Declarative DeckIR v4.1 Compiler for tool-web-slide.

Provides a single declarative source-of-truth IR that compiles in parallel to:
1. `ir_to_html_slides(ir)` -> MWG 1.0 compliant `<section class="slide">` fragments (12 block kinds, Ghost wireframes, `dataRef` lineage)
2. `ir_to_pptx_payload(ir, theme_spec)` -> Direct native PPTX payload (`pptx_render.js`) with native `<c:chart>` and vector SVG projection
"""

from __future__ import annotations
import base64
import copy
import json
import math
from pathlib import Path
import re
import sys
import xml.etree.ElementTree as ET
from typing import Any

SKILL_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))
import _deck_evidence  # noqa: E402
import svg_charts  # noqa: E402

SLIDE_ID_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
VALID_BLOCK_KINDS = {
    "kpi",
    "cards",
    "table",
    "scorecard_table",
    "chart",
    "text",
    "media",
    "callout",
    "bento",
    "tabs",
    "from_to",
    "equation",
}
VALID_SLIDE_STATUSES = {"ghost", "drafted", "filled"}
VALID_BENTO_SPANS = {"4x2", "5x2", "6x2", "6x1", "4x1", "3x1", "8x1"}


def is_deck_ir(obj: Any) -> bool:
    if not isinstance(obj, dict):
        return False
    ver = str(obj.get("schemaVersion") or "")
    if ver.startswith("4."):
        return True
    if any(k in obj for k in ("dataPoints", "storyline", "decisionAudit", "compile")):
        return True
    slides = obj.get("slides")
    if isinstance(slides, list):
        return any(
            isinstance(sl, dict) and (isinstance(sl.get("blocks"), list) or sl.get("status") in VALID_SLIDE_STATUSES or sl.get("role") == "exec-summary")
            for sl in slides
        )
    return False


def resolve_ir_includes(
    node: Any,
    base_dir: Path,
    allowed_root: Path | None = None,
    _seen: frozenset[Path] | None = None,
) -> Any:
    """Recursively resolve `{"$include": "rel/path.json"}` shards within `allowed_root`."""
    root = (allowed_root or base_dir).resolve()
    visited = _seen or frozenset()

    if isinstance(node, dict):
        if "$include" in node:
            rel = str(node["$include"] or "").strip()
            if not rel:
                raise ValueError("Empty '$include' path in modular DeckIR.")
            cand = (base_dir / rel).resolve()
            if not cand.is_relative_to(root):
                raise ValueError(f"Blocked DeckIR '$include' path traversal outside {root}: {rel!r}")
            if cand in visited:
                raise ValueError(f"Circular '$include' dependency detected at {cand}")
            if not cand.is_file():
                raise FileNotFoundError(f"Included DeckIR shard not found: {cand}")
            loaded = json.loads(cand.read_text(encoding="utf-8-sig"))
            resolved_inc = resolve_ir_includes(loaded, cand.parent, root, visited | {cand})
            extra_keys = {k: v for k, v in node.items() if k != "$include"}
            if extra_keys and isinstance(resolved_inc, dict):
                merged = dict(resolved_inc)
                for ek, ev in extra_keys.items():
                    merged[ek] = resolve_ir_includes(ev, base_dir, root, visited)
                return merged
            return resolved_inc
        return {k: resolve_ir_includes(v, base_dir, root, visited) for k, v in node.items()}

    if isinstance(node, list):
        out_list: list[Any] = []
        for item in node:
            is_inc = isinstance(item, dict) and "$include" in item and len(item) == 1
            resolved_item = resolve_ir_includes(item, base_dir, root, visited)
            if is_inc and isinstance(resolved_item, list):
                out_list.extend(resolved_item)
            else:
                out_list.append(resolved_item)
        return out_list

    return node


def load_deck_ir_file(path: Path, allowed_root: Path | None = None) -> dict[str, Any]:
    """Load a DeckIR or JSON spec file and expand any modular `$include` shards safely."""
    resolved_path = path.resolve()
    root = (allowed_root or resolved_path.parent).resolve()
    if not resolved_path.is_relative_to(root):
        raise ValueError(f"Blocked DeckIR path outside {root}: {path}")
    raw = json.loads(resolved_path.read_text(encoding="utf-8-sig"))
    expanded = resolve_ir_includes(raw, resolved_path.parent, root, frozenset({resolved_path}))
    if not isinstance(expanded, dict):
        raise ValueError(f"DeckIR root in {path} must resolve to a JSON object.")
    return expanded


_BLOCK_OVERFLOW_CAPS: dict[str, tuple[str, int]] = {
    "table": ("rows", 7),
    "scorecard_table": ("rows", 7),
    "cards": ("items", 8),
    "from_to": ("rows", 6),
    "bento": ("items", 12),
}


def _propagate_continuation_ids(obj: Any, expansion_map: dict[str, list[str]]) -> None:
    """Propagate auto-split continuation slide IDs into `slideIds` arrays across storyline/compile/decisionAudit."""
    if not expansion_map:
        return
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k == "slideIds" and isinstance(v, list):
                new_ids: list[str] = []
                for sid in v:
                    s_str = str(sid)
                    new_ids.append(s_str)
                    for cont_id in expansion_map.get(s_str, []):
                        if cont_id not in new_ids and cont_id not in v:
                            new_ids.append(cont_id)
                obj[k] = new_ids
            else:
                _propagate_continuation_ids(v, expansion_map)
    elif isinstance(obj, list):
        for it in obj:
            _propagate_continuation_ids(it, expansion_map)


def expand_ir_pagination_and_storyline(ir: dict[str, Any]) -> dict[str, Any]:
    """Deterministically materialize `exec-summary` slides and split overflowing blocks into continuation slides."""
    if not isinstance(ir, dict) or ir.get("_expanded_v42"):
        return ir
    out = copy.deepcopy(ir)
    slides_in = [sl for sl in (out.get("slides") or []) if isinstance(sl, dict)]
    storyline = out.get("storyline") if isinstance(out.get("storyline"), dict) else None

    # 1) Auto-insert exec-summary slide when storyline.autoExecSummary is true
    if storyline and storyline.get("autoExecSummary") and not any(sl.get("role") == "exec-summary" for sl in slides_in):
        gov_thought = str(storyline.get("governingThought") or out.get("title") or "核心战略结论总览")
        exec_claims = [str(it.get("claim", "")) for it in (storyline.get("execSummary") or []) if isinstance(it, dict) and it.get("claim")]
        auto_sl: dict[str, Any] = {
            "id": "exec-summary",
            "layout": "exec-summary",
            "role": "exec-summary",
            "eyebrow": "EXECUTIVE SUMMARY · 核心结论总览",
            "title": gov_thought,
            "time": "01:30",
            "evidence": "none",
            "notes": "执行摘要口述主线：" + ("；".join(exec_claims) if exec_claims else gov_thought),
            "blocks": [],
        }
        insert_pos = 1 if (slides_in and slides_in[0].get("role") == "cover") else 0
        slides_in.insert(insert_pos, auto_sl)

    # 2) Split overflowing data blocks into lossless continuation slides (zero silent data truncation)
    expanded_slides: list[dict[str, Any]] = []
    expansion_map: dict[str, list[str]] = {}
    existing_ids = {str(s.get("id") or "") for s in slides_in}

    for sl in slides_in:
        blocks = list(sl.get("blocks") or [])
        target_b_idx = -1
        list_key = ""
        cap = 0
        seq_items: list[Any] = []

        for bi, blk in enumerate(blocks):
            if not isinstance(blk, dict):
                continue
            bk = str(blk.get("kind") or "")
            if bk in _BLOCK_OVERFLOW_CAPS:
                lk, cp = _BLOCK_OVERFLOW_CAPS[bk]
                cand_seq = list(blk.get(lk) or [])
                if len(cand_seq) > cp:
                    target_b_idx, list_key, cap, seq_items = bi, lk, cp, cand_seq
                    break
            elif bk == "chart" and isinstance(blk.get("spec"), dict):
                cspec = blk["spec"]
                if cspec.get("type") in ("bar_table", "dumbbell_gap"):
                    cand_rows = list(cspec.get("rows") or [])
                    if len(cand_rows) > 8:
                        target_b_idx, list_key, cap, seq_items = bi, "_chart_rows", 8, cand_rows
                        break

        if target_b_idx < 0:
            expanded_slides.append(sl)
            continue

        total_parts = (len(seq_items) + cap - 1) // cap
        orig_sid = str(sl.get("id") or "slide")
        orig_title = str(sl.get("title") or "")
        cont_ids: list[str] = []

        for p_idx in range(total_parts):
            chunk = seq_items[p_idx * cap : (p_idx + 1) * cap]
            sl_copy = copy.deepcopy(sl)
            sl_copy["part"] = f"{p_idx + 1}/{total_parts}"
            new_blk = copy.deepcopy(blocks[target_b_idx])
            if list_key == "_chart_rows":
                new_blk["spec"]["rows"] = chunk
            else:
                new_blk[list_key] = chunk

            if p_idx == 0:
                new_blocks = list(blocks)
                new_blocks[target_b_idx] = new_blk
                sl_copy["blocks"] = new_blocks
                if f"1/{total_parts}" not in orig_title:
                    sl_copy["title"] = f"{orig_title}（1/{total_parts}）"
            else:
                cand_id = f"{orig_sid}-cont-{p_idx + 1}"
                while cand_id in existing_ids:
                    cand_id = f"{cand_id}-x"
                existing_ids.add(cand_id)
                cont_ids.append(cand_id)
                sl_copy["id"] = cand_id
                sl_copy["originSlideId"] = orig_sid
                sl_copy["title"] = f"{orig_title}（续 {p_idx + 1}/{total_parts}）"
                # Give continuation table/cards full stage width if original was 2-col split
                if len(blocks) > 1 and sl_copy.get("layout") in ("split", "comparison", "biostat-split", "kpi-scene"):
                    sl_copy["layout"] = "table1-scorecard" if new_blk.get("kind") in ("table", "scorecard_table") else "bento-grid"
                sl_copy["blocks"] = [new_blk]
            expanded_slides.append(sl_copy)

        if cont_ids:
            expansion_map[orig_sid] = cont_ids

    out["slides"] = expanded_slides
    if expansion_map:
        for gkey in ("storyline", "compile", "decisionAudit"):
            if out.get(gkey):
                _propagate_continuation_ids(out[gkey], expansion_map)

    # 3) Populate empty `exec-summary` slide blocks from `storyline` with accurate post-expansion page indices
    page_of_sid = {str(s.get("id") or ""): i for i, s in enumerate(expanded_slides, start=1)}
    for sl in expanded_slides:
        if sl.get("role") == "exec-summary" and not sl.get("blocks") and storyline:
            exec_items = [it for it in (storyline.get("execSummary") or []) if isinstance(it, dict)]
            sec_labels = {
                str(sc.get("id")): str(sc.get("label"))
                for sc in (storyline.get("sections") or [])
                if isinstance(sc, dict) and sc.get("id") and sc.get("label")
            }
            cards_items: list[dict[str, Any]] = []
            for idx_e, eit in enumerate(exec_items, start=1):
                sids_e = [str(x) for x in (eit.get("slideIds") or []) if str(x) in page_of_sid]
                p_nums = sorted(page_of_sid[x] for x in sids_e)
                if not p_nums:
                    p_badge = ""
                elif len(p_nums) == 1:
                    p_badge = f"P{p_nums[0]:02d}"
                else:
                    p_badge = f"P{p_nums[0]:02d}–P{p_nums[-1]:02d}"
                sec_key = str(eit.get("sectionId") or eit.get("id") or f"0{idx_e}")
                hdr_lbl = sec_labels.get(sec_key, f"0{idx_e} · {sec_key.upper()}")
                title_card = f"{hdr_lbl} ({p_badge})" if p_badge else hdr_lbl
                cards_items.append({
                    "title": title_card,
                    "body": str(eit.get("claim") or ""),
                    "highlight": idx_e == 1,
                })
            gov_t = str(storyline.get("governingThought") or "")
            synth_blocks: list[dict[str, Any]] = []
            if gov_t and gov_t != str(sl.get("title") or ""):
                synth_blocks.append({"kind": "callout", "text": f"核心总论断：{gov_t}"})
            if cards_items:
                synth_blocks.append({
                    "kind": "cards",
                    "columns": min(3, max(1, len(cards_items))),
                    "items": cards_items,
                })
            sl["blocks"] = synth_blocks

    out["_expanded_v42"] = True
    return out


def _extract_deck_sections(ir: dict[str, Any]) -> tuple[list[tuple[str, str]], dict[str, str]]:
    """Return `(ordered_sections[(sec_id, label)], slide_id_to_sec_id)` for breadcrumb progress tracking."""
    storyline = ir.get("storyline") if isinstance(ir.get("storyline"), dict) else {}
    slides = [s for s in (ir.get("slides") or []) if isinstance(s, dict)]

    sections: list[tuple[str, str]] = []
    seen_sec: set[str] = set()
    sid_to_sec: dict[str, str] = {}

    for sc in storyline.get("sections") or []:
        if isinstance(sc, dict) and sc.get("id") and sc.get("label"):
            sc_id = str(sc["id"])
            if sc_id not in seen_sec:
                sections.append((sc_id, str(sc["label"])))
                seen_sec.add(sc_id)

    for idx_e, eit in enumerate(storyline.get("execSummary") or [], start=1):
        if not isinstance(eit, dict):
            continue
        sc_id = str(eit.get("sectionId") or eit.get("id") or f"sec-{idx_e}")
        if sc_id not in seen_sec and not storyline.get("sections"):
            lbl = str(eit.get("sectionId") or f"{idx_e:02d}")
            sections.append((sc_id, lbl))
            seen_sec.add(sc_id)
        for s_ref in eit.get("slideIds") or []:
            sid_to_sec.setdefault(str(s_ref), sc_id)

    cur_sec_id = ""
    sec_counter = 0
    for sl in slides:
        sid = str(sl.get("id") or "")
        explicit_sec = str(sl.get("sectionId") or "").strip()
        if sl.get("role") == "section":
            sec_counter += 1
            sc_id = explicit_sec or sid or f"sec-{sec_counter}"
            cur_sec_id = sc_id
            if sc_id not in seen_sec:
                raw_lbl = str(sl.get("eyebrow") or sl.get("chapter") or sl.get("title") or f"{sec_counter:02d}")
                short_lbl = raw_lbl[:14]
                sections.append((sc_id, short_lbl))
                seen_sec.add(sc_id)
        if explicit_sec:
            sid_to_sec[sid] = explicit_sec
            if explicit_sec not in seen_sec:
                sections.append((explicit_sec, explicit_sec))
                seen_sec.add(explicit_sec)
        elif cur_sec_id and sid not in sid_to_sec:
            sid_to_sec[sid] = cur_sec_id

    return sections[:6], sid_to_sec


def _render_section_tracker_html(sections: list[tuple[str, str]], active_sec_id: str) -> str:
    if len(sections) < 2 or not active_sec_id:
        return ""
    pills: list[str] = []
    for sc_id, sc_lbl in sections:
        is_cur = sc_id == active_sec_id
        cls = "c-tracker-pill is-current" if is_cur else "c-tracker-pill"
        aria = ' aria-current="step"' if is_cur else ""
        pills.append(f'<span class="{cls}"{aria}>{svg_charts.esc(sc_lbl)}</span>')
    return f'<nav class="c-section-tracker" aria-label="章节进度">{"".join(pills)}</nav>'


def _load_valid_layouts() -> set[str]:
    lf = SKILL_ROOT / "references" / "layouts.json"
    data = json.loads(lf.read_text(encoding="utf-8-sig"))
    return {item["id"] for item in data.get("layouts", []) if "id" in item}


def validate_deck_ir(ir: dict[str, Any]) -> list[str]:
    errs: list[str] = []
    if not isinstance(ir, dict):
        return ["DeckIR root must be a JSON object."]
    if not ir.get("title"):
        errs.append("Missing required root field 'title'.")
    slides = ir.get("slides")
    if not isinstance(slides, list) or not slides:
        errs.append("Root field 'slides' must be a non-empty list.")
        return errs

    try:
        import jsonschema  # type: ignore
        schema_path = SKILL_ROOT / "references" / "deck-ir.schema.json"
        if schema_path.is_file():
            schema_obj = json.loads(schema_path.read_text(encoding="utf-8-sig"))
            validator = jsonschema.Draft202012Validator(schema_obj)
            for e in sorted(validator.iter_errors(ir), key=lambda err: [str(p) for p in err.path]):
                loc = ".".join(str(p) for p in e.path) or "root"
                errs.append(f"Schema error at {loc}: {e.message}")
    except ImportError:
        pass

    valid_layouts = _load_valid_layouts()
    seen_ids: set[str] = set()
    for idx, sl in enumerate(slides, start=1):
        if not isinstance(sl, dict):
            errs.append(f"Slide {idx} must be a dict.")
            continue
        sid = str(sl.get("id") or "")
        if not sid or not SLIDE_ID_RE.match(sid):
            errs.append(f"Slide {idx} invalid or missing kebab-case 'id': {sid!r}")
        elif sid in seen_ids:
            errs.append(f"Duplicate slide 'id': {sid!r}")
        seen_ids.add(sid)

        lyt = str(sl.get("layout") or ("hero" if sl.get("role") in ("cover", "closing") else "split"))
        if lyt not in valid_layouts:
            errs.append(f"Slide {idx} ({sid}) unregistered layout={lyt!r}")
        if not sl.get("title"):
            errs.append(f"Slide {idx} ({sid}) missing required 'title'.")
        st = str(sl.get("status") or "filled")
        if st not in VALID_SLIDE_STATUSES:
            errs.append(f"Slide {idx} ({sid}) invalid status={st!r}; expected one of {sorted(VALID_SLIDE_STATUSES)}")

        for b_idx, blk in enumerate(sl.get("blocks") or []):
            if not isinstance(blk, dict):
                errs.append(f"Slide {idx} block {b_idx} must be a dict.")
                continue
            bk = blk.get("kind")
            if bk not in VALID_BLOCK_KINDS:
                errs.append(f"Slide {idx} block {b_idx} invalid kind={bk!r}; expected one of {sorted(VALID_BLOCK_KINDS)}")
    return errs


def normalize_spec_to_ir(spec: dict[str, Any]) -> dict[str, Any]:
    """Deterministically normalize a legacy JSON spec dict into DeckIR v4.1."""
    if is_deck_ir(spec):
        return spec
    slides_out: list[dict[str, Any]] = []
    for idx, raw_sl in enumerate(spec.get("slides") or [], start=1):
        if isinstance(raw_sl, str):
            continue
        sl = dict(raw_sl)
        role = sl.get("pageRole") or sl.get("role") or ("cover" if idx == 1 else "content")
        default_lyt = "section-divider" if role == "section" else ("hero" if role in ("cover", "closing") else "split")
        blocks: list[dict[str, Any]] = []
        if isinstance(sl.get("chart"), dict):
            blocks.append({"kind": "chart", "spec": sl["chart"]})
        elif sl.get("subtitle") and role not in ("cover", "closing", "section"):
            blocks.append({"kind": "text", "paragraphs": [str(sl["subtitle"])]})
        slides_out.append({
            "id": sl.get("id") or f"slide-{idx:02d}",
            "layout": sl.get("layout") or default_lyt,
            "role": role,
            "status": sl.get("status", "filled"),
            "sectionId": sl.get("sectionId", ""),
            "chapter": sl.get("chapter", ""),
            "time": sl.get("time", "01:00"),
            "notes": sl.get("notes", ""),
            "evidence": sl.get("evidence", "none" if role in ("cover", "section", "closing") else "advisory"),
            "source": sl.get("source", ""),
            "sourceDate": sl.get("sourceDate", ""),
            "sourceTier": sl.get("sourceTier", ""),
            "eyebrow": sl.get("eyebrow", sl.get("chapter", "")),
            "title": sl.get("title", ""),
            "subtitle": sl.get("subtitle", ""),
            "assumptions": sl.get("assumptions") or [],
            "basis": sl.get("basis") or [],
            "dataRequirements": sl.get("dataRequirements") or [],
            "blocks": blocks,
            "rawHtml": sl.get("html", ""),
        })
    out_ir: dict[str, Any] = {
        "schemaVersion": "4.1.0",
        "title": spec.get("title", "Presentation Deck"),
        "lang": spec.get("lang", "zh-CN"),
        "theme": spec.get("theme", "swiss"),
        "themeMode": spec.get("themeMode", "dark"),
        "deliveryMode": spec.get("deliveryMode", "hybrid"),
        "aspect": spec.get("aspect", "16:9"),
        "width": int(spec.get("width", 1920)),
        "height": int(spec.get("height", 1080)),
        "footer": spec.get("footer", spec.get("title", "Strategic Presentation")),
        "slides": slides_out,
    }
    for gkey in ("storyline", "sources", "dataPoints", "decisionAudit", "compile"):
        if spec.get(gkey):
            out_ir[gkey] = spec[gkey]
    return out_ir


def _build_dp_and_src_maps(ir: dict[str, Any]) -> tuple[dict[str, dict[str, Any]], dict[str, dict[str, Any]]]:
    dps = {str(d["id"]): d for d in (ir.get("dataPoints") or []) if isinstance(d, dict) and d.get("id")}
    srcs = {str(s["id"]): s for s in (ir.get("sources") or []) if isinstance(s, dict) and s.get("id")}
    return dps, srcs


def _resolve_chart_points(node: Any, dp_map: dict[str, dict[str, Any]]) -> Any:
    """Recursively resolve `{dataRef}` or `{placeholder}` inside a chart spec into concrete numbers/strings."""
    if isinstance(node, dict):
        if node.get("placeholder") is True and set(node.keys()) <= {"placeholder", "label"}:
            return 0.0
        if isinstance(node.get("dataRef"), str) and set(node.keys()) <= {"dataRef", "format"}:
            resolved = _deck_evidence.resolve_point(node, dp_map)
            return resolved["numeric"] if resolved["numeric"] is not None else 0.0
        out: dict[str, Any] = {}
        for k, v in node.items():
            if k == "point" and isinstance(v, dict) and ("dataRef" in v or "placeholder" in v):
                res = _deck_evidence.resolve_point(v, dp_map)
                out["value"] = res["numeric"] if res["numeric"] is not None else 0.0
                out.setdefault("display", res["text"])
                if v.get("dataRef") and v["dataRef"] in dp_map:
                    dp = dp_map[v["dataRef"]]
                    if dp.get("range") and "low" not in out and "high" not in out:
                        out["low"] = dp["range"].get("low")
                        out["high"] = dp["range"].get("high")
                        if dp["range"].get("basis"):
                            out.setdefault("range_basis", dp["range"]["basis"])
            else:
                out[k] = _resolve_chart_points(v, dp_map)
        return out
    if isinstance(node, list):
        return [_resolve_chart_points(x, dp_map) for x in node]
    return node


def _render_chart_with_b64(spec: dict[str, Any], dp_map: dict[str, dict[str, Any]] | None = None) -> str:
    resolved_spec = _resolve_chart_points(spec, dp_map or {})
    if resolved_spec.get("type") == "estimate_model" and dp_map:
        resolved_spec = dict(resolved_spec)
        resolved_spec.setdefault("_dp_values", {
            k: float(v["value"]) for k, v in dp_map.items()
            if isinstance(v.get("value"), (int, float)) and not isinstance(v.get("value"), bool)
        })
        if isinstance(resolved_spec.get("result_ref"), str) and resolved_spec["result_ref"] in dp_map:
            rdp = dp_map[resolved_spec["result_ref"]]
            resolved_spec.setdefault("calc", rdp.get("calc", ""))
            resolved_spec.setdefault("base_result", rdp.get("value", 0.0))
            resolved_spec.setdefault("unit", rdp.get("unit", ""))
    svg_code = svg_charts.render_chart_spec(resolved_spec)
    serializable_spec = {k: v for k, v in resolved_spec.items() if not str(k).startswith("_")}
    b64 = base64.urlsafe_b64encode(
        json.dumps(serializable_spec, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    ).decode("ascii")
    if svg_code.startswith("<svg "):
        return f'<svg data-chart-b64="{b64}" ' + svg_code[5:]
    return svg_code


def _render_point_html(val: Any, dp_map: dict[str, dict[str, Any]]) -> str:
    res = _deck_evidence.resolve_point(val, dp_map)
    if res["isPlaceholder"]:
        lbl = svg_charts.esc(res["label"])
        return f'<span class="c-placeholder-pill" title="{lbl}">? <small>{lbl}</small></span>'
    return svg_charts.esc(res["text"])


def _render_terms_row_html(terms: list[dict[str, Any]], dp_map: dict[str, dict[str, Any]], is_basis: bool = False) -> str:
    parts: list[str] = []
    cls_wrap = "c-basis-strip" if is_basis else "c-equation-row"
    for idx, term in enumerate(terms):
        if not isinstance(term, dict):
            continue
        op = str(term.get("op") or "").strip()
        if op and idx > 0:
            parts.append(f'<div class="c-eq-op" aria-hidden="true">{svg_charts.esc(op)}</div>')
        is_res = bool(term.get("highlight")) or (op == "=") or (idx == len(terms) - 1 and len(terms) >= 3)
        card_cls = "c-eq-card is-result" if is_res else "c-eq-card"
        val_html = _render_point_html(term.get("point", term.get("value", "")), dp_map)
        lbl_html = svg_charts.esc(term.get("label", ""))
        parts.append(
            f'<div class="{card_cls}">'
            f'<div class="text-xs t-muted font-semibold">{lbl_html}</div>'
            f'<div class="text-xl font-bold tabular-nums t-primary">{val_html}</div>'
            f'</div>'
        )
    return f'<div class="{cls_wrap}">{"".join(parts)}</div>'


def _render_block_html(blk: dict[str, Any], dp_map: dict[str, dict[str, Any]], slide_id: str = "s", blk_idx: int = 0) -> str:
    kind = blk.get("kind", "text")
    if kind == "kpi":
        res = _deck_evidence.resolve_point(blk.get("value", ""), dp_map)
        val_html = (
            f'<span class="c-placeholder-pill">?</span>'
            if res["isPlaceholder"]
            else svg_charts.esc(res["text"])
        )
        lbl = svg_charts.esc(blk.get("label", ""))
        sub_raw = f"Data needed: {res['label']}" if res["isPlaceholder"] and not blk.get("sublabel") else blk.get("sublabel", "")
        sub = svg_charts.esc(sub_raw)
        cls = "c-hammer-mega" if blk.get("mega") else "c-metric-hammer"
        sub_html = f'<p class="text-sm t-muted">{sub}</p>' if sub else ""
        return (
            f'<div class="stage-open flex flex-col justify-center gap-2">'
            f'<div class="{cls}">{val_html}</div>'
            f'<div class="text-base font-semibold t-primary">{lbl}</div>'
            f'{sub_html}</div>'
        )
    if kind == "cards":
        items = list(blk.get("items") or [])
        cols = max(1, min(4, int(blk.get("columns") or min(len(items) or 1, 3))))
        card_parts = []
        for it in items:
            hi = "surface-highlight" if it.get("highlight") else "surface-card"
            t_txt = svg_charts.esc(it.get("title", ""))
            d_txt = svg_charts.esc(it.get("body", it.get("desc", "")))
            v_html = ""
            if "value" in it or "point" in it:
                v_str = _render_point_html(it.get("point", it.get("value")), dp_map)
                v_html = f'<div class="text-xl font-bold tabular-nums t-accent">{v_str}</div>'
            card_parts.append(
                f'<div class="{hi} p-4 flex flex-col gap-1.5">'
                f'<div class="item-title text-base font-bold t-primary">{t_txt}</div>'
                f'{v_html}'
                f'<p class="item-desc text-sm t-secondary">{d_txt}</p></div>'
            )
        return f'<div class="grid grid-cols-{cols} gap-4">{"".join(card_parts)}</div>'
    if kind == "table":
        headers = list(blk.get("headers") or [])
        rows = list(blk.get("rows") or [])
        th_html = "".join(f'<th scope="col">{svg_charts.esc(h)}</th>' for h in headers)
        tr_html = "".join(
            "<tr>" + "".join(f"<td>{_render_point_html(c, dp_map)}</td>" for c in row) + "</tr>"
            for row in rows
        )
        return (
            f'<div class="stage-open">'
            f'<table class="c-table-editorial tabular-nums"><thead><tr>{th_html}</tr></thead>'
            f'<tbody>{tr_html}</tbody></table></div>'
        )
    if kind == "scorecard_table":
        headers = list(blk.get("headers") or [])
        rows = list(blk.get("rows") or [])
        th_html = "".join(f'<th scope="col">{svg_charts.esc(h)}</th>' for h in headers)
        tr_parts: list[str] = []
        for row_item in rows:
            cells = row_item.get("cells", []) if isinstance(row_item, dict) else (row_item if isinstance(row_item, list) else [])
            td_parts: list[str] = []
            for cell in cells:
                if isinstance(cell, dict):
                    if "sparkbar" in cell:
                        pct = max(0.0, min(100.0, float(cell.get("sparkbar") or 0)))
                        disp = _render_point_html(cell.get("point", cell.get("text", f"{pct:g}%")), dp_map)
                        td_parts.append(
                            f'<td><div class="c-sparkbar"><span class="spark-track"><span class="spark-fill" style="--pct: {pct:.1f}%;"></span></span>'
                            f'<span class="t-accent font-bold">{disp}</span></div></td>'
                        )
                    elif "harvey" in cell:
                        raw_f = int(cell.get("harvey") or 0)
                        fill = min((0, 25, 50, 75, 100), key=lambda x: abs(x - raw_f))
                        hlbl = svg_charts.esc(cell.get("label", f"{fill}%"))
                        td_parts.append(
                            f'<td><span class="c-harvey" data-fill="{fill}" role="img" aria-label="成熟度 {fill}%"></span> '
                            f'<span class="text-xs t-secondary ml-1">{hlbl}</span></td>'
                        )
                    elif "status" in cell:
                        st_k = str(cell.get("status") or "pass").lower()
                        st_cls = "is-fail" if st_k == "fail" else ("is-watch" if st_k == "watch" else "is-pass")
                        st_txt = svg_charts.esc(cell.get("text", st_k.upper()))
                        td_parts.append(f'<td><span class="c-status-chip {st_cls}">{st_txt}</span></td>')
                    else:
                        td_parts.append(f"<td>{_render_point_html(cell, dp_map)}</td>")
                else:
                    td_parts.append(f"<td>{_render_point_html(cell, dp_map)}</td>")
            tr_parts.append("<tr>" + "".join(td_parts) + "</tr>")
        return (
            f'<div class="stage-open">'
            f'<table class="c-table-editorial tabular-nums"><thead><tr>{th_html}</tr></thead>'
            f'<tbody>{"".join(tr_parts)}</tbody></table></div>'
        )
    if kind == "bento":
        items = list(blk.get("items") or [])
        cells_html: list[str] = []
        for it in items:
            sp = str(it.get("span") or "4x1")
            sp_cls = f"bento-{sp}" if sp in VALID_BENTO_SPANS else "bento-4x1"
            eb = f'<div class="text-xs font-mono t-accent font-semibold">{svg_charts.esc(it["eyebrow"])}</div>' if it.get("eyebrow") else ""
            tt = f'<div class="item-title text-base font-bold t-primary">{svg_charts.esc(it.get("title", ""))}</div>' if it.get("title") else ""
            vh = f'<div class="c-metric-hammer-sm tabular-nums t-accent">{_render_point_html(it.get("point", it.get("value")), dp_map)}</div>' if ("value" in it or "point" in it) else ""
            bd = f'<p class="item-desc text-sm t-secondary">{svg_charts.esc(it.get("body", ""))}</p>' if it.get("body") else ""
            cells_html.append(f'<div class="bento-cell {sp_cls} p-4 flex flex-col justify-between gap-1.5">{eb}{tt}{vh}{bd}</div>')
        return f'<div class="c-bento-grid">{"".join(cells_html)}</div>'
    if kind == "tabs":
        tab_items = list(blk.get("tabs") or [])
        btns: list[str] = []
        panels: list[str] = []
        for t_idx, tb in enumerate(tab_items):
            tid = svg_charts.esc(tb.get("id") or f"tab-{slide_id}-{blk_idx}-{t_idx}")
            active_cls = " is-active" if t_idx == 0 else ""
            btns.append(
                f'<button type="button" class="c-tab-btn{active_cls}" role="tab" data-tab-target="{tid}">'
                f'{svg_charts.esc(tb.get("label", f"Tab {t_idx + 1}"))}</button>'
            )
            t_head = f'<div class="text-base font-bold t-primary mb-1">{svg_charts.esc(tb["title"])}</div>' if tb.get("title") else ""
            t_paras = "".join(f'<p class="text-sm t-secondary">{svg_charts.esc(p)}</p>' for p in (tb.get("paragraphs") or []))
            t_buls = (
                '<ul class="space-y-1.5 text-sm t-secondary">'
                + "".join(f"<li>{svg_charts.esc(b)}</li>" for b in (tb.get("bullets") or []))
                + "</ul>"
                if tb.get("bullets") else ""
            )
            panels.append(
                f'<div id="{tid}" data-tab-panel="{tid}" class="c-tab-panel{active_cls} flex-col gap-2" role="tabpanel">{t_head}{t_paras}{t_buls}</div>'
            )
        expand_attr = ' data-print-expand="all"' if len(tab_items) > 1 else ""
        return (
            f'<div class="stage-open flex flex-col gap-3" data-tabs{expand_attr}>'
            f'<div class="c-tab-list" role="tablist">{"".join(btns)}</div>'
            f'<div class="relative flex-1 min-h-0 flex flex-col">{"".join(panels)}</div></div>'
        )
    if kind == "from_to":
        f_lbl = svg_charts.esc(blk.get("fromLabel") or "传统现状 (From)")
        t_lbl = svg_charts.esc(blk.get("toLabel") or "目标新态 (To)")
        rows = list(blk.get("rows") or [])
        row_htmls = [
            f'<div class="text-xs font-mono t-muted uppercase">维度</div>'
            f'<div class="text-xs font-mono t-muted uppercase">{f_lbl}</div>'
            f'<div></div>'
            f'<div class="text-xs font-mono t-accent font-bold uppercase">{t_lbl}</div>'
        ]
        for rw in rows:
            if not isinstance(rw, dict):
                continue
            dim = svg_charts.esc(rw.get("label", ""))
            fr = svg_charts.esc(rw.get("from", ""))
            to = svg_charts.esc(rw.get("to", ""))
            row_htmls.append(
                f'<div class="font-bold text-sm t-primary">{dim}</div>'
                f'<div class="c-muted-item p-3 text-sm t-secondary">{fr}</div>'
                f'<div class="c-eq-op" aria-hidden="true">→</div>'
                f'<div class="surface-highlight p-3 text-sm font-semibold t-primary">{to}</div>'
            )
        return f'<div class="stage-open c-from-to-grid">{"".join(row_htmls)}</div>'
    if kind == "equation":
        terms = list(blk.get("terms") or [])
        eq_html = _render_terms_row_html(terms, dp_map, is_basis=False)
        ahdr = svg_charts.esc(blk.get("assumptionsHeader") or "关键测算假设与边界条件")
        assumps = list(blk.get("assumptions") or [])
        a_html = (
            f'<div class="surface-card p-4 flex flex-col gap-1.5">'
            f'<div class="text-sm font-bold t-accent">{ahdr}</div>'
            f'<ul class="space-y-1 text-sm t-secondary">'
            + "".join(f"<li>{svg_charts.esc(a)}</li>" for a in assumps)
            + "</ul></div>"
            if assumps else ""
        )
        return f'<div class="stage-open flex flex-col justify-center gap-4">{eq_html}{a_html}</div>'
    if kind == "chart":
        spec = blk.get("spec") or {}
        return f'<div class="stage-open svg-stage flex-1 min-h-0 flex flex-col">{_render_chart_with_b64(spec, dp_map)}</div>'
    if kind == "media":
        src = svg_charts.esc(blk.get("src", ""))
        alt = svg_charts.esc(blk.get("alt", "Stage image"))
        cap = svg_charts.esc(blk.get("caption", ""))
        cap_html = f'<figcaption class="img-cap">{cap}</figcaption>' if cap else ""
        return f'<figure class="stage-open flex flex-col min-h-0"><img class="frame-img" src="{src}" alt="{alt}"/>{cap_html}</figure>'
    if kind == "callout":
        txt = svg_charts.esc(blk.get("text", ""))
        return f'<div class="callout"><p class="text-sm t-secondary">{txt}</p></div>'

    # text block (with optional numbered mark badges matching chart marks)
    paras = "".join(f'<p class="text-base t-secondary">{svg_charts.esc(p)}</p>' for p in (blk.get("paragraphs") or []))
    bullets = list(blk.get("bullets") or [])
    if blk.get("numbered") and bullets:
        li_html = "".join(
            f'<li class="flex items-start gap-2.5"><span class="c-mark-badge" data-mark-n="{i}">{i}</span><span>{svg_charts.esc(b)}</span></li>'
            for i, b in enumerate(bullets, start=1)
        )
        ul_html = f'<ul class="space-y-2 text-sm t-secondary">{li_html}</ul>'
    else:
        ul_html = (
            '<ul class="space-y-1.5 text-sm t-secondary">'
            + "".join(f"<li>{svg_charts.esc(b)}</li>" for b in bullets)
            + "</ul>"
            if bullets else ""
        )
    return f'<div class="stage-open flex flex-col gap-2">{paras}{ul_html}</div>'


def _synthesize_slide_source(
    sl: dict[str, Any],
    dp_map: dict[str, dict[str, Any]],
    src_map: dict[str, dict[str, Any]],
) -> tuple[str, str, str]:
    """Return `(source_text, source_date, source_tier)` explicitly set on slide or derived from referenced dataPoints."""
    explicit_txt = str(sl.get("source") or "").strip()
    explicit_date = str(sl.get("sourceDate") or "").strip()
    explicit_tier = str(sl.get("sourceTier") or "").strip()
    if explicit_txt:
        return explicit_txt, explicit_date, explicit_tier

    refs, _ = _deck_evidence.collect_point_refs(sl)
    seen_srcs: list[str] = []
    dates: list[str] = []
    has_est = False
    best_tier = ""
    for r in refs:
        dp = dp_map.get(r)
        if not dp:
            continue
        if dp.get("estimate"):
            has_est = True
        sid = str(dp.get("sourceId") or "")
        s_obj = src_map.get(sid)
        if s_obj and s_obj.get("kind") != "derived":
            nm = str(s_obj.get("name") or sid)
            if nm not in seen_srcs:
                seen_srcs.append(nm)
            pub = str(s_obj.get("published") or s_obj.get("accessed") or "").strip()
            if pub and pub not in dates:
                dates.append(pub[:10])
            t = str(s_obj.get("tier") or "")
            if t == "T1" and not best_tier:
                best_tier = "primary"
            elif t == "T2" and best_tier != "primary":
                best_tier = "audited"
    if has_est and "团队模型测算" not in seen_srcs:
        seen_srcs.append("团队模型测算")
        if not best_tier:
            best_tier = "estimate"
    return ("; ".join(seen_srcs[:3]), dates[0] if dates else "", explicit_tier or best_tier)


def ir_to_html_slides(ir: dict[str, Any]) -> list[str]:
    """Compile a validated DeckIR v4.0/v4.1/v4.2 document into MWG 1.0 `<section class='slide'>` HTML fragments."""
    ir_exp = expand_ir_pagination_and_storyline(ir)
    slides = list(ir_exp.get("slides") or [])
    total = len(slides)
    org_footer = str(ir_exp.get("footer") or ir_exp.get("title") or "Strategic Presentation")
    dmode = str(ir_exp.get("deliveryMode") or "hybrid")
    dp_map, src_map = _build_dp_and_src_maps(ir_exp)
    deck_sections, sid_to_sec = _extract_deck_sections(ir_exp)
    out: list[str] = []

    for idx, sl in enumerate(slides, start=1):
        sid = str(sl.get("id") or f"slide-{idx:02d}")
        raw_role = str(sl.get("role") or ("cover" if idx == 1 else "content"))
        dom_role = "content" if raw_role == "backup" else raw_role
        status = str(sl.get("status") or "filled")
        default_lyt = (
            "section-divider" if dom_role == "section"
            else ("hero" if dom_role in ("cover", "closing") else ("exec-summary" if dom_role == "exec-summary" else "split"))
        )
        layout = str(sl.get("layout") or default_lyt)
        evidence = str(sl.get("evidence") or ("none" if dom_role in ("cover", "section", "closing", "exec-summary") else "advisory"))
        chapter = str(sl.get("chapter") or ("APPENDIX · 备份附录" if raw_role == "backup" else ""))
        target_time = str(sl.get("time") or "01:00")
        notes = str(sl.get("notes") or "")

        _, ph_labels = _deck_evidence.collect_point_refs(sl)
        needs_sticker = (status in ("ghost", "drafted")) or bool(ph_labels)

        if sl.get("rawHtml"):
            inner = str(sl["rawHtml"])
        elif dom_role in ("cover", "closing") or layout == "hero":
            eyebrow = str(sl.get("eyebrow") or chapter)
            eyebrow_html = (
                f'<div class="eyebrow-pill inline-flex items-center gap-2 px-4 py-1.5 rounded-full surface-elevated t-accent font-semibold mb-4">'
                f'<span>{svg_charts.esc(eyebrow)}</span></div>'
                if eyebrow else ""
            )
            sub = str(sl.get("subtitle") or "")
            sub_html = f'<p class="text-xl t-secondary font-medium mt-4 max-w-4xl text-center">{svg_charts.esc(sub)}</p>' if sub else ""
            ns_items = list((ir_exp.get("storyline") or {}).get("nextSteps") or []) if dom_role == "closing" else []
            ns_html = ""
            if ns_items:
                rows_ns = "".join(
                    f'<div class="surface-card p-4 text-left flex flex-col gap-1">'
                    f'<div class="text-xs font-mono t-accent font-bold">{svg_charts.esc(n.get("timing", "NEXT"))} · {svg_charts.esc(n.get("owner", ""))}</div>'
                    f'<div class="text-sm font-semibold t-primary">{svg_charts.esc(n.get("action", ""))}</div></div>'
                    for n in ns_items[:4]
                )
                ns_html = f'<div class="grid grid-cols-{min(4, len(ns_items))} gap-4 mt-6 w-full max-w-5xl">{rows_ns}</div>'
            inner = f"""
  <div class="keynote-bg-layer keynote-bg-stage bg-preset-aurora"></div>
  <div class="keynote-bg-overlay"></div>
  <div class="relative z-10 flex-1 flex flex-col items-center justify-center text-center px-4">
    {eyebrow_html}
    <h1 class="stage-keynote-title is-single-line t-primary">{svg_charts.esc(sl.get("title", ""))}</h1>
    {sub_html}
    {ns_html}
  </div>
  <footer class="relative z-10 shrink-0 flex items-center justify-between pt-2.5 border-t text-xs t-muted">
    <div class="t-secondary">{svg_charts.esc(org_footer)}</div>
    <span class="slide-num font-semibold tabular-nums t-secondary">{idx:02d} / {total:02d}</span>
  </footer>"""
        elif dom_role == "section" or layout == "section-divider":
            sec_num = str(sl.get("sectionNum") or f"{idx:02d}")
            eyebrow = str(sl.get("eyebrow") or chapter)
            question = str(sl.get("subtitle") or sl.get("title") or "")
            inner = f"""
  <div class="keynote-bg-layer keynote-bg-stage bg-preset-topo"></div>
  <div class="keynote-bg-overlay"></div>
  <div class="relative z-10 flex-1 grid grid-cols-12 gap-8 items-center px-6">
    <div class="col-span-5 flex flex-col items-start text-left">
      <div class="c-sec-numeral" aria-hidden="true">{svg_charts.esc(sec_num)}</div>
      <div class="eyebrow-pill inline-flex items-center gap-2 px-3 py-1 rounded-full surface-elevated t-accent font-semibold mt-2">
        <span>{svg_charts.esc(eyebrow)}</span>
      </div>
      <h1 class="stage-keynote-title t-primary mt-3">{svg_charts.esc(sl.get("title", ""))}</h1>
    </div>
    <div class="col-span-7 surface-highlight p-8 flex flex-col justify-between">
      <div class="text-xs font-mono font-semibold t-accent uppercase tracking-widest">CORE QUESTION · 核心命题</div>
      <p class="font-editorial text-2xl font-bold t-primary leading-relaxed my-4">{svg_charts.esc(question)}</p>
    </div>
  </div>
  <footer class="relative z-10 shrink-0 flex items-center justify-between pt-2.5 border-t text-xs t-muted">
    <div class="t-secondary">{svg_charts.esc(org_footer)}</div>
    <span class="slide-num font-semibold tabular-nums t-secondary">{idx:02d} / {total:02d}</span>
  </footer>"""
        else:
            eyebrow = str(sl.get("eyebrow") or chapter or "STRATEGY")
            sticker_html = (
                '<span class="c-data-needed-sticker">ILLUSTRATIVE — DATA NEEDED · 待补实证数据</span>'
                if needs_sticker else ""
            )
            blocks = list(sl.get("blocks") or [])
            if status == "ghost" and not blocks:
                reqs = list(sl.get("dataRequirements") or [])
                req_li = "".join(
                    f'<li><strong class="t-primary">{svg_charts.esc(r.get("description", ""))}</strong>'
                    + (f' <span class="t-muted">({svg_charts.esc(r.get("unit", ""))} {svg_charts.esc(r.get("period", ""))})</span>' if (r.get("unit") or r.get("period")) else "")
                    + "</li>"
                    for r in reqs
                )
                req_ul = f'<ul class="space-y-1.5 text-sm t-secondary">{req_li}</ul>' if req_li else '<p class="text-sm t-muted">待锁定故事线后采集实证指标</p>'
                sub_ghost = f'<p class="text-base font-semibold t-primary">{svg_charts.esc(sl["subtitle"])}</p>' if sl.get("subtitle") else ""
                body_inner = (
                    f'<div class="c-ghost-wireframe flex-1">'
                    f'<div class="text-xs font-mono t-accent font-bold uppercase">GHOST WIREFRAME · 预设版式 {svg_charts.esc(layout)}</div>'
                    f'{sub_ghost}'
                    f'<div class="text-xs font-mono t-muted uppercase mt-2">DATA REQUIREMENTS · 需验证数据清单</div>'
                    f'{req_ul}</div>'
                )
                canvas_cls = f"canvas-card layout-{svg_charts.esc(layout)} flex-1 min-h-0 flex flex-col gap-4"
            else:
                rendered_blocks = [_render_block_html(b, dp_map, sid, bi) for bi, b in enumerate(blocks)]
                if layout in ("split", "comparison", "biostat-split", "kpi-scene") and len(rendered_blocks) == 2:
                    canvas_cls = (
                        "canvas-card is-grid-biostat flex-1 min-h-0"
                        if layout in ("biostat-split", "kpi-scene")
                        else "canvas-card is-grid-split flex-1 min-h-0"
                    )
                    body_inner = "".join(rendered_blocks)
                else:
                    canvas_cls = f"canvas-card layout-{svg_charts.esc(layout)} flex-1 min-h-0 flex flex-col gap-4"
                    body_inner = "".join(rendered_blocks)

            basis_terms = list(sl.get("basis") or [])
            basis_html = _render_terms_row_html(basis_terms, dp_map, is_basis=True) if basis_terms else ""

            assump_list = list(sl.get("assumptions") or [])
            assump_html = (
                '<div class="c-assumption-strip">'
                + "".join(f"<span>{svg_charts.esc(a)}</span>" for a in assump_list)
                + "</div>"
                if assump_list else ""
            )
            source_txt, source_date, source_tier = _synthesize_slide_source(sl, dp_map, src_map)
            tier_attr = f' data-source-tier="{svg_charts.esc(source_tier)}"' if source_tier else ""
            date_attr = f' data-source-date="{svg_charts.esc(source_date)}"' if source_date else ""
            source_html = (
                f'<span class="source-note"{tier_attr}{date_attr} data-source="{svg_charts.esc(source_txt)}">'
                f'Source: {svg_charts.esc(source_txt)}{(" · " + svg_charts.esc(source_date)) if source_date else ""}</span>'
                if source_txt else ""
            )
            tracker_html = (
                _render_section_tracker_html(deck_sections, sid_to_sec.get(sid, ""))
                if dmode != "stage" and dom_role not in ("exec-summary",)
                else ""
            )
            right_hdr_html = f'<div class="flex items-center gap-3">{tracker_html}{sticker_html}</div>' if (tracker_html or sticker_html) else ""
            inner = f"""
  <header class="shrink-0">
    <div class="meta-row c-header-top">
      <div class="eyebrow-rule"><span>{svg_charts.esc(eyebrow)}</span></div>
      {right_hdr_html}
    </div>
    <h1 class="t-primary">{svg_charts.esc(sl.get("title", ""))}</h1>
  </header>
  <div class="{canvas_cls}">
    {body_inner}
  </div>
  {basis_html}
  {assump_html}
  <footer class="shrink-0 flex items-center justify-between pt-2.5 border-t text-xs t-muted">
    <div class="t-secondary">{svg_charts.esc(org_footer)}</div>
    <div class="flex items-center gap-4 tabular-nums">
      {source_html}
      <span class="slide-num font-semibold t-secondary">{idx:02d} / {total:02d}</span>
    </div>
  </footer>"""

        status_attr = f' data-slide-status="{svg_charts.esc(status)}"' if status != "filled" else ""
        sec_attr = f' data-section-id="{svg_charts.esc(str(sl["sectionId"]))}"' if sl.get("sectionId") else ""
        part_attr = f' data-part="{svg_charts.esc(str(sl["part"]))}"' if sl.get("part") else ""
        out.append(
            f'<section class="slide layout-{svg_charts.esc(layout)}" '
            f'data-slide-id="{svg_charts.esc(sid)}" '
            f'data-layout="{svg_charts.esc(layout)}" '
            f'data-page-role="{svg_charts.esc(dom_role)}" '
            f'data-evidence="{svg_charts.esc(evidence)}" '
            f'data-chapter="{svg_charts.esc(chapter)}" '
            f'data-time="{svg_charts.esc(target_time)}" '
            f'data-notes="{svg_charts.esc(notes)}"{status_attr}{sec_attr}{part_attr}>{inner}\n</section>'
        )
    return out


def build_waterfall_native_series(steps: list[dict[str, Any]]) -> dict[str, Any] | None:
    """Build cross-zero safe stacked column series for PowerPoint native `<c:barChart>` waterfalls."""
    if not steps:
        return None
    labels: list[str] = []
    pos_base: list[float] = []
    pos_rise: list[float] = []
    pos_fall: list[float] = []
    pos_total: list[float] = []
    neg_base: list[float] = []
    neg_part: list[float] = []

    running = 0.0
    has_negative = False
    for idx, st in enumerate(steps):
        lbl = str(st.get("label") or f"Step {idx + 1}")
        val = float(st.get("value") or 0.0)
        kind = str(st.get("kind") or ("total" if idx in (0, len(steps) - 1) and st.get("is_total", idx == 0) else "delta")).lower()
        is_tot = bool(st.get("is_total")) or kind in ("total", "start", "end", "subtotal")
        labels.append(lbl)

        pb = pr = pf = pt = nb = np = 0.0
        if is_tot:
            running = val
            if val >= 0:
                pt = val
            else:
                has_negative = True
                np = val
        else:
            prev = running
            nxt = prev + val
            running = nxt
            lo, hi = min(prev, nxt), max(prev, nxt)
            if lo >= 0:
                pb = lo
                if val >= 0:
                    pr = hi - lo
                else:
                    pf = hi - lo
            elif hi <= 0:
                has_negative = True
                nb = hi
                np = lo - hi  # negative delta hanging from negative base
            else:
                # Bar crosses zero: split into positive part [0..hi] and negative part [lo..0]
                has_negative = True
                if val >= 0:
                    pr = hi
                else:
                    pf = hi
                np = lo

        pos_base.append(round(pb, 4))
        pos_rise.append(round(pr, 4))
        pos_fall.append(round(pf, 4))
        pos_total.append(round(pt, 4))
        neg_base.append(round(nb, 4))
        neg_part.append(round(np, 4))

    series: list[dict[str, Any]] = [
        {"name": "_base_pos", "labels": labels, "values": pos_base, "invisible": True},
        {"name": "基线/总计", "labels": labels, "values": pos_total, "role": "accent1"},
        {"name": "正向贡献", "labels": labels, "values": pos_rise, "role": "accent2"},
        {"name": "负向压降", "labels": labels, "values": pos_fall, "role": "accent5"},
    ]
    if has_negative:
        series.append({"name": "_base_neg", "labels": labels, "values": neg_base, "invisible": True})
        series.append({"name": "零轴下区间", "labels": labels, "values": neg_part, "role": "accent5"})
    return {"series": series, "hasNegative": has_negative}


def _build_native_chart_from_spec(spec: dict[str, Any], rect: tuple[float, float, float, float]) -> dict[str, Any] | None:
    ctype = spec.get("type", "")
    x, y, w, h = rect
    if ctype == "bar_cagr_bridge":
        bars = spec.get("bars") or spec.get("items") or []
        if bars:
            orient = str(spec.get("orientation") or "vertical").lower()
            return {
                "kind": "native_chart",
                "chartType": "bar",
                "barDir": "bar" if orient == "horizontal" else "col",
                "x": x, "y": y, "w": w, "h": h,
                "title": spec.get("cagr_badge") or spec.get("title") or "",
                "series": [{
                    "name": spec.get("cagr_badge") or spec.get("title") or "指标",
                    "labels": [str(b.get("label", "")) for b in bars],
                    "values": [float(b.get("value") or 0) for b in bars],
                }],
            }
    elif ctype == "waterfall_bridge":
        steps = spec.get("steps") or spec.get("items") or []
        wf = build_waterfall_native_series(steps)
        if wf:
            return {
                "kind": "native_chart",
                "chartType": "waterfall",
                "x": x, "y": y, "w": w, "h": h,
                "title": spec.get("title") or spec.get("unit") or "",
                "series": wf["series"],
            }
    elif ctype == "quadrant_sweetspot":
        pts = spec.get("items") or spec.get("points") or []
        if pts:
            xs = [float(p.get("x", 50)) for p in pts]
            ys = [float(p.get("y", 50)) for p in pts]
            lbls = [str(p.get("name") or p.get("label") or f"P{i+1}") for i, p in enumerate(pts)]
            pt_labels = [
                {
                    "text": lbls[i],
                    "nx": max(0.05, min(0.92, xs[i] / 100.0)),
                    "ny": max(0.08, min(0.90, 1.0 - (ys[i] / 100.0))),
                    "isSweet": str(pts[i].get("role") or "").lower() in ("sweet", "accent", "primary"),
                }
                for i in range(len(pts))
            ]
            return {
                "kind": "native_chart",
                "chartType": "scatter",
                "x": x, "y": y, "w": w, "h": h,
                "title": spec.get("title") or spec.get("sweet_label") or "",
                "xAxisTitle": spec.get("x_label") or "",
                "yAxisTitle": spec.get("y_label") or "",
                "pointLabels": pt_labels,
                "series": [
                    {"name": "X", "values": xs},
                    {"name": spec.get("sweet_label") or "分布点", "values": ys, "labels": lbls},
                ],
            }
    elif ctype == "radar_polygon":
        axes = [str(a) for a in (spec.get("axes") or [])]
        if len(axes) >= 3:
            ser = []
            if isinstance(spec.get("baseline_scores"), list):
                ser.append({"name": spec.get("baseline_label", "基线"), "labels": axes, "values": [float(v or 0) for v in spec["baseline_scores"]]})
            if isinstance(spec.get("target_scores"), list):
                ser.append({"name": spec.get("target_label", "目标"), "labels": axes, "values": [float(v or 0) for v in spec["target_scores"]]})
            if ser:
                return {"kind": "native_chart", "chartType": "radar", "x": x, "y": y, "w": w, "h": h, "title": spec.get("title", ""), "series": ser}
    elif ctype == "scissors_divergence":
        u_pts = [float(v or 0) for v in (spec.get("upper_points") or [18, 32, 56, 82, 96])]
        l_pts = [float(v or 0) for v in (spec.get("lower_points") or [18, 32, 32, 25, 18])]
        n = min(len(u_pts), len(l_pts))
        if n >= 2:
            ticks = [str(t) for t in (spec.get("x_ticks") or [f"T+{i}" for i in range(n)])][:n]
            return {
                "kind": "native_chart", "chartType": "line", "x": x, "y": y, "w": w, "h": h,
                "title": spec.get("gap_callout") or spec.get("title") or "",
                "series": [
                    {"name": str(spec.get("upper_label") or "业务动态需求"), "labels": ticks, "values": u_pts[:n]},
                    {"name": str(spec.get("lower_label") or "架构支撑力"), "labels": ticks, "values": l_pts[:n]},
                ],
            }
    elif ctype == "burndown_chart":
        lbls = [str(v) for v in (spec.get("labels") or spec.get("days") or spec.get("sprints") or [])]
        act = spec.get("actual") or spec.get("points") or []
        if len(lbls) >= 2 and act:
            top_v = float(spec.get("scope_total") if spec.get("scope_total") is not None else (act[0] or 100))
            ideal = [round(top_v * (1 - i / max(1, len(lbls) - 1)), 1) for i in range(len(lbls))]
            vc = min(len(lbls), len(act))
            return {
                "kind": "native_chart", "chartType": "line", "x": x, "y": y, "w": w, "h": h,
                "title": spec.get("status_badge") or spec.get("title") or "",
                "series": [
                    {"name": "理想基线", "labels": lbls, "values": ideal},
                    {"name": "实际剩余", "labels": lbls[:vc], "values": [None if v is None else float(v) for v in act[:vc]]},
                ],
            }
    elif ctype == "kaplan_meier_step":
        raw_ser = spec.get("series") or []
        if raw_ser and isinstance(raw_ser[0].get("points"), list):
            lbls = [str(pt[0]) for pt in raw_ser[0]["points"]]
            ser = [{"name": str(s.get("name", "队列")), "labels": lbls, "values": [float(pt[1] or 0) for pt in (s.get("points") or [])]} for s in raw_ser]
            return {"kind": "native_chart", "chartType": "line", "x": x, "y": y, "w": w, "h": h, "title": spec.get("title", ""), "series": ser}
    elif ctype in ("stacked_bar_100", "grouped_bar"):
        cats = [str(c) for c in (spec.get("categories") or spec.get("labels") or [])]
        raw_ser = [s for s in (spec.get("series") or spec.get("items") or []) if isinstance(s, dict)]
        if cats and raw_ser:
            orient = str(spec.get("orientation") or "vertical").lower()
            ser = [
                {
                    "name": str(s.get("name") or f"S{i+1}"),
                    "labels": cats,
                    "values": [float(v or 0) for v in list(s.get("values") or [])[:len(cats)]],
                }
                for i, s in enumerate(raw_ser)
            ]
            return {
                "kind": "native_chart",
                "chartType": "bar",
                "barDir": "bar" if orient == "horizontal" else "col",
                "barGrouping": "percentStacked" if ctype == "stacked_bar_100" else "clustered",
                "x": x, "y": y, "w": w, "h": h,
                "title": spec.get("title", ""),
                "series": ser,
            }
    elif ctype == "multi_line":
        ticks = [str(t) for t in (spec.get("x_ticks") or spec.get("labels") or [])]
        raw_ser = [s for s in (spec.get("series") or spec.get("items") or []) if isinstance(s, dict)]
        if len(ticks) >= 2 and raw_ser:
            ser = [
                {
                    "name": str(s.get("name") or f"S{i+1}"),
                    "labels": ticks,
                    "values": [None if v is None else float(v) for v in list(s.get("values") or [])[:len(ticks)]],
                }
                for i, s in enumerate(raw_ser)
            ]
            return {"kind": "native_chart", "chartType": "line", "x": x, "y": y, "w": w, "h": h, "title": spec.get("title", ""), "series": ser}
    return None


def _svg_color_role(attr_val: str, fallback: str) -> str:
    s = str(attr_val or "").lower()
    if "rose" in s:
        return "accent5"
    if "amber" in s:
        return "accent4"
    if "indigo" in s:
        return "accent3"
    if "secondary" in s:
        return "accent2"
    if "accent" in s:
        return "accent1"
    if "muted" in s or "border" in s:
        return "tx2"
    if "on-color" in s or "btn-contrast" in s:
        return "bg1"
    if "svg-card" in s or "svg-elevated" in s or "svg-surface" in s:
        return "bg2"
    if "text-primary" in s or "text-secondary" in s:
        return "tx1"
    return fallback


def _is_svg_none(val: str | None) -> bool:
    s = str(val or "").strip().lower()
    return s in ("", "none", "transparent")


def _parse_svg_dash(node: ET.Element) -> str | None:
    da = str(node.attrib.get("stroke-dasharray") or "").strip()
    if not da or da in ("none", "0", "0px"):
        return None
    return da


def _svg_arc_to_cubic(
    x1: float, y1: float, rx_in: float, ry_in: float, phi_deg: float, fa: int, fs: int, x2: float, y2: float
) -> list[tuple[str, list[float]]]:
    if (abs(x1 - x2) < 1e-5 and abs(y1 - y2) < 1e-5) or rx_in <= 0 or ry_in <= 0:
        return [("L", [x2, y2])]
    rx, ry = abs(rx_in), abs(ry_in)
    phi = math.radians(phi_deg % 360.0)
    cos_p, sin_p = math.cos(phi), math.sin(phi)
    dx2, dy2 = (x1 - x2) / 2.0, (y1 - y2) / 2.0
    x1p = cos_p * dx2 + sin_p * dy2
    y1p = -sin_p * dx2 + cos_p * dy2
    lam = (x1p * x1p) / (rx * rx) + (y1p * y1p) / (ry * ry)
    if lam > 1.0:
        s = math.sqrt(lam)
        rx *= s
        ry *= s
    rx2, ry2, x1p2, y1p2 = rx * rx, ry * ry, x1p * x1p, y1p * y1p
    num = max(0.0, rx2 * ry2 - rx2 * y1p2 - ry2 * x1p2)
    den = rx2 * y1p2 + ry2 * x1p2
    coef = (-1.0 if fa == fs else 1.0) * math.sqrt(num / den if den > 1e-9 else 0.0)
    cxp = coef * ((rx * y1p) / ry)
    cyp = coef * (-(ry * x1p) / rx)
    cx = cos_p * cxp - sin_p * cyp + (x1 + x2) / 2.0
    cy = sin_p * cxp + cos_p * cyp + (y1 + y2) / 2.0

    def _ang(ux: float, uy: float, vx: float, vy: float) -> float:
        dot = ux * vx + uy * vy
        ln = math.hypot(ux, uy) * math.hypot(vx, vy)
        a = math.acos(max(-1.0, min(1.0, dot / ln if ln > 1e-9 else 1.0)))
        return -a if (ux * vy - uy * vx) < 0 else a

    ux, uy = (x1p - cxp) / rx, (y1p - cyp) / ry
    vx, vy = (-x1p - cxp) / rx, (-y1p - cyp) / ry
    theta1 = _ang(1.0, 0.0, ux, uy)
    d_theta = _ang(ux, uy, vx, vy)
    if not fs and d_theta > 0:
        d_theta -= 2.0 * math.pi
    elif fs and d_theta < 0:
        d_theta += 2.0 * math.pi
    segs = max(1, int(math.ceil(abs(d_theta) / (math.pi / 2.0))))
    delta = d_theta / segs
    alpha = (4.0 / 3.0) * math.tan(delta / 4.0)
    out: list[tuple[str, list[float]]] = []
    for k in range(segs):
        t1 = theta1 + k * delta
        t2 = t1 + delta
        c1, s1 = math.cos(t1), math.sin(t1)
        c2, s2 = math.cos(t2), math.sin(t2)

        def _mp(px: float, py: float) -> tuple[float, float]:
            return (cos_p * rx * px - sin_p * ry * py + cx, sin_p * rx * px + cos_p * ry * py + cy)

        p1 = _mp(c1 - alpha * s1, s1 + alpha * c1)
        p2 = _mp(c2 + alpha * s2, s2 - alpha * c2)
        p = _mp(c2, s2)
        out.append(("C", [p1[0], p1[1], p2[0], p2[1], p[0], p[1]]))
    return out


def _parse_svg_path_commands(d_str: str) -> list[tuple[str, list[float]]] | None:
    """Normalize SVG `<path d='...'>` into absolute `M`, `L`, `C`, `Q`, `Z` commands."""
    if not d_str:
        return None
    tokens = re.findall(r"[MLHVCSQTAZmlhvcsqtaz]|[-+]?\d*\.?\d+(?:[eE][-+]?\d+)?", d_str)
    if len(tokens) < 3:
        return None
    cmds: list[tuple[str, list[float]]] = []
    cx, cy = 0.0, 0.0
    sx0, sy0 = 0.0, 0.0
    last_c2x, last_c2y = 0.0, 0.0
    last_qx, last_qy = 0.0, 0.0
    prev_cmd = ""
    cmd = ""
    i = 0

    def _has_nums(n: int) -> bool:
        return i + n <= len(tokens) and all(not re.fullmatch(r"[A-Za-z]", tokens[i + k]) for k in range(n))

    while i < len(tokens):
        tk = tokens[i]
        if re.fullmatch(r"[MLHVCSQTAZmlhvcsqtaz]", tk):
            cmd = tk
            i += 1
            if cmd in ("Z", "z"):
                cmds.append(("Z", []))
                cx, cy = sx0, sy0
                prev_cmd = "Z"
                continue
        if cmd in ("M", "m"):
            if not _has_nums(2):
                break
            nx, ny = float(tokens[i]), float(tokens[i + 1])
            i += 2
            if cmd == "m":
                cx += nx
                cy += ny
            else:
                cx, cy = nx, ny
            sx0, sy0 = cx, cy
            cmds.append(("M", [cx, cy]))
            prev_cmd = cmd
            cmd = "l" if cmd == "m" else "L"
        elif cmd in ("L", "l"):
            if not _has_nums(2):
                break
            nx, ny = float(tokens[i]), float(tokens[i + 1])
            i += 2
            cx = cx + nx if cmd == "l" else nx
            cy = cy + ny if cmd == "l" else ny
            cmds.append(("L", [cx, cy]))
            prev_cmd = cmd
        elif cmd in ("H", "h"):
            if not _has_nums(1):
                break
            nx = float(tokens[i])
            i += 1
            cx = cx + nx if cmd == "h" else nx
            cmds.append(("L", [cx, cy]))
            prev_cmd = cmd
        elif cmd in ("V", "v"):
            if not _has_nums(1):
                break
            ny = float(tokens[i])
            i += 1
            cy = cy + ny if cmd == "v" else ny
            cmds.append(("L", [cx, cy]))
            prev_cmd = cmd
        elif cmd in ("C", "c"):
            if not _has_nums(6):
                break
            vals = [float(tokens[i + k]) for k in range(6)]
            i += 6
            if cmd == "c":
                x1, y1 = cx + vals[0], cy + vals[1]
                x2, y2 = cx + vals[2], cy + vals[3]
                x, y = cx + vals[4], cy + vals[5]
            else:
                x1, y1, x2, y2, x, y = vals
            cmds.append(("C", [x1, y1, x2, y2, x, y]))
            last_c2x, last_c2y = x2, y2
            cx, cy = x, y
            prev_cmd = cmd
        elif cmd in ("S", "s"):
            if not _has_nums(4):
                break
            vals = [float(tokens[i + k]) for k in range(4)]
            i += 4
            if prev_cmd in ("C", "c", "S", "s"):
                x1, y1 = 2 * cx - last_c2x, 2 * cy - last_c2y
            else:
                x1, y1 = cx, cy
            if cmd == "s":
                x2, y2 = cx + vals[0], cy + vals[1]
                x, y = cx + vals[2], cy + vals[3]
            else:
                x2, y2, x, y = vals
            cmds.append(("C", [x1, y1, x2, y2, x, y]))
            last_c2x, last_c2y = x2, y2
            cx, cy = x, y
            prev_cmd = cmd
        elif cmd in ("Q", "q"):
            if not _has_nums(4):
                break
            vals = [float(tokens[i + k]) for k in range(4)]
            i += 4
            if cmd == "q":
                qx, qy = cx + vals[0], cy + vals[1]
                x, y = cx + vals[2], cy + vals[3]
            else:
                qx, qy, x, y = vals
            cmds.append(("Q", [qx, qy, x, y]))
            last_qx, last_qy = qx, qy
            cx, cy = x, y
            prev_cmd = cmd
        elif cmd in ("T", "t"):
            if not _has_nums(2):
                break
            vals = [float(tokens[i]), float(tokens[i + 1])]
            i += 2
            if prev_cmd in ("Q", "q", "T", "t"):
                qx, qy = 2 * cx - last_qx, 2 * cy - last_qy
            else:
                qx, qy = cx, cy
            x = cx + vals[0] if cmd == "t" else vals[0]
            y = cy + vals[1] if cmd == "t" else vals[1]
            cmds.append(("Q", [qx, qy, x, y]))
            last_qx, last_qy = qx, qy
            cx, cy = x, y
            prev_cmd = cmd
        elif cmd in ("A", "a"):
            if not _has_nums(7):
                break
            vals = [float(tokens[i + k]) for k in range(7)]
            i += 7
            x = cx + vals[5] if cmd == "a" else vals[5]
            y = cy + vals[6] if cmd == "a" else vals[6]
            for seg in _svg_arc_to_cubic(cx, cy, vals[0], vals[1], vals[2], int(vals[3] != 0), int(vals[4] != 0), x, y):
                cmds.append(seg)
            cx, cy = x, y
            prev_cmd = cmd
        else:
            break
    return cmds if len(cmds) >= 2 else None


def _parse_svg_polyline_d(d_str: str) -> list[tuple[float, float]] | None:
    if not d_str or re.search(r"[CQSTA]", d_str, re.IGNORECASE):
        return None
    cmds = _parse_svg_path_commands(d_str)
    if not cmds:
        return None
    pts: list[tuple[float, float]] = []
    for op, args in cmds:
        if op in ("M", "L") and len(args) == 2:
            pts.append((args[0], args[1]))
        elif op == "Z" and pts:
            pts.append(pts[0])
    return pts if len(pts) >= 2 else None


def _project_svg_to_pptx_elements(svg_markup: str, rect: tuple[float, float, float, float], group_id: str) -> list[dict[str, Any]]:
    """Project parametric SVG primitives (`rect/circle/ellipse/polyline/polygon/line/path/text`) into editable OOXML shapes without a browser."""
    bx, by, bw, bh = rect
    try:
        root = ET.fromstring(svg_markup)
    except ET.ParseError:
        return []
    vb_raw = root.attrib.get("viewBox", "0 0 1200 540").split()
    vb_x = float(vb_raw[0]) if len(vb_raw) == 4 else 0.0
    vb_y = float(vb_raw[1]) if len(vb_raw) == 4 else 0.0
    vb_w = max(1.0, float(vb_raw[2]) if len(vb_raw) == 4 else 1200.0)
    vb_h = max(1.0, float(vb_raw[3]) if len(vb_raw) == 4 else 540.0)
    sx = bw / vb_w
    sy = bh / vb_h

    def _map_x(vx: float) -> float:
        return bx + (vx - vb_x) * sx

    def _map_y(vy: float) -> float:
        return by + (vy - vb_y) * sy

    elems: list[dict[str, Any]] = []

    def _walk_svg(node: ET.Element, tx_off: float = 0.0, ty_off: float = 0.0) -> None:
        tag = node.tag.split("}")[-1].lower()
        if tag in ("defs", "marker", "style", "clippath", "mask", "lineargradient", "radialgradient"):
            return
        tr = node.attrib.get("transform", "")
        tm = re.search(r"translate\(\s*([-+]?\d*\.?\d+)(?:[\s,]+([-+]?\d*\.?\d+))?\s*\)", tr)
        cur_tx = tx_off + (float(tm.group(1)) if tm else 0.0)
        cur_ty = ty_off + (float(tm.group(2)) if (tm and tm.group(2)) else 0.0)

        if tag == "rect":
            fill_a = node.attrib.get("fill", "")
            stroke_a = node.attrib.get("stroke", "")
            no_fill = _is_svg_none(fill_a) if "fill" in node.attrib else False
            no_stroke = _is_svg_none(stroke_a)
            if not (no_fill and no_stroke):
                rw = float(node.attrib.get("width") or 0) * sx
                rh = float(node.attrib.get("height") or 0) * sy
                if rw >= 4 and rh >= 3:
                    rx = _map_x(float(node.attrib.get("x") or 0) + cur_tx)
                    ry = _map_y(float(node.attrib.get("y") or 0) + cur_ty)
                    f_role = _svg_color_role(fill_a, "bg2")
                    b_role = _svg_color_role(stroke_a, "tx2" if (no_fill or f_role == "bg2") else f_role)
                    raw_rx = float(node.attrib.get("rx") or node.attrib.get("ry") or 0)
                    item: dict[str, Any] = {
                        "kind": "panel",
                        "x": rx, "y": ry, "w": rw, "h": rh,
                        "radiusPx": raw_rx * min(sx, sy),
                        "noFill": no_fill,
                        "fillRole": f_role,
                        "noStroke": no_stroke and not no_fill and "stroke" in node.attrib and stroke_a == "none",
                        "borderRole": b_role,
                        "strokeWidthPx": float(node.attrib.get("stroke-width") or 1.2),
                        "isHighlight": (not no_fill and f_role != "bg2") or (not no_stroke and b_role != "tx2"),
                        "groupId": group_id,
                    }
                    dash = _parse_svg_dash(node)
                    if dash:
                        item["dash"] = dash
                    elems.append(item)
        elif tag in ("circle", "ellipse"):
            fill_a = node.attrib.get("fill", "")
            stroke_a = node.attrib.get("stroke", "")
            no_fill = _is_svg_none(fill_a) if "fill" in node.attrib else False
            no_stroke = _is_svg_none(stroke_a)
            if tag == "circle":
                rad_x = rad_y = float(node.attrib.get("r") or 0)
            else:
                rad_x = float(node.attrib.get("rx") or 0)
                rad_y = float(node.attrib.get("ry") or 0)
            if not (no_fill and no_stroke) and min(rad_x * sx, rad_y * sy) >= 2.5:
                cx = _map_x(float(node.attrib.get("cx") or 0) + cur_tx)
                cy = _map_y(float(node.attrib.get("cy") or 0) + cur_ty)
                rw, rh = rad_x * 2 * sx, rad_y * 2 * sy
                f_role = _svg_color_role(fill_a, "accent1")
                b_role = _svg_color_role(stroke_a, "accent1" if no_fill else f_role)
                item = {
                    "kind": "oval",
                    "x": cx - rw / 2, "y": cy - rh / 2, "w": rw, "h": rh,
                    "noFill": no_fill,
                    "fillRole": f_role,
                    "noStroke": no_stroke and not no_fill and stroke_a == "none",
                    "borderRole": b_role,
                    "strokeWidthPx": float(node.attrib.get("stroke-width") or 1.2),
                    "groupId": group_id,
                }
                dash = _parse_svg_dash(node)
                if dash:
                    item["dash"] = dash
                elems.append(item)
        elif tag == "polyline":
            stroke_a = node.attrib.get("stroke", "")
            if not _is_svg_none(stroke_a):
                nums = [float(v) for v in re.findall(r"[-+]?\d*\.?\d+", node.attrib.get("points", ""))]
                if len(nums) >= 4:
                    pts_pl = [(_map_x(nums[k] + cur_tx), _map_y(nums[k + 1] + cur_ty)) for k in range(0, len(nums) - 1, 2)]
                    has_arr = bool(node.attrib.get("marker-end"))
                    has_start = bool(node.attrib.get("marker-start"))
                    c_role = _svg_color_role(stroke_a, "tx2")
                    w_px = float(node.attrib.get("stroke-width") or 1.8)
                    dash = _parse_svg_dash(node)
                    for idx_p in range(len(pts_pl) - 1):
                        ln_item: dict[str, Any] = {
                            "kind": "line",
                            "x1": pts_pl[idx_p][0], "y1": pts_pl[idx_p][1],
                            "x2": pts_pl[idx_p + 1][0], "y2": pts_pl[idx_p + 1][1],
                            "colorRole": c_role,
                            "widthPx": w_px,
                            "hasStartArrow": has_start and (idx_p == 0),
                            "hasEndArrow": has_arr and (idx_p == len(pts_pl) - 2),
                            "groupId": group_id,
                        }
                        if dash:
                            ln_item["dash"] = dash
                        elems.append(ln_item)
        elif tag == "polygon":
            fill_a = node.attrib.get("fill", "")
            stroke_a = node.attrib.get("stroke", "")
            no_fill = _is_svg_none(fill_a) if "fill" in node.attrib else False
            no_stroke = _is_svg_none(stroke_a)
            nums = [float(v) for v in re.findall(r"[-+]?\d*\.?\d+", node.attrib.get("points", ""))]
            if not (no_fill and no_stroke) and len(nums) >= 6:
                xs = [_map_x(nums[i] + cur_tx) for i in range(0, len(nums) - 1, 2)]
                ys = [_map_y(nums[i + 1] + cur_ty) for i in range(0, len(nums) - 1, 2)]
                min_x, max_x = min(xs), max(xs)
                min_y, max_y = min(ys), max(ys)
                if (max_x - min_x) >= 4 and (max_y - min_y) >= 4:
                    n_pts = len(xs)
                    pkind = "triangle" if n_pts == 3 else ("chevron" if n_pts >= 5 else "diamond")
                    f_role = _svg_color_role(fill_a, "accent1")
                    b_role = _svg_color_role(stroke_a, "accent1" if no_fill else f_role)
                    item = {
                        "kind": pkind,
                        "x": min_x, "y": min_y, "w": max_x - min_x, "h": max_y - min_y,
                        "noFill": no_fill,
                        "fillRole": f_role,
                        "noStroke": no_stroke and not no_fill and stroke_a == "none",
                        "borderRole": b_role,
                        "strokeWidthPx": float(node.attrib.get("stroke-width") or 1.2),
                        "groupId": group_id,
                    }
                    dash = _parse_svg_dash(node)
                    if dash:
                        item["dash"] = dash
                    elems.append(item)
        elif tag == "line":
            stroke_a = node.attrib.get("stroke", "")
            if not _is_svg_none(stroke_a):
                x1 = _map_x(float(node.attrib.get("x1") or 0) + cur_tx)
                y1 = _map_y(float(node.attrib.get("y1") or 0) + cur_ty)
                x2 = _map_x(float(node.attrib.get("x2") or 0) + cur_tx)
                y2 = _map_y(float(node.attrib.get("y2") or 0) + cur_ty)
                ln_item = {
                    "kind": "line",
                    "x1": x1, "y1": y1, "x2": x2, "y2": y2,
                    "colorRole": _svg_color_role(stroke_a, "tx2"),
                    "widthPx": float(node.attrib.get("stroke-width") or 1.8),
                    "hasStartArrow": bool(node.attrib.get("marker-start")),
                    "hasEndArrow": bool(node.attrib.get("marker-end")),
                    "groupId": group_id,
                }
                dash = _parse_svg_dash(node)
                if dash:
                    ln_item["dash"] = dash
                elems.append(ln_item)
        elif tag == "path":
            fill_a = node.attrib.get("fill", "")
            stroke_a = node.attrib.get("stroke", "")
            no_fill = _is_svg_none(fill_a) if "fill" in node.attrib else False
            no_stroke = _is_svg_none(stroke_a)
            if not (no_fill and no_stroke):
                d_raw = node.attrib.get("d", "")
                has_curve_or_close = bool(re.search(r"[CQSTAZ]", d_raw, re.IGNORECASE))
                dash = _parse_svg_dash(node)
                if no_fill and not has_curve_or_close:
                    pts = _parse_svg_polyline_d(d_raw)
                    if pts and len(pts) >= 2:
                        has_arr = bool(node.attrib.get("marker-end"))
                        has_start = bool(node.attrib.get("marker-start"))
                        c_role = _svg_color_role(stroke_a, "tx2")
                        w_px = float(node.attrib.get("stroke-width") or 1.8)
                        for idx_p in range(len(pts) - 1):
                            p1x, p1y = _map_x(pts[idx_p][0] + cur_tx), _map_y(pts[idx_p][1] + cur_ty)
                            p2x, p2y = _map_x(pts[idx_p + 1][0] + cur_tx), _map_y(pts[idx_p + 1][1] + cur_ty)
                            ln_item = {
                                "kind": "line",
                                "x1": p1x, "y1": p1y, "x2": p2x, "y2": p2y,
                                "colorRole": c_role,
                                "widthPx": w_px,
                                "hasStartArrow": has_start and (idx_p == 0),
                                "hasEndArrow": has_arr and (idx_p == len(pts) - 2),
                                "groupId": group_id,
                            }
                            if dash:
                                ln_item["dash"] = dash
                            elems.append(ln_item)
                else:
                    cmds = _parse_svg_path_commands(d_raw)
                    if cmds:
                        t_cmds: list[list[Any]] = []
                        all_xs: list[float] = []
                        all_ys: list[float] = []
                        for op, nums in cmds:
                            if op == "Z":
                                t_cmds.append(["Z", []])
                            else:
                                mapped: list[float] = []
                                for k in range(0, len(nums) - 1, 2):
                                    mx = _map_x(nums[k] + cur_tx)
                                    my = _map_y(nums[k + 1] + cur_ty)
                                    mapped.extend([mx, my])
                                    all_xs.append(mx)
                                    all_ys.append(my)
                                t_cmds.append([op, mapped])
                        if all_xs and all_ys:
                            min_px, max_px = min(all_xs), max(all_xs)
                            min_py, max_py = min(all_ys), max(all_ys)
                            f_role = _svg_color_role(fill_a, "accent1")
                            b_role = _svg_color_role(stroke_a, "tx2" if no_fill else f_role)
                            style_str = str(node.attrib.get("style") or "")
                            m_op = re.search(r"opacity\s*:\s*([0-9.]+)", style_str)
                            op_v = float(m_op.group(1)) if m_op else float(node.attrib.get("fill-opacity") or node.attrib.get("opacity") or 1.0)
                            if "soft" in str(fill_a).lower():
                                op_v = min(op_v, 0.22)
                            cust_item: dict[str, Any] = {
                                "kind": "cust_path",
                                "x": min_px,
                                "y": min_py,
                                "w": max(2.0, max_px - min_px),
                                "h": max(2.0, max_py - min_py),
                                "cmds": t_cmds,
                                "noFill": no_fill,
                                "fillRole": f_role,
                                "noStroke": no_stroke,
                                "borderRole": b_role,
                                "strokeWidthPx": float(node.attrib.get("stroke-width") or 1.8),
                                "hasStartArrow": bool(node.attrib.get("marker-start")),
                                "hasEndArrow": bool(node.attrib.get("marker-end")),
                                "groupId": group_id,
                            }
                            if not no_fill and op_v < 0.88:
                                cust_item["fillTransparency"] = max(5, min(95, int(round((1.0 - op_v) * 100))))
                            if dash:
                                cust_item["dash"] = dash
                            elems.append(cust_item)
        elif tag == "text":
            base_fs = float(re.sub(r"[^0-9.]", "", node.attrib.get("font-size") or "16") or 16.0)
            base_fw = node.attrib.get("font-weight", "400")
            base_fill = node.attrib.get("fill", "")
            anchor = node.attrib.get("text-anchor", "start")
            align = "center" if anchor == "middle" else ("right" if anchor == "end" else "left")

            tspans = [ch for ch in node if ch.tag.split("}")[-1].lower() == "tspan"]
            runs: list[dict[str, Any]] = []
            lines_w: list[float] = []
            cur_line_w = 0.0
            line_count = 1

            def _push_ir_run(raw_t: str, fs_attr: str, fw_attr: str, fill_attr: str, new_line: bool) -> None:
                nonlocal cur_line_w, line_count
                cleaned = " ".join(raw_t.split())
                if not cleaned:
                    return
                if new_line and runs:
                    runs[-1]["breakAfter"] = True
                    lines_w.append(cur_line_w)
                    cur_line_w = 0.0
                    line_count += 1
                r_fs = float(re.sub(r"[^0-9.]", "", fs_attr) or base_fs)
                fs_px = max(11.5, r_fs * min(sx, sy))
                is_b = fw_attr == "bold" or (fw_attr.isdigit() and int(fw_attr) >= 600)
                runs.append({
                    "text": cleaned if new_line or not runs else (" " + cleaned if not runs[-1]["text"].endswith(" ") else cleaned),
                    "bold": is_b,
                    "fontSizePx": fs_px,
                    "colorRole": _svg_color_role(fill_attr or base_fill, "tx1"),
                    "align": align,
                    "breakAfter": False,
                })
                cur_line_w += svg_charts.estimate_px_width(cleaned, fs_px)

            if not tspans:
                txt = " ".join("".join(node.itertext()).split()).strip()
                if txt:
                    _push_ir_run(txt, str(base_fs), base_fw, base_fill, False)
            else:
                if node.text and node.text.strip():
                    _push_ir_run(node.text, str(base_fs), base_fw, base_fill, False)
                prev_y = node.attrib.get("y")
                for sp_el in tspans:
                    dy_raw = sp_el.attrib.get("dy")
                    y_raw = sp_el.attrib.get("y")
                    dy_v = float(re.sub(r"[^0-9.+-]", "", dy_raw) or 0.0) if dy_raw else 0.0
                    is_nl = bool(runs) and (
                        abs(dy_v) > 1.5
                        or (y_raw is not None and prev_y is not None and abs(float(y_raw) - float(prev_y)) > 2.0)
                    )
                    if y_raw is not None:
                        prev_y = y_raw
                    sp_txt = "".join(sp_el.itertext())
                    _push_ir_run(
                        sp_txt,
                        sp_el.attrib.get("font-size", str(base_fs)),
                        sp_el.attrib.get("font-weight", base_fw),
                        sp_el.attrib.get("fill", base_fill),
                        is_nl,
                    )
                    if sp_el.tail and sp_el.tail.strip():
                        _push_ir_run(sp_el.tail, str(base_fs), base_fw, base_fill, False)

            if runs:
                lines_w.append(cur_line_w)
                max_fs_px = max(r["fontSizePx"] for r in runs)
                est_w = max(24.0, max(lines_w) * 1.14 + 12.0)
                est_h = max(16.0, max_fs_px * 1.22 * line_count)
                tx = _map_x(float(node.attrib.get("x") or 0) + cur_tx)
                ty = _map_y(float(node.attrib.get("y") or 0) + cur_ty) - max_fs_px * 0.90
                if align == "center":
                    tx -= est_w / 2.0
                elif align == "right":
                    tx -= est_w
                elems.append({
                    "kind": "text",
                    "x": max(0.0, tx), "y": max(0.0, ty), "w": est_w, "h": est_h,
                    "align": align,
                    "valign": "top" if line_count > 1 else "middle",
                    "isHeading": False,
                    "isSingleLine": line_count == 1,
                    "runs": runs,
                    "groupId": group_id,
                })
            return

        for child in node:
            _walk_svg(child, cur_tx, cur_ty)

    _walk_svg(root)
    return elems


_IR_MEDIA_MIME = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".gif": "image/gif",
}


def _resolve_ir_media_data_uri(src: str, base_dir: Path | None) -> str | None:
    if not src:
        return None
    if src.startswith("data:image/"):
        return src
    if base_dir is None or src.startswith(("http://", "https://", "//")):
        return None
    root = base_dir.resolve()
    cand = (root / src).resolve()
    if not cand.is_relative_to(root):
        raise ValueError(f"Blocked DeckIR media path traversal outside {root}: {src!r}")
    mime = _IR_MEDIA_MIME.get(cand.suffix.lower())
    if cand.is_file() and mime:
        encoded = base64.b64encode(cand.read_bytes()).decode("ascii")
        return f"data:{mime};base64,{encoded}"
    return None


def ir_to_pptx_payload(ir: dict[str, Any], theme_spec: dict[str, Any], base_dir: Path | None = None) -> dict[str, Any]:
    """Compile DeckIR v4.0/v4.1/v4.2 directly to a native `pptx_render.js` payload with zero browser startup."""
    slides_norm = expand_ir_pagination_and_storyline(normalize_spec_to_ir(ir))
    dp_map, src_map = _build_dp_and_src_maps(slides_norm)
    deck_w = int(slides_norm.get("width") or 1920)
    deck_h = int(slides_norm.get("height") or 1080)
    footer_org = str(slides_norm.get("footer") or slides_norm.get("title") or "Strategic Advisory")
    slides_out: list[dict[str, Any]] = []
    svg_grp_seq = 0

    # Expand multi-tab slides into dedicated continuation slides (1:1 parity with `dom` mode)
    pptx_slides: list[dict[str, Any]] = []
    for raw_sl in slides_norm.get("slides") or []:
        blks_raw = list(raw_sl.get("blocks") or [])
        tab_blk_idx = next(
            (i for i, b in enumerate(blks_raw) if isinstance(b, dict) and b.get("kind") == "tabs" and len(b.get("tabs") or []) > 1),
            -1,
        )
        if tab_blk_idx < 0:
            pptx_slides.append(raw_sl)
            continue
        tab_list = list(blks_raw[tab_blk_idx].get("tabs") or [])
        m_tabs = len(tab_list)
        for ti, tb in enumerate(tab_list):
            sl_tb = copy.deepcopy(raw_sl)
            if ti > 0:
                sl_tb["id"] = f"{raw_sl.get('id', 'slide')}-tab-{ti + 1}"
            tb_lbl = str(tb.get("label") or f"Tab {ti + 1}")
            sl_tb["title"] = f"{raw_sl.get('title', '')} · [{ti + 1}/{m_tabs}] {tb_lbl}"
            new_blks = list(blks_raw)
            new_blks[tab_blk_idx] = {"kind": "tabs", "tabs": [tb], "_allTabLabels": [str(x.get("label", "")) for x in tab_list], "_activeTabIdx": ti}
            sl_tb["blocks"] = new_blks
            pptx_slides.append(sl_tb)

    for sl in pptx_slides:
        role = str(sl.get("role") or "content")
        layout = str(sl.get("layout") or "split")
        status = str(sl.get("status") or "filled")
        elems: list[dict[str, Any]] = []
        title = str(sl.get("title") or "")
        eyebrow = str(sl.get("eyebrow") or sl.get("chapter") or "")

        if role in ("cover", "closing", "section"):
            if eyebrow:
                elems.append({
                    "kind": "text", "x": 160, "y": 320, "w": 1600, "h": 48,
                    "align": "center", "valign": "middle", "isHeading": False,
                    "runs": [{"text": eyebrow.upper(), "bold": True, "fontSizePx": 18, "colorRole": "accent1", "align": "center", "breakAfter": False}],
                })
            elems.append({
                "kind": "text", "x": 140, "y": 400, "w": 1640, "h": 150,
                "align": "center", "valign": "middle", "isHeading": True,
                "runs": [{"text": title, "bold": True, "fontSizePx": 58, "colorRole": "tx1", "align": "center", "breakAfter": False}],
            })
            if sl.get("subtitle"):
                elems.append({
                    "kind": "text", "x": 240, "y": 570, "w": 1440, "h": 90,
                    "align": "center", "valign": "top", "isHeading": False,
                    "runs": [{"text": str(sl["subtitle"]), "bold": False, "fontSizePx": 26, "colorRole": "tx2", "align": "center", "breakAfter": False}],
                })
        elif layout == "blackout-statement":
            if eyebrow:
                elems.append({
                    "kind": "text", "x": 180, "y": 290, "w": 1560, "h": 44,
                    "align": "center", "valign": "middle", "isHeading": False,
                    "runs": [{"text": eyebrow.upper(), "bold": True, "fontSizePx": 16, "colorRole": "accent1", "align": "center", "breakAfter": False}],
                })
            elems.append({
                "kind": "text", "x": 140, "y": 360, "w": 1640, "h": 240,
                "align": "center", "valign": "middle", "isHeading": True,
                "runs": [{"text": title, "bold": True, "fontSizePx": 56, "colorRole": "tx1", "align": "center", "breakAfter": False}],
            })
            if sl.get("subtitle"):
                elems.append({
                    "kind": "text", "x": 240, "y": 620, "w": 1440, "h": 80,
                    "align": "center", "valign": "top", "isHeading": False,
                    "runs": [{"text": str(sl["subtitle"]), "bold": False, "fontSizePx": 24, "colorRole": "tx2", "align": "center", "breakAfter": False}],
                })
        elif layout == "full-bleed-media":
            blocks = list(sl.get("blocks") or [])
            media_blk = next((b for b in blocks if b.get("kind") == "media"), None)
            if media_blk:
                uri = _resolve_ir_media_data_uri(str(media_blk.get("src") or "").strip(), base_dir)
                if uri:
                    elems.append({"kind": "image", "x": 0.0, "y": 0.0, "w": float(deck_w), "h": float(deck_h), "dataUri": uri})
            cap_runs: list[dict[str, Any]] = []
            if eyebrow:
                cap_runs.append({"text": eyebrow.upper(), "bold": True, "fontSizePx": 15, "colorRole": "accent1", "breakAfter": True, "paraSpaceAfterPt": 4})
            cap_runs.append({"text": title, "bold": True, "fontSizePx": 36, "colorRole": "tx1", "breakAfter": bool(sl.get("subtitle") or (media_blk and media_blk.get("caption"))), "paraSpaceAfterPt": 6})
            sub_txt = str(sl.get("subtitle") or (media_blk.get("caption") if media_blk else "") or "")
            if sub_txt:
                cap_runs.append({"text": sub_txt, "bold": False, "fontSizePx": 18, "colorRole": "tx2", "breakAfter": False})
            elems.append({
                "kind": "card_text", "x": 72.0, "y": float(deck_h - 270), "w": float(deck_w - 144), "h": 190.0,
                "radiusPx": 14, "fillRole": "bg2", "borderRole": "accent1", "isHighlight": False,
                "padPx": [16, 24, 16, 24], "valign": "middle", "runs": cap_runs,
            })
        else:
            _, phs = _deck_evidence.collect_point_refs(sl)
            if eyebrow:
                elems.append({
                    "kind": "text", "x": 72, "y": 40, "w": 1350, "h": 34,
                    "align": "left", "valign": "middle", "isHeading": False,
                    "runs": [{"text": eyebrow.upper(), "bold": True, "fontSizePx": 15, "colorRole": "accent1", "align": "left", "breakAfter": False}],
                })
            if status in ("ghost", "drafted") or phs:
                elems.append({
                    "kind": "card_text", "x": 1430, "y": 36, "w": 418, "h": 38,
                    "radiusPx": 18, "fillRole": "bg2", "borderRole": "accent4", "isHighlight": True,
                    "padPx": [4, 12, 4, 12], "valign": "middle",
                    "runs": [{"text": "ILLUSTRATIVE — DATA NEEDED", "bold": True, "fontSizePx": 14, "colorRole": "accent4", "align": "center", "breakAfter": False}],
                })
            elems.append({
                "kind": "text", "x": 72, "y": 78, "w": 1776, "h": 74,
                "align": "left", "valign": "middle", "isHeading": True,
                "runs": [{"text": title, "bold": True, "fontSizePx": 34, "colorRole": "tx1", "align": "left", "breakAfter": False}],
            })

            blocks = list(sl.get("blocks") or [])
            assumps = list(sl.get("assumptions") or [])
            basis_terms = list(sl.get("basis") or [])
            body_bottom = 870.0 if (assumps and basis_terms) else (918.0 if (assumps or basis_terms) else 972.0)
            body_top = 172.0
            body_h = body_bottom - body_top

            if status == "ghost" and not blocks:
                reqs = [str(r.get("description", "")) for r in (sl.get("dataRequirements") or []) if isinstance(r, dict)]
                ghost_txt = " | ".join(reqs) if reqs else "待锁定故事线后补齐实证数据"
                elems.append({
                    "kind": "card_text", "x": 72.0, "y": body_top, "w": 1776.0, "h": body_h,
                    "radiusPx": 14, "fillRole": "bg2", "borderRole": "accent4", "isHighlight": False,
                    "padPx": [20, 24, 20, 24], "valign": "middle",
                    "runs": [
                        {"text": f"GHOST WIREFRAME ({layout})", "bold": True, "fontSizePx": 18, "colorRole": "accent1", "breakAfter": True, "paraSpaceAfterPt": 8},
                        {"text": f"Data needed: {ghost_txt}", "bold": False, "fontSizePx": 18, "colorRole": "tx2", "breakAfter": False},
                    ],
                })

            use_2col = len(blocks) == 2 and layout in ("split", "comparison", "biostat-split", "kpi-scene")
            rects: list[tuple[float, float, float, float]] = []
            if layout == "split-photo-bleed" and len(blocks) == 2:
                if blocks[0].get("kind") == "media":
                    rects = [(0.0, 0.0, 960.0, float(deck_h)), (1016.0, body_top, 832.0, body_h)]
                else:
                    rects = [(72.0, body_top, 832.0, body_h), (960.0, 0.0, 960.0, float(deck_h))]
            elif use_2col:
                rects = [(72.0, body_top, 852.0, body_h), (960.0, body_top, 888.0, body_h)]
            elif blocks:
                n_blk = len(blocks)
                gap = 20.0
                row_h = (body_h - gap * (n_blk - 1)) / n_blk
                for bi in range(n_blk):
                    rects.append((72.0, body_top + bi * (row_h + gap), 1776.0, row_h))

            for blk, (bx, by, bw, bh) in zip(blocks, rects):
                bkind = blk.get("kind", "text")
                if bkind == "kpi":
                    res = _deck_evidence.resolve_point(blk.get("value", ""), dp_map)
                    elems.append({
                        "kind": "card_text", "x": bx, "y": by, "w": bw, "h": bh,
                        "radiusPx": 14, "fillRole": "bg2", "borderRole": "accent1", "isHighlight": True,
                        "padPx": [16, 20, 16, 20], "valign": "middle",
                        "runs": [
                            {"text": res["text"], "bold": True, "fontSizePx": 56, "colorRole": "accent4" if res["isPlaceholder"] else "accent1", "breakAfter": True},
                            {"text": str(blk.get("label", "")), "bold": True, "fontSizePx": 22, "colorRole": "tx1", "breakAfter": bool(blk.get("sublabel") or res["isPlaceholder"])},
                            *([{"text": str(blk.get("sublabel") or f"Data needed: {res['label']}"), "bold": False, "fontSizePx": 16, "colorRole": "tx2", "breakAfter": False}] if (blk.get("sublabel") or res["isPlaceholder"]) else []),
                        ],
                    })
                elif bkind in ("cards", "bento"):
                    items = list(blk.get("items") or [])
                    cols = max(1, min(4, int(blk.get("columns") or (3 if bkind == "bento" else min(len(items) or 1, 3)))))
                    rows_cnt = max(1, (len(items) + cols - 1) // cols)
                    cg, rg = 18.0, 16.0
                    cw = (bw - cg * (cols - 1)) / cols
                    ch = (bh - rg * (rows_cnt - 1)) / rows_cnt
                    for ci, it in enumerate(items):
                        r_i, c_i = divmod(ci, cols)
                        cx = bx + c_i * (cw + cg)
                        cy = by + r_i * (ch + rg)
                        hi = bool(it.get("highlight"))
                        runs_c: list[dict[str, Any]] = []
                        if it.get("title"):
                            runs_c.append({"text": str(it.get("title", "")), "bold": True, "fontSizePx": 20, "colorRole": "tx1", "breakAfter": True, "paraSpaceAfterPt": 4})
                        if "value" in it or "point" in it:
                            rv = _deck_evidence.resolve_point(it.get("point", it.get("value")), dp_map)
                            runs_c.append({"text": rv["text"], "bold": True, "fontSizePx": 26, "colorRole": "accent1", "breakAfter": True, "paraSpaceAfterPt": 4})
                        body_c = str(it.get("body", it.get("desc", "")))
                        if body_c:
                            runs_c.append({"text": body_c, "bold": False, "fontSizePx": 16, "colorRole": "tx2", "breakAfter": False})
                        elems.append({
                            "kind": "card_text", "x": cx, "y": cy, "w": cw, "h": ch,
                            "radiusPx": 12, "fillRole": "bg2", "borderRole": "accent1" if hi else "tx2", "isHighlight": hi,
                            "padPx": [12, 16, 12, 16], "valign": "top",
                            "runs": runs_c or [{"text": "-", "bold": False, "fontSizePx": 16, "colorRole": "tx2", "breakAfter": False}],
                        })
                elif bkind in ("table", "scorecard_table"):
                    headers = list(blk.get("headers") or [])
                    rows_raw = list(blk.get("rows") or [])
                    tbl_rows = []
                    if headers:
                        tbl_rows.append([{"text": str(h), "isHeader": True, "align": "left", "colorRole": "accent1"} for h in headers])
                    for rr in rows_raw:
                        cells_iter = rr.get("cells", []) if isinstance(rr, dict) else (rr if isinstance(rr, list) else [])
                        row_cells = []
                        for c in cells_iter:
                            c_role = "tx1"
                            if isinstance(c, dict) and "status" in c:
                                st_k = str(c.get("status", "")).lower()
                                c_role = "accent5" if st_k == "fail" else ("accent4" if st_k == "watch" else "accent1")
                                c_txt = str(c.get("text") or st_k.upper())
                            elif isinstance(c, dict) and "sparkbar" in c:
                                c_role = "accent1"
                                c_txt = _deck_evidence.resolve_point(c.get("point", c.get("text", f"{c['sparkbar']}%")), dp_map)["text"]
                            elif isinstance(c, dict) and "harvey" in c:
                                c_txt = f"{c.get('harvey', 0)}% {c.get('label', '')}".strip()
                            else:
                                c_txt = _deck_evidence.resolve_point(c, dp_map)["text"]
                            row_cells.append({"text": c_txt, "isHeader": False, "align": "left", "colorRole": c_role})
                        if row_cells:
                            tbl_rows.append(row_cells)
                    ncols = max(1, len(headers) or (len(tbl_rows[0]) if tbl_rows else 1))
                    elems.append({
                        "kind": "table", "x": bx, "y": by, "w": bw, "h": bh,
                        "colWidths": [bw / ncols] * ncols,
                        "rows": tbl_rows,
                    })
                elif bkind == "from_to":
                    f_lbl = str(blk.get("fromLabel") or "From")
                    t_lbl = str(blk.get("toLabel") or "To")
                    tbl_rows = [[
                        {"text": "维度", "isHeader": True, "align": "left", "colorRole": "tx2"},
                        {"text": f_lbl, "isHeader": True, "align": "left", "colorRole": "tx2"},
                        {"text": t_lbl, "isHeader": True, "align": "left", "colorRole": "accent1"},
                    ]]
                    for rw in list(blk.get("rows") or []):
                        if isinstance(rw, dict):
                            tbl_rows.append([
                                {"text": str(rw.get("label", "")), "isHeader": False, "align": "left", "colorRole": "tx1"},
                                {"text": str(rw.get("from", "")), "isHeader": False, "align": "left", "colorRole": "tx2"},
                                {"text": str(rw.get("to", "")), "isHeader": False, "align": "left", "colorRole": "accent1"},
                            ])
                    elems.append({
                        "kind": "table", "x": bx, "y": by, "w": bw, "h": bh,
                        "colWidths": [bw * 0.2, bw * 0.38, bw * 0.42],
                        "rows": tbl_rows,
                    })
                elif bkind == "equation":
                    terms = list(blk.get("terms") or [])
                    n_t = max(1, len(terms))
                    cw = (bw - 14.0 * (n_t - 1)) / n_t
                    eq_h = min(150.0, bh * 0.48)
                    for ti, term in enumerate(terms):
                        tx = bx + ti * (cw + 14.0)
                        op_prefix = f"{term['op']} " if (ti > 0 and term.get("op")) else ""
                        rv = _deck_evidence.resolve_point(term.get("point", term.get("value", "")), dp_map)
                        is_res = bool(term.get("highlight")) or term.get("op") == "=" or ti == n_t - 1
                        elems.append({
                            "kind": "card_text", "x": tx, "y": by, "w": cw, "h": eq_h,
                            "radiusPx": 10, "fillRole": "bg2", "borderRole": "accent1" if is_res else "tx2", "isHighlight": is_res,
                            "padPx": [10, 12, 10, 12], "valign": "middle",
                            "runs": [
                                {"text": f"{op_prefix}{term.get('label', '')}", "bold": True, "fontSizePx": 15, "colorRole": "tx2", "breakAfter": True},
                                {"text": rv["text"], "bold": True, "fontSizePx": 26, "colorRole": "accent1" if is_res else "tx1", "breakAfter": False},
                            ],
                        })
                    eq_assumps = list(blk.get("assumptions") or [])
                    if eq_assumps and bh - eq_h > 50:
                        elems.append({
                            "kind": "card_text", "x": bx, "y": by + eq_h + 16.0, "w": bw, "h": bh - eq_h - 16.0,
                            "radiusPx": 10, "fillRole": "bg2", "borderRole": "tx2", "isHighlight": False,
                            "padPx": [12, 16, 12, 16], "valign": "top",
                            "runs": [
                                {"text": str(blk.get("assumptionsHeader") or "关键测算假设"), "bold": True, "fontSizePx": 16, "colorRole": "accent1", "breakAfter": True, "paraSpaceAfterPt": 4},
                                *[{"text": str(a), "bold": False, "fontSizePx": 15, "colorRole": "tx1", "bullet": True, "breakAfter": idx_a < len(eq_assumps) - 1} for idx_a, a in enumerate(eq_assumps)],
                            ],
                        })
                elif bkind == "tabs":
                    tab_items = list(blk.get("tabs") or [])
                    all_lbls = list(blk.get("_allTabLabels") or [str(t.get("label", "")) for t in tab_items])
                    act_ti = int(blk.get("_activeTabIdx") or 0)
                    bar_y = by
                    panel_y = by
                    panel_h = bh
                    if len(all_lbls) > 1:
                        bar_h = 40.0
                        pill_w = (bw - 12.0 * (len(all_lbls) - 1)) / len(all_lbls)
                        for li_idx, lbl_txt in enumerate(all_lbls):
                            is_act = li_idx == act_ti
                            elems.append({
                                "kind": "card_text", "x": bx + li_idx * (pill_w + 12.0), "y": bar_y, "w": pill_w, "h": bar_h,
                                "radiusPx": 8, "fillRole": "bg2", "borderRole": "accent1" if is_act else "tx2", "isHighlight": is_act,
                                "padPx": [6, 10, 6, 10], "valign": "middle",
                                "runs": [{"text": lbl_txt, "bold": True, "fontSizePx": 15, "colorRole": "accent1" if is_act else "tx2", "align": "center", "breakAfter": False}],
                            })
                        panel_y = by + bar_h + 12.0
                        panel_h = max(80.0, bh - bar_h - 12.0)
                    tb = tab_items[0] if tab_items else {}
                    runs_t: list[dict[str, Any]] = []
                    if tb.get("title") or tb.get("label"):
                        runs_t.append({"text": str(tb.get("title") or tb.get("label") or ""), "bold": True, "fontSizePx": 20, "colorRole": "accent1", "breakAfter": True, "paraSpaceAfterPt": 6})
                    for p in tb.get("paragraphs") or []:
                        runs_t.append({"text": str(p), "bold": False, "fontSizePx": 17, "colorRole": "tx2", "breakAfter": True, "paraSpaceAfterPt": 6})
                    for b in tb.get("bullets") or []:
                        runs_t.append({"text": str(b), "bold": False, "fontSizePx": 17, "colorRole": "tx1", "bullet": True, "breakAfter": True, "paraSpaceAfterPt": 5})
                    if runs_t:
                        runs_t[-1]["breakAfter"] = False
                    elems.append({
                        "kind": "card_text", "x": bx, "y": panel_y, "w": bw, "h": panel_h,
                        "radiusPx": 10, "fillRole": "bg2", "borderRole": "accent1", "isHighlight": True,
                        "padPx": [16, 20, 16, 20], "valign": "top",
                        "runs": runs_t or [{"text": "-", "bold": False, "fontSizePx": 16, "colorRole": "tx2", "breakAfter": False}],
                    })
                elif bkind == "chart":
                    raw_cspec = blk.get("spec") or {}
                    resolved_cspec = _resolve_chart_points(raw_cspec, dp_map)
                    if resolved_cspec.get("type") == "estimate_model" and dp_map:
                        resolved_cspec = dict(resolved_cspec)
                        resolved_cspec.setdefault("_dp_values", {
                            k: float(v["value"]) for k, v in dp_map.items()
                            if isinstance(v.get("value"), (int, float)) and not isinstance(v.get("value"), bool)
                        })
                        if isinstance(resolved_cspec.get("result_ref"), str) and resolved_cspec["result_ref"] in dp_map:
                            rdp = dp_map[resolved_cspec["result_ref"]]
                            resolved_cspec.setdefault("calc", rdp.get("calc", ""))
                            resolved_cspec.setdefault("base_result", rdp.get("value", 0.0))
                            resolved_cspec.setdefault("unit", rdp.get("unit", ""))
                    native_c = _build_native_chart_from_spec(resolved_cspec, (bx, by, bw, bh))
                    if native_c:
                        elems.append(native_c)
                    else:
                        svg_grp_seq += 1
                        svg_markup = svg_charts.render_chart_spec(resolved_cspec)
                        projected = _project_svg_to_pptx_elements(svg_markup, (bx, by, bw, bh), f"ir_svg_{svg_grp_seq}")
                        elems.extend(projected)
                elif bkind == "media":
                    raw_src = str(blk.get("src") or "").strip()
                    data_uri = _resolve_ir_media_data_uri(raw_src, base_dir)
                    cap = str(blk.get("caption") or "").strip()
                    if data_uri:
                        img_h = max(80.0, bh - (38.0 if cap else 0.0))
                        elems.append({"kind": "image", "x": bx, "y": by, "w": bw, "h": img_h, "dataUri": data_uri})
                        if cap:
                            elems.append({
                                "kind": "text", "x": bx, "y": by + img_h + 4.0, "w": bw, "h": 34.0,
                                "align": "center", "valign": "top", "isHeading": False,
                                "runs": [{"text": cap, "bold": False, "fontSizePx": 14, "colorRole": "tx2", "align": "center", "breakAfter": False}],
                            })
                    else:
                        fallback_lbl = str(blk.get("alt") or cap or raw_src or "Media")
                        elems.append({
                            "kind": "card_text", "x": bx, "y": by, "w": bw, "h": bh,
                            "radiusPx": 12, "fillRole": "bg2", "borderRole": "tx2", "isHighlight": False,
                            "padPx": [14, 18, 14, 18], "valign": "middle",
                            "runs": [{"text": f"[media] {fallback_lbl}", "bold": True, "fontSizePx": 18, "colorRole": "tx2", "align": "center", "breakAfter": False}],
                        })
                elif bkind == "callout":
                    elems.append({
                        "kind": "card_text", "x": bx, "y": by, "w": bw, "h": bh,
                        "radiusPx": 10, "fillRole": "bg2", "borderRole": "accent1", "isHighlight": False,
                        "padPx": [12, 16, 12, 16], "valign": "middle",
                        "runs": [{"text": str(blk.get("text", "")), "bold": False, "fontSizePx": 18, "colorRole": "tx1", "breakAfter": False}],
                    })
                else:
                    runs = []
                    for p in blk.get("paragraphs") or []:
                        runs.append({"text": str(p), "bold": False, "fontSizePx": 18, "colorRole": "tx2", "breakAfter": True, "paraSpaceAfterPt": 8})
                    numbered = bool(blk.get("numbered"))
                    for bi_num, b in enumerate(blk.get("bullets") or [], start=1):
                        prefix_num = f"[{bi_num}] " if numbered else ""
                        runs.append({"text": f"{prefix_num}{b}", "bold": False, "fontSizePx": 17, "colorRole": "tx1", "bullet": not numbered, "breakAfter": True, "paraSpaceAfterPt": 6})
                    if runs:
                        runs[-1]["breakAfter"] = False
                        elems.append({"kind": "text", "x": bx, "y": by, "w": bw, "h": bh, "align": "left", "valign": "top", "runs": runs})

            strip_y = body_bottom + 10.0
            if basis_terms:
                basis_parts = []
                for ti, term in enumerate(basis_terms):
                    op_s = f" {term['op']} " if (ti > 0 and term.get("op")) else ""
                    rv = _deck_evidence.resolve_point(term.get("point", term.get("value", "")), dp_map)
                    basis_parts.append(f"{op_s}{term.get('label', '')}: {rv['text']}")
                elems.append({
                    "kind": "card_text", "x": 72, "y": strip_y, "w": 1776, "h": 42,
                    "radiusPx": 8, "fillRole": "bg2", "borderRole": "accent1", "isHighlight": False,
                    "padPx": [6, 12, 6, 12], "valign": "middle",
                    "runs": [{"text": "".join(basis_parts).strip(), "bold": True, "fontSizePx": 14, "colorRole": "tx1", "breakAfter": False}],
                })
                strip_y += 48.0

            if assumps:
                elems.append({
                    "kind": "card_text", "x": 72, "y": strip_y, "w": 1776, "h": 42,
                    "radiusPx": 8, "fillRole": "bg2", "borderRole": "tx2", "isHighlight": False,
                    "padPx": [6, 12, 6, 12], "valign": "middle",
                    "runs": [{"text": " | ".join(str(a) for a in assumps), "bold": False, "fontSizePx": 14, "colorRole": "tx2", "breakAfter": False}],
                })

        src_txt, src_date, _ = _synthesize_slide_source(sl, dp_map, src_map)
        src_note = f"Source: {src_txt}{(' · ' + src_date) if src_date else ''}" if src_txt else ""
        slides_out.append({
            "id": sl.get("id", ""),
            "notes": sl.get("notes", ""),
            "sourceText": src_note,
            "footerOrg": footer_org,
            "bgImage": None,
            "elements": elems,
        })

    return {
        "mode": "dom",
        "title": str(slides_norm.get("title") or "Strategic Presentation"),
        "footerOrg": footer_org,
        "stageWidth": deck_w,
        "stageHeight": deck_h,
        "themeSpec": theme_spec,
        "slides": slides_out,
    }
