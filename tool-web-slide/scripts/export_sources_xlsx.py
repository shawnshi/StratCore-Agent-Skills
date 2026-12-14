#!/usr/bin/env python3
"""
Live-Formula Evidence Workbook Exporter for tool-web-slide (v4.1).

Compiles DeckIR v4.1 (`deck-ir.json`) or compiled standalone HTML (`deck.html` carrying `#ws-deck-governance`)
into an auditable `<deck>-sources.xlsx` workbook:
- `Index`: Every slide, sourced figure count, missing/placeholder count, and clickable sheet links.
- `p<N> (<slide-id>)`: Per-slide data points with value, unit, source tier, confidence grade (A/B/C/E), verbatim excerpt, and locator.
- `Calculations`: Topologically sorted inputs (blue) and live Excel formulas (`=(C6-C5)/C5`) with assumptions and low/high sensitivity ranges.
- `Sources`: Master bibliography with tier, publisher, URL, and recency notes.
"""

from __future__ import annotations
import argparse
from pathlib import Path
import re
import sys
from typing import Any

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))
import _cdp_host  # noqa: E402
import _deck_evidence  # noqa: E402
import _deck_ir  # noqa: E402
import deck_text  # noqa: E402

GRADES_DESC = {
    "A": "一手/权威研究信源 (T1/T2)，原页摘录已复核匹配，核心标题指标经第二独立信源交叉印证",
    "B": "一手/内部提供信源，摘录或定位符匹配，尚未执行二次网页重抓或单信源支撑",
    "C": "置信度较低：二手转引信源 (T3)、网页重抓未命中/不可达，或多源口径存在未解释偏差",
    "E": "团队测算/估算指标 (Estimate)：基于已溯源输入与显式假设通过活公式推导",
}
_GRADE_RANK = "ABCE"
GRADE_FILL = {"A": "E3F1E6", "B": None, "C": "FBE3E1", "E": "EEF3FB"}

PAGE_COLS = [
    "Id", "指标名称", "数值", "单位", "统计周期", "信源名称", "信源类型",
    "Tier", "Grade", "URL", "原页逐字摘录 (Excerpt)", "定位符 (Locator)",
    "访问日期", "公式推导与模型引用", "核验说明",
]
PAGE_WIDTHS = [12, 30, 13, 9, 12, 32, 13, 7, 8, 34, 42, 18, 12, 34, 36]


def _agrees(a: float, b: float, rel: float = 0.02) -> bool:
    if a == b:
        return True
    return abs(a - b) <= rel * max(abs(a), abs(b))


def compute_dp_grade(
    dp_id: str,
    dp_map: dict[str, dict[str, Any]],
    src_map: dict[str, dict[str, Any]],
    key_ids: set[str] | None = None,
    _seen: set[str] | None = None,
) -> tuple[str, str]:
    """Compute `(grade_letter, reason)` for a dataPoint."""
    dp = dp_map.get(dp_id)
    if dp is None:
        return "C", "未注册数据点"
    if dp.get("estimate") is True:
        return "E", "团队模型估算 (含假设与活公式)"
    src = src_map.get(str(dp.get("sourceId") or ""), {})
    skind = str(src.get("kind") or "")
    if skind == "derived" or dp.get("calc"):
        visited = (_seen or set()) | {dp_id}
        parents = list(dp.get("derivedFrom") or [])
        if not parents and dp.get("calc"):
            parents = _deck_evidence.referenced_ids_in_calc(str(dp["calc"]), set(dp_map.keys()))
        sub_grades = [compute_dp_grade(p, dp_map, src_map, key_ids, visited) for p in parents if p not in visited]
        if any(g == "E" for g, _ in sub_grades):
            return "E", "基于估算输入派生"
        worst = max(sub_grades, key=lambda item: _GRADE_RANK.index(item[0]), default=("B", "公式派生"))
        return worst[0], f"公式派生 (最弱输入: {worst[0]})"

    ver = dp.get("verified") or {}
    if skind == "web":
        tier = str(src.get("tier") or "")
        if tier in ("T3", "T4") or not tier:
            return "C", f"信源分级 {tier or '未分级'}"
        if ver.get("result") in ("not_found", "unreachable"):
            return "C", f"二次复核: {ver['result']}"
    val_num = dp.get("value")
    for corr in dp.get("corroboration") or []:
        cval = corr.get("value")
        if isinstance(val_num, (int, float)) and isinstance(cval, (int, float)):
            if not _agrees(float(val_num), float(cval)) and not corr.get("note"):
                return "C", f"交叉信源 {corr.get('sourceId')} 数值偏差 ({cval:g})"
    if skind != "web":
        return "B", "用户/内部提供数据" if skind in ("user_provided", "internal") else skind
    if ver.get("result") != "match":
        return "B", "原页摘录匹配 (待二次重抓)"
    if key_ids and dp_id in key_ids and not dp.get("corroboration"):
        return "B", "关键指标单信源已复核"
    return "A", "原页重抓匹配" + (" + 双源印证" if dp.get("corroboration") else "")


