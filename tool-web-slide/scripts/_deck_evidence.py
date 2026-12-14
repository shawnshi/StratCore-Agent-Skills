#!/usr/bin/env python3
"""
Evidence Lineage, Safe Formula AST Re-Evaluation & Consulting Logic Kernel for tool-web-slide (v4.1).

Implements deterministic consulting gates adapted from McKinsey-style storyline verification:
1. `SL-01` (B-04): Storyline executive summary <-> content slide bidirectional mapping.
2. `EV-REF-01` (A-07): Referential integrity for `dataPoints`, `sources`, `derivedFrom`, and `status` (`ghost`/`filled`).
3. `EV-CALC-01` (B-08): Safe AST arithmetic re-evaluation (`+ - * / ()`) of `calc` expressions & estimate basis checks.
4. `EV-TIER-01..04` (V-01..V-04): Source tiering (`T1`..`T4`), excerpt figure matching, and 4-year recency guard.
5. `EV-EQ-01` (B-13): Multi-driver equation build rules & sensitivity model backup checks.
6. HTML-level `all()` headline figure reconciliation, `A-04` count-word matching, `A-09` title template variety, and `B-05` chart-echo detection.
"""

from __future__ import annotations
import ast
import datetime
import json
import math
import operator
import re
from typing import Any

_AST_BIN_OPS: dict[type[ast.operator], Any] = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
}

GOVERNANCE_SCRIPT_RE = re.compile(
    r'<script\b[^>]*\bid=["\']ws-deck-governance["\'][^>]*>(.*?)</script>',
    re.DOTALL | re.IGNORECASE,
)

HEADLINE_METRIC_ALL_RE = re.compile(
    r"(?<![A-Za-z0-9_.-])([+-]?\d+(?:,\d{3})*(?:\.\d+)?)\s*"
    r"(%|‰|pp|bps|ms|s|min|hr|x|X|倍|万元|亿元|万|亿|M|B|K|家|例|天|个月)"
    r"(?![A-Za-z0-9_])"
)

YEAR_ONLY_RE = re.compile(r"^(?:19|20)\d{2}$")

ZH_COUNT_MAP = {
    "两": 2, "二": 2, "双": 2,
    "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8,
    "2": 2, "3": 3, "4": 4, "5": 5, "6": 6, "7": 7, "8": 8,
}
EN_COUNT_MAP = {
    "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8,
}

ZH_COUNT_PHRASE_RE = re.compile(
    r"([两二双三四五六七八2-8])\s*(?:大|项|条|道|个|重|步|层|类)[\u4e00-\u9fff]{0,4}?"
    r"(?:抓手|支柱|防线|引擎|阶段|举措|杠杆|维度|模块|步骤|路径|策略|工程|闭环|底座|跃迁)"
)
EN_COUNT_PHRASE_RE = re.compile(
    r"\b(two|three|four|five|six|seven|eight)\s+"
    r"(levers|pillars|steps|moves|phases|drivers|initiatives|layers|engines|gates)\b",
    re.IGNORECASE,
)

PROSE_FIGURE_RE = re.compile(
    r"(?<![A-Za-z0-9_/-])([+-]?\d+(?:,\d{3})*(?:\.\d+)?)\s*(%|‰|pp|bps|倍|万|亿|万元|亿元|ms|x|X)?(?![A-Za-z0-9_])"
)


def safe_eval_calc(expr: str, dp_values: dict[str, float]) -> float:
    """Safely evaluate arithmetic `calc` over `dp_values` using an AST whitelist (`+ - * / ()` only)."""
    if not isinstance(expr, str) or not expr.strip():
        raise ValueError("Empty calc expression.")
    normalized = expr.replace("−", "-").replace("×", "*").replace("÷", "/")
    env: dict[str, float] = {}
    for idx, dp_id in enumerate(sorted(dp_values.keys(), key=len, reverse=True)):
        pattern = rf"(?<![A-Za-z0-9_.]){re.escape(dp_id)}(?![A-Za-z0-9_-])"
        replaced = re.sub(pattern, f"_v{idx}", normalized)
        if replaced != normalized:
            val = dp_values[dp_id]
            if isinstance(val, bool) or not isinstance(val, (int, float)) or not math.isfinite(float(val)):
                raise ValueError(f"Non-finite value on input {dp_id!r}")
            env[f"_v{idx}"] = float(val)
            normalized = replaced

    def _eval_node(node: ast.AST) -> float:
        if isinstance(node, ast.Expression):
            return _eval_node(node.body)
        if isinstance(node, ast.BinOp) and type(node.op) in _AST_BIN_OPS:
            left = _eval_node(node.left)
            right = _eval_node(node.right)
            res = float(_AST_BIN_OPS[type(node.op)](left, right))
            if not math.isfinite(res):
                raise ValueError("Non-finite arithmetic result.")
            return res
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd)):
            operand = _eval_node(node.operand)
            return -operand if isinstance(node.op, ast.USub) else operand
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
            return float(node.value)
        if isinstance(node, ast.Name) and node.id in env:
            return env[node.id]
        raise ValueError(f"Unsupported token in calc expression: {ast.unparse(node)!r}")

    parsed = ast.parse(normalized, mode="eval")
    return _eval_node(parsed)


