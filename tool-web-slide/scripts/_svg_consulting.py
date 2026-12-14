#!/usr/bin/env python3
"""
Consulting Quantitative & Sensitivity SVG Generators for tool-web-slide (v4.1).

Adds three high-frequency executive decision chart archetypes plus chart-to-sidebar numbered mark callouts:
1. `bar_table`: Multi-measure aligned mini-bar comparison table with independent column scales, unscaled benchmark row, and status chips.
2. `dumbbell_gap`: Shared-axis before/after or us-vs-peer paired dot-gap chart sorted by gap magnitude with a derived delta column.
3. `estimate_model`: Driver assumptions & range table paired with an AST-recomputed Tornado sensitivity chart.
4. `render_bar_annotations`: Dashed `outline` group boxes and numbered `marks` (`data-mark-n`) badges matching sidebar bullets.
"""

from __future__ import annotations
import html
import math
from typing import Any, Sequence

import _deck_evidence


def _esc(val: Any) -> str:
    return html.escape(str(val if val is not None else ""), quote=True)


def _num(val: Any, default: float = 0.0) -> float:
    if val is None or isinstance(val, bool):
        return default
    try:
        out = float(val)
    except (TypeError, ValueError):
        return default
    if not math.isfinite(out):
        raise ValueError(f"Non-finite numeric value {val!r} -> Fix: supply finite real numbers.")
    return out


def _fmt_num(val: float, unit: str = "", signed: bool = False) -> str:
    prefix = "+" if (signed and val > 0) else ""
    if float(val).is_integer():
        s = f"{int(val):,}"
    elif abs(val) >= 10:
        s = f"{val:,.1f}"
    else:
        s = f"{val:,.2f}".rstrip("0").rstrip(".")
    u = (unit or "").strip()
    if not u:
        return f"{prefix}{s}"
    if u in ("%", "‰", "x", "X", "倍"):
        return f"{prefix}{s}{u}"
    if u in ("pp", "bps", "ms", "s"):
        return f"{prefix}{s} {u}"
    return f"{prefix}{s}{u}"


def render_bar_annotations(
    bar_boxes: dict[str, tuple[float, float, float, float]],
    marks: Sequence[dict[str, Any]] | None = None,
    outline: dict[str, Any] | None = None,
    min_y: float = 24.0,
) -> str:
    """Render optional dashed `outline` group box and numbered `marks` badges on bar/waterfall charts."""
    parts: list[str] = []
    if isinstance(outline, dict):
        target_lbls = [str(x) for x in (outline.get("labels") or outline.get("categories") or [])]
        matched = [bar_boxes[k] for k in target_lbls if k in bar_boxes]
        if matched:
            x0 = min(b[0] for b in matched) - 8.0
            y0 = max(6.0, min(b[1] for b in matched) - 10.0)
            x1 = max(b[2] for b in matched) + 8.0
            y1 = max(b[3] for b in matched) + 6.0
            parts.append(
                f'<rect x="{x0:.1f}" y="{y0:.1f}" width="{max(16.0, x1 - x0):.1f}" height="{max(16.0, y1 - y0):.1f}" '
                f'rx="8" fill="none" stroke="var(--accent)" stroke-width="2" stroke-dasharray="6 4"/>'
            )
            out_n = outline.get("n")
            cap = str(outline.get("caption") or outline.get("label") or "").strip()
            cx = (x0 + x1) / 2.0
            cy = max(min_y, y0 - 14.0)
            if isinstance(out_n, int):
                parts.append(
                    f'<g data-mark-n="{out_n}">'
                    f'<circle cx="{cx - (44.0 if cap else 0.0):.1f}" cy="{cy:.1f}" r="12" fill="var(--accent)"/>'
                    f'<text x="{cx - (44.0 if cap else 0.0):.1f}" y="{cy + 5.5:.1f}" text-anchor="middle" font-size="16" font-weight="700" fill="var(--btn-contrast)">{out_n}</text>'
                    f'</g>'
                )
            if cap:
                tx = cx + (12.0 if isinstance(out_n, int) else 0.0)
                parts.append(
                    f'<text x="{tx:.1f}" y="{cy + 5.5:.1f}" text-anchor="middle" font-size="16" font-weight="600" fill="var(--accent)">{_esc(cap)}</text>'
                )

    for mk in marks or []:
        if not isinstance(mk, dict):
            continue
        lbl = str(mk.get("label") or mk.get("category") or "")
        if lbl not in bar_boxes:
            continue
        x0, y0, x1, _y1 = bar_boxes[lbl]
        cx = (x0 + x1) / 2.0
        cy = max(min_y, y0 - 26.0)
        n_val = int(mk.get("n") or 1)
        note = str(mk.get("note") or "").strip()
        parts.append(
            f'<g data-mark-n="{n_val}">'
            f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="12.5" fill="var(--accent)"/>'
            f'<text x="{cx:.1f}" y="{cy + 5.5:.1f}" text-anchor="middle" font-size="16" font-weight="700" fill="var(--btn-contrast)">{n_val}</text>'
            f'</g>'
        )
        if note:
            parts.append(
                f'<text x="{cx + 18.0:.1f}" y="{cy + 5.5:.1f}" text-anchor="start" font-size="16" font-weight="600" fill="var(--accent)">{_esc(note)}</text>'
            )
    return "".join(parts)


