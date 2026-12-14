#!/usr/bin/env python3
"""
Bidirectional Excel-to-DeckIR Assumption & Formula Sync Engine for tool-web-slide (v4.2).

Reads user-edited leaf assumptions, sensitivity ranges (`low` / `high`), and notes from
`<deck>-sources.xlsx` (`Calculations` and `p<N>` slide sheets), topologically recomputes all
`calc`-derived `dataPoints` via `_deck_evidence.safe_eval_calc`, writes the updated `DeckIR` JSON,
and optionally recompiles standalone `.html`, editable `.pptx`, and refreshed `-sources.xlsx`.
"""

from __future__ import annotations
import argparse
import copy
import json
import math
from pathlib import Path
import sys
from typing import Any

from openpyxl import load_workbook

SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))
import _deck_evidence  # noqa: E402
import _deck_ir  # noqa: E402
import build_standalone  # noqa: E402
import export_pptx  # noqa: E402
import export_sources_xlsx  # noqa: E402


def _configure_utf8_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        reconf = getattr(stream, "reconfigure", None)
        if callable(reconf):
            try:
                reconf(encoding="utf-8")
            except Exception:
                pass


def _parse_finite_cell_number(val: Any) -> float | None:
    if val is None or isinstance(val, bool):
        return None
    if isinstance(val, (int, float)):
        fval = float(val)
        return fval if math.isfinite(fval) else None
    if isinstance(val, str):
        s = val.strip()
        if not s or s.startswith("="):
            return None
        s_clean = s.replace(",", "").rstrip("%xX倍").strip()
        try:
            fval = float(s_clean)
            return fval if math.isfinite(fval) else None
        except ValueError:
            return None
    return None


def _parse_assumptions_cell(val: Any) -> list[str] | None:
    if not isinstance(val, str) or not val.strip():
        return None
    items: list[str] = []
    for raw_ln in val.splitlines():
        cleaned = raw_ln.strip().lstrip("•-*·").strip()
        if cleaned:
            items.append(cleaned)
    return items or None


def _topological_calc_order(dp_map: dict[str, dict[str, Any]]) -> list[str]:
    visited: set[str] = set()
    visiting: set[str] = set()
    order: list[str] = []
    known_ids = set(dp_map.keys())

    def _visit(dp_id: str) -> None:
        if dp_id in visited or dp_id not in dp_map:
            return
        if dp_id in visiting:
            raise ValueError(f"Cycle detected in dataPoints calc dependency graph at {dp_id!r}")
        visiting.add(dp_id)
        dp = dp_map[dp_id]
        parents = list(dp.get("derivedFrom") or [])
        for c_ref in _deck_evidence.referenced_ids_in_calc(str(dp.get("calc") or ""), known_ids):
            if c_ref not in parents:
                parents.append(c_ref)
        for p in parents:
            _visit(str(p))
        visiting.remove(dp_id)
        visited.add(dp_id)
        order.append(dp_id)

    for dp_id in dp_map:
        _visit(dp_id)
    return order