def referenced_ids_in_calc(expr: str, known_ids: set[str]) -> list[str]:
    """Return ordered dataPoint IDs referenced inside `calc`."""
    if not expr:
        return []
    found: list[str] = []
    probe = expr
    for dp_id in sorted(known_ids, key=len, reverse=True):
        pat = rf"(?<![A-Za-z0-9_.]){re.escape(dp_id)}(?![A-Za-z0-9_-])"
        if re.search(pat, probe):
            found.append(dp_id)
            probe = re.sub(pat, " ", probe)
    return found


def format_dp_value(dp: dict[str, Any], fmt_override: str | None = None) -> str:
    """Format a structured `dataPoint` into display text with unit and precision."""
    if fmt_override:
        return fmt_override
    raw_v = dp.get("value", 0)
    val = float(raw_v) if isinstance(raw_v, (int, float)) else 0.0
    unit = str(dp.get("unit") or "").strip()
    dec = dp.get("decimals")

    if unit == "%" and abs(val) <= 1.0 and ("." in str(raw_v)) and abs(val) > 0 and dec is None:
        # Support 0.243 stored as ratio OR 24.3 stored as percentage points:
        # Convention: values in dataPoints with unit="%" are stored in display percentage (e.g. 24.3 -> 24.3%),
        # unless explicitly < 1 and excerpt contains decimal percentage. Keep literal scale consistent with calc.
        pass

    if isinstance(dec, int) and 0 <= dec <= 6:
        num_s = f"{val:,.{dec}f}"
    elif float(val).is_integer():
        num_s = f"{int(val):,}"
    else:
        num_s = f"{val:,.1f}" if abs(val) >= 10 else f"{val:,.2f}".rstrip("0").rstrip(".")

    if not unit:
        return num_s
    if unit in ("%", "‰", "x", "X", "倍"):
        return f"{num_s}{unit}"
    if unit in ("$M", "$B", "$K"):
        sign = "-" if val < 0 else ""
        abs_s = num_s.lstrip("-")
        return f"{sign}${abs_s}{unit[1:]}"
    if unit in ("pp", "bps", "ms", "s", "min", "hr"):
        return f"{num_s} {unit}"
    return f"{num_s}{unit}"