def bar_table(
    columns: Sequence[dict[str, Any]],
    rows: Sequence[dict[str, Any]],
    label_header: str = "评估对象",
    width: int = 920,
    height: int = 380,
) -> str:
    """Multi-measure aligned mini-bar comparison table with independent column scales and status chips."""
    cols = [c for c in columns if isinstance(c, dict)][:4]
    raw_rows = [r for r in rows if isinstance(r, dict)]
    if len(raw_rows) > 12:
        raise ValueError(f"bar_table received {len(raw_rows)} rows (>12 single-slide ceiling) -> Fix: compile via DeckIR for automatic continuation pagination or split into 2 slides.")
    row_list = raw_rows
    if not cols or not row_list:
        raise ValueError("bar_table requires non-empty columns[] and rows[].")

    pad_x, pad_t, pad_b = 24.0, 26.0, 20.0
    label_w = 190.0
    n_cols = len(cols)
    col_w = (width - 2 * pad_x - label_w) / n_cols
    header_h = 44.0
    body_h = height - pad_t - pad_b - header_h
    row_h = body_h / len(row_list)

    # Compute independent max scale per bar column (excluding benchmark rows unless all rows are benchmark)
    col_maxes: list[float] = []
    for ci, col in enumerate(cols):
        ckind = str(col.get("kind") or "bar").lower()
        if ckind != "bar":
            col_maxes.append(1.0)
            continue
        non_bench_vals: list[float] = []
        all_vals: list[float] = []
        for rw in row_list:
            cells = list(rw.get("cells") or [])
            raw_c = cells[ci] if ci < len(cells) else 0.0
            cv = _num(raw_c.get("value") if isinstance(raw_c, dict) else raw_c, 0.0)
            all_vals.append(abs(cv))
            if not rw.get("benchmark"):
                non_bench_vals.append(abs(cv))
        mx = max(non_bench_vals or all_vals or [1.0])
        col_maxes.append(max(1e-6, mx))

    parts = [
        f'<svg viewBox="0 0 {width} {height}" class="w-full h-full overflow-visible" role="img" aria-label="多指标独立比例尺微条形对标表">',
        f'<rect x="{pad_x:.1f}" y="{pad_t:.1f}" width="{width - 2 * pad_x:.1f}" height="{header_h:.1f}" rx="8" fill="var(--svg-elevated)"/>',
        f'<text x="{pad_x + 14.0:.1f}" y="{pad_t + 28.0:.1f}" font-size="16" font-weight="700" fill="var(--text-primary)">{_esc(label_header)}</text>',
    ]
    for ci, col in enumerate(cols):
        cx0 = pad_x + label_w + ci * col_w
        chdr = str(col.get("header") or f"指标 {ci + 1}")
        cunit = str(col.get("unit") or "").strip()
        hdr_txt = f"{chdr} ({cunit})" if cunit else chdr
        parts.append(
            f'<text x="{cx0 + 10.0:.1f}" y="{pad_t + 28.0:.1f}" font-size="16" font-weight="700" fill="var(--accent)">{_esc(hdr_txt)}</text>'
        )

    for ri, rw in enumerate(row_list):
        ry = pad_t + header_h + ri * row_h
        rcy = ry + row_h / 2.0
        is_hi = bool(rw.get("highlight"))
        is_bench = bool(rw.get("benchmark"))
        if is_hi:
            parts.append(
                f'<rect x="{pad_x:.1f}" y="{ry + 3.0:.1f}" width="{width - 2 * pad_x:.1f}" height="{row_h - 6.0:.1f}" '
                f'rx="8" fill="var(--svg-card)" stroke="var(--accent)" stroke-width="1.8"/>'
            )
        elif is_bench:
            parts.append(
                f'<rect x="{pad_x:.1f}" y="{ry + 3.0:.1f}" width="{width - 2 * pad_x:.1f}" height="{row_h - 6.0:.1f}" '
                f'rx="6" fill="var(--svg-surface)" stroke="var(--border-subtle)" stroke-dasharray="4 3" stroke-width="1.2"/>'
            )
        else:
            parts.append(
                f'<line x1="{pad_x:.1f}" y1="{ry + row_h:.1f}" x2="{width - pad_x:.1f}" y2="{ry + row_h:.1f}" stroke="var(--border-subtle)" stroke-width="1"/>'
            )

        lbl_col = "var(--accent)" if is_hi else ("var(--text-muted)" if is_bench else "var(--text-primary)")
        lbl_fw = "700" if is_hi else "600"
        parts.append(
            f'<text x="{pad_x + 14.0:.1f}" y="{rcy + 6.0:.1f}" font-size="16" font-weight="{lbl_fw}" fill="{lbl_col}">{_esc(rw.get("label", f"Item {ri + 1}"))}</text>'
        )

        cells = list(rw.get("cells") or [])
        for ci, col in enumerate(cols):
            cx0 = pad_x + label_w + ci * col_w + 10.0
            ckind = str(col.get("kind") or "bar").lower()
            cunit = str(col.get("unit") or "")
            raw_cell = cells[ci] if ci < len(cells) else ""

            if ckind == "status" or (isinstance(raw_cell, dict) and "status" in raw_cell):
                st_val = str(raw_cell.get("status", "pass") if isinstance(raw_cell, dict) else raw_cell).lower()
                st_txt = str(raw_cell.get("text", st_val.upper()) if isinstance(raw_cell, dict) else raw_cell)
                if st_val == "fail":
                    s_stroke, s_txt_col = "var(--accent-rose)", "var(--accent-rose)"
                elif st_val == "watch":
                    s_stroke, s_txt_col = "var(--accent-amber)", "var(--accent-amber)"
                else:
                    s_stroke, s_txt_col = "var(--accent)", "var(--accent)"
                chip_w = min(col_w - 20.0, max(84.0, len(st_txt) * 16.5 + 24.0))
                parts.extend([
                    f'<rect x="{cx0:.1f}" y="{rcy - 14.0:.1f}" width="{chip_w:.1f}" height="28" rx="14" fill="var(--svg-elevated)" stroke="{s_stroke}" stroke-width="1.6"/>',
                    f'<text x="{cx0 + chip_w / 2.0:.1f}" y="{rcy + 5.5:.1f}" text-anchor="middle" font-size="16" font-weight="700" fill="{s_txt_col}">{_esc(st_txt)}</text>',
                ])
            elif ckind == "text":
                t_val = raw_cell.get("text", "") if isinstance(raw_cell, dict) else str(raw_cell)
                parts.append(
                    f'<text x="{cx0:.1f}" y="{rcy + 5.5:.1f}" font-size="16" font-weight="500" fill="var(--text-secondary)">{_esc(t_val)}</text>'
                )
            else:
                v_num = _num(raw_cell.get("value") if isinstance(raw_cell, dict) else raw_cell, 0.0)
                disp = str(raw_cell.get("display") or _fmt_num(v_num, cunit)) if isinstance(raw_cell, dict) else _fmt_num(v_num, cunit)
                track_w = max(48.0, col_w - 98.0)
                ratio = min(1.0, max(0.06, abs(v_num) / col_maxes[ci])) if v_num != 0 else 0.04
                fill_w = track_w * ratio
                bar_h = min(20.0, row_h * 0.44)
                if is_bench:
                    bfill, bstroke, tfill = "var(--svg-elevated)", "var(--border-strong)", "var(--text-muted)"
                elif is_hi:
                    bfill, bstroke, tfill = "var(--accent-soft)", "var(--accent)", "var(--accent)"
                else:
                    bfill, bstroke, tfill = "var(--accent-indigo-soft)", "var(--accent-indigo)", "var(--text-primary)"
                parts.extend([
                    f'<rect x="{cx0:.1f}" y="{rcy - bar_h / 2.0:.1f}" width="{track_w:.1f}" height="{bar_h:.1f}" rx="4" fill="var(--svg-surface)"/>',
                    f'<rect x="{cx0:.1f}" y="{rcy - bar_h / 2.0:.1f}" width="{fill_w:.1f}" height="{bar_h:.1f}" rx="4" fill="{bfill}" stroke="{bstroke}" stroke-width="1.5"/>',
                    f'<text x="{cx0 + track_w + 10.0:.1f}" y="{rcy + 5.5:.1f}" font-size="16" font-weight="700" class="tabular-nums" fill="{tfill}">{_esc(disp)}</text>',
                ])

    parts.append("</svg>")
    return "".join(parts)