def compile_excel_formula(calc_expr: str, cell_of: dict[str, str]) -> str:
    """Compile a DeckIR `calc` expression (`(rev - cost) / rev`) into an Excel live formula (`=(C6-C5)/C6`)."""
    expr = calc_expr.replace("−", "-").replace("×", "*").replace("÷", "/")
    for dp_id in sorted(cell_of.keys(), key=len, reverse=True):
        pat = rf"(?<![A-Za-z0-9_.]){re.escape(dp_id)}(?![A-Za-z0-9_-])"
        expr = re.sub(pat, cell_of[dp_id], expr)
    return "=" + expr.replace(" ", "")


def _excel_num_format(unit: str) -> str:
    u = (unit or "").strip()
    if u == "%":
        return '0.0"%"'
    if u in ("x", "X", "倍"):
        return '0.0"x"'
    if u in ("$M", "$B"):
        return f'"$"#,##0.0"{u[1:]}"'
    return "#,##0.0#"


def _style_header_row(ws: Any, row_idx: int, col_count: int, fill_hex: str) -> None:
    for col in range(1, col_count + 1):
        cell = ws.cell(row=row_idx, column=col)
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor=fill_hex)
        cell.alignment = Alignment(vertical="center", wrap_text=True)


def _build_calculations_sheet(wb: Workbook, dp_map: dict[str, dict[str, Any]], src_map: dict[str, dict[str, Any]], primary_hex: str) -> dict[str, int]:
    derived = [d for d in dp_map.values() if d.get("calc")]
    if not derived:
        return {}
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

    for d in derived:
        _visit(str(d["id"]))

    ws = wb.create_sheet("Calculations")
    ws["A1"] = "测算模型与活公式账本：修改蓝色输入单元格，下游派生与估算结果自动重算"
    ws["A1"].font = Font(bold=True, size=13)
    ws["A2"] = "蓝色数值 = 已溯源底层输入；黑色公式 = 派生计算；浅蓝底色行 = 团队估算 (Estimate)。"
    ws["A2"].font = Font(color="6A7682")
    headers = ["Id", "指标名称", "数值 / 活公式", "单位", "周期", "类别", "算式定义", "核心假设 (Assumptions)", "信源", "低值 (Low)", "高值 (High)", "区间依据"]
    ws.append([])
    ws.append(headers)
    _style_header_row(ws, 4, len(headers), primary_hex)
    for w, col_let in zip([14, 38, 15, 9, 12, 12, 34, 46, 30, 12, 12, 32], "ABCDEFGHIJKL"):
        ws.column_dimensions[col_let].width = w

    row_of = {dp_id: 5 + idx for idx, dp_id in enumerate(order)}
    cell_of = {dp_id: f"C{r}" for dp_id, r in row_of.items()}

    for dp_id in order:
        d = dp_map[dp_id]
        src = src_map.get(str(d.get("sourceId") or ""), {})
        kind = "estimate" if d.get("estimate") else ("calculated" if d.get("calc") else "input")
        cell_val = compile_excel_formula(str(d["calc"]), cell_of) if d.get("calc") else d.get("value")
        rng = d.get("range") or {}
        assump_txt = "\n".join(f"• {a}" for a in (d.get("assumptions") or []))
        ws.append([
            dp_id,
            d.get("label"),
            cell_val,
            d.get("unit"),
            d.get("period"),
            kind,
            d.get("formula") or d.get("calc"),
            assump_txt,
            src.get("name"),
            rng.get("low"),
            rng.get("high"),
            rng.get("basis"),
        ])
        r = ws.max_row
        v_cell = ws.cell(row=r, column=3)
        nf = _excel_num_format(str(d.get("unit") or ""))
        v_cell.number_format = nf
        for c_idx in (10, 11):
            ws.cell(row=r, column=c_idx).number_format = nf
        if kind == "input":
            v_cell.font = Font(color="1F4FD1", bold=True)
        if kind == "estimate":
            est_fill = PatternFill("solid", fgColor="EEF3FB")
            for c_idx in range(1, len(headers) + 1):
                ws.cell(row=r, column=c_idx).fill = est_fill
        for c_idx in range(1, len(headers) + 1):
            ws.cell(row=r, column=c_idx).alignment = Alignment(vertical="top", wrap_text=True)

    ws.freeze_panes = "A5"
    return row_of