def resolve_point(val: Any, dp_map: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """Resolve a scalar or structured `point` (`dataRef` / `placeholder`) into display and numeric fields."""
    if isinstance(val, dict):
        if val.get("placeholder") is True:
            lbl = str(val.get("label") or "待补实证数据")
            return {
                "text": "?",
                "numeric": None,
                "isPlaceholder": True,
                "label": lbl,
                "dataRef": None,
            }
        ref_id = str(val.get("dataRef") or "").strip()
        if ref_id:
            dp = dp_map.get(ref_id)
            if dp is None:
                return {
                    "text": f"[missing:{ref_id}]",
                    "numeric": None,
                    "isPlaceholder": False,
                    "label": ref_id,
                    "dataRef": ref_id,
                }
            return {
                "text": format_dp_value(dp, val.get("format")),
                "numeric": float(dp["value"]) if isinstance(dp.get("value"), (int, float)) else None,
                "isPlaceholder": False,
                "label": str(dp.get("label") or ref_id),
                "dataRef": ref_id,
            }
    if isinstance(val, (int, float)) and not isinstance(val, bool):
        return {
            "text": f"{int(val):,}" if float(val).is_integer() else f"{val:g}",
            "numeric": float(val),
            "isPlaceholder": False,
            "label": "",
            "dataRef": None,
        }
    return {
        "text": str(val if val is not None else ""),
        "numeric": None,
        "isPlaceholder": False,
        "label": "",
        "dataRef": None,
    }


def collect_point_refs(obj: Any) -> tuple[list[str], list[str]]:
    """Recursively collect `(data_refs, placeholder_labels)` inside a slide or block dict."""
    refs: list[str] = []
    phs: list[str] = []

    def _walk(node: Any) -> None:
        if isinstance(node, dict):
            if node.get("placeholder") is True and set(node.keys()) <= {"placeholder", "label"}:
                phs.append(str(node.get("label") or "待补数据"))
                return
            if isinstance(node.get("dataRef"), str) and set(node.keys()) <= {"dataRef", "format"}:
                refs.append(node["dataRef"])
                return
            for v in node.values():
                _walk(v)
        elif isinstance(node, list):
            for item in node:
                _walk(item)

    _walk(obj)
    return refs, phs


def extract_governance_payload(ir_or_cfg: dict[str, Any]) -> dict[str, Any] | None:
    """Extract serializable v4.1 governance metadata from DeckIR or `deck.config.json`."""
    gov: dict[str, Any] = {}
    for key in ("storyline", "sources", "dataPoints", "decisionAudit", "compile"):
        val = ir_or_cfg.get(key)
        if val:
            gov[key] = val
    slide_gov: list[dict[str, Any]] = []
    for sl in ir_or_cfg.get("slides") if isinstance(ir_or_cfg.get("slides"), list) else []:
        if not isinstance(sl, dict):
            continue
        refs, phs = collect_point_refs(sl)
        has_eq = any(
            isinstance(b, dict) and b.get("kind") == "equation"
            for b in (sl.get("blocks") or [])
        )
        has_model = any(
            isinstance(b, dict) and b.get("kind") == "chart" and isinstance(b.get("spec"), dict) and b["spec"].get("type") == "estimate_model"
            for b in (sl.get("blocks") or [])
        )
        eq_blocks = [
            b for b in (sl.get("blocks") or [])
            if isinstance(b, dict) and b.get("kind") == "equation"
        ]
        slide_gov.append({
            "id": sl.get("id", ""),
            "title": sl.get("title", ""),
            "role": sl.get("role") or sl.get("pageRole") or "content",
            "status": sl.get("status", "filled"),
            "sectionId": sl.get("sectionId", ""),
            "dataRefs": refs,
            "placeholders": phs,
            "hasBasis": bool(sl.get("basis") or sl.get("assumptions") or has_eq),
            "hasEstimateModel": has_model,
            "equationBlocks": eq_blocks,
            "dataRequirements": sl.get("dataRequirements") or [],
        })
    if (
        str(ir_or_cfg.get("schemaVersion") or "").startswith("4.1")
        or gov
        or any(sg["dataRefs"] or sg["placeholders"] or sg["status"] != "filled" for sg in slide_gov)
    ):
        gov["slideMeta"] = slide_gov
        gov["fromDeckIr"] = True
        gov["irSchemaVersion"] = str(ir_or_cfg.get("schemaVersion") or "4.0.0")
        return gov
    return None


def extract_governance_from_html(html_text: str) -> dict[str, Any] | None:
    """Parse embedded `#ws-deck-governance` JSON block from a compiled standalone HTML deck."""
    m = GOVERNANCE_SCRIPT_RE.search(html_text)
    if not m:
        return None
    raw = re.sub(r"<\\/(script)", r"</\1", m.group(1).strip(), flags=re.IGNORECASE)
    try:
        parsed = json.loads(raw)
        return parsed if isinstance(parsed, dict) else None
    except json.JSONDecodeError:
        return None


def value_appears_in_excerpt(value: float, unit: str, excerpt: str) -> bool:
    """Check whether `value` (or common unit/rounding representation) appears in `excerpt` (`V-01`)."""
    if not excerpt or not excerpt.strip():
        return False
    cleaned = excerpt.replace(",", "").replace("，", "").replace(" ", "")
    nums = [float(m.group(0)) for m in re.finditer(r"[-+]?\d+(?:\.\d+)?", cleaned)]
    if not nums:
        return False
    candidates = [value]
    if unit == "%":
        candidates.extend([value * 100.0, value / 100.0])
    elif unit in ("万", "万元"):
        candidates.extend([value * 10000.0, value / 10000.0])
    elif unit in ("亿", "亿元"):
        candidates.extend([value * 10000.0, value / 10000.0])
    for cand in candidates:
        tol = max(0.06, abs(cand) * 0.015)
        if any(abs(n - cand) <= tol for n in nums):
            return True
    return False


def _leaf_inputs(dp_id: str, dp_map: dict[str, dict[str, Any]], seen: set[str] | None = None) -> set[str]:
    visited = (seen or set()) | {dp_id}
    dp = dp_map.get(dp_id)
    if not dp:
        return set()
    parents = list(dp.get("derivedFrom") or [])
    if not parents and dp.get("calc"):
        parents = referenced_ids_in_calc(str(dp["calc"]), set(dp_map.keys()))
    if not parents:
        return {dp_id}
    leaves: set[str] = set()
    for pid in parents:
        if pid not in visited:
            leaves |= _leaf_inputs(pid, dp_map, visited)
    return leaves


def audit_governance_evidence(
    gov: dict[str, Any],
    active_slide_ids: list[str],
    current_year: int | None = None,
) -> tuple[list[tuple[str | None, str]], list[tuple[str | None, str]]]:
    """Run deterministic `SL-01`, `EV-REF-01`, `EV-CALC-01`, `EV-TIER-01..04`, and `EV-EQ-01` checks."""
    errors: list[tuple[str | None, str]] = []
    warnings: list[tuple[str | None, str]] = []
    year_now = current_year or datetime.date.today().year

    active_set = set(active_slide_ids)
    slide_meta_list = list(gov.get("slideMeta") or [])
    slide_meta_map = {str(sm.get("id")): sm for sm in slide_meta_list if sm.get("id")}

    sources = {str(s["id"]): s for s in (gov.get("sources") or []) if isinstance(s, dict) and s.get("id")}
    dps = {str(d["id"]): d for d in (gov.get("dataPoints") or []) if isinstance(d, dict) and d.get("id")}
    dp_numeric: dict[str, float] = {
        k: float(v["value"])
        for k, v in dps.items()
        if isinstance(v.get("value"), (int, float)) and not isinstance(v.get("value"), bool)
    }

    # 1. SL-01 (B-04): Storyline <-> Content Slides bidirectional completeness
    storyline = gov.get("storyline")
    if isinstance(storyline, dict):
        exec_items = list(storyline.get("execSummary") or [])
        assigned_counts: dict[str, int] = {}
        for item in exec_items:
            if not isinstance(item, dict):
                continue
            eid = str(item.get("id") or "exec")
            sids = [str(x) for x in (item.get("slideIds") or [])]
            valid_sids = [x for x in sids if x in active_set]
            if not valid_sids:
                errors.append((
                    None,
                    f"[SL-01] storyline.execSummary item {eid!r} has no valid supporting content slide -> Fix: bind slideIds to at least one content slide.",
                ))
            for x in sids:
                if x not in active_set:
                    errors.append((
                        None,
                        f"[SL-01] storyline.execSummary item {eid!r} references unknown slideId={x!r} -> Fix: align storyline.execSummary.slideIds with slides[].id.",
                    ))
                else:
                    assigned_counts[x] = assigned_counts.get(x, 0) + 1

        for sm in slide_meta_list:
            sid = str(sm.get("id") or "")
            role = str(sm.get("role") or "content")
            if sid in active_set and role == "content":
                cnt = assigned_counts.get(sid, 0)
                if cnt != 1:
                    errors.append((
                        sid,
                        f"[SL-01] Content slide {sid!r} belongs to {cnt} execSummary items (expected 1) -> Fix: assign every non-backup content slide to exactly one storyline.execSummary item.",
                    ))

    # 2. EV-REF-01 & Slide Status consistency
    has_backup_slides = any(str(sm.get("role")) == "backup" for sm in slide_meta_list)
    has_any_model_slide = any(bool(sm.get("hasEstimateModel")) for sm in slide_meta_list)

    for sm in slide_meta_list:
        sid = str(sm.get("id") or "")
        if sid not in active_set:
            continue
        st = str(sm.get("status") or "filled")
        refs = [str(r) for r in (sm.get("dataRefs") or [])]
        phs = list(sm.get("placeholders") or [])
        if st == "filled" and phs:
            errors.append((
                sid,
                f"[EV-REF-01] Slide {sid!r} has status='filled' but still contains {len(phs)} placeholder(s) -> Fix: supply sourced dataPoints or set status='drafted'|'ghost'.",
            ))
        if st == "ghost" and refs:
            errors.append((
                sid,
                f"[EV-REF-01] Ghost slide {sid!r} references concrete dataRef(s) {refs[:4]} -> Fix: keep ghost slides as pure placeholder wireframes or promote status to 'drafted'/'filled'.",
            ))
        for r in refs:
            if r not in dps:
                errors.append((
                    sid,
                    f"[EV-REF-01] Slide {sid!r} references undefined dataRef={r!r} -> Fix: declare {r!r} in top-level dataPoints[].",
                ))

        # EV-EQ-01 (B-13): Equation block structure
        for eq_blk in sm.get("equationBlocks") or []:
            terms = list(eq_blk.get("terms") or [])
            ops = [str(t.get("op") or "") for t in terms if isinstance(t, dict) and t.get("op")]
            non_eq_ops = [op for op in ops if op != "="]
            input_count = len(non_eq_ops) + 1 if non_eq_ops else len(terms)
            if input_count < 3:
                errors.append((
                    sid,
                    f"[EV-EQ-01] Equation block on {sid!r} has only {input_count} input(s) (single-step arithmetic) -> Fix: unpack >=3 underlying drivers or move single-step formula into slide.basis strip.",
                ))
            elif non_eq_ops and all(op in ("+", "-", "−") for op in non_eq_ops):
                errors.append((
                    sid,
                    f"[EV-EQ-01] Equation block on {sid!r} uses only addition/subtraction -> Fix: render additive bridges as waterfall_bridge chart or slide.basis strip.",
                ))

        # Estimate basis visibility on slide
        est_missing_basis = [
            r for r in refs
            if r in dps and dps[r].get("estimate") is True and not sm.get("hasBasis") and not has_any_model_slide
        ]
        if est_missing_basis:
            errors.append((
                sid,
                f"[EV-CALC-01] Slide {sid!r} displays estimate dataPoint(s) {sorted(set(est_missing_basis))} without visible derivation basis -> Fix: add slide.basis[], slide.assumptions[], or an equation/estimate_model block.",
            ))

    # 3. DataPoint-level checks: sources, tiers, excerpts, calc AST evaluation
    for dp_id, dp in dps.items():
        sid_hint = str(dp.get("slideId") or "") or None
        if sid_hint and sid_hint not in active_set:
            sid_hint = None
        src_id = str(dp.get("sourceId") or "")
        src = sources.get(src_id)
        if src is None:
            errors.append((
                sid_hint,
                f"[EV-REF-01] dataPoint {dp_id!r} cites unknown sourceId={src_id!r} -> Fix: register {src_id!r} in top-level sources[].",
            ))
            continue

        for parent_id in dp.get("derivedFrom") or []:
            if str(parent_id) not in dps:
                errors.append((
                    sid_hint,
                    f"[EV-REF-01] dataPoint {dp_id!r} derivedFrom unknown dataPoint {parent_id!r} -> Fix: add {parent_id!r} to dataPoints[].",
                ))

        kind = str(src.get("kind") or "")
        tier = str(src.get("tier") or "")
        if kind == "web":
            if not tier:
                errors.append((
                    sid_hint,
                    f"[EV-TIER-01] Web source {src_id!r} lacks tier ('T1'..'T4') -> Fix: classify official/peer-reviewed as T1, research bodies as T2, secondary press as T3.",
                ))
            elif tier == "T4":
                errors.append((
                    sid_hint,
                    f"[EV-TIER-01] dataPoint {dp_id!r} rests on forbidden T4 source {src_id!r} (marketing blog/aggregator) -> Fix: replace with T1/T2 primary evidence or mark as placeholder.",
                ))
            elif tier == "T3" and not str(src.get("cites") or "").strip():
                warnings.append((
                    sid_hint,
                    f"[EV-TIER-02] Secondary T3 source {src_id!r} on {dp_id!r} lacks primary attribution -> Fix: open primary source or set source.cites.",
                ))

            pub = str(src.get("published") or "")
            ym = re.search(r"\b(19\d{2}|20\d{2})\b", pub)
            if ym and (year_now - int(ym.group(1))) >= 4 and not str(src.get("recencyOk") or "").strip():
                warnings.append((
                    sid_hint,
                    f"[EV-TIER-04] Web source {src_id!r} was published in {ym.group(1)} (>=4 yrs old) -> Fix: update to latest edition or state recencyOk reason.",
                ))

            if not dp.get("calc") and not dp.get("estimate"):
                exc = str(dp.get("excerpt") or "").strip()
                if not exc:
                    errors.append((
                        sid_hint,
                        f"[EV-TIER-03] Web dataPoint {dp_id!r} has no verbatim excerpt -> Fix: quote the exact sentence/cell from {src_id!r} in dataPoint.excerpt.",
                    ))
                elif dp_id in dp_numeric and not value_appears_in_excerpt(dp_numeric[dp_id], str(dp.get("unit") or ""), exc):
                    errors.append((
                        sid_hint,
                        f"[EV-TIER-03] Value {dp.get('value')} ({dp.get('unit', '')}) of {dp_id!r} does not match excerpt {exc[:60]!r} -> Fix: quote verbatim figure or declare a derived dataPoint with calc.",
                    ))
        elif kind in ("user_provided", "internal") and not dp.get("calc") and not dp.get("estimate"):
            if not str(dp.get("excerpt") or "").strip() and not str(dp.get("locator") or "").strip():
                warnings.append((
                    sid_hint,
                    f"[EV-TIER-03] Internal/user dataPoint {dp_id!r} lacks both excerpt and locator -> Fix: specify sheet/page/table in dataPoint.locator.",
                ))

        if kind == "derived" and not (dp.get("derivedFrom") or dp.get("calc")):
            errors.append((
                sid_hint,
                f"[EV-REF-01] Derived dataPoint {dp_id!r} lists neither derivedFrom nor calc -> Fix: provide derivedFrom[] and calc expression.",
            ))

        calc_expr = str(dp.get("calc") or "").strip()
        if calc_expr:
            try:
                recomputed = safe_eval_calc(calc_expr, dp_numeric)
                declared = dp_numeric.get(dp_id, 0.0)
                tol = max(0.011, abs(declared) * 0.01)
                if abs(recomputed - declared) > tol:
                    errors.append((
                        sid_hint,
                        f"[EV-CALC-01] dataPoint {dp_id!r} calc {calc_expr!r} evaluates to {recomputed:.4g}, mismatching value={declared:g} -> Fix: align dataPoint.value with calc formula.",
                    ))
            except Exception as exc:
                errors.append((
                    sid_hint,
                    f"[EV-CALC-01] dataPoint {dp_id!r} calc {calc_expr!r} failed safe evaluation ({exc}) -> Fix: use only dataPoint IDs and + - * / ().",
                ))

        if dp.get("estimate") is True:
            if not calc_expr:
                errors.append((
                    sid_hint,
                    f"[EV-CALC-01] Estimate dataPoint {dp_id!r} is missing calc expression -> Fix: add machine-evaluable calc for live Excel formula export.",
                ))
            if not list(dp.get("assumptions") or []):
                errors.append((
                    sid_hint,
                    f"[EV-CALC-01] Estimate dataPoint {dp_id!r} has empty assumptions[] -> Fix: document key estimation assumptions.",
                ))
            leaves = _leaf_inputs(dp_id, dps)
            if len(leaves) >= 3 and has_backup_slides and not has_any_model_slide:
                warnings.append((
                    sid_hint,
                    f"[EV-EQ-01] Estimate {dp_id!r} depends on {len(leaves)} inputs ({sorted(leaves)}) without an estimate_model sensitivity slide -> Fix: add a backup estimate_model tornado chart.",
                ))

    return errors, warnings


def extract_unreconciled_headline_metrics(h1_text: str, body_svg_text: str) -> list[str]:
    """Return every quantitative figure in `h1_text` missing from `body_svg_text` (`all()` reconciliation)."""
    if not h1_text or not body_svg_text.strip():
        return []
    body_compact = re.sub(r"[\s,，]+", "", body_svg_text)
    body_no_commas = body_svg_text.replace(",", "").replace("，", "")
    missing: list[str] = []
    for m in HEADLINE_METRIC_ALL_RE.finditer(h1_text):
        raw_num = m.group(1)
        unit = m.group(2)
        stem = raw_num.replace(",", "").lstrip("+")
        if YEAR_ONLY_RE.match(stem) and unit not in ("%", "‰", "pp", "bps", "倍", "x", "X", "万", "亿", "万元", "亿元"):
            continue
        full_norm = re.sub(r"[\s,]+", "", m.group(0)).lstrip("+")
        matched = (full_norm in body_compact) or bool(
            re.search(rf"(?<![0-9.]){re.escape(stem)}(?![0-9.])", body_no_commas)
        )
        if not matched:
            missing.append(m.group(0).strip())
    return missing


def check_title_count_mismatch(h1_text: str, candidate_counts: list[int]) -> str | None:
    """`A-04`: Check whether an explicit count phrase in `h1_text` disagrees with structural element counts."""
    valid_counts = [c for c in candidate_counts if c >= 2]
    if not valid_counts:
        return None
    zh_m = ZH_COUNT_PHRASE_RE.search(h1_text)
    if zh_m:
        want = ZH_COUNT_MAP.get(zh_m.group(1))
        if want and want not in valid_counts:
            return (
                f"[A-04] Headline names '{zh_m.group(0)}' (count={want}), but slide body renders {sorted(set(valid_counts))} structural items "
                f"-> Fix: align card/row/step count to {want} or update the headline count word."
            )
    en_m = EN_COUNT_PHRASE_RE.search(h1_text)
    if en_m:
        want = EN_COUNT_MAP.get(en_m.group(1).lower())
        if want and want not in valid_counts:
            return (
                f"[A-04] Headline names '{en_m.group(0)}' (count={want}), but slide body renders {sorted(set(valid_counts))} structural items "
                f"-> Fix: align card/row/step count to {want} or update the headline count word."
            )
    return None


def classify_title_skeleton(h1_text: str) -> str:
    """Classify the rhetorical sentence skeleton of an action title (`A-09`)."""
    t = h1_text.strip()
    if re.search(r"^(?:通过|依托|借助|基于|凭借).+(?:实现|达成|驱动|构建|完成)", t):
        return "通过X实现Y"
    if re.search(r"^以.+(?:驱动|重构|打通|引领|支撑|筑牢)", t):
        return "以X驱动Y"
    if re.search(r"^从.+到.+", t):
        return "从X到Y"
    if re.search(r",\s+so\s+", t, re.IGNORECASE):
        return "X, so Y"
    if re.search(r"^by\s+[a-z]+ing\b", t, re.IGNORECASE):
        return "By X-ing, Y"
    return "varied"


def detect_title_template_streaks(body_titles: list[tuple[int, str, str]]) -> list[tuple[tuple[str, ...], str]]:
    """Detect 3+ consecutive content titles repeating the exact rhetorical template (`A-09`)."""
    streaks: list[tuple[tuple[str, ...], str]] = []
    run: list[tuple[int, str, str]] = []
    for idx, sid, h1 in body_titles:
        skel = classify_title_skeleton(h1)
        if skel == "varied":
            run = []
            continue
        if run and run[-1][2] == skel:
            run.append((idx, sid, skel))
            if len(run) == 3:
                trip = tuple(x[1] for x in run if x[1])
                msg = (
                    f"[A-09] Slides {', '.join(f'P{x[0]:02d}({x[1]})' for x in run)} repeat identical title skeleton {skel!r} 3 times in a row "
                    f"-> Fix: vary sentence structure (lead with conclusion subject, causal inversion, or direct quantitative judgment)."
                )
                streaks.append((trip, msg))
        else:
            run = [(idx, sid, skel)]
    return streaks


def check_split_chart_number_echo(prose_text: str, svg_text: str) -> str | None:
    """`B-05`: Warn when a split sidebar merely repeats raw chart numbers (>=3 figures, >=85% verbatim overlap)."""
    if not prose_text.strip() or not svg_text.strip():
        return None

    def _extract_stems(txt: str) -> list[str]:
        out: list[str] = []
        for m in PROSE_FIGURE_RE.finditer(txt):
            stem = m.group(1).replace(",", "").lstrip("+")
            if YEAR_ONLY_RE.match(stem) or stem in ("0", "1", "2", "3"):
                continue
            out.append(stem)
        return out

    svg_nums = set(_extract_stems(svg_text))
    if len(svg_nums) < 2:
        return None
    prose_nums = _extract_stems(prose_text)
    unique_prose = list(dict.fromkeys(prose_nums))
    if len(unique_prose) < 3:
        return None
    overlap = [n for n in unique_prose if n in svg_nums]
    if len(overlap) / len(unique_prose) >= 0.85:
        return (
            f"[B-05] Sidebar prose echoes {len(overlap)}/{len(unique_prose)} raw chart numbers ({overlap[:4]}) without new derived insight "
            f"-> Fix: interpret drivers, share of total, or decision implications instead of re-reading chart values."
        )
    return None