def dumbbell_gap(
    rows: Sequence[dict[str, Any]],
    from_label: str = "改造前基线",
    to_label: str = "改造后目标",
    unit: str = "%",
    change_header: str = "净变化",
    sort_by_gap: bool = True,
    width: int = 920,
    height: int = 380,
) -> str:
    """Shared-axis paired dot-gap dumbbell chart with automatic gap sorting and a right-hand delta column."""
    items: list[dict[str, Any]] = []
    for idx, rw in enumerate(rows):
        if not isinstance(rw, dict):
            continue
        f_v = _num(rw.get("from"), 0.0)
        t_v = _num(rw.get("to"), 0.0)
        items.append({
            "label": str(rw.get("label") or f"维度 {idx + 1}"),
            "from": f_v,
            "to": t_v,
            "delta": t_v - f_v,
            "change": str(rw.get("change") or _fmt_num(t_v - f_v, "pp" if unit == "%" else unit, signed=True)),
            "highlight": bool(rw.get("highlight", idx == 0)),
        })
    if not items:
        raise ValueError("dumbbell_gap requires non-empty rows[].")
    if sort_by_gap:
        items.sort(key=lambda x: abs(x["delta"]), reverse=True)

    all_pts = [x["from"] for x in items] + [x["to"] for x in items]
    lo_raw, hi_raw = min(all_pts), max(all_pts)
    span_raw = max(1.0, hi_raw - lo_raw)
    v_min = lo_raw - span_raw * 0.14
    v_max = hi_raw + span_raw * 0.16
    v_span = max(1e-6, v_max - v_min)

    pad_l, pad_r, pad_t, pad_b = 210.0, 136.0, 56.0, 34.0
    plot_w = width - pad_l - pad_r
    plot_h = height - pad_t - pad_b
    row_h = plot_h / len(items)
    delta_col_x = width - pad_r + 24.0

    def xp(v: float) -> float:
        return pad_l + ((v - v_min) / v_span) * plot_w

    parts = [
        f'<svg viewBox="0 0 {width} {height}" class="w-full h-full overflow-visible" role="img" aria-label="前后差距对标哑铃图">',
        # Legend
        f'<circle cx="{pad_l + 8.0:.1f}" cy="24" r="7" fill="var(--svg-elevated)" stroke="var(--border-strong)" stroke-width="2"/>',
        f'<text x="{pad_l + 22.0:.1f}" y="30" font-size="16" font-weight="600" fill="var(--text-secondary)">{_esc(from_label)}</text>',
        f'<circle cx="{pad_l + 168.0:.1f}" cy="24" r="7.5" fill="var(--accent)"/>',
        f'<text x="{pad_l + 182.0:.1f}" y="30" font-size="16" font-weight="700" fill="var(--accent)">{_esc(to_label)}</text>',
        f'<text x="{delta_col_x:.1f}" y="30" font-size="16" font-weight="700" fill="var(--text-primary)">{_esc(change_header)}</text>',
        f'<line x1="24" y1="44" x2="{width - 24:.1f}" y2="44" stroke="var(--border-subtle)" stroke-width="1.2"/>',
    ]

    for idx, it in enumerate(items):
        cy = pad_t + (idx + 0.5) * row_h
        x1, x2 = xp(it["from"]), xp(it["to"])
        is_hi = it["highlight"]
        if is_hi:
            parts.append(
                f'<rect x="20" y="{cy - row_h * 0.42:.1f}" width="{width - 40:.1f}" height="{row_h * 0.84:.1f}" '
                f'rx="8" fill="var(--svg-card)" stroke="var(--border-subtle)" stroke-width="1"/>'
            )
        line_col = "var(--accent)" if is_hi else "var(--accent-indigo)"
        dot_to_col = "var(--accent)" if is_hi else "var(--accent-indigo)"
        lbl_fw = "700" if is_hi else "600"

        f_lbl_x = (x1 - 14.0) if x1 <= x2 else (x1 + 14.0)
        f_anc = "end" if x1 <= x2 else "start"
        t_lbl_x = (x2 + 14.0) if x2 >= x1 else (x2 - 14.0)
        t_anc = "start" if x2 >= x1 else "end"

        parts.extend([
            f'<text x="{pad_l - 16.0:.1f}" y="{cy + 5.5:.1f}" text-anchor="end" font-size="16" font-weight="{lbl_fw}" fill="var(--text-primary)">{_esc(it["label"])}</text>',
            f'<line x1="{pad_l:.1f}" y1="{cy:.1f}" x2="{pad_l + plot_w:.1f}" y2="{cy:.1f}" stroke="var(--border-subtle)" stroke-dasharray="3 4" stroke-width="1"/>',
            f'<line x1="{x1:.1f}" y1="{cy:.1f}" x2="{x2:.1f}" y2="{cy:.1f}" stroke="{line_col}" stroke-width="4.2"/>',
            f'<circle cx="{x1:.1f}" cy="{cy:.1f}" r="7.5" fill="var(--svg-elevated)" stroke="var(--border-strong)" stroke-width="2.2"/>',
            f'<circle cx="{x2:.1f}" cy="{cy:.1f}" r="8.5" fill="{dot_to_col}"/>',
            f'<text x="{f_lbl_x:.1f}" y="{cy + 5.5:.1f}" text-anchor="{f_anc}" font-size="16" font-weight="600" class="tabular-nums" fill="var(--text-muted)">{_esc(_fmt_num(it["from"], unit))}</text>',
            f'<text x="{t_lbl_x:.1f}" y="{cy + 5.5:.1f}" text-anchor="{t_anc}" font-size="16" font-weight="700" class="tabular-nums" fill="{dot_to_col}">{_esc(_fmt_num(it["to"], unit))}</text>',
            f'<text x="{delta_col_x:.1f}" y="{cy + 5.5:.1f}" font-size="16" font-weight="700" class="tabular-nums" fill="{dot_to_col}">{_esc(it["change"])}</text>',
        ])

    parts.append("</svg>")
    return "".join(parts)