def _load_governance_from_input(input_path: Path) -> dict[str, Any]:
    if input_path.suffix.lower() == ".json":
        cfg = _deck_ir.load_deck_ir_file(input_path.resolve(), allowed_root=input_path.resolve().parent)
        if _deck_ir.is_deck_ir(cfg):
            cfg = _deck_ir.expand_ir_pagination_and_storyline(cfg)
        gov = _deck_evidence.extract_governance_payload(cfg) or {}
        gov.setdefault("slideMeta", [
            {
                "id": sl.get("id", f"slide-{i:02d}"),
                "title": sl.get("title", ""),
                "role": sl.get("role") or sl.get("pageRole") or "content",
                "status": sl.get("status", "filled"),
                "dataRefs": _deck_evidence.collect_point_refs(sl)[0],
                "placeholders": _deck_evidence.collect_point_refs(sl)[1],
                "dataRequirements": sl.get("dataRequirements") or [],
            }
            for i, sl in enumerate(cfg.get("slides") or [], start=1)
            if isinstance(sl, dict)
        ])
        return gov

    html_txt = input_path.read_text(encoding="utf-8-sig")
    gov_html = _deck_evidence.extract_governance_from_html(html_txt)
    if gov_html:
        return gov_html

    ext = deck_text.extract_deck(input_path)
    fallback_slides = []
    for idx, sl in enumerate(ext.slides, start=1):
        fallback_slides.append({
            "id": sl.get("id") or f"slide-{idx:02d}",
            "title": sl.get("title") or "",
            "role": sl.get("role") or "content",
            "status": "filled",
            "dataRefs": [],
            "placeholders": [],
            "dataRequirements": [],
            "fallbackSource": sl.get("source") or "",
        })
    return {"slideMeta": fallback_slides, "sources": [], "dataPoints": []}