def sync_ir_from_workbook(
    ir: dict[str, Any],
    xlsx_path: Path,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Apply user-edited leaf numbers/ranges/assumptions from `xlsx_path` onto `ir` and recompute `calc` nodes."""
    updated_ir = copy.deepcopy(ir)
    dp_list = [d for d in (updated_ir.get("dataPoints") or []) if isinstance(d, dict) and d.get("id")]
    dp_map = {str(d["id"]): d for d in dp_list}

    wb = load_workbook(filename=str(xlsx_path), data_only=False)
    leaf_updates: dict[str, dict[str, Any]] = {}
    range_updates: dict[str, tuple[float | None, float | None]] = {}
    assump_updates: dict[str, list[str]] = {}

    try:
        # 1. Read `Calculations` sheet (row 5+: col A=Id, col C=Value/Formula, col H=Assumptions, col J=Low, col K=High)
        if "Calculations" in wb.sheetnames:
            ws_calc = wb["Calculations"]
            for r_idx in range(5, ws_calc.max_row + 1):
                raw_id = ws_calc.cell(row=r_idx, column=1).value
                dp_id = str(raw_id or "").strip()
                if not dp_id or dp_id not in dp_map:
                    continue
                dp_orig = dp_map[dp_id]
                raw_val = ws_calc.cell(row=r_idx, column=3).value
                parsed_num = _parse_finite_cell_number(raw_val)
                # Only treat as leaf value override if the dataPoint has no `calc` OR user explicitly overwrote formula with a constant
                if parsed_num is not None and not dp_orig.get("calc"):
                    leaf_updates[dp_id] = {"value": parsed_num, "sheet": "Calculations"}

                lo_num = _parse_finite_cell_number(ws_calc.cell(row=r_idx, column=10).value)
                hi_num = _parse_finite_cell_number(ws_calc.cell(row=r_idx, column=11).value)
                if lo_num is not None or hi_num is not None:
                    range_updates[dp_id] = (lo_num, hi_num)

                parsed_assumps = _parse_assumptions_cell(ws_calc.cell(row=r_idx, column=8).value)
                if parsed_assumps is not None:
                    assump_updates[dp_id] = parsed_assumps

        # 2. Read per-slide `p<N> (...)` sheets for leaf dataPoints not present in `Calculations`
        for sname in wb.sheetnames:
            if sname in ("Index", "Calculations", "Sources"):
                continue
            ws_p = wb[sname]
            for r_idx in range(5, ws_p.max_row + 1):
                raw_id = ws_p.cell(row=r_idx, column=1).value
                dp_id = str(raw_id or "").strip()
                if not dp_id or dp_id not in dp_map or dp_id in leaf_updates:
                    continue
                if dp_map[dp_id].get("calc"):
                    continue
                parsed_num = _parse_finite_cell_number(ws_p.cell(row=r_idx, column=3).value)
                if parsed_num is not None:
                    leaf_updates[dp_id] = {"value": parsed_num, "sheet": sname}
    finally:
        wb.close()

    changed_inputs: list[dict[str, Any]] = []
    for dp_id, upd in leaf_updates.items():
        dp = dp_map[dp_id]
        old_v = dp.get("value")
        new_v = upd["value"]
        if isinstance(old_v, (int, float)) and math.isclose(float(old_v), float(new_v), rel_tol=1e-9, abs_tol=1e-9):
            continue
        dp["value"] = int(new_v) if float(new_v).is_integer() and isinstance(old_v, int) else new_v
        changed_inputs.append({"id": dp_id, "old": old_v, "new": dp["value"], "sheet": upd["sheet"]})

    changed_ranges: list[str] = []
    for dp_id, (lo_v, hi_v) in range_updates.items():
        dp = dp_map[dp_id]
        cur_rng = dict(dp.get("range") or {})
        mutated = False
        if lo_v is not None and cur_rng.get("low") != lo_v:
            cur_rng["low"] = lo_v
            mutated = True
        if hi_v is not None and cur_rng.get("high") != hi_v:
            cur_rng["high"] = hi_v
            mutated = True
        if mutated and "low" in cur_rng and "high" in cur_rng:
            dp["range"] = cur_rng
            changed_ranges.append(dp_id)

    for dp_id, new_a in assump_updates.items():
        dp = dp_map[dp_id]
        if dp.get("assumptions") and dp.get("assumptions") != new_a:
            dp["assumptions"] = new_a

    # 3. Topologically recompute all `calc`-derived dataPoints so downstream numbers stay 100% consistent
    order = _topological_calc_order(dp_map)
    env: dict[str, float] = {
        k: float(v["value"])
        for k, v in dp_map.items()
        if isinstance(v.get("value"), (int, float)) and not isinstance(v.get("value"), bool)
    }
    recomputed_derived: list[dict[str, Any]] = []
    for dp_id in order:
        dp = dp_map[dp_id]
        calc_expr = str(dp.get("calc") or "").strip()
        if not calc_expr:
            continue
        raw_res = _deck_evidence.safe_eval_calc(calc_expr, env)
        if isinstance(dp.get("decimals"), int):
            new_res: float | int = round(raw_res, int(dp["decimals"]))
        else:
            new_res = round(raw_res, 4)
            if float(new_res).is_integer():
                new_res = int(new_res)
        old_res = dp.get("value")
        env[dp_id] = float(raw_res)
        if not (isinstance(old_res, (int, float)) and math.isclose(float(old_res), float(new_res), rel_tol=1e-7, abs_tol=1e-7)):
            dp["value"] = new_res
            recomputed_derived.append({"id": dp_id, "old": old_res, "new": new_res, "calc": calc_expr})

    summary = {
        "changedInputs": changed_inputs,
        "changedRanges": changed_ranges,
        "recomputedDerived": recomputed_derived,
        "totalDataPoints": len(dp_list),
    }
    return updated_ir, summary


def main() -> None:
    _configure_utf8_stdio()
    parser = argparse.ArgumentParser(
        description="Sync edited leaf assumptions from <deck>-sources.xlsx back into DeckIR and optionally rebuild HTML/PPTX."
    )
    parser.add_argument("--ir", required=True, help="Path to source DeckIR JSON file.")
    parser.add_argument("--xlsx", required=True, help="Path to edited <deck>-sources.xlsx workbook.")
    parser.add_argument("-o", "--out-ir", help="Output path for updated DeckIR JSON (defaults to overwriting --ir when --write is set).")
    parser.add_argument("--write", action="store_true", help="Overwrite --ir in place when --out-ir is omitted.")
    parser.add_argument("--rebuild-html", help="Optional output path to recompile standalone HTML from the synced DeckIR.")
    parser.add_argument("--rebuild-pptx", help="Optional output path to re-export editable PPTX (`--layout-mode ir`) from the synced DeckIR.")
    parser.add_argument("--refresh-xlsx", action="store_true", help="Re-export --xlsx with updated derived values and live formulas.")
    parser.add_argument("--json", action="store_true", help="Print JSON summary report.")
    args = parser.parse_args()

    ir_path = Path(args.ir).resolve()
    xlsx_path = Path(args.xlsx).resolve()
    if not ir_path.is_file():
        raise FileNotFoundError(f"DeckIR JSON not found: {ir_path}")
    if not xlsx_path.is_file():
        raise FileNotFoundError(f"Sources XLSX workbook not found: {xlsx_path}")

    ir_obj = _deck_ir.load_deck_ir_file(ir_path, allowed_root=ir_path.parent)
    synced_ir, report = sync_ir_from_workbook(ir_obj, xlsx_path)

    target_ir_path: Path | None = None
    if args.out_ir:
        target_ir_path = Path(args.out_ir).resolve()
    elif args.write:
        target_ir_path = ir_path

    if target_ir_path is not None:
        target_ir_path.parent.mkdir(parents=True, exist_ok=True)
        target_ir_path.write_text(json.dumps(synced_ir, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        report["writtenIr"] = str(target_ir_path)

    active_ir_for_build = target_ir_path
    if (args.rebuild_html or args.rebuild_pptx or args.refresh_xlsx) and active_ir_for_build is None:
        raise ValueError("Specify --write or --out-ir when using --rebuild-html, --rebuild-pptx, or --refresh-xlsx.")

    if args.rebuild_html and active_ir_for_build is not None:
        out_html = Path(args.rebuild_html).resolve()
        ns = argparse.Namespace(
            ir=str(active_ir_for_build),
            spec=None,
            slides_html=None,
            project_dir=None,
            title=synced_ir.get("title", "Presentation Deck"),
            lang=synced_ir.get("lang", "zh-CN"),
            theme=synced_ir.get("theme", "swiss"),
            theme_mode=synced_ir.get("themeMode", "dark"),
            delivery_mode=synced_ir.get("deliveryMode", "hybrid"),
            design_css=None,
            embed_heading_font=None,
            embed_font_family=None,
            cover_bg_dark=None,
            cover_bg_light=None,
            closing_bg_dark=None,
            closing_bg_light=None,
        )
        b_inputs = build_standalone.load_build_inputs(ns)
        build_standalone.compile_deck(b_inputs, mode="standalone", out_path=out_html)
        report["rebuiltHtml"] = str(out_html)

    if args.rebuild_pptx and active_ir_for_build is not None:
        out_pptx = Path(args.rebuild_pptx).resolve()
        export_pptx.export_to_pptx(active_ir_for_build, out_pptx, layout_mode="ir")
        report["rebuiltPptx"] = str(out_pptx)

    if args.refresh_xlsx and active_ir_for_build is not None:
        export_sources_xlsx.export_sources_workbook(active_ir_for_build, xlsx_path)
        report["refreshedXlsx"] = str(xlsx_path)

    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(
            f"[OK] Synced XLSX -> DeckIR: {len(report['changedInputs'])} leaf input(s) updated, "
            f"{len(report['recomputedDerived'])} derived formula(s) recomputed."
        )


if __name__ == "__main__":
    main()