def estimate_model(
    drivers: Sequence[dict[str, Any]],
    base_result: float = 0.0,
    calc: str = "",
    unit: str = "万元",
    result_label: str = "基准测算净值",
    result_ref: str = "",
    width: int = 1020,
    height: int = 400,
    _dp_values: dict[str, float] | None = None,
) -> str:
    """Driver assumptions & range table (left) paired with an AST-recomputed Tornado sensitivity chart (right)."""
    drv_raw = [d for d in drivers if isinstance(d, dict)][:6]
    if not drv_raw:
        raise ValueError("estimate_model requires non-empty drivers[].")

    base_env: dict[str, float] = dict(_dp_values or {})
    for d in drv_raw:
        did = str(d.get("id") or "").strip()
        if did and "value" in d:
            base_env[did] = _num(d.get("value"), 0.0)

    if calc and base_result == 0.0 and base_env:
        try:
            base_result = _deck_evidence.safe_eval_calc(calc, base_env)
        except Exception:
            pass

    computed: list[dict[str, Any]] = []
    for idx, d in enumerate(drv_raw):
        did = str(d.get("id") or f"d{idx + 1}")
        val = _num(d.get("value"), base_env.get(did, 0.0))
        lo_in = _num(d.get("low"), val * 0.85)
        hi_in = _num(d.get("high"), val * 1.15)
        d_unit = str(d.get("unit") or "")

        if "low_result" in d and "high_result" in d:
            res_lo = _num(d.get("low_result"), base_result)
            res_hi = _num(d.get("high_result"), base_result)
        elif calc and did in base_env:
            env_lo = dict(base_env)
            env_lo[did] = lo_in
            env_hi = dict(base_env)
            env_hi[did] = hi_in
            res_lo = _deck_evidence.safe_eval_calc(calc, env_lo)
            res_hi = _deck_evidence.safe_eval_calc(calc, env_hi)
        else:
            delta_span = abs(base_result or 100.0) * 0.2 / max(1, idx + 1)
            res_lo = base_result - delta_span
            res_hi = base_result + delta_span

        computed.append({
            "label": str(d.get("label") or did),
            "val_txt": str(d.get("display") or _fmt_num(val, d_unit)),
            "range_txt": f"{_fmt_num(lo_in, d_unit)} ~ {_fmt_num(hi_in, d_unit)}",
            "basis": str(d.get("basis") or ""),
            "res_lo": res_lo,
            "res_hi": res_hi,
            "swing": abs(res_hi - res_lo),
        })

    computed.sort(key=lambda x: x["swing"], reverse=True)

    all_outcomes = [base_result] + [x["res_lo"] for x in computed] + [x["res_hi"] for x in computed]
    o_min, o_max = min(all_outcomes), max(all_outcomes)
    o_span = max(1.0, o_max - o_min)
    ax_min = o_min - o_span * 0.18
    ax_max = o_max + o_span * 0.18
    ax_span = max(1e-6, ax_max - ax_min)

    tbl_x, tbl_w = 20.0, 468.0
    tor_x, tor_w = 520.0, width - 544.0
    pad_t, hdr_h, foot_h = 22.0, 44.0, 46.0
    body_h = height - pad_t - hdr_h - foot_h - 18.0
    row_h = body_h / len(computed)

    def tx(v: float) -> float:
        return tor_x + ((v - ax_min) / ax_span) * tor_w

    base_x = tx(base_result)

    parts = [
        f'<svg viewBox="0 0 {width} {height}" class="w-full h-full overflow-visible" role="img" aria-label="驱动因子假设与龙卷风敏感性模型">',
        # Left Header
        f'<rect x="{tbl_x:.1f}" y="{pad_t:.1f}" width="{tbl_w:.1f}" height="{hdr_h:.1f}" rx="8" fill="var(--svg-elevated)"/>',
        f'<text x="{tbl_x + 12.0:.1f}" y="{pad_t + 28.0:.1f}" font-size="17" font-weight="700" fill="var(--text-primary)">核心驱动假设</text>',
        f'<text x="{tbl_x + 206.0:.1f}" y="{pad_t + 28.0:.1f}" font-size="17" font-weight="700" fill="var(--accent)">基准值</text>',
        f'<text x="{tbl_x + 308.0:.1f}" y="{pad_t + 28.0:.1f}" font-size="17" font-weight="700" fill="var(--text-secondary)">低 ~ 高测试区间</text>',
        # Right Header
        f'<rect x="{tor_x:.1f}" y="{pad_t:.1f}" width="{tor_w:.1f}" height="{hdr_h:.1f}" rx="8" fill="var(--svg-elevated)"/>',
        f'<text x="{tor_x + tor_w / 2.0:.1f}" y="{pad_t + 28.0:.1f}" text-anchor="middle" font-size="17" font-weight="700" fill="var(--accent)">{_esc(f"敏感性振幅 (基准 = {_fmt_num(base_result, unit)})")}</text>',
        # Center Base Line
        f'<line x1="{base_x:.1f}" y1="{pad_t + hdr_h + 4.0:.1f}" x2="{base_x:.1f}" y2="{pad_t + hdr_h + body_h:.1f}" stroke="var(--accent)" stroke-width="2" stroke-dasharray="5 4"/>',
    ]

    for ri, item in enumerate(computed):
        ry = pad_t + hdr_h + ri * row_h
        rcy = ry + row_h / 2.0
        parts.extend([
            f'<line x1="{tbl_x:.1f}" y1="{ry + row_h:.1f}" x2="{tbl_x + tbl_w:.1f}" y2="{ry + row_h:.1f}" stroke="var(--border-subtle)" stroke-width="1"/>',
            f'<text x="{tbl_x + 12.0:.1f}" y="{rcy + 6.0:.1f}" font-size="17" font-weight="600" fill="var(--text-primary)">{_esc(item["label"])}</text>',
            f'<text x="{tbl_x + 206.0:.1f}" y="{rcy + 6.0:.1f}" font-size="17" font-weight="700" class="tabular-nums" fill="var(--accent)">{_esc(item["val_txt"])}</text>',
            f'<text x="{tbl_x + 308.0:.1f}" y="{rcy + 6.0:.1f}" font-size="16.5" font-weight="500" class="tabular-nums" fill="var(--text-muted)">{_esc(item["range_txt"])}</text>',
        ])

        x_lo, x_hi = tx(item["res_lo"]), tx(item["res_hi"])
        left_x, right_x = min(x_lo, x_hi), max(x_lo, x_hi)
        left_v = item["res_lo"] if x_lo <= x_hi else item["res_hi"]
        right_v = item["res_hi"] if x_hi >= x_lo else item["res_lo"]
        bh = min(24.0, row_h * 0.48)

        # Left side of base_x vs Right side of base_x
        if left_x < base_x:
            lw = max(3.0, min(base_x, right_x) - left_x)
            parts.append(
                f'<rect x="{left_x:.1f}" y="{rcy - bh / 2.0:.1f}" width="{lw:.1f}" height="{bh:.1f}" rx="4" fill="var(--accent-indigo-soft)" stroke="var(--accent-indigo)" stroke-width="1.6"/>'
            )
        if right_x > base_x:
            rx0 = max(base_x, left_x)
            rw = max(3.0, right_x - rx0)
            parts.append(
                f'<rect x="{rx0:.1f}" y="{rcy - bh / 2.0:.1f}" width="{rw:.1f}" height="{bh:.1f}" rx="4" fill="var(--accent-soft)" stroke="var(--accent)" stroke-width="1.6"/>'
            )

        parts.extend([
            f'<text x="{max(tor_x + 4.0, left_x - 8.0):.1f}" y="{rcy + 5.5:.1f}" text-anchor="end" font-size="16.5" font-weight="600" class="tabular-nums" fill="var(--accent-indigo)">{_esc(_fmt_num(left_v, unit))}</text>',
            f'<text x="{min(width - 22.0, right_x + 8.0):.1f}" y="{rcy + 5.5:.1f}" text-anchor="start" font-size="16.5" font-weight="700" class="tabular-nums" fill="var(--accent)">{_esc(_fmt_num(right_v, unit))}</text>',
        ])

    fy = pad_t + hdr_h + body_h + 10.0
    top_drv = computed[0]["label"]
    top_swg = _fmt_num(computed[0]["swing"], unit)
    parts.extend([
        f'<rect x="{tbl_x:.1f}" y="{fy:.1f}" width="{width - 44.0:.1f}" height="{foot_h - 6.0:.1f}" rx="8" fill="var(--svg-card)" stroke="var(--accent)" stroke-width="1.6"/>',
        f'<text x="{tbl_x + 16.0:.1f}" y="{fy + 26.0:.1f}" font-size="17" font-weight="700" fill="var(--text-primary)">{_esc(result_label)}</text>',
        f'<text x="{tbl_x + 206.0:.1f}" y="{fy + 26.0:.1f}" font-size="18" font-weight="700" class="tabular-nums" fill="var(--accent)">{_esc(_fmt_num(base_result, unit))}</text>',
        f'<text x="{tor_x + 12.0:.1f}" y="{fy + 26.0:.1f}" font-size="16.5" font-weight="600" fill="var(--text-secondary)">{_esc(f"最大单因子振幅: {top_drv} (Δ {top_swg})")}</text>',
    ])
    parts.append("</svg>")
    return "".join(parts)