def export_sources_workbook(input_path: Path, out_xlsx: Path, primary_hex: str = "0B1F33") -> dict[str, Any]:
    """Generate `<deck>-sources.xlsx` from a DeckIR JSON or compiled standalone HTML file."""
    gov = _load_governance_from_input(input_path)
    primary = primary_hex.lstrip("#")
    dp_map = {str(d["id"]): d for d in (gov.get("dataPoints") or []) if isinstance(d, dict) and d.get("id")}
    src_map = {str(s["id"]): s for s in (gov.get("sources") or []) if isinstance(s, dict) and s.get("id")}
    slide_metas = list(gov.get("slideMeta") or [])

    wb = Workbook()
    idx_ws = wb.active
    idx_ws.title = "Index"
    idx_ws.append(["Page", "Slide ID", "Title", "Status", "Sourced Numbers", "Missing / Placeholders", "Sheet"])
    _style_header_row(idx_ws, 1, 7, primary)
    for w, col_let in zip([8, 22, 64, 12, 18, 22, 22], "ABCDEFG"):
        idx_ws.column_dimensions[col_let].width = w

    thin_border = Border(bottom=Side(style="thin", color="D5DBDF"))
    missing_fill = PatternFill("solid", fgColor="FFF4D6")

    calc_rows = _build_calculations_sheet(wb, dp_map, src_map, primary)

    for page_no, sm in enumerate(slide_metas, start=1):
        role = str(sm.get("role") or "content")
        if role in ("cover", "section", "closing"):
            continue
        sid = str(sm.get("id") or f"s{page_no}")
        title = str(sm.get("title") or "")
        status = str(sm.get("status") or "filled")

        refs: list[str] = []
        for r in sm.get("dataRefs") or []:
            if r in dp_map and r not in refs:
                refs.append(r)
                for parent in dp_map[r].get("derivedFrom") or []:
                    if parent in dp_map and parent not in refs:
                        refs.append(parent)
        for dp_id, d in dp_map.items():
            if d.get("slideId") == sid and dp_id not in refs:
                refs.append(dp_id)

        open_reqs = [
            r for r in (sm.get("dataRequirements") or [])
            if isinstance(r, dict) and r.get("status", "needed") in ("needed", "not_found")
        ]
        ph_list = list(sm.get("placeholders") or [])
        sheet_title = re.sub(r"[:\\/?*\[\]]", "-", f"p{page_no} ({sid})")[:31]
        ws = wb.create_sheet(sheet_title)
        ws["A1"] = title
        ws["A1"].font = Font(bold=True, size=13)
        ws["A2"] = f"Slide ID: {sid} · Status: {status} · Role: {role}"
        ws["A2"].font = Font(color="6A7682")
        ws.append([])
        ws.append(PAGE_COLS)
        _style_header_row(ws, 4, len(PAGE_COLS), primary)
        for col_i, w in enumerate(PAGE_WIDTHS, start=1):
            ws.column_dimensions[get_column_letter(col_i)].width = w

        for r_id in refs:
            d = dp_map[r_id]
            s = src_map.get(str(d.get("sourceId") or ""), {})
            calc_desc = ""
            if d.get("formula") or d.get("calc"):
                calc_desc = str(d.get("formula") or d.get("calc") or "")
            if r_id in calc_rows:
                calc_desc += f"  → Calculations!C{calc_rows[r_id]}"
            g_letter, g_why = compute_dp_grade(r_id, dp_map, src_map)
            ver = d.get("verified") or {}
            ver_note = g_why + (f" | re-check={ver['result']} ({ver.get('at', '')})" if ver.get("result") else "")
            ws.append([
                r_id,
                d.get("label"),
                d.get("value"),
                d.get("unit"),
                d.get("period"),
                s.get("name"),
                s.get("kind"),
                s.get("tier"),
                g_letter,
                s.get("url"),
                d.get("excerpt"),
                d.get("locator"),
                s.get("accessed"),
                calc_desc.strip(),
                ver_note,
            ])
            cur_r = ws.max_row
            ws.cell(row=cur_r, column=3).number_format = _excel_num_format(str(d.get("unit") or ""))
            if s.get("url"):
                ws.cell(row=cur_r, column=10).hyperlink = str(s["url"])
            if GRADE_FILL.get(g_letter):
                ws.cell(row=cur_r, column=9).fill = PatternFill("solid", fgColor=GRADE_FILL[g_letter])
            for c_i in range(1, len(PAGE_COLS) + 1):
                ws.cell(row=cur_r, column=c_i).alignment = Alignment(vertical="top", wrap_text=True)
                ws.cell(row=cur_r, column=c_i).border = thin_border

        for req in open_reqs:
            ws.append([
                "-",
                req.get("description"),
                "MISSING",
                req.get("unit"),
                req.get("period"),
                "; ".join(req.get("candidateSources") or []),
                "needed",
                None, None, None, None, None, None, "placeholder", "待采集实证指标",
            ])
            cur_r = ws.max_row
            for c_i in range(1, len(PAGE_COLS) + 1):
                ws.cell(row=cur_r, column=c_i).fill = missing_fill
                ws.cell(row=cur_r, column=c_i).alignment = Alignment(vertical="top", wrap_text=True)

        for ph_lbl in ph_list:
            if not open_reqs:
                ws.append(["-", ph_lbl, "MISSING", None, None, None, "placeholder", None, None, None, None, None, None, None, "页面占位符"])
                cur_r = ws.max_row
                for c_i in range(1, len(PAGE_COLS) + 1):
                    ws.cell(row=cur_r, column=c_i).fill = missing_fill

        ws.freeze_panes = "A5"
        n_miss = len(open_reqs) + (0 if open_reqs else len(ph_list))
        idx_ws.append([page_no, sid, title, status, len(refs), n_miss, sheet_title])
        idx_ws.cell(row=idx_ws.max_row, column=7).hyperlink = f"#'{sheet_title}'!A1"

    idx_ws.append([])
    idx_ws.append([None, "置信评级说明 (Grade)"])
    idx_ws.cell(row=idx_ws.max_row, column=2).font = Font(bold=True)
    for g_key, g_txt in GRADES_DESC.items():
        idx_ws.append([g_key, g_txt])
        if GRADE_FILL.get(g_key):
            idx_ws.cell(row=idx_ws.max_row, column=1).fill = PatternFill("solid", fgColor=GRADE_FILL[g_key])

    if "Calculations" in wb.sheetnames:
        calc_sheet = wb["Calculations"]
        wb._sheets.remove(calc_sheet)
        wb._sheets.append(calc_sheet)

    src_ws = wb.create_sheet("Sources")
    src_headers = ["Id", "信源名称", "类型", "Tier", "发布机构", "URL", "发布日期", "访问日期", "一手源说明 (T3)", "时效性说明"]
    src_ws.append(src_headers)
    _style_header_row(src_ws, 1, len(src_headers), primary)
    for s_obj in gov.get("sources") or []:
        if isinstance(s_obj, dict):
            src_ws.append([
                s_obj.get("id"), s_obj.get("name"), s_obj.get("kind"), s_obj.get("tier"),
                s_obj.get("publisher"), s_obj.get("url"), s_obj.get("published"),
                s_obj.get("accessed"), s_obj.get("cites"), s_obj.get("recencyOk"),
            ])
    for w, col_let in zip([12, 46, 14, 8, 28, 40, 13, 13, 28, 30], "ABCDEFGHIJ"):
        src_ws.column_dimensions[col_let].width = w

    out_xlsx.parent.mkdir(parents=True, exist_ok=True)
    wb.save(out_xlsx)
    return {
        "path": str(out_xlsx.resolve()),
        "sheets": len(wb.sheetnames),
        "dataPoints": len(dp_map),
        "calculatedFormulas": sum(1 for d in dp_map.values() if d.get("calc")),
    }


def main() -> None:
    _cdp_host.configure_utf8_stdio()
    parser = argparse.ArgumentParser(description="Export a live-formula evidence workbook (<deck>-sources.xlsx) from DeckIR JSON or compiled HTML.")
    parser.add_argument("input_file", help="Path to DeckIR .json or compiled standalone .html deck.")
    parser.add_argument("-o", "--out", help="Output .xlsx file path (defaults to <stem>-sources.xlsx).")
    args = parser.parse_args()

    in_path = Path(args.input_file).resolve()
    if not in_path.is_file():
        print(f"[ERROR] Input file not found: {in_path}", file=sys.stderr)
        sys.exit(1)
    out_path = Path(args.out).resolve() if args.out else in_path.with_name(f"{in_path.stem}-sources.xlsx")
    res = export_sources_workbook(in_path, out_path)
    print(
        f"[OK] Exported evidence workbook ({res['sheets']} sheets, {res['dataPoints']} data points, "
        f"{res['calculatedFormulas']} live formulas) -> {res['path']}"
    )


if __name__ == "__main__":
    main()