_SERIES_PALETTE: tuple[tuple[str, str, str], ...] = (
    ("var(--accent-soft)", "var(--accent)", "var(--accent)"),
    ("var(--accent-sec-soft)", "var(--accent-secondary)", "var(--accent-secondary)"),
    ("var(--accent-indigo-soft)", "var(--accent-indigo)", "var(--accent-indigo)"),
    ("var(--accent-amber-soft)", "var(--accent-amber)", "var(--accent-amber)"),
    ("var(--accent-rose-soft)", "var(--accent-rose)", "var(--accent-rose)"),
    ("var(--svg-elevated)", "var(--border-strong)", "var(--text-muted)"),
)


def _series_colors(role: str | None, idx: int) -> tuple[str, str, str]:
    r = str(role or "").strip().lower()
    if r in ("accent", "primary", "sweet"):
        return _SERIES_PALETTE[0]
    if r in ("secondary", "sec"):
        return _SERIES_PALETTE[1]
    if r == "indigo":
        return _SERIES_PALETTE[2]
    if r in ("amber", "warn", "warning"):
        return _SERIES_PALETTE[3]
    if r in ("rose", "risk", "critical"):
        return _SERIES_PALETTE[4]
    if r in ("muted", "neutral", "base"):
        return _SERIES_PALETTE[5]
    return _SERIES_PALETTE[idx % len(_SERIES_PALETTE)]


def stacked_bar_100(
    categories: Sequence[str],
    series: Sequence[dict[str, Any]],
    orientation: str = "vertical",
    show_connectors: bool = True,
    marks: Sequence[dict[str, Any]] | None = None,
    outline: dict[str, Any] | None = None,
    width: int = 880,
    height: int = 380,
) -> str:
    """100% normalized stacked column/bar chart for structural share & mix-shift evolution."""
    cats = [str(c) for c in categories if str(c).strip()]
    ser_list = [s for s in series if isinstance(s, dict)]
    if not cats or not ser_list:
        raise ValueError("stacked_bar_100 requires non-empty categories[] and series[].")
    n_c = len(cats)
    is_horiz = str(orientation or "vertical").lower() == "horizontal"

    # Normalize each category column to 100%
    raw_matrix: list[list[float]] = []
    for s in ser_list:
        vals = [max(0.0, _num(v, 0.0)) for v in (s.get("values") or [])]
        while len(vals) < n_c:
            vals.append(0.0)
        raw_matrix.append(vals[:n_c])

    pct_matrix: list[list[float]] = [[0.0] * n_c for _ in ser_list]
    for ci in range(n_c):
        col_sum = sum(raw_matrix[si][ci] for si in range(len(ser_list)))
        denom = col_sum if col_sum > 1e-9 else 1.0
        for si in range(len(ser_list)):
            pct_matrix[si][ci] = (raw_matrix[si][ci] / denom) * 100.0

    parts = [
        f'<svg viewBox="0 0 {width} {height}" class="w-full h-full overflow-visible" role="img" aria-label="100% 结构份额堆叠对比图">',
    ]
    # Top Legend
    leg_x = 32.0
    for si, s in enumerate(ser_list):
        fill, stroke, tcol = _series_colors(s.get("role"), si)
        sname = str(s.get("name") or f"系列 {si + 1}")
        parts.extend([
            f'<rect x="{leg_x:.1f}" y="14" width="16" height="16" rx="4" fill="{fill}" stroke="{stroke}" stroke-width="1.6"/>',
            f'<text x="{leg_x + 22.0:.1f}" y="28" font-size="16" font-weight="600" fill="{tcol}">{_esc(sname)}</text>',
        ])
        leg_x += max(96.0, len(sname) * 16.5 + 42.0)

    bar_boxes: dict[str, tuple[float, float, float, float]] = {}

    if not is_horiz:
        pad_l, pad_r, pad_t, pad_b = 58.0, 28.0, 56.0, 46.0
        plot_w = width - pad_l - pad_r
        plot_h = height - pad_t - pad_b
        slot_w = plot_w / n_c
        bar_w = min(108.0, slot_w * 0.56)

        for pct_tick in (0, 25, 50, 75, 100):
            gy = pad_t + plot_h * (1.0 - pct_tick / 100.0)
            parts.extend([
                f'<line x1="{pad_l:.1f}" y1="{gy:.1f}" x2="{width - pad_r:.1f}" y2="{gy:.1f}" stroke="var(--border-subtle)" stroke-dasharray="3 4" stroke-width="1"/>',
                f'<text x="{pad_l - 10.0:.1f}" y="{gy + 5.0:.1f}" text-anchor="end" font-size="16" class="tabular-nums" fill="var(--text-muted)">{pct_tick}%</text>',
            ])

        seg_Bounds: list[list[tuple[float, float, float, float]]] = [[(0.0, 0.0, 0.0, 0.0)] * n_c for _ in ser_list]
        for ci, cat in enumerate(cats):
            bx = pad_l + ci * slot_w + (slot_w - bar_w) / 2.0
            cur_bottom = pad_t + plot_h
            bar_boxes[cat] = (bx, pad_t, bx + bar_w, pad_t + plot_h)
            for si, s in enumerate(ser_list):
                pct = pct_matrix[si][ci]
                sh = (pct / 100.0) * plot_h
                sy = cur_bottom - sh
                seg_Bounds[si][ci] = (bx, sy, bx + bar_w, cur_bottom)
                if sh >= 1.5:
                    fill, stroke, tcol = _series_colors(s.get("role"), si)
                    parts.append(
                        f'<rect x="{bx:.1f}" y="{sy:.1f}" width="{bar_w:.1f}" height="{max(1.5, sh - 1.0):.1f}" '
                        f'rx="4" fill="{fill}" stroke="{stroke}" stroke-width="1.6"/>'
                    )
                    if pct >= 10.0 and sh >= 24.0:
                        parts.append(
                            f'<text x="{bx + bar_w / 2.0:.1f}" y="{sy + sh / 2.0 + 5.5:.1f}" text-anchor="middle" '
                            f'font-size="16" font-weight="700" class="tabular-nums" fill="var(--text-primary)">{pct:.0f}%</text>'
                        )
                cur_bottom = sy
            parts.append(
                f'<text x="{bx + bar_w / 2.0:.1f}" y="{pad_t + plot_h + 28.0:.1f}" text-anchor="middle" font-size="16" font-weight="600" fill="var(--text-primary)">{_esc(cat)}</text>'
            )

        if show_connectors and n_c >= 2:
            for si, s in enumerate(ser_list):
                _, stroke, _ = _series_colors(s.get("role"), si)
                for ci in range(n_c - 1):
                    _x0, y_top_a, x1_a, _yb = seg_Bounds[si][ci]
                    x0_b, y_top_b, _x1b, _yb2 = seg_Bounds[si][ci + 1]
                    parts.append(
                        f'<line x1="{x1_a:.1f}" y1="{y_top_a:.1f}" x2="{x0_b:.1f}" y2="{y_top_b:.1f}" '
                        f'stroke="{stroke}" stroke-dasharray="4 3" stroke-width="1.2"/>'
                    )
    else:
        pad_l, pad_r, pad_t, pad_b = 160.0, 32.0, 52.0, 34.0
        plot_w = width - pad_l - pad_r
        plot_h = height - pad_t - pad_b
        row_h = plot_h / n_c
        bar_h = min(36.0, row_h * 0.62)
        for ci, cat in enumerate(cats):
            by = pad_t + ci * row_h + (row_h - bar_h) / 2.0
            cur_x = pad_l
            bar_boxes[cat] = (pad_l, by, pad_l + plot_w, by + bar_h)
            parts.append(
                f'<text x="{pad_l - 14.0:.1f}" y="{by + bar_h / 2.0 + 5.5:.1f}" text-anchor="end" font-size="16" font-weight="600" fill="var(--text-primary)">{_esc(cat)}</text>'
            )
            for si, s in enumerate(ser_list):
                pct = pct_matrix[si][ci]
                sw = (pct / 100.0) * plot_w
                if sw >= 1.5:
                    fill, stroke, _ = _series_colors(s.get("role"), si)
                    parts.append(
                        f'<rect x="{cur_x:.1f}" y="{by:.1f}" width="{max(1.5, sw - 1.0):.1f}" height="{bar_h:.1f}" '
                        f'rx="4" fill="{fill}" stroke="{stroke}" stroke-width="1.6"/>'
                    )
                    if pct >= 10.0 and sw >= 46.0:
                        parts.append(
                            f'<text x="{cur_x + sw / 2.0:.1f}" y="{by + bar_h / 2.0 + 5.5:.1f}" text-anchor="middle" '
                            f'font-size="16" font-weight="700" class="tabular-nums" fill="var(--text-primary)">{pct:.0f}%</text>'
                        )
                cur_x += sw

    parts.append(render_bar_annotations(bar_boxes, marks=marks, outline=outline, min_y=42.0))
    parts.append("</svg>")
    return "".join(parts)


def multi_line(
    x_ticks: Sequence[str],
    series: Sequence[dict[str, Any]],
    unit: str = "",
    y_label: str = "",
    forecast_from: int | None = None,
    target_band: Sequence[float] | None = None,
    width: int = 880,
    height: int = 380,
) -> str:
    """Multi-series (2–6) scenario/peer trajectory line chart with direct end-of-line anti-collision labels."""
    ticks = [str(t) for t in x_ticks if str(t).strip()]
    ser_list = [s for s in series if isinstance(s, dict)][:6]
    if len(ticks) < 2 or not ser_list:
        raise ValueError("multi_line requires >=2 x_ticks[] and non-empty series[].")
    n_t = len(ticks)

    all_vals: list[float] = []
    parsed_series: list[list[float | None]] = []
    for s in ser_list:
        pts: list[float | None] = []
        for raw_v in list(s.get("values") or [])[:n_t]:
            if raw_v is None:
                pts.append(None)
            else:
                fv = _num(raw_v, 0.0)
                pts.append(fv)
                all_vals.append(fv)
        while len(pts) < n_t:
            pts.append(None)
        parsed_series.append(pts)

    if isinstance(target_band, (list, tuple)) and len(target_band) >= 2:
        all_vals.extend([_num(target_band[0]), _num(target_band[1])])
    if not all_vals:
        all_vals = [0.0, 100.0]

    v_min_raw, v_max_raw = min(all_vals), max(all_vals)
    v_span_raw = max(1.0, v_max_raw - v_min_raw)
    v_min = 0.0 if (v_min_raw >= 0 and v_min_raw < v_max_raw * 0.35) else (v_min_raw - v_span_raw * 0.12)
    v_max = v_max_raw + v_span_raw * 0.14
    v_span = max(1e-6, v_max - v_min)

    pad_l, pad_r, pad_t, pad_b = 68.0, 176.0, 42.0, 46.0
    plot_w = width - pad_l - pad_r
    plot_h = height - pad_t - pad_b

    def xp(i: int) -> float:
        return pad_l + (i / max(1, n_t - 1)) * plot_w

    def yp(v: float) -> float:
        return pad_t + plot_h - ((v - v_min) / v_span) * plot_h

    parts = [
        f'<svg viewBox="0 0 {width} {height}" class="w-full h-full overflow-visible" role="img" aria-label="多序列趋势与情景折线对比图">',
    ]
    if y_label:
        parts.append(
            f'<text x="{pad_l:.1f}" y="24" font-size="16" font-weight="600" fill="var(--text-muted)">{_esc(y_label)}</text>'
        )

    for step_i in range(5):
        tv = v_min + (step_i / 4.0) * v_span
        gy = yp(tv)
        parts.extend([
            f'<line x1="{pad_l:.1f}" y1="{gy:.1f}" x2="{pad_l + plot_w:.1f}" y2="{gy:.1f}" stroke="var(--border-subtle)" stroke-dasharray="3 4" stroke-width="1"/>',
            f'<text x="{pad_l - 10.0:.1f}" y="{gy + 5.0:.1f}" text-anchor="end" font-size="16" class="tabular-nums" fill="var(--text-muted)">{_esc(_fmt_num(tv, unit))}</text>',
        ])

    if isinstance(target_band, (list, tuple)) and len(target_band) >= 2:
        b_lo, b_hi = min(_num(target_band[0]), _num(target_band[1])), max(_num(target_band[0]), _num(target_band[1]))
        by_top, by_bot = yp(b_hi), yp(b_lo)
        parts.append(
            f'<rect x="{pad_l:.1f}" y="{by_top:.1f}" width="{plot_w:.1f}" height="{max(2.0, by_bot - by_top):.1f}" '
            f'fill="var(--accent-soft)" stroke="none"/>'
        )

    if isinstance(forecast_from, int) and 0 < forecast_from < n_t:
        fx = xp(forecast_from)
        parts.extend([
            f'<rect x="{fx:.1f}" y="{pad_t:.1f}" width="{pad_l + plot_w - fx:.1f}" height="{plot_h:.1f}" fill="var(--svg-elevated)" style="fill-opacity: 0.42;"/>',
            f'<line x1="{fx:.1f}" y1="{pad_t:.1f}" x2="{fx:.1f}" y2="{pad_t + plot_h:.1f}" stroke="var(--border-strong)" stroke-dasharray="5 4" stroke-width="1.4"/>',
            f'<text x="{fx + 8.0:.1f}" y="{pad_t + 18.0:.1f}" font-size="16" font-weight="600" fill="var(--text-muted)">预测区间</text>',
        ])

    for ti, tk in enumerate(ticks):
        tx = xp(ti)
        parts.append(
            f'<text x="{tx:.1f}" y="{pad_t + plot_h + 28.0:.1f}" text-anchor="middle" font-size="16" font-weight="600" fill="var(--text-primary)">{_esc(tk)}</text>'
        )

    end_labels: list[dict[str, Any]] = []
    for si, (s, pts) in enumerate(zip(ser_list, parsed_series)):
        _fill, stroke, tcol = _series_colors(s.get("role"), si)
        is_dashed = bool(s.get("dashed"))
        dash_attr = ' stroke-dasharray="7 5"' if is_dashed else ""
        sw = 3.4 if si == 0 else 2.6
        valid_coords = [(xp(i), yp(v), i, v) for i, v in enumerate(pts) if v is not None]
        if len(valid_coords) >= 2:
            d_str = " ".join(f"{'M' if j == 0 else 'L'} {cx:.1f} {cy:.1f}" for j, (cx, cy, _, _) in enumerate(valid_coords))
            parts.append(f'<path d="{d_str}" fill="none" stroke="{stroke}" stroke-width="{sw:.1f}"{dash_attr}/>')
        for cx, cy, _, _ in valid_coords:
            parts.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="5.0" fill="var(--svg-card)" stroke="{stroke}" stroke-width="2.4"/>')
        if valid_coords:
            lx, ly, _, lv = valid_coords[-1]
            sname = str(s.get("name") or f"系列 {si + 1}")
            end_labels.append({"y": ly, "x": lx, "text": f"{sname} {_fmt_num(lv, unit)}", "color": tcol})

    # Anti-collision vertical nudging for direct end-of-line labels
    end_labels.sort(key=lambda item: item["y"])
    min_gap = 22.0
    for i in range(1, len(end_labels)):
        if end_labels[i]["y"] - end_labels[i - 1]["y"] < min_gap:
            end_labels[i]["y"] = end_labels[i - 1]["y"] + min_gap
    for el in end_labels:
        parts.append(
            f'<text x="{pad_l + plot_w + 12.0:.1f}" y="{min(height - 14.0, el["y"] + 5.5):.1f}" '
            f'font-size="16" font-weight="700" class="tabular-nums" fill="{el["color"]}">{_esc(el["text"])}</text>'
        )

    parts.append("</svg>")
    return "".join(parts)


def grouped_bar(
    categories: Sequence[str],
    series: Sequence[dict[str, Any]],
    unit: str = "",
    benchmark_value: float | None = None,
    benchmark_label: str = "",
    marks: Sequence[dict[str, Any]] | None = None,
    outline: dict[str, Any] | None = None,
    width: int = 880,
    height: int = 380,
) -> str:
    """Clustered multi-series grouped column chart with cross-zero support and optional benchmark line."""
    cats = [str(c) for c in categories if str(c).strip()]
    ser_list = [s for s in series if isinstance(s, dict)][:5]
    if not cats or not ser_list:
        raise ValueError("grouped_bar requires non-empty categories[] and series[].")
    n_c = len(cats)
    n_s = len(ser_list)

    matrix: list[list[float]] = []
    all_vals: list[float] = [0.0]
    for s in ser_list:
        vals = [_num(v, 0.0) for v in list(s.get("values") or [])[:n_c]]
        while len(vals) < n_c:
            vals.append(0.0)
        matrix.append(vals)
        all_vals.extend(vals)
    if benchmark_value is not None:
        all_vals.append(_num(benchmark_value))

    v_min_raw, v_max_raw = min(all_vals), max(all_vals)
    span_raw = max(1.0, v_max_raw - v_min_raw)
    v_min = (v_min_raw - span_raw * 0.16) if v_min_raw < 0 else 0.0
    v_max = (v_max_raw + span_raw * 0.18) if v_max_raw > 0 else 0.0
    v_span = max(1e-6, v_max - v_min)

    pad_l, pad_r, pad_t, pad_b = 64.0, 28.0, 58.0, 46.0
    plot_w = width - pad_l - pad_r
    plot_h = height - pad_t - pad_b

    def yp(v: float) -> float:
        return pad_t + plot_h - ((v - v_min) / v_span) * plot_h

    zero_y = yp(0.0)
    parts = [
        f'<svg viewBox="0 0 {width} {height}" class="w-full h-full overflow-visible" role="img" aria-label="多维分组并列柱状对比图">',
    ]
    leg_x = 32.0
    for si, s in enumerate(ser_list):
        fill, stroke, tcol = _series_colors(s.get("role"), si)
        sname = str(s.get("name") or f"系列 {si + 1}")
        parts.extend([
            f'<rect x="{leg_x:.1f}" y="14" width="16" height="16" rx="4" fill="{fill}" stroke="{stroke}" stroke-width="1.6"/>',
            f'<text x="{leg_x + 22.0:.1f}" y="28" font-size="16" font-weight="600" fill="{tcol}">{_esc(sname)}</text>',
        ])
        leg_x += max(96.0, len(sname) * 16.5 + 42.0)

    for step_i in range(5):
        tv = v_min + (step_i / 4.0) * v_span
        gy = yp(tv)
        parts.extend([
            f'<line x1="{pad_l:.1f}" y1="{gy:.1f}" x2="{width - pad_r:.1f}" y2="{gy:.1f}" stroke="var(--border-subtle)" stroke-dasharray="3 4" stroke-width="1"/>',
            f'<text x="{pad_l - 10.0:.1f}" y="{gy + 5.0:.1f}" text-anchor="end" font-size="16" class="tabular-nums" fill="var(--text-muted)">{_esc(_fmt_num(tv, unit))}</text>',
        ])

    slot_w = plot_w / n_c
    grp_w = min(slot_w * 0.74, n_s * 46.0)
    inner_gap = 6.0 if n_s <= 3 else 4.0
    bar_w = max(12.0, (grp_w - inner_gap * (n_s - 1)) / n_s)
    bar_boxes: dict[str, tuple[float, float, float, float]] = {}

    for ci, cat in enumerate(cats):
        gx0 = pad_l + ci * slot_w + (slot_w - grp_w) / 2.0
        g_top = zero_y
        g_bot = zero_y
        for si, s in enumerate(ser_list):
            val = matrix[si][ci]
            bx = gx0 + si * (bar_w + inner_gap)
            vy = yp(val)
            by = min(zero_y, vy)
            bh = max(2.0, abs(vy - zero_y))
            g_top = min(g_top, by)
            g_bot = max(g_bot, by + bh)
            fill, stroke, tcol = _series_colors(s.get("role"), si)
            parts.append(
                f'<rect x="{bx:.1f}" y="{by:.1f}" width="{bar_w:.1f}" height="{bh:.1f}" rx="4" fill="{fill}" stroke="{stroke}" stroke-width="1.6"/>'
            )
            lbl_y = (by - 7.0) if val >= 0 else (by + bh + 18.0)
            parts.append(
                f'<text x="{bx + bar_w / 2.0:.1f}" y="{lbl_y:.1f}" text-anchor="middle" font-size="16" font-weight="700" class="tabular-nums" fill="{tcol}">{_esc(_fmt_num(val, unit))}</text>'
            )
        bar_boxes[cat] = (gx0, g_top, gx0 + grp_w, g_bot)
        parts.append(
            f'<text x="{gx0 + grp_w / 2.0:.1f}" y="{pad_t + plot_h + 28.0:.1f}" text-anchor="middle" font-size="16" font-weight="600" fill="var(--text-primary)">{_esc(cat)}</text>'
        )

    parts.append(f'<line x1="{pad_l:.1f}" y1="{zero_y:.1f}" x2="{width - pad_r:.1f}" y2="{zero_y:.1f}" stroke="var(--border-strong)" stroke-width="1.5"/>')

    if benchmark_value is not None:
        by_b = yp(_num(benchmark_value))
        b_lbl = benchmark_label or f"基准 {_fmt_num(_num(benchmark_value), unit)}"
        parts.extend([
            f'<line x1="{pad_l:.1f}" y1="{by_b:.1f}" x2="{width - pad_r:.1f}" y2="{by_b:.1f}" stroke="var(--accent-amber)" stroke-dasharray="6 4" stroke-width="2"/>',
            f'<text x="{width - pad_r - 6.0:.1f}" y="{max(44.0, by_b - 8.0):.1f}" text-anchor="end" font-size="16" font-weight="700" fill="var(--accent-amber)">{_esc(b_lbl)}</text>',
        ])

    parts.append(render_bar_annotations(bar_boxes, marks=marks, outline=outline, min_y=42.0))
    parts.append("</svg>")
    return "".join(parts)


def cost_curve(
    levers: Sequence[dict[str, Any]],
    x_unit: str = "万例",
    y_unit: str = "元/例",
    x_label: str = "累计可覆盖业务规模",
    y_label: str = "单位边际净成本 / 净节省",
    sort_by_cost: bool = True,
    width: int = 920,
    height: int = 390,
) -> str:
    """McKinsey-style variable-width × signed-height marginal cost / TCO abatement value curve."""
    items: list[dict[str, Any]] = []
    for idx, lv in enumerate(levers):
        if not isinstance(lv, dict):
            continue
        w_val = max(0.01, _num(lv.get("width", lv.get("volume", 10.0)), 10.0))
        c_val = _num(lv.get("cost", lv.get("value", 0.0)), 0.0)
        items.append({
            "label": str(lv.get("label") or lv.get("name") or f"举措 {idx + 1}"),
            "width": w_val,
            "cost": c_val,
            "role": lv.get("role"),
        })
    if not items:
        raise ValueError("cost_curve requires non-empty levers[].")
    if sort_by_cost:
        items.sort(key=lambda x: x["cost"])

    total_w = sum(x["width"] for x in items)
    costs = [0.0] + [x["cost"] for x in items]
    c_min_raw, c_max_raw = min(costs), max(costs)
    c_span_raw = max(1.0, c_max_raw - c_min_raw)
    v_min = (c_min_raw - c_span_raw * 0.24) if c_min_raw < 0 else 0.0
    v_max = (c_max_raw + c_span_raw * 0.24) if c_max_raw > 0 else (c_span_raw * 0.18)
    v_span = max(1e-6, v_max - v_min)

    pad_l, pad_r, pad_t, pad_b = 76.0, 28.0, 44.0, 56.0
    plot_w = width - pad_l - pad_r
    plot_h = height - pad_t - pad_b

    def xp(cum_w: float) -> float:
        return pad_l + (cum_w / max(1e-6, total_w)) * plot_w

    def yp(c_v: float) -> float:
        return pad_t + plot_h - ((c_v - v_min) / v_span) * plot_h

    zero_y = yp(0.0)
    parts = [
        f'<svg viewBox="0 0 {width} {height}" class="w-full h-full overflow-visible" role="img" aria-label="不等宽边际成本与降本杠杆曲线">',
        f'<text x="{pad_l:.1f}" y="24" font-size="16" font-weight="600" fill="var(--text-muted)">{_esc(f"{y_label} ({y_unit})")}</text>',
        f'<text x="{width - pad_r:.1f}" y="24" text-anchor="end" font-size="16" font-weight="700" class="tabular-nums" fill="var(--accent)">{_esc(f"总规模: {_fmt_num(total_w, x_unit)}")}</text>',
    ]

    for step_i in range(5):
        tv = v_min + (step_i / 4.0) * v_span
        gy = yp(tv)
        parts.extend([
            f'<line x1="{pad_l:.1f}" y1="{gy:.1f}" x2="{width - pad_r:.1f}" y2="{gy:.1f}" stroke="var(--border-subtle)" stroke-dasharray="3 4" stroke-width="1"/>',
            f'<text x="{pad_l - 10.0:.1f}" y="{gy + 5.0:.1f}" text-anchor="end" font-size="16" class="tabular-nums" fill="var(--text-muted)">{_esc(_fmt_num(tv))}</text>',
        ])

    cum_x = 0.0
    for idx, it in enumerate(items):
        x0 = xp(cum_x)
        cum_x += it["width"]
        x1 = xp(cum_x)
        bw = max(4.0, x1 - x0 - 1.5)
        cv = it["cost"]
        vy = yp(cv)
        by = min(zero_y, vy)
        bh = max(3.0, abs(vy - zero_y))

        if it["role"]:
            fill, stroke, tcol = _series_colors(it["role"], idx)
        elif cv <= 0:
            fill, stroke, tcol = "var(--accent-soft)", "var(--accent)", "var(--accent)"
        else:
            fill, stroke, tcol = "var(--accent-amber-soft)", "var(--accent-amber)", "var(--accent-amber)"

        parts.append(
            f'<rect x="{x0:.1f}" y="{by:.1f}" width="{bw:.1f}" height="{bh:.1f}" rx="3" fill="{fill}" stroke="{stroke}" stroke-width="1.6"/>'
        )
        cx = x0 + bw / 2.0
        val_y = (by + bh + 18.0) if cv < 0 else (by - 8.0)
        lbl_y = (zero_y - 10.0) if cv < 0 else (zero_y + 20.0)
        parts.append(
            f'<text x="{cx:.1f}" y="{val_y:.1f}" text-anchor="middle" font-size="16" font-weight="700" class="tabular-nums" fill="{tcol}">{_esc(_fmt_num(cv, signed=True))}</text>'
        )
        if bw >= 54.0:
            short_lbl = it["label"] if len(it["label"]) <= 7 else (it["label"][:6] + "…")
            parts.append(
                f'<text x="{cx:.1f}" y="{lbl_y:.1f}" text-anchor="middle" font-size="16" font-weight="600" fill="var(--text-primary)">{_esc(short_lbl)}</text>'
            )

    parts.extend([
        f'<line x1="{pad_l:.1f}" y1="{zero_y:.1f}" x2="{width - pad_r:.1f}" y2="{zero_y:.1f}" stroke="var(--border-strong)" stroke-width="1.8"/>',
        f'<text x="{pad_l + plot_w / 2.0:.1f}" y="{height - 14.0:.1f}" text-anchor="middle" font-size="16" font-weight="600" fill="var(--text-muted)">{_esc(f"{x_label} ({x_unit})")}</text>',
    ])
    parts.append("</svg>")
    return "".join(parts)
