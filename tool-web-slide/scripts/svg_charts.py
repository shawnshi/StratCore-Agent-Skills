#!/usr/bin/env python3
"""
Parametric Publication-Grade SVG Geometry Engine for tool-web-slide (v3.3 Six-Pillar Keynote × Consulting Edition, 18 Generators).
Enhancements in v3.3:
1. Industrial Vector <defs> Marker Library + Orthogonal Rounded Elbow Routing (eliminates Unicode '➔' glyphs & raw diagonal lines).
2. Calm Peripheral Motion Discipline: restricts .svg-flow-line strictly to primary value trunks (solid structural pins elsewhere).
3. True Port-Stacking & Flow-Conserving Sankey, Negative-Safe Waterfall Bridge, Data-Driven Smooth Scissors Divergence,
   1D Label Collision Relaxation (kaplan_meier_step & quadrant_sweetspot), and 2-Line CJK Auto-Wrap (workstation_copilot_ui).
4. Consulting & Benchmark Flagship Generators: bar_cagr_bridge, marimekko_matrix, horizon_roadmap, swimlane_dag, and multiplier_hammer.
"""

from __future__ import annotations
import argparse
import hashlib
import html
import json
import math
from pathlib import Path
import sys
from typing import Any, Sequence


def esc(text: Any) -> str:
    return html.escape(str(text), quote=True)


def short_uid(seed: str) -> str:
    return hashlib.md5(seed.encode("utf-8"), usedforsecurity=False).hexdigest()[:6]


def estimate_px_width(text: str, font_size: float = 16.0) -> float:
    total = 0.0
    for ch in str(text):
        if ord(ch) > 0x2E80:
            total += font_size * 1.04
        elif ch.isupper() or ch.isdigit():
            total += font_size * 0.64
        else:
            total += font_size * 0.54
    return total


def wrap_svg_lines(text: str, max_units: float = 14.0, max_lines: int = 2) -> list[str]:
    """Split CJK/Latin mixed copy into balanced lines by optical width without blind [:14] truncation."""
    s = str(text or "").strip()
    if not s:
        return [""]
    lines: list[str] = []
    cur: list[str] = []
    units = 0.0
    for idx, ch in enumerate(s):
        w = 1.0 if ord(ch) > 0x2E80 else 0.56
        if units + w > max_units and cur:
            if len(lines) == max_lines - 1:
                remaining = s[idx:]
                if len(remaining) > 1:
                    cur.append("…")
                else:
                    cur.append(remaining)
                break
            lines.append("".join(cur).strip())
            cur = [ch]
            units = w
        else:
            cur.append(ch)
            units += w
    if cur and len(lines) < max_lines:
        lines.append("".join(cur).strip())
    return lines or [s]


def dodge_y_positions(targets: Sequence[float], min_gap: float = 24.0, y_min: float = 24.0, y_max: float = 336.0) -> list[float]:
    """1D iterative label collision relaxation preserving vertical rank order."""
    n = len(targets)
    if n <= 1:
        return [max(y_min, min(y_max, float(t))) for t in targets]
    order = sorted(range(n), key=lambda i: targets[i])
    pos = [max(y_min, min(y_max, float(targets[i]))) for i in order]
    for _ in range(24):
        changed = False
        for k in range(1, n):
            overlap = min_gap - (pos[k] - pos[k - 1])
            if overlap > 0.1:
                shift = overlap * 0.5
                pos[k - 1] = max(y_min, pos[k - 1] - shift)
                pos[k] = min(y_max, pos[k - 1] + min_gap)
                changed = True
        for k in range(n - 2, -1, -1):
            if pos[k + 1] - pos[k] < min_gap - 0.1:
                pos[k] = max(y_min, pos[k + 1] - min_gap)
                changed = True
        if not changed:
            break
    out = [0.0] * n
    for rank_i, orig_i in enumerate(order):
        out[orig_i] = pos[rank_i]
    return out


def svg_defs_markers(uid: str, include_rose: bool = False) -> str:
    """Standardized industrial vector arrowheads & architectural pin caps."""
    specs = [
        ("acc", "var(--accent)"),
        ("sec", "var(--accent-secondary)"),
        ("ind", "var(--accent-indigo)"),
        ("mut", "var(--border-strong)"),
    ]
    if include_rose:
        specs.append(("ros", "var(--accent-rose)"))
    items = []
    for code, col in specs:
        items.append(
            f'<marker id="arr-{code}-{uid}" viewBox="0 0 10 10" refX="8.4" refY="5" '
            f'markerWidth="6.2" markerHeight="6.2" orient="auto-start-reverse">'
            f'<path d="M 1.2 1.6 L 8.8 5 L 1.2 8.4 z" fill="{col}"/></marker>'
        )
        items.append(
            f'<marker id="dot-{code}-{uid}" viewBox="0 0 10 10" refX="5" refY="5" '
            f'markerWidth="5.2" markerHeight="5.2">'
            f'<circle cx="5" cy="5" r="3.2" fill="{col}"/></marker>'
        )
    return f"<defs>{''.join(items)}</defs>"


def ortho_elbow_path(x1: float, y1: float, x2: float, y2: float, r: float = 10.0) -> str:
    """Generate clean orthogonal H-V-H rounded elbow path between (x1, y1) and (x2, y2)."""
    if abs(y2 - y1) < 1.5:
        return f"M {x1:.1f} {y1:.1f} L {x2:.1f} {y2:.1f}"
    mx = (x1 + x2) / 2.0
    dx = 1.0 if x2 >= x1 else -1.0
    dy = 1.0 if y2 >= y1 else -1.0
    rad = min(r, abs(mx - x1) * 0.8, abs(x2 - mx) * 0.8, abs(y2 - y1) * 0.45)
    return (
        f"M {x1:.1f} {y1:.1f} "
        f"L {mx - dx * rad:.1f} {y1:.1f} "
        f"Q {mx:.1f} {y1:.1f} {mx:.1f} {y1 + dy * rad:.1f} "
        f"L {mx:.1f} {y2 - dy * rad:.1f} "
        f"Q {mx:.1f} {y2:.1f} {mx + dx * rad:.1f} {y2:.1f} "
        f"L {x2:.1f} {y2:.1f}"
    )


def smooth_catmull_bezier(pts: Sequence[tuple[float, float]], tension: float = 0.22) -> str:
    """Convert ordered 2D data points into a smooth tangent-continuous cubic Bezier SVG path."""
    if not pts:
        return ""
    if len(pts) == 1:
        return f"M {pts[0][0]:.1f} {pts[0][1]:.1f}"
    if len(pts) == 2:
        return f"M {pts[0][0]:.1f} {pts[0][1]:.1f} L {pts[1][0]:.1f} {pts[1][1]:.1f}"
    cmds = [f"M {pts[0][0]:.1f} {pts[0][1]:.1f}"]
    n = len(pts)
    for i in range(n - 1):
        p0 = pts[max(0, i - 1)]
        p1 = pts[i]
        p2 = pts[i + 1]
        p3 = pts[min(n - 1, i + 2)]
        c1x = p1[0] + (p2[0] - p0[0]) * tension
        c1y = p1[1] + (p2[1] - p0[1]) * tension
        c2x = p2[0] - (p3[0] - p1[0]) * tension
        c2y = p2[1] - (p3[1] - p1[1]) * tension
        cmds.append(f"C {c1x:.1f} {c1y:.1f}, {c2x:.1f} {c2y:.1f}, {p2[0]:.1f} {p2[1]:.1f}")
    return " ".join(cmds)


def keynote_pulse_wave(width: int = 760, height: int = 56) -> str:
    mid = height // 2
    return (
        f'<svg viewBox="0 0 {width} {height}" class="w-full h-auto" style="max-width:{width}px;height:{height}px;" aria-hidden="true">'
        f'<line x1="20" y1="{mid}" x2="{width - 20}" y2="{mid}" stroke="var(--border-subtle)" stroke-width="1.5"/>'
        f'<path d="M {width*0.18:.0f} {mid} H {width*0.41:.0f} L {width*0.44:.0f} {mid-16} '
        f'L {width*0.475:.0f} {mid+18} L {width*0.51:.0f} {mid-22} L {width*0.545:.0f} {mid+12} '
        f'L {width*0.575:.0f} {mid} H {width*0.82:.0f}" '
        f'fill="none" stroke="var(--accent)" stroke-width="2.8" stroke-linecap="round" stroke-linejoin="round"/>'
        f'<circle cx="{width*0.51:.0f}" cy="{mid-22}" r="4.5" fill="var(--accent)"/>'
        f'</svg>'
    )


def forest_plot(
    studies: Sequence[dict[str, Any]],
    null_val: float = 1.0,
    domain: Sequence[float] = (0.15, 1.55),
    pooled: dict[str, Any] | None = None,
    favor_left: str = "利于创新方案组",
    favor_right: str = "利于传统基线组",
    metric_label: str = "效应值 [95% CI]",
    width: int = 940,
    height: int = 360,
) -> str:
    uid = short_uid(f"fp-{len(studies)}-{metric_label}")
    d_min, d_max = float(domain[0]), float(domain[1])
    span = max(1e-6, d_max - d_min)
    plot_l, plot_r = 340.0, width - 205.0
    plot_w = plot_r - plot_l

    def x_pos(val: float) -> float:
        clamped = max(d_min, min(d_max, float(val)))
        return plot_l + ((clamped - d_min) / span) * plot_w

    rows_count = len(studies) + (1 if pooled else 0)
    top_y = 62.0
    bottom_y = height - 58.0
    row_step = (bottom_y - top_y) / max(1, rows_count)
    null_x = x_pos(null_val)
    clean_fl = str(favor_left).lstrip("◀◁ ").strip()
    clean_fr = str(favor_right).rstrip("▶▷ ").strip()

    parts = [
        f'<svg viewBox="0 0 {width} {height}" class="w-full h-full overflow-visible" role="img" aria-label="森林图统计分析">',
        svg_defs_markers(uid),
        f'<text x="18" y="32" font-size="16" font-weight="600" fill="var(--text-muted)">亚组 / 观测队列</text>',
        f'<text x="{null_x:.1f}" y="30" text-anchor="middle" font-size="15.5" font-weight="600" fill="var(--accent-indigo)">无效线 ({null_val:.1f})</text>',
        f'<text x="{width - 16}" y="32" text-anchor="end" font-size="16" font-weight="600" fill="var(--text-muted)">{esc(metric_label)}</text>',
        f'<line x1="18" y1="45" x2="{width - 16}" y2="45" stroke="var(--border-subtle)" stroke-width="1.5"/>',
        f'<line x1="{null_x:.1f}" y1="45" x2="{null_x:.1f}" y2="{bottom_y:.1f}" stroke="var(--accent-indigo)" stroke-width="2.2" stroke-dasharray="5 4"/>',
        f'<line x1="{plot_l:.1f}" y1="{bottom_y:.1f}" x2="{plot_r:.1f}" y2="{bottom_y:.1f}" stroke="var(--border-strong)" stroke-width="2"/>',
    ]

    for tick in (d_min, round((d_min + null_val) / 2, 2), null_val, d_max):
        tx = x_pos(tick)
        parts.append(f'<line x1="{tx:.1f}" y1="{bottom_y:.1f}" x2="{tx:.1f}" y2="{bottom_y + 6:.1f}" stroke="var(--border-strong)" stroke-width="1.8"/>')
        parts.append(f'<text x="{tx:.1f}" y="{bottom_y + 24:.1f}" text-anchor="middle" font-size="15.5" font-weight="400" class="tabular-nums" fill="var(--text-muted)">{tick:.2f}</text>')

    parts.extend([
        f'<line x1="{null_x - 14:.1f}" y1="{height - 13:.1f}" x2="{plot_l + 8:.1f}" y2="{height - 13:.1f}" stroke="var(--accent)" stroke-width="1.8" marker-end="url(#arr-acc-{uid})"/>',
        f'<text x="{(plot_l + null_x)/2:.1f}" y="{height - 20:.1f}" text-anchor="middle" font-size="15.5" font-weight="600" fill="var(--accent)">{esc(clean_fl)}</text>',
        f'<line x1="{null_x + 14:.1f}" y1="{height - 13:.1f}" x2="{plot_r - 8:.1f}" y2="{height - 13:.1f}" stroke="var(--border-strong)" stroke-width="1.6" marker-end="url(#arr-mut-{uid})"/>',
        f'<text x="{(null_x + plot_r)/2:.1f}" y="{height - 20:.1f}" text-anchor="middle" font-size="15.5" font-weight="400" fill="var(--text-muted)">{esc(clean_fr)}</text>',
    ])

    for idx, st in enumerate(studies):
        cy = top_y + (idx + 0.5) * row_step
        est, low, high = float(st["est"]), float(st["low"]), float(st["high"])
        sx, lx, hx = x_pos(est), x_pos(low), x_pos(high)
        box_sz = float(st.get("size", 13))
        val_txt = st.get("text") or f"{est:.2f} [{low:.2f} - {high:.2f}]"
        parts.extend([
            f'<text x="18" y="{cy + 6:.1f}" font-size="16.5" font-weight="600" fill="var(--text-primary)">{esc(st["name"])}</text>',
            f'<line x1="{lx:.1f}" y1="{cy:.1f}" x2="{hx:.1f}" y2="{cy:.1f}" stroke="var(--accent)" stroke-width="2.8"/>',
            f'<line x1="{lx:.1f}" y1="{cy - 5:.1f}" x2="{lx:.1f}" y2="{cy + 5:.1f}" stroke="var(--accent)" stroke-width="2.2"/>',
            f'<line x1="{hx:.1f}" y1="{cy - 5:.1f}" x2="{hx:.1f}" y2="{cy + 5:.1f}" stroke="var(--accent)" stroke-width="2.2"/>',
            f'<rect x="{sx - box_sz/2:.1f}" y="{cy - box_sz/2:.1f}" width="{box_sz:.1f}" height="{box_sz:.1f}" rx="2" fill="var(--accent)"/>',
            f'<text x="{width - 16}" y="{cy + 6:.1f}" text-anchor="end" font-size="16" font-weight="500" class="tabular-nums" fill="var(--text-secondary)">{esc(val_txt)}</text>',
        ])

    if pooled:
        cy = top_y + (len(studies) + 0.52) * row_step
        est, low, high = float(pooled["est"]), float(pooled["low"]), float(pooled["high"])
        sx, lx, hx = x_pos(est), x_pos(low), x_pos(high)
        val_txt = pooled.get("text") or f"{est:.2f} [{low:.2f} - {high:.2f}]"
        pts = f"{lx:.1f},{cy:.1f} {sx:.1f},{cy - 9:.1f} {hx:.1f},{cy:.1f} {sx:.1f},{cy + 9:.1f}"
        parts.extend([
            f'<line x1="18" y1="{cy - row_step*0.42:.1f}" x2="{width - 16}" y2="{cy - row_step*0.42:.1f}" stroke="var(--border-subtle)" stroke-width="1.2" stroke-dasharray="4 3"/>',
            f'<text x="18" y="{cy + 6:.1f}" font-size="17.5" font-weight="700" fill="var(--accent)">{esc(pooled.get("name", "总体合并效应 (Pooled)"))}</text>',
            f'<polygon points="{pts}" fill="var(--accent)"/>',
            f'<text x="{width - 16}" y="{cy + 6:.1f}" text-anchor="end" font-size="17" font-weight="700" class="tabular-nums" fill="var(--accent)">{esc(val_txt)}</text>',
        ])

    parts.append("</svg>")
    return "".join(parts)


def kaplan_meier_step(
    series: Sequence[dict[str, Any]],
    x_max: float = 24.0,
    x_label: str = "时间周期 (月)",
    y_label: str = "达标 / 留存率 (%)",
    stat_badge: str = "HR = 0.51 · P < 0.001",
    width: int = 920,
    height: int = 360,
) -> str:
    pad_l, pad_r, pad_t, pad_b = 78.0, 206.0, 38.0, 58.0
    pw, ph = width - pad_l - pad_r, height - pad_t - pad_b

    def xp(x: float) -> float:
        return pad_l + (max(0.0, min(x_max, float(x))) / max(1e-6, x_max)) * pw

    def yp(y: float) -> float:
        return pad_t + (1.0 - max(0.0, min(100.0, float(y))) / 100.0) * ph

    parts = [f'<svg viewBox="0 0 {width} {height}" class="w-full h-full overflow-visible" role="img" aria-label="阶梯累积曲线">']

    for y_tick in (0, 25, 50, 75, 100):
        gy = yp(y_tick)
        parts.append(f'<line x1="{pad_l:.1f}" y1="{gy:.1f}" x2="{pad_l + pw:.1f}" y2="{gy:.1f}" stroke="var(--border-subtle)" stroke-width="1.2" stroke-dasharray="4 4"/>')
        parts.append(f'<text x="{pad_l - 12:.1f}" y="{gy + 5.5:.1f}" text-anchor="end" font-size="15.5" font-weight="400" class="tabular-nums" fill="var(--text-muted)">{y_tick}%</text>')

    for step_i in range(5):
        xv = (x_max / 4.0) * step_i
        gx = xp(xv)
        lbl = f"{int(xv)}" if xv == int(xv) else f"{xv:.1f}"
        parts.append(f'<text x="{gx:.1f}" y="{pad_t + ph + 26:.1f}" text-anchor="middle" font-size="15.5" font-weight="400" class="tabular-nums" fill="var(--text-muted)">{lbl}</text>')

    parts.extend([
        f'<line x1="{pad_l:.1f}" y1="{pad_t:.1f}" x2="{pad_l:.1f}" y2="{pad_t + ph:.1f}" stroke="var(--border-strong)" stroke-width="2"/>',
        f'<line x1="{pad_l:.1f}" y1="{pad_t + ph:.1f}" x2="{pad_l + pw:.1f}" y2="{pad_t + ph:.1f}" stroke="var(--border-strong)" stroke-width="2"/>',
        f'<text x="{pad_l + pw/2:.1f}" y="{height - 8}" text-anchor="middle" font-size="16" font-weight="600" fill="var(--text-secondary)">{esc(x_label)}</text>',
        f'<text x="18" y="{pad_t - 12:.1f}" font-size="16" font-weight="600" fill="var(--text-secondary)">{esc(y_label)}</text>',
    ])

    valid_series = [s for s in series if s.get("points")]
    raw_end_ys = [yp(s["points"][-1][1]) for s in valid_series]
    dodged_ys = dodge_y_positions(raw_end_ys, min_gap=26.0, y_min=pad_t + 10.0, y_max=pad_t + ph - 6.0)

    for idx_s, s in enumerate(valid_series):
        pts = s["points"]
        role = s.get("role", "primary")
        stroke = "var(--accent)" if role == "primary" else ("var(--accent-indigo)" if role == "indigo" else "var(--text-muted)")
        sw = "3.6" if role == "primary" else "2.6"
        fw = "700" if role == "primary" else "500"
        dash = "" if role == "primary" else ' stroke-dasharray="6 4"'

        cmds = [f"M {xp(pts[0][0]):.1f} {yp(pts[0][1]):.1f}"]
        for _, curr in zip(pts, pts[1:]):
            cmds.append(f"H {xp(curr[0]):.1f}")
            cmds.append(f"V {yp(curr[1]):.1f}")
        d_str = " ".join(cmds)
        end_x, end_y = xp(pts[-1][0]), raw_end_ys[idx_s]
        lbl_y = dodged_ys[idx_s]
        parts.append(f'<path d="{d_str}" fill="none" stroke="{stroke}" stroke-width="{sw}"{dash}/>')
        parts.append(f'<circle cx="{end_x:.1f}" cy="{end_y:.1f}" r="5" fill="{stroke}"/>')
        if abs(lbl_y - end_y) > 2.5:
            parts.append(f'<path d="M {end_x + 5:.1f} {end_y:.1f} L {end_x + 11:.1f} {lbl_y:.1f}" fill="none" stroke="{stroke}" stroke-width="1.2"/>')
        parts.append(
            f'<text x="{end_x + 14:.1f}" y="{lbl_y + 5.5:.1f}" font-size="16" font-weight="{fw}" fill="{stroke}">'
            f'{esc(s["name"])} ({pts[-1][1]}%)</text>'
        )

    if stat_badge:
        bx = pad_l + pw - 252
        by = pad_t + 8
        parts.extend([
            f'<rect x="{bx:.1f}" y="{by:.1f}" width="242" height="36" rx="8" fill="var(--accent-soft)" stroke="var(--border-highlight)" stroke-width="1.5"/>',
            f'<text x="{bx + 121:.1f}" y="{by + 24:.1f}" text-anchor="middle" font-size="16" font-weight="700" class="tabular-nums" fill="var(--accent)">{esc(stat_badge)}</text>',
        ])

    parts.append("</svg>")
    return "".join(parts)


def waterfall_bridge(
    steps: Sequence[dict[str, Any]],
    unit: str = "",
    width: int = 940,
    height: int = 360,
) -> str:
    pad_l, pad_r, pad_t, pad_b = 56.0, 32.0, 52.0, 62.0
    pw, ph = width - pad_l - pad_r, height - pad_t - pad_b

    running = 0.0
    bars = []
    vals_seen = [0.0]
    for st in steps:
        kind = st.get("kind", "gain")
        v = float(st["value"])
        if kind == "total":
            start, end = 0.0, v
            running = v
        else:
            start, end = running, running + v
            running = end
        bars.append({"label": st["label"], "value": v, "start": start, "end": end, "kind": kind})
        vals_seen.extend([start, end])

    raw_min, raw_max = min(vals_seen), max(vals_seen)
    span_raw = max(1e-6, raw_max - min(0.0, raw_min))
    v_min = min(0.0, raw_min - (span_raw * 0.14 if raw_min < 0 else 0.0))
    v_max = max(raw_max * 1.16, 1.0)
    v_span = max(1e-6, v_max - v_min)

    def yp(val: float) -> float:
        return pad_t + (1.0 - (val - v_min) / v_span) * ph

    n = max(1, len(bars))
    slot_w = pw / n
    bar_w = min(96.0, slot_w * 0.58)
    zero_y = yp(0.0)
    axis_bottom_y = pad_t + ph

    parts = [
        f'<svg viewBox="0 0 {width} {height}" class="w-full h-full overflow-visible" role="img" aria-label="价值归因瀑布图">',
        f'<line x1="{pad_l:.1f}" y1="{zero_y:.1f}" x2="{pad_l + pw:.1f}" y2="{zero_y:.1f}" stroke="var(--border-strong)" stroke-width="1.8"/>',
    ]
    if abs(axis_bottom_y - zero_y) > 4.0:
        parts.append(f'<line x1="{pad_l:.1f}" y1="{axis_bottom_y:.1f}" x2="{pad_l + pw:.1f}" y2="{axis_bottom_y:.1f}" stroke="var(--border-subtle)" stroke-width="1.3"/>')

    for idx, b in enumerate(bars):
        cx = pad_l + (idx + 0.5) * slot_w
        bx = cx - bar_w / 2.0
        y1, y2 = yp(b["start"]), yp(b["end"])
        top_y, bot_y = min(y1, y2), max(y1, y2)
        bh = max(6.0, bot_y - top_y)

        if b["kind"] == "total":
            fill, stroke, txt_color, prefix = "var(--accent-sec-soft)", "var(--accent-secondary)", "var(--accent-secondary)", ""
        elif b["kind"] == "gain":
            fill, stroke, txt_color, prefix = "var(--accent-soft)", "var(--accent)", "var(--accent)", ("+" if b["value"] > 0 else "")
        else:
            fill, stroke, txt_color, prefix = "var(--accent-indigo-soft)", "var(--accent-indigo)", "var(--accent-indigo)", ("+" if b["value"] > 0 else "")

        val_str = f"{prefix}{b['value']:g}{unit}"
        val_y = (bot_y + 21.0) if (b["value"] < 0 and b["kind"] != "total" and bot_y + 24.0 < axis_bottom_y) else (top_y - 10.0)
        parts.extend([
            f'<rect x="{bx:.1f}" y="{top_y:.1f}" width="{bar_w:.1f}" height="{bh:.1f}" rx="6" fill="{fill}" stroke="{stroke}" stroke-width="2.2"/>',
            f'<text x="{cx:.1f}" y="{val_y:.1f}" text-anchor="middle" font-size="17" font-weight="700" class="tabular-nums" fill="{txt_color}">{esc(val_str)}</text>',
            f'<text x="{cx:.1f}" y="{axis_bottom_y + 28:.1f}" text-anchor="middle" font-size="16" font-weight="500" fill="var(--text-primary)">{esc(b["label"])}</text>',
        ])

        if idx < len(bars) - 1:
            nx = pad_l + (idx + 1.5) * slot_w - bar_w / 2.0
            conn_y = yp(b["end"])
            parts.append(
                f'<line x1="{bx + bar_w:.1f}" y1="{conn_y:.1f}" x2="{nx:.1f}" y2="{conn_y:.1f}" '
                f'stroke="var(--border-strong)" stroke-width="1.6" stroke-dasharray="4 3"/>'
            )

    parts.append("</svg>")
    return "".join(parts)


def quadrant_sweetspot(
    items: Sequence[dict[str, Any]],
    x_label: str = "工程实施复杂度 / 推进阻力",
    y_label: str = "业务与战略价值贡献",
    sweet_label: str = "★ 核心战略甜点区 (Sweet Spot)",
    width: int = 920,
    height: int = 390,
) -> str:
    uid = short_uid(f"quad-{len(items)}")
    pad_l, pad_r, pad_t, pad_b = 72.0, 44.0, 44.0, 52.0
    pw, ph = width - pad_l - pad_r, height - pad_t - pad_b
    mid_x, mid_y = pad_l + pw / 2.0, pad_t + ph / 2.0
    clean_xl = str(x_label).rstrip("➔→ ").strip()
    clean_yl = str(y_label).lstrip("▲△ ").strip()

    def xp(v: float) -> float:
        return pad_l + (max(0.0, min(100.0, float(v))) / 100.0) * pw

    def yp(v: float) -> float:
        return pad_t + (1.0 - max(0.0, min(100.0, float(v))) / 100.0) * ph

    parts = [
        f'<svg viewBox="0 0 {width} {height}" class="w-full h-full overflow-visible" role="img" aria-label="战略四象限矩阵">',
        svg_defs_markers(uid),
        f'<rect x="{mid_x:.1f}" y="{pad_t:.1f}" width="{pw/2:.1f}" height="{ph/2:.1f}" rx="12" fill="var(--accent-soft)" stroke="var(--border-highlight)" stroke-width="2"/>',
        f'<text x="{pad_l + pw - 16:.1f}" y="{pad_t + 28:.1f}" text-anchor="end" font-size="16.5" font-weight="700" fill="var(--accent)">{esc(sweet_label)}</text>',
        f'<line x1="{pad_l:.1f}" y1="{pad_t + ph:.1f}" x2="{pad_l + pw + 8:.1f}" y2="{pad_t + ph:.1f}" stroke="var(--border-strong)" stroke-width="2.2" marker-end="url(#arr-mut-{uid})"/>',
        f'<line x1="{pad_l:.1f}" y1="{pad_t + ph:.1f}" x2="{pad_l:.1f}" y2="{pad_t - 8:.1f}" stroke="var(--border-strong)" stroke-width="2.2" marker-end="url(#arr-mut-{uid})"/>',
        f'<line x1="{pad_l:.1f}" y1="{mid_y:.1f}" x2="{pad_l + pw:.1f}" y2="{mid_y:.1f}" stroke="var(--border-subtle)" stroke-width="1.6" stroke-dasharray="5 4"/>',
        f'<line x1="{mid_x:.1f}" y1="{pad_t:.1f}" x2="{mid_x:.1f}" y2="{pad_t + ph:.1f}" stroke="var(--border-subtle)" stroke-width="1.6" stroke-dasharray="5 4"/>',
        f'<text x="{pad_l + pw:.1f}" y="{height - 10}" text-anchor="end" font-size="15.5" font-weight="500" fill="var(--text-muted)">{esc(clean_xl)}</text>',
        f'<text x="{pad_l + 10:.1f}" y="{pad_t - 12:.1f}" font-size="15.5" font-weight="500" fill="var(--text-muted)">{esc(clean_yl)}</text>',
    ]

    placed_labels: list[tuple[float, float, float]] = []
    for it in items:
        cx, cy = xp(it["x"]), yp(it["y"])
        r = float(it.get("r", 26))
        role = it.get("role", "sweet")
        if role == "sweet":
            stroke, fill, dash, fw = "var(--accent)", "var(--accent-soft)", "", "700"
        elif role == "secondary":
            stroke, fill, dash, fw = "var(--accent-secondary)", "var(--accent-sec-soft)", "", "600"
        elif role == "indigo":
            stroke, fill, dash, fw = "var(--accent-indigo)", "var(--accent-indigo-soft)", "", "600"
        else:
            stroke, fill, dash, fw = "var(--text-muted)", "var(--svg-elevated)", ' stroke-dasharray="4 3"', "400"

        tw = estimate_px_width(it["name"], 16.0)
        cand_below = cy + r + 20.0
        cand_above = cy - r - 9.0
        lbl_y = cand_below
        for px, py, ptw in placed_labels:
            if abs(cx - px) < (tw + ptw) * 0.52 and abs(lbl_y - py) < 20.0:
                lbl_y = cand_above if cand_above > pad_t + 16 else (py + 22.0)
        placed_labels.append((cx, lbl_y, tw))

        parts.extend([
            f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{r:.1f}" fill="{fill}" stroke="{stroke}" stroke-width="2.2"{dash}/>',
            f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="5.5" fill="{stroke}"/>',
            f'<text x="{cx:.1f}" y="{lbl_y:.1f}" text-anchor="middle" font-size="16" font-weight="{fw}" fill="var(--text-primary)">{esc(it["name"])}</text>',
        ])

    parts.append("</svg>")
    return "".join(parts)


def radar_polygon(
    axes: Sequence[str],
    baseline_scores: Sequence[float],
    target_scores: Sequence[float],
    max_score: float = 100.0,
    baseline_label: str = "现状基线",
    target_label: str = "目标态能力",
    width: int = 820,
    height: int = 400,
) -> str:
    cx, cy = width / 2.0, height / 2.0 + 12.0
    radius = min(width, height) * 0.33
    axes_list = [str(a) for a in axes]
    while len(axes_list) < 3:
        axes_list.append(f"维度 {len(axes_list) + 1}")
    n = len(axes_list)
    b_scores = [float(baseline_scores[i]) if i < len(baseline_scores) else 0.0 for i in range(n)]
    t_scores = [float(target_scores[i]) if i < len(target_scores) else 0.0 for i in range(n)]

    def polar_xy(score: float, idx: int) -> tuple[float, float]:
        angle = -math.pi / 2.0 + (2.0 * math.pi * idx) / n
        r = (max(0.0, min(max_score, float(score))) / max(1e-6, max_score)) * radius
        return cx + r * math.cos(angle), cy + r * math.sin(angle)

    parts = [f'<svg viewBox="0 0 {width} {height}" class="w-full h-full overflow-visible" role="img" aria-label="多维能力雷达图">']

    for level in (0.25, 0.5, 0.75, 1.0):
        ring_pts = " ".join(f"{polar_xy(max_score * level, i)[0]:.1f},{polar_xy(max_score * level, i)[1]:.1f}" for i in range(n))
        parts.append(f'<polygon points="{ring_pts}" fill="none" stroke="var(--border-subtle)" stroke-width="1.3"/>')

    for i, label in enumerate(axes_list):
        ex, ey = polar_xy(max_score, i)
        lx, ly = polar_xy(max_score * 1.22, i)
        anchor = "start" if (lx - cx > 18) else ("end" if (cx - lx > 18) else "middle")
        parts.append(f'<line x1="{cx:.1f}" y1="{cy:.1f}" x2="{ex:.1f}" y2="{ey:.1f}" stroke="var(--border-subtle)" stroke-width="1.3"/>')
        parts.append(f'<text x="{lx:.1f}" y="{ly + 5.5:.1f}" text-anchor="{anchor}" font-size="16" font-weight="600" fill="var(--text-primary)">{esc(label)}</text>')

    base_pts = " ".join(f"{polar_xy(b_scores[i], i)[0]:.1f},{polar_xy(b_scores[i], i)[1]:.1f}" for i in range(n))
    targ_pts = " ".join(f"{polar_xy(t_scores[i], i)[0]:.1f},{polar_xy(t_scores[i], i)[1]:.1f}" for i in range(n))

    parts.extend([
        f'<polygon points="{base_pts}" fill="var(--accent-sec-soft)" stroke="var(--text-muted)" stroke-width="2.2" stroke-dasharray="5 3"/>',
        f'<polygon points="{targ_pts}" fill="var(--accent-soft)" stroke="var(--accent)" stroke-width="3"/>',
    ])
    for i in range(n):
        tx, ty = polar_xy(t_scores[i], i)
        parts.append(f'<circle cx="{tx:.1f}" cy="{ty:.1f}" r="5" fill="var(--accent)"/>')

    parts.extend([
        f'<line x1="24" y1="24" x2="54" y2="24" stroke="var(--text-muted)" stroke-width="2.4" stroke-dasharray="5 3"/>',
        f'<text x="64" y="29" font-size="15.5" font-weight="500" fill="var(--text-muted)">{esc(baseline_label)}</text>',
        f'<line x1="196" y1="24" x2="226" y2="24" stroke="var(--accent)" stroke-width="3"/>',
        f'<text x="236" y="29" font-size="15.5" font-weight="700" fill="var(--accent)">{esc(target_label)}</text>',
        "</svg>",
    ])
    return "".join(parts)


def sankey_flow(
    columns: Sequence[Sequence[dict[str, Any]]],
    links: Sequence[dict[str, Any]],
    width: int = 1560,
    height: int = 315,
) -> str:
    """Port-Stacking & Flow-Conserving Sankey Diagram (v2.6)."""
    pad_x, pad_y = 28.0, 22.0
    col_n = max(2, len(columns))
    node_w = min(286.0, (width - 2 * pad_x) * 0.24)
    col_gap = (width - 2 * pad_x - col_n * node_w) / (col_n - 1)
    avail_h = height - 2 * pad_y

    node_box: dict[str, tuple[float, float, float, float, str]] = {}
    parts = [f'<svg viewBox="0 0 {width} {height}" class="w-full h-full overflow-visible" role="img" aria-label="全链路流向桑基图">']

    for c_idx, col in enumerate(columns):
        cx = pad_x + c_idx * (node_w + col_gap)
        total_w = sum(float(n.get("weight", 1.0)) for n in col) or 1.0
        gap_y = 18.0
        usable_h = avail_h - gap_y * max(0, len(col) - 1)
        cur_y = pad_y
        for n in col:
            nh = max(56.0, (float(n.get("weight", 1.0)) / total_w) * usable_h)
            role = n.get("role", "primary")
            node_box[n["id"]] = (cx, cur_y, node_w, nh, role)
            cur_y += nh + gap_y

    valid_links = [lk for lk in links if lk.get("source") in node_box and lk.get("target") in node_box]
    out_sum: dict[str, float] = {}
    in_sum: dict[str, float] = {}
    for lk in valid_links:
        val = float(lk.get("value", lk.get("ratio", 0.5)))
        out_sum[lk["source"]] = out_sum.get(lk["source"], 0.0) + val
        in_sum[lk["target"]] = in_sum.get(lk["target"], 0.0) + val

    out_cursor: dict[str, float] = {nid: 0.0 for nid in node_box}
    in_cursor: dict[str, float] = {nid: 0.0 for nid in node_box}

    primary_candidates = [
        (idx_l, float(lk.get("value", lk.get("ratio", 0.5))))
        for idx_l, lk in enumerate(valid_links)
        if lk.get("active", True) and node_box[lk["target"]][4] != "exclude"
    ]
    hero_link_idx = max(primary_candidates, key=lambda item: item[1])[0] if primary_candidates else -1

    for idx_l, lk in enumerate(valid_links):
        sid, tid = lk["source"], lk["target"]
        sx, sy, sw, sh, _ = node_box[sid]
        tx, ty, tw, th, t_role = node_box[tid]
        val = float(lk.get("value", lk.get("ratio", 0.5)))

        s_usable = sh * 0.76
        t_usable = th * 0.76
        s_band = s_usable * (val / max(1e-6, out_sum.get(sid, val)))
        t_band = t_usable * (val / max(1e-6, in_sum.get(tid, val)))
        band = max(6.0, min(s_band, t_band))

        y1 = sy + (sh - s_usable) / 2.0 + out_cursor[sid] + s_band / 2.0
        y2 = ty + (th - t_usable) / 2.0 + in_cursor[tid] + t_band / 2.0
        out_cursor[sid] += s_band
        in_cursor[tid] += t_band

        x1, x2 = sx + sw, tx
        mx = (x1 + x2) / 2.0
        if t_role == "exclude":
            stroke = "var(--accent-rose)"
        elif t_role == "indigo":
            stroke = "var(--accent-indigo)"
        elif lk.get("active", True):
            stroke = "var(--accent)"
        else:
            stroke = "var(--border-strong)"

        parts.append(
            f'<path d="M {x1:.1f} {y1:.1f} C {mx:.1f} {y1:.1f}, {mx:.1f} {y2:.1f}, {x2:.1f} {y2:.1f}" '
            f'fill="none" stroke="{stroke}" style="stroke-opacity: var(--svg-band-opacity, 0.22);" stroke-width="{band:.1f}"/>'
        )
        if idx_l == hero_link_idx:
            parts.append(
                f'<path d="M {x1:.1f} {y1:.1f} C {mx:.1f} {y1:.1f}, {mx:.1f} {y2:.1f}, {x2:.1f} {y2:.1f}" '
                f'fill="none" stroke="var(--accent)" stroke-width="2.4" class="svg-flow-line"/>'
            )

    for nid, (nx, ny, nw, nh, role) in node_box.items():
        meta = next(item for col in columns for item in col if item["id"] == nid)
        if role == "exclude":
            fill, stroke, tcol = "var(--accent-rose-soft)", "var(--accent-rose)", "var(--accent-rose)"
        elif role == "secondary":
            fill, stroke, tcol = "var(--accent-sec-soft)", "var(--accent-secondary)", "var(--accent-secondary)"
        elif role == "indigo":
            fill, stroke, tcol = "var(--accent-indigo-soft)", "var(--accent-indigo)", "var(--accent-indigo)"
        else:
            fill, stroke, tcol = "var(--accent-soft)", "var(--border-highlight)", "var(--accent)"

        parts.extend([
            f'<rect x="{nx:.1f}" y="{ny:.1f}" width="{nw:.1f}" height="{nh:.1f}" rx="10" fill="{fill}" stroke="{stroke}" stroke-width="2"/>',
            f'<text x="{nx + nw/2:.1f}" y="{ny + nh/2 - (7 if meta.get("sub") else -6):.1f}" text-anchor="middle" font-size="17.5" font-weight="700" fill="var(--text-primary)">{esc(meta["label"])}</text>',
        ])
        if meta.get("sub"):
            parts.append(
                f'<text x="{nx + nw/2:.1f}" y="{ny + nh/2 + 17:.1f}" text-anchor="middle" font-size="15.5" font-weight="500" class="tabular-nums" fill="{tcol}">{esc(meta["sub"])}</text>'
            )

    parts.append("</svg>")
    return "".join(parts)


def architecture_d1(
    layers: Sequence[dict[str, Any]],
    coupling_banner: str = "⚡ 双核语义与执行实时耦合约束",
    coupling_indices: Sequence[int] = (1, 2),
    left_pillar: str = "全域安全治理",
    right_pillar: str = "工程驾驭框架",
    left_items: Sequence[str] = ("处方权法定鉴权", "锁定医生终审签名", "法律可解释证据链"),
    right_items: Sequence[str] = ("医学基准评测 Evals", "Safety Guardrails", "Harness 步数与禁外联"),
    width: int = 1600,
    height: int = 475,
) -> str:
    uid = short_uid(f"arch1-{len(layers)}-{left_pillar}")
    pil_w = 236.0
    pin_gap = 28.0
    main_x = 8.0 + pil_w + pin_gap
    main_w = width - 2.0 * (8.0 + pil_w + pin_gap)
    n_layers = max(3, len(layers))
    pad_y = 12.0
    gap_y = 12.0
    layer_h = (height - 2 * pad_y - (n_layers - 1) * gap_y) / n_layers

    parts = [
        f'<svg viewBox="0 0 {width} {height}" class="w-full h-full overflow-visible" role="img" aria-label="多层双翼参考架构蓝图">',
        svg_defs_markers(uid),
        f'<rect x="8" y="{pad_y:.1f}" width="{pil_w:.1f}" height="{height - 2*pad_y:.1f}" rx="12" fill="var(--svg-elevated)" stroke="var(--accent-secondary)" stroke-width="2"/>',
        f'<text x="{8 + pil_w/2:.1f}" y="{pad_y + 30:.1f}" text-anchor="middle" font-size="17" font-weight="700" fill="var(--accent-secondary)">{esc(left_pillar)}</text>',
        f'<line x1="22" y1="{pad_y + 46:.1f}" x2="{8 + pil_w - 14:.1f}" y2="{pad_y + 46:.1f}" stroke="var(--border-subtle)" stroke-width="1.2"/>',
        f'<rect x="{width - 8 - pil_w:.1f}" y="{pad_y:.1f}" width="{pil_w:.1f}" height="{height - 2*pad_y:.1f}" rx="12" fill="var(--svg-elevated)" stroke="var(--accent-indigo)" stroke-width="2"/>',
        f'<text x="{width - 8 - pil_w/2:.1f}" y="{pad_y + 30:.1f}" text-anchor="middle" font-size="17" font-weight="700" fill="var(--accent-indigo)">{esc(right_pillar)}</text>',
        f'<line x1="{width - 8 - pil_w + 14:.1f}" y1="{pad_y + 46:.1f}" x2="{width - 22:.1f}" y2="{pad_y + 46:.1f}" stroke="var(--border-subtle)" stroke-width="1.2"/>',
    ]

    pil_inner_top = pad_y + 60.0
    pil_inner_h = height - 2 * pad_y - 72.0
    for idx_i, l_txt in enumerate(left_items):
        slot_h = pil_inner_h / max(1, len(left_items))
        iy = pil_inner_top + idx_i * slot_h + 6.0
        ih = slot_h - 14.0
        parts.extend([
            f'<rect x="20" y="{iy:.1f}" width="{pil_w - 24:.1f}" height="{ih:.1f}" rx="8" fill="var(--svg-surface)" stroke="var(--border-subtle)" stroke-width="1.3"/>',
            f'<text x="{8 + pil_w/2:.1f}" y="{iy + ih/2 + 5.5:.1f}" text-anchor="middle" font-size="15.5" font-weight="500" fill="var(--text-primary)">{esc(l_txt)}</text>',
        ])
    for idx_i, r_txt in enumerate(right_items):
        slot_h = pil_inner_h / max(1, len(right_items))
        iy = pil_inner_top + idx_i * slot_h + 6.0
        ih = slot_h - 14.0
        parts.extend([
            f'<rect x="{width - 8 - pil_w + 12:.1f}" y="{iy:.1f}" width="{pil_w - 24:.1f}" height="{ih:.1f}" rx="8" fill="var(--svg-surface)" stroke="var(--border-subtle)" stroke-width="1.3"/>',
            f'<text x="{width - 8 - pil_w/2:.1f}" y="{iy + ih/2 + 5.5:.1f}" text-anchor="middle" font-size="15.5" font-weight="500" fill="var(--text-primary)">{esc(r_txt)}</text>',
        ])

    for idx, lyr in enumerate(layers):
        ly = pad_y + idx * (layer_h + gap_y)
        cy = ly + layer_h / 2.0
        is_core = idx in coupling_indices
        is_bottom = idx == n_layers - 1
        l_stroke = "var(--border-highlight)" if is_core else "var(--border-subtle)"
        l_fill = "var(--accent-soft)" if is_core else "var(--svg-surface)"

        parts.append(f'<rect x="{main_x:.1f}" y="{ly:.1f}" width="{main_w:.1f}" height="{layer_h:.1f}" rx="10" fill="{l_fill}" stroke="{l_stroke}" stroke-width="1.8"/>')
        parts.append(f'<text x="{main_x + 16:.1f}" y="{cy - 4:.1f}" font-size="15.5" font-weight="700" class="tabular-nums" fill="var(--accent)">{esc(lyr.get("code", f"L{n_layers - idx}"))}</text>')
        parts.append(f'<text x="{main_x + 16:.1f}" y="{cy + 16:.1f}" font-size="16.5" font-weight="700" fill="var(--text-primary)">{esc(lyr["title"])}</text>')

        # Solid architectural pins with vector arrowheads (no peripheral marching-ants distraction!)
        parts.extend([
            f'<line x1="{8 + pil_w:.1f}" y1="{cy:.1f}" x2="{main_x - 3:.1f}" y2="{cy:.1f}" stroke="var(--accent-secondary)" stroke-width="2" marker-start="url(#dot-sec-{uid})" marker-end="url(#arr-sec-{uid})"/>',
            f'<line x1="{width - 8 - pil_w:.1f}" y1="{cy:.1f}" x2="{main_x + main_w + 3:.1f}" y2="{cy:.1f}" stroke="var(--accent-indigo)" stroke-width="2" marker-start="url(#dot-ind-{uid})" marker-end="url(#arr-ind-{uid})"/>',
        ])

        blocks = lyr.get("blocks", [])
        if blocks:
            blk_area_x = main_x + 182.0
            blk_area_w = main_w - 196.0
            blk_gap = 10.0
            bw = (blk_area_w - blk_gap * (len(blocks) - 1)) / len(blocks)
            bh = layer_h - 14.0
            by = ly + 7.0
            blk_fw = "600" if is_core else "500"
            for b_i, b_txt in enumerate(blocks):
                bx = blk_area_x + b_i * (bw + blk_gap)
                parts.append(f'<rect x="{bx:.1f}" y="{by:.1f}" width="{bw:.1f}" height="{bh:.1f}" rx="7" fill="var(--svg-elevated)" stroke="var(--border-strong)" stroke-width="1.3"/>')
                parts.append(f'<text x="{bx + bw/2:.1f}" y="{by + bh/2 + 5.5:.1f}" text-anchor="middle" font-size="16" font-weight="{blk_fw}" fill="var(--text-primary)">{esc(b_txt)}</text>')
                if is_bottom:
                    parts.append(f'<rect x="{bx + 18:.1f}" y="{by - 5:.1f}" width="14" height="5" rx="2" fill="var(--accent)"/>')
                    parts.append(f'<rect x="{bx + 40:.1f}" y="{by - 5:.1f}" width="14" height="5" rx="2" fill="var(--accent)"/>')

    if coupling_indices:
        i0, i1 = min(coupling_indices), max(coupling_indices)
        if 0 <= i0 < n_layers and 0 <= i1 < n_layers:
            cy_top = pad_y + i0 * (layer_h + gap_y) - 3.0
            cy_bot = pad_y + i1 * (layer_h + gap_y) + layer_h + 3.0
            parts.append(
                f'<rect x="{main_x + 176:.1f}" y="{cy_top:.1f}" width="{main_w - 184:.1f}" height="{cy_bot - cy_top:.1f}" '
                f'rx="11" fill="none" stroke="var(--accent)" stroke-width="2.2" class="svg-flow-line"/>'
            )
            mid_seam = pad_y + i0 * (layer_h + gap_y) + layer_h + gap_y / 2.0
            bw_ban = max(290.0, estimate_px_width(coupling_banner, 15.5) + 40.0)
            bx_ban = main_x + 176.0 + (main_w - 184.0 - bw_ban) / 2.0
            parts.extend([
                f'<rect x="{bx_ban:.1f}" y="{mid_seam - 13:.1f}" width="{bw_ban:.1f}" height="26" rx="13" fill="var(--svg-surface)" stroke="var(--accent)" stroke-width="1.8"/>',
                f'<text x="{bx_ban + bw_ban/2:.1f}" y="{mid_seam + 5:.1f}" text-anchor="middle" font-size="15.5" font-weight="700" fill="var(--accent)">{esc(coupling_banner)}</text>',
            ])

    parts.append("</svg>")
    return "".join(parts)


def agent_swarm_polar(
    hub_title: str,
    hub_sub: str,
    agents: Sequence[dict[str, Any]],
    width: int = 940,
    height: int = 380,
) -> str:
    uid = short_uid(f"swarm-{hub_title}-{len(agents)}")
    cx, cy = width / 2.0, height / 2.0
    rx, ry = width * 0.31, height * 0.34
    n = max(3, len(agents))

    parts = [
        f'<svg viewBox="0 0 {width} {height}" class="w-full h-full overflow-visible" role="img" aria-label="多智能体协同拓扑">',
        svg_defs_markers(uid),
        f'<ellipse cx="{cx:.1f}" cy="{cy:.1f}" rx="{rx:.1f}" ry="{ry:.1f}" fill="none" stroke="var(--border-subtle)" stroke-width="1.4" class="svg-flow-line"/>',
    ]
    hub_r = max(86.0, max(estimate_px_width(hub_title, 18.0), estimate_px_width(hub_sub, 15.5)) * 0.56)
    placed = []
    for i, ag in enumerate(agents):
        ang = -math.pi / 2.0 + (2.0 * math.pi * i) / n
        sub_txt = ag.get("latency", "")
        text_w = max(estimate_px_width(ag["name"], 16.5), estimate_px_width(sub_txt, 15.5))
        cw = max(186.0, text_w + 36.0)
        ch = 64.0 if sub_txt else 46.0

        raw_x = cx + rx * math.cos(ang)
        raw_y = cy + ry * math.sin(ang)
        ax = max(cw / 2.0 + 12.0, min(width - cw / 2.0 - 12.0, raw_x))
        ay = max(ch / 2.0 + 12.0, min(height - ch / 2.0 - 12.0, raw_y))
        placed.append((ax, ay, cw, ch, ag))

        ux, uy = ax - cx, ay - cy
        dist = max(1.0, math.hypot(ux, uy))
        sx, sy = cx + (ux / dist) * (hub_r + 4.0), cy + (uy / dist) * (hub_r + 4.0)
        ex, ey = ax - (ux / dist) * (cw * 0.42), ay - (uy / dist) * (ch * 0.54)
        parts.append(
            f'<line x1="{sx:.1f}" y1="{sy:.1f}" x2="{ex:.1f}" y2="{ey:.1f}" '
            f'stroke="var(--accent)" stroke-width="2" marker-start="url(#arr-acc-{uid})" marker-end="url(#arr-acc-{uid})"/>'
        )

    parts.extend([
        f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{hub_r:.1f}" fill="var(--svg-elevated)" stroke="var(--border-highlight)" stroke-width="3"/>',
        f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{hub_r - 8:.1f}" fill="var(--accent-soft)" stroke="none"/>',
        f'<text x="{cx:.1f}" y="{cy - 5:.1f}" text-anchor="middle" font-size="18" font-weight="700" fill="var(--text-primary)">{esc(hub_title)}</text>',
        f'<text x="{cx:.1f}" y="{cy + 19:.1f}" text-anchor="middle" font-size="15.5" font-weight="600" fill="var(--accent)">{esc(hub_sub)}</text>',
    ])

    for ax, ay, cw, ch, ag in placed:
        sub_txt = ag.get("latency", "")
        parts.extend([
            f'<rect x="{ax - cw/2:.1f}" y="{ay - ch/2:.1f}" width="{cw:.1f}" height="{ch:.1f}" rx="10" fill="var(--svg-elevated)" stroke="var(--border-strong)" stroke-width="1.8"/>',
            f'<text x="{ax:.1f}" y="{ay - (5 if sub_txt else -6):.1f}" text-anchor="middle" font-size="16.5" font-weight="600" fill="var(--text-primary)">{esc(ag["name"])}</text>',
        ])
        if sub_txt:
            parts.append(
                f'<text x="{ax:.1f}" y="{ay + 18:.1f}" text-anchor="middle" font-size="15.5" font-weight="500" fill="var(--accent)">{esc(sub_txt)}</text>'
            )

    parts.append("</svg>")
    return "".join(parts)


def value_chain_porter(
    support_bars: Sequence[dict[str, str]],
    primary_steps: Sequence[dict[str, str]],
    mode: str = "legacy_open",
    margin_title: str = "利润天花板",
    margin_sub: str = "控费封顶约束",
    loop_label: str = "真实世界数据 (RWD) 闭环回流持续进化",
    width: int = 1600,
    height: int = 305,
) -> str:
    uid = short_uid(f"porter-{mode}-{len(primary_steps)}")
    is_loop = mode == "digital_loop"
    parts = [
        f'<svg viewBox="0 0 {width} {height}" class="w-full h-full overflow-visible" role="img" aria-label="波特价值链模型">',
        svg_defs_markers(uid),
    ]

    sup_h = 138.0
    n_sup = max(1, len(support_bars))
    bar_h = (sup_h - 6.0 * (n_sup - 1)) / n_sup
    body_w = (width - 196.0) if is_loop else (width - 440.0)

    parts.extend([
        f'<rect x="16" y="12" width="152" height="{sup_h:.1f}" rx="10" fill="var(--svg-elevated)" stroke="var(--border-subtle)" stroke-width="1.6"/>',
        f'<text x="92" y="{12 + sup_h/2 - 4:.1f}" text-anchor="middle" font-size="17" font-weight="700" fill="var(--text-secondary)">支撑活动</text>',
        f'<text x="92" y="{12 + sup_h/2 + 21:.1f}" text-anchor="middle" font-size="15.5" font-weight="400" fill="var(--text-muted)">{"数智底座" if is_loop else "职能条线"}</text>',
    ])

    for i, bar in enumerate(support_bars):
        by = 12.0 + i * (bar_h + 6.0)
        b_fill = "var(--accent-soft)" if (is_loop and i == 0) else "var(--svg-surface)"
        b_stroke = "var(--border-highlight)" if (is_loop and i == 0) else "var(--border-subtle)"
        parts.extend([
            f'<rect x="180" y="{by:.1f}" width="{body_w:.1f}" height="{bar_h:.1f}" rx="6" fill="{b_fill}" stroke="{b_stroke}"/>',
            f'<text x="200" y="{by + bar_h/2 + 5.5:.1f}" font-size="16" font-weight="600" fill="var(--text-primary)">{esc(bar["title"])}</text>',
            f'<text x="392" y="{by + bar_h/2 + 5.5:.1f}" font-size="15.5" font-weight="400" fill="var(--text-secondary)">{esc(bar.get("desc", ""))}</text>',
        ])

    prim_y = 164.0
    prim_h = 88.0 if is_loop else 112.0
    parts.extend([
        f'<rect x="16" y="{prim_y:.1f}" width="152" height="{prim_h:.1f}" rx="10" fill="{"var(--accent-soft)" if is_loop else "var(--svg-elevated)"}" stroke="var(--border-strong)" stroke-width="1.8"/>',
        f'<text x="92" y="{prim_y + prim_h/2 - 4:.1f}" text-anchor="middle" font-size="17" font-weight="700" fill="{"var(--accent)" if is_loop else "var(--accent-secondary)"}">基本活动</text>',
        f'<text x="92" y="{prim_y + prim_h/2 + 21:.1f}" text-anchor="middle" font-size="15.5" font-weight="400" fill="var(--text-muted)">{"闭环流转" if is_loop else "单向流转"}</text>',
    ])

    n_p = max(1, len(primary_steps))
    arrow_gap = 28.0
    step_w = (body_w - arrow_gap * (n_p - 1)) / n_p
    arr_code = "acc" if is_loop else "mut"
    arr_col = "var(--accent)" if is_loop else "var(--border-strong)"

    for idx, st in enumerate(primary_steps):
        sx = 180.0 + idx * (step_w + arrow_gap)
        s_stroke = "var(--accent)" if is_loop else "var(--border-subtle)"
        parts.extend([
            f'<rect x="{sx:.1f}" y="{prim_y:.1f}" width="{step_w:.1f}" height="{prim_h:.1f}" rx="10" fill="var(--svg-elevated)" stroke="{s_stroke}" stroke-width="1.7"/>',
            f'<text x="{sx + step_w/2:.1f}" y="{prim_y + prim_h/2 - 6:.1f}" text-anchor="middle" font-size="17" font-weight="700" fill="var(--text-primary)">{esc(st["title"])}</text>',
            f'<text x="{sx + step_w/2:.1f}" y="{prim_y + prim_h/2 + 19:.1f}" text-anchor="middle" font-size="15.5" font-weight="400" fill="var(--text-secondary)">{esc(st.get("sub", ""))}</text>',
        ])
        if idx < n_p - 1:
            cy_mid = prim_y + prim_h / 2.0
            parts.append(
                f'<line x1="{sx + step_w + 4:.1f}" y1="{cy_mid:.1f}" x2="{sx + step_w + arrow_gap - 5:.1f}" y2="{cy_mid:.1f}" '
                f'stroke="{arr_col}" stroke-width="2.2" marker-end="url(#arr-{arr_code}-{uid})"/>'
            )

    if is_loop:
        first_cx = 180.0 + step_w / 2.0
        last_cx = 180.0 + (n_p - 1) * (step_w + arrow_gap) + step_w / 2.0
        ly = height - 15.0
        pill_w = max(560.0, estimate_px_width(loop_label, 16.0) + 48.0)
        parts.extend([
            f'<path d="M {last_cx:.1f} {prim_y + prim_h:.1f} L {last_cx:.1f} {ly - 10:.1f} Q {last_cx:.1f} {ly:.1f} {last_cx - 10:.1f} {ly:.1f} L {first_cx + 10:.1f} {ly:.1f} Q {first_cx:.1f} {ly:.1f} {first_cx:.1f} {ly - 10:.1f} L {first_cx:.1f} {prim_y + prim_h + 4:.1f}" fill="none" stroke="var(--accent)" stroke-width="2.6" class="svg-flow-line" marker-end="url(#arr-acc-{uid})"/>',
            f'<rect x="{width/2 - pill_w/2:.1f}" y="{ly - 17:.1f}" width="{pill_w:.1f}" height="34" rx="17" fill="var(--svg-surface)" stroke="var(--accent)" stroke-width="1.8"/>',
            f'<text x="{width/2:.1f}" y="{ly + 5.5:.1f}" text-anchor="middle" font-size="16" font-weight="600" fill="var(--accent)">{esc(loop_label)}</text>',
        ])
    else:
        wx = 180.0 + body_w + 16.0
        parts.extend([
            f'<polygon points="{wx:.1f},12 {width - 54:.1f},12 {width - 14:.1f},144 {width - 54:.1f},276 {wx:.1f},276" fill="var(--accent-indigo-soft)" stroke="var(--accent-indigo)" stroke-width="2.2"/>',
            f'<text x="{(wx + width - 34)/2:.1f}" y="132" text-anchor="middle" font-size="18" font-weight="700" fill="var(--accent-indigo)">{esc(margin_title)}</text>',
            f'<text x="{(wx + width - 34)/2:.1f}" y="164" text-anchor="middle" font-size="15.5" font-weight="500" fill="var(--text-primary)">{esc(margin_sub)}</text>',
        ])

    parts.append("</svg>")
    return "".join(parts)


def scissors_divergence(
    upper_label: str = "业务动态演进需求",
    upper_sub: str = "高频规则迭代 · 全域实时协同",
    lower_label: str = "传统固化架构有效支撑力",
    inflection_label: str = "上线即功能固化拐点",
    gap_callout: str = "僵化代码沦为发展阻累",
    x_label: str = "系统上线后演进周期 (T0 → T+N 年)",
    y_label: str = "业务复杂度 / 系统支撑效能",
    x_ticks: Sequence[str] | None = None,
    upper_points: Sequence[float] | None = None,
    lower_points: Sequence[float] | None = None,
    inflection_idx: int = 1,
    width: int = 940,
    height: int = 350,
) -> str:
    """Data-driven smooth tangent-continuous Scissors Divergence chart (backward-compatible with zero-arg defaults)."""
    uid = short_uid(f"scis-{upper_label}")
    u_vals = [float(v) for v in (upper_points if upper_points is not None and len(upper_points) > 0 else [18.0, 32.0, 56.0, 82.0, 96.0])]
    l_vals = [float(v) for v in (lower_points if lower_points is not None and len(lower_points) > 0 else [18.0, 32.0, 32.0, 25.0, 18.0])]
    if len(u_vals) == 1:
        u_vals = [u_vals[0], u_vals[0]]
    if len(l_vals) == 1:
        l_vals = [l_vals[0], l_vals[0]]
    n = min(len(u_vals), len(l_vals))
    u_vals, l_vals = u_vals[:n], l_vals[:n]

    pad_l, pad_r, pad_t, pad_b = 76.0, 85.0, 36.0, 54.0
    pw, ph = width - pad_l - pad_r, height - pad_t - pad_b

    def xp(i: int) -> float:
        return pad_l + 22.0 + (i / max(1, n - 1)) * (pw - 22.0)

    def yp(val: float) -> float:
        return pad_t + (1.0 - max(0.0, min(100.0, val)) / 100.0) * ph

    u_xy = [(xp(i), yp(u_vals[i])) for i in range(n)]
    l_xy = [(xp(i), yp(l_vals[i])) for i in range(n)]
    inf_i = max(0, min(n - 2, int(inflection_idx)))
    gap_i = max(inf_i + 1, n - 2)

    poly_pts = [f"{x:.1f},{y:.1f}" for x, y in u_xy[inf_i:]] + [f"{x:.1f},{y:.1f}" for x, y in reversed(l_xy[inf_i:])]
    u_path = smooth_catmull_bezier(u_xy)
    l_path = smooth_catmull_bezier(l_xy)
    call_w = max(296.0, estimate_px_width(gap_callout, 16.0) + 40.0)
    gx, gu_y, gl_y = u_xy[gap_i][0], u_xy[gap_i][1], l_xy[gap_i][1]
    g_mid_y = (gu_y + gl_y) / 2.0

    parts = [
        f'<svg viewBox="0 0 {width} {height}" class="w-full h-full overflow-visible" role="img" aria-label="业务需求与固化软件剪刀差曲线">',
        svg_defs_markers(uid),
        f'<line x1="{pad_l:.1f}" y1="{pad_t + ph:.1f}" x2="{pad_l:.1f}" y2="{pad_t - 6:.1f}" stroke="var(--border-strong)" stroke-width="2" marker-end="url(#arr-mut-{uid})"/>',
        f'<line x1="{pad_l:.1f}" y1="{pad_t + ph:.1f}" x2="{width - 42:.1f}" y2="{pad_t + ph:.1f}" stroke="var(--border-strong)" stroke-width="2" marker-end="url(#arr-mut-{uid})"/>',
        f'<text x="{pad_l + 10:.1f}" y="{pad_t - 10:.1f}" font-size="15.5" font-weight="500" fill="var(--text-muted)">{esc(str(y_label).lstrip("▲ "))}</text>',
        f'<text x="{width/2:.1f}" y="{height - 10:.1f}" text-anchor="middle" font-size="15.5" font-weight="500" fill="var(--text-muted)">{esc(x_label)}</text>',
        f'<polygon points="{" ".join(poly_pts)}" fill="var(--accent-soft)"/>',
        f'<path d="{u_path}" fill="none" stroke="var(--accent)" stroke-width="4"/>',
        f'<circle cx="{u_xy[-1][0]:.1f}" cy="{u_xy[-1][1]:.1f}" r="6" fill="var(--accent)"/>',
        f'<text x="{u_xy[-1][0] - 8:.1f}" y="{max(22.0, u_xy[-1][1] - 12):.1f}" text-anchor="end" font-size="17.5" font-weight="700" fill="var(--accent)">{esc(upper_label)}</text>',
        f'<text x="{u_xy[-1][0] - 8:.1f}" y="{u_xy[-1][1] + 24:.1f}" text-anchor="end" font-size="15.5" font-weight="400" fill="var(--text-secondary)">{esc(upper_sub)}</text>',
        f'<path d="{l_path}" fill="none" stroke="var(--text-muted)" stroke-width="3" stroke-dasharray="7 5"/>',
        f'<circle cx="{u_xy[inf_i][0]:.1f}" cy="{u_xy[inf_i][1]:.1f}" r="6" fill="var(--accent-indigo)"/>',
        f'<text x="{u_xy[inf_i][0]:.1f}" y="{u_xy[inf_i][1] - 18:.1f}" text-anchor="middle" font-size="16" font-weight="600" fill="var(--accent-indigo)">{esc(inflection_label)}</text>',
        f'<circle cx="{l_xy[-1][0]:.1f}" cy="{l_xy[-1][1]:.1f}" r="5.5" fill="var(--text-muted)"/>',
        f'<text x="{l_xy[-1][0] - 8:.1f}" y="{min(pad_t + ph - 6, l_xy[-1][1] + 22):.1f}" text-anchor="end" font-size="16" font-weight="500" fill="var(--text-muted)">{esc(lower_label)}</text>',
        f'<line x1="{gx:.1f}" y1="{gu_y + 8:.1f}" x2="{gx:.1f}" y2="{gl_y - 8:.1f}" stroke="var(--accent-indigo)" stroke-width="2" stroke-dasharray="4 3" marker-start="url(#arr-ind-{uid})" marker-end="url(#arr-ind-{uid})"/>',
        f'<rect x="{gx - call_w/2:.1f}" y="{g_mid_y - 20:.1f}" width="{call_w:.1f}" height="40" rx="20" fill="var(--svg-elevated)" stroke="var(--accent-indigo)" stroke-width="1.8"/>',
        f'<text x="{gx:.1f}" y="{g_mid_y + 5.5:.1f}" text-anchor="middle" font-size="16" font-weight="700" fill="var(--accent-indigo)">{esc(gap_callout)}</text>',
    ]
    if x_ticks:
        for i, tk in enumerate(x_ticks[:n]):
            parts.append(f'<text x="{xp(i):.1f}" y="{pad_t + ph + 22:.1f}" text-anchor="middle" font-size="15.5" font-weight="400" fill="var(--text-muted)">{esc(tk)}</text>')
    parts.append("</svg>")
    return "".join(parts)


def causal_kpi_tree(
    left_cards: Sequence[dict[str, str]],
    mid_title: str,
    mid_bullets: Sequence[str],
    right_title: str,
    right_items: Sequence[str],
    width: int = 1600,
    height: int = 250,
) -> str:
    uid = short_uid(f"tree-{mid_title}-{right_title}")
    parts = [
        f'<svg viewBox="0 0 {width} {height}" class="w-full h-full overflow-visible" role="img" aria-label="三级指标传导钩稽树">',
        svg_defs_markers(uid),
    ]
    nl = max(1, len(left_cards))
    lh = (height - 28.0 - 14.0 * (nl - 1)) / nl
    for i, lc in enumerate(left_cards):
        ly = 14.0 + i * (lh + 14.0)
        elbow = ortho_elbow_path(500.0, ly + lh / 2.0, 562.0, height / 2.0, r=12.0)
        parts.extend([
            f'<rect x="16" y="{ly:.1f}" width="484" height="{lh:.1f}" rx="10" fill="var(--svg-elevated)" stroke="var(--border-strong)" stroke-width="1.8"/>',
            f'<text x="36" y="{ly + 36:.1f}" font-size="17.5" font-weight="700" fill="var(--accent)">{esc(lc["title"])}</text>',
            f'<text x="36" y="{ly + 68:.1f}" font-size="15.5" font-weight="400" fill="var(--text-primary)">{esc(lc.get("desc", ""))}</text>',
            f'<path d="{elbow}" fill="none" stroke="var(--accent-secondary)" stroke-width="2.2" marker-end="url(#arr-sec-{uid})"/>',
        ])

    parts.extend([
        f'<rect x="568" y="24" width="444" height="{height - 48:.1f}" rx="12" fill="var(--svg-surface)" stroke="var(--accent-secondary)" stroke-width="2"/>',
        f'<text x="790" y="62" text-anchor="middle" font-size="18" font-weight="700" fill="var(--accent-secondary)">{esc(mid_title)}</text>',
    ])
    for bi, btxt in enumerate(mid_bullets[:4]):
        parts.append(f'<text x="790" y="{100 + bi * 34:.1f}" text-anchor="middle" font-size="16" font-weight="500" fill="var(--text-primary)">• {esc(btxt)}</text>')

    parts.extend([
        f'<line x1="1012" y1="{height/2:.1f}" x2="1082" y2="{height/2:.1f}" stroke="var(--accent)" stroke-width="3" class="svg-flow-line" marker-end="url(#arr-acc-{uid})"/>',
        f'<rect x="1088" y="16" width="496" height="{height - 32:.1f}" rx="14" fill="var(--accent-soft)" stroke="var(--border-highlight)" stroke-width="2.4"/>',
        f'<text x="1336" y="54" text-anchor="middle" font-size="18.5" font-weight="700" fill="var(--accent)">{esc(right_title)}</text>',
    ])
    for ri, rtxt in enumerate(right_items[:3]):
        ry = 74.0 + ri * 48.0
        parts.extend([
            f'<rect x="1114" y="{ry:.1f}" width="444" height="39" rx="7" fill="var(--svg-elevated)" stroke="var(--border-strong)"/>',
            f'<text x="1336" y="{ry + 25.5:.1f}" text-anchor="middle" font-size="16" font-weight="600" fill="var(--text-primary)">{esc(rtxt)}</text>',
        ])

    parts.append("</svg>")
    return "".join(parts)


def workstation_copilot_ui(
    window_title: str = "临床工作站 · 伴随感知与高信噪比临床副驾",
    left_title: str = "① 多模态伴随感知",
    voice_quote: str = "实时流式转写与临床要素结构化提取",
    center_title: str = "② 结构化文书生成",
    doc_header: str = "主诉与核心病史摘要自动映射预填",
    cta_label: str = "专家审阅一键签章",
    right_title: str = "③ 高信噪比循证干预",
    alert_title: str = "⚡ 上下文精准联动",
    alert_body: str = "融合全景历史推送循证干预建议",
    right_tone: str = "indigo",
    width: int = 940,
    height: int = 355,
) -> str:
    r_color = "var(--accent-amber)" if right_tone == "amber" else "var(--accent-indigo)"
    v_lines = wrap_svg_lines(voice_quote, max_units=12.8, max_lines=2)
    d_lines = wrap_svg_lines(doc_header, max_units=15.5, max_lines=2)
    a_lines = wrap_svg_lines(alert_body, max_units=13.5, max_lines=2)

    v_svg = "".join(f'<text x="54" y="{196 + i*24}" font-size="15.5" font-weight="400" fill="var(--text-secondary)">{esc(ln)}</text>' for i, ln in enumerate(v_lines))
    d_svg = "".join(f'<text x="328" y="{148 + i*24}" font-size="16" font-weight="600" fill="var(--text-primary)">{esc(ln)}</text>' for i, ln in enumerate(d_lines))
    a_svg = "".join(f'<text x="658" y="{184 + i*24}" font-size="15.5" font-weight="400" fill="var(--text-primary)">{esc(ln)}</text>' for i, ln in enumerate(a_lines))

    return (
        f'<svg viewBox="0 0 {width} {height}" class="w-full h-full overflow-visible" role="img" aria-label="临床工作站三栏协同微界面">'
        f'<rect x="12" y="8" width="{width - 24}" height="{height - 16}" rx="12" fill="var(--svg-surface)" stroke="var(--border-strong)" stroke-width="2"/>'
        f'<rect x="12" y="8" width="{width - 24}" height="40" rx="12" fill="var(--svg-elevated)"/>'
        f'<circle cx="34" cy="28" r="5" fill="var(--border-strong)"/>'
        f'<circle cx="52" cy="28" r="5" fill="var(--accent-secondary)"/>'
        f'<circle cx="70" cy="28" r="5" fill="var(--accent)"/>'
        f'<text x="{width/2:.1f}" y="34" text-anchor="middle" font-size="15.5" font-weight="600" fill="var(--text-secondary)">{esc(window_title)}</text>'
        f'<rect x="28" y="62" width="256" height="{height - 88}" rx="10" fill="var(--svg-elevated)" stroke="var(--border-subtle)"/>'
        f'<text x="44" y="94" font-size="16.5" font-weight="700" fill="var(--accent-secondary)">{esc(left_title)}</text>'
        f'<path d="M 48 128 L 66 110 L 84 142 L 102 104 L 120 146 L 138 116 L 156 136 L 174 110 L 192 132 H 262" fill="none" stroke="var(--accent)" stroke-width="2.6"/>'
        f'<rect x="42" y="164" width="228" height="84" rx="6" fill="var(--svg-surface)"/>'
        f'{v_svg}'
        f'<rect x="298" y="62" width="316" height="{height - 88}" rx="10" fill="var(--accent-soft)" stroke="var(--border-highlight)" stroke-width="2"/>'
        f'<text x="316" y="94" font-size="16.5" font-weight="700" fill="var(--accent)">{esc(center_title)}</text>'
        f'<rect x="314" y="114" width="284" height="122" rx="6" fill="var(--svg-surface)" stroke="var(--border-subtle)"/>'
        f'{d_svg}'
        f'<text x="328" y="216" font-size="15.5" font-weight="400" fill="var(--text-muted)">结构化字段已完成映射校验</text>'
        f'<rect x="314" y="252" width="284" height="46" rx="8" fill="var(--accent)"/>'
        f'<text x="456" y="281" text-anchor="middle" font-size="16" font-weight="700" fill="var(--btn-contrast)">{esc(cta_label)}</text>'
        f'<rect x="628" y="62" width="284" height="{height - 88}" rx="10" fill="var(--svg-elevated)" stroke="{r_color}" stroke-width="1.8"/>'
        f'<text x="646" y="94" font-size="16.5" font-weight="700" fill="{r_color}">{esc(right_title)}</text>'
        f'<rect x="644" y="114" width="252" height="138" rx="8" fill="var(--svg-surface)" stroke="var(--border-strong)"/>'
        f'<text x="658" y="150" font-size="16" font-weight="700" fill="{r_color}">{esc(alert_title)}</text>'
        f'{a_svg}'
        f'</svg>'
    )


# ==============================================================================
# NEW IN v2.6: Four Consulting & Enterprise Architecture Flagship Generators
# ==============================================================================

def bar_cagr_bridge(
    bars: Sequence[dict[str, Any]],
    cagr_badge: str = "",
    unit: str = "",
    orientation: str = "vertical",
    width: int = 920,
    height: int = 360,
) -> str:
    """McKinsey-grade Bar Series with Overhead CAGR / Delta Oval Callout Bracket."""
    uid = short_uid(f"cagr-{len(bars)}-{cagr_badge}")
    vals = [max(0.0, float(b["value"])) for b in bars] or [100.0]
    v_max = max(vals) * (1.32 if cagr_badge else 1.18) or 100.0
    n = max(1, len(bars))

    parts = [
        f'<svg viewBox="0 0 {width} {height}" class="w-full h-full overflow-visible" role="img" aria-label="增长趋势与复合增长率对比图">',
        svg_defs_markers(uid),
    ]

    if orientation == "horizontal":
        pad_l, pad_r, pad_t, pad_b = 210.0, 110.0, 28.0, 32.0
        pw, ph = width - pad_l - pad_r, height - pad_t - pad_b
        row_h = ph / n
        bh = min(40.0, row_h * 0.58)
        parts.append(f'<line x1="{pad_l:.1f}" y1="{pad_t:.1f}" x2="{pad_l:.1f}" y2="{pad_t + ph:.1f}" stroke="var(--border-strong)" stroke-width="2"/>')
        for i, b in enumerate(bars):
            cy = pad_t + (i + 0.5) * row_h
            v = float(b["value"])
            bw = max(8.0, (v / max(1e-6, max(vals) * 1.12)) * pw)
            role = b.get("role", "accent" if i == n - 1 else "secondary")
            fill, stroke, tcol = (
                ("var(--accent-soft)", "var(--accent)", "var(--accent)") if role == "accent"
                else (("var(--accent-indigo-soft)", "var(--accent-indigo)", "var(--accent-indigo)") if role == "indigo"
                      else ("var(--svg-elevated)", "var(--border-strong)", "var(--text-secondary)"))
            )
            parts.extend([
                f'<text x="{pad_l - 14:.1f}" y="{cy + 5.5:.1f}" text-anchor="end" font-size="16" font-weight="600" fill="var(--text-primary)">{esc(b["label"])}</text>',
                f'<rect x="{pad_l:.1f}" y="{cy - bh/2:.1f}" width="{bw:.1f}" height="{bh:.1f}" rx="6" fill="{fill}" stroke="{stroke}" stroke-width="2"/>',
                f'<text x="{pad_l + bw + 12:.1f}" y="{cy + 6:.1f}" font-size="17" font-weight="700" class="tabular-nums" fill="{tcol}">{esc(f"{v:g}{unit}")}</text>',
            ])
        parts.append("</svg>")
        return "".join(parts)

    pad_l, pad_r, pad_t, pad_b = 54.0, 36.0, 62.0, 56.0
    pw, ph = width - pad_l - pad_r, height - pad_t - pad_b
    slot_w = pw / n
    bar_w = min(98.0, slot_w * 0.56)
    base_y = pad_t + ph
    parts.append(f'<line x1="{pad_l:.1f}" y1="{base_y:.1f}" x2="{pad_l + pw:.1f}" y2="{base_y:.1f}" stroke="var(--border-strong)" stroke-width="2"/>')

    centers_x: list[float] = []
    tops_y: list[float] = []
    for i, b in enumerate(bars):
        cx = pad_l + (i + 0.5) * slot_w
        v = float(b["value"])
        bh = max(8.0, (v / v_max) * ph)
        ty = base_y - bh
        centers_x.append(cx)
        tops_y.append(ty)
        role = b.get("role", "accent" if i == n - 1 else ("secondary" if i == n - 2 else "muted"))
        if role == "accent":
            fill, stroke, tcol = "var(--accent-soft)", "var(--accent)", "var(--accent)"
        elif role == "secondary":
            fill, stroke, tcol = "var(--accent-sec-soft)", "var(--accent-secondary)", "var(--accent-secondary)"
        elif role == "indigo":
            fill, stroke, tcol = "var(--accent-indigo-soft)", "var(--accent-indigo)", "var(--accent-indigo)"
        else:
            fill, stroke, tcol = "var(--svg-elevated)", "var(--border-strong)", "var(--text-secondary)"

        parts.extend([
            f'<rect x="{cx - bar_w/2:.1f}" y="{ty:.1f}" width="{bar_w:.1f}" height="{bh:.1f}" rx="6" fill="{fill}" stroke="{stroke}" stroke-width="2"/>',
            f'<text x="{cx:.1f}" y="{ty - 10:.1f}" text-anchor="middle" font-size="17.5" font-weight="700" class="tabular-nums" fill="{tcol}">{esc(f"{v:g}{unit}")}</text>',
            f'<text x="{cx:.1f}" y="{base_y + 28:.1f}" text-anchor="middle" font-size="16" font-weight="500" fill="var(--text-primary)">{esc(b["label"])}</text>',
        ])

    if cagr_badge and n >= 2:
        x1, y1 = centers_x[0], tops_y[0] - 28.0
        x2, y2 = centers_x[-1], tops_y[-1] - 28.0
        arch_y = max(20.0, min(tops_y) - 48.0)
        mx = (x1 + x2) / 2.0
        pill_w = max(176.0, estimate_px_width(cagr_badge, 16.0) + 36.0)
        parts.extend([
            f'<path d="M {x1:.1f} {y1:.1f} L {x1:.1f} {arch_y:.1f} L {x2:.1f} {arch_y:.1f} L {x2:.1f} {y2 - 4:.1f}" fill="none" stroke="var(--accent)" stroke-width="2.2" marker-end="url(#arr-acc-{uid})"/>',
            f'<rect x="{mx - pill_w/2:.1f}" y="{arch_y - 17:.1f}" width="{pill_w:.1f}" height="34" rx="17" fill="var(--svg-surface)" stroke="var(--accent)" stroke-width="2"/>',
            f'<text x="{mx:.1f}" y="{arch_y + 5.5:.1f}" text-anchor="middle" font-size="16" font-weight="700" class="tabular-nums" fill="var(--accent)">{esc(cagr_badge)}</text>',
        ])

    parts.append("</svg>")
    return "".join(parts)


def marimekko_matrix(
    columns: Sequence[dict[str, Any]],
    x_label: str = "细分市场规模权重 (%)",
    y_label: str = "结构渗透率 / 价值池构成 (%)",
    width: int = 960,
    height: int = 380,
) -> str:
    """McKinsey Marimekko Variable-Width × Stacked-Height Profit Pool / Market Matrix."""
    pad_l, pad_r, pad_t, pad_b = 68.0, 28.0, 38.0, 58.0
    pw, ph = width - pad_l - pad_r, height - pad_t - pad_b
    total_w = sum(max(1.0, float(c.get("share", 25.0))) for c in columns) or 100.0
    col_gap = 6.0
    usable_pw = pw - col_gap * max(0, len(columns) - 1)

    parts = [
        f'<svg viewBox="0 0 {width} {height}" class="w-full h-full overflow-visible" role="img" aria-label="不等宽市场份额与利润池矩阵">',
        f'<text x="{pad_l:.1f}" y="22" font-size="15.5" font-weight="600" fill="var(--text-muted)">{esc(y_label)}</text>',
        f'<text x="{pad_l + pw/2:.1f}" y="{height - 8:.1f}" text-anchor="middle" font-size="15.5" font-weight="600" fill="var(--text-muted)">{esc(x_label)}</text>',
    ]
    for y_pct in (0, 50, 100):
        yy = pad_t + (1.0 - y_pct / 100.0) * ph
        parts.append(f'<text x="{pad_l - 10:.1f}" y="{yy + 5:.1f}" text-anchor="end" font-size="15.5" font-weight="400" class="tabular-nums" fill="var(--text-muted)">{y_pct}%</text>')

    cur_x = pad_l
    for col in columns:
        c_share = max(1.0, float(col.get("share", 25.0)))
        cw = (c_share / total_w) * usable_pw
        segs = col.get("segments", [])
        seg_total = sum(max(1.0, float(s.get("value", 50.0))) for s in segs) or 100.0
        cur_y = pad_t
        for s_idx, seg in enumerate(segs):
            sv = max(1.0, float(seg.get("value", 50.0)))
            sh = (sv / seg_total) * ph - (3.0 if s_idx < len(segs) - 1 else 0.0)
            role = seg.get("role", "muted")
            if role == "sweet":
                fill, stroke, tcol = "var(--accent-soft)", "var(--accent)", "var(--accent)"
            elif role == "secondary":
                fill, stroke, tcol = "var(--accent-sec-soft)", "var(--accent-secondary)", "var(--accent-secondary)"
            elif role == "indigo":
                fill, stroke, tcol = "var(--accent-indigo-soft)", "var(--accent-indigo)", "var(--accent-indigo)"
            else:
                fill, stroke, tcol = "var(--svg-elevated)", "var(--border-subtle)", "var(--text-secondary)"

            parts.append(f'<rect x="{cur_x:.1f}" y="{cur_y:.1f}" width="{cw:.1f}" height="{max(12.0, sh):.1f}" rx="5" fill="{fill}" stroke="{stroke}" stroke-width="1.7"/>')
            if cw >= 92.0 and sh >= 36.0:
                parts.append(f'<text x="{cur_x + cw/2:.1f}" y="{cur_y + sh/2 + 5.5:.1f}" text-anchor="middle" font-size="15.5" font-weight="600" fill="{tcol}">{esc(seg["label"])}</text>')
            cur_y += sh + 3.0

        parts.extend([
            f'<text x="{cur_x + cw/2:.1f}" y="{pad_t + ph + 24:.1f}" text-anchor="middle" font-size="16" font-weight="600" fill="var(--text-primary)">{esc(col["name"])}</text>',
            f'<text x="{cur_x + cw/2:.1f}" y="{pad_t - 8:.1f}" text-anchor="middle" font-size="15.5" font-weight="600" class="tabular-nums" fill="var(--accent-secondary)">{c_share:g}%</text>',
        ])
        cur_x += cw + col_gap

    parts.append("</svg>")
    return "".join(parts)


def horizon_roadmap(
    horizons: Sequence[dict[str, Any]],
    width: int = 1560,
    height: int = 340,
) -> str:
    """Three-Horizon S-Curve Strategic Wave & Milestone Roadmap."""
    uid = short_uid(f"hz-{len(horizons)}")
    n = max(2, len(horizons))
    pad_x, pad_t, pad_b = 28.0, 20.0, 24.0
    col_w = (width - 2 * pad_x) / n
    base_y = height - pad_b

    parts = [
        f'<svg viewBox="0 0 {width} {height}" class="w-full h-full overflow-visible" role="img" aria-label="三波次战略演进路线图">',
        svg_defs_markers(uid),
        f'<line x1="{pad_x:.1f}" y1="{base_y:.1f}" x2="{width - pad_x:.1f}" y2="{base_y:.1f}" stroke="var(--border-strong)" stroke-width="2" marker-end="url(#arr-acc-{uid})"/>',
    ]

    curve_pts = [(pad_x + 24.0, base_y - 26.0)]
    tones = [("var(--accent-secondary)", "var(--accent-sec-soft)"), ("var(--accent-indigo)", "var(--accent-indigo-soft)"), ("var(--accent)", "var(--accent-soft)")]

    for i, hz in enumerate(horizons):
        cx0 = pad_x + i * col_w
        cx_mid = cx0 + col_w * 0.5
        col_stroke, col_soft = tones[min(i, len(tones) - 1)]
        if i > 0:
            parts.append(f'<line x1="{cx0:.1f}" y1="{pad_t:.1f}" x2="{cx0:.1f}" y2="{base_y:.1f}" stroke="var(--border-subtle)" stroke-width="1.5" stroke-dasharray="6 5"/>')

        wy = base_y - (52.0 + (i + 1) / n * (height - 135.0))
        curve_pts.append((cx_mid, wy))

        card_w = col_w - 36.0
        card_x = cx0 + 18.0
        parts.extend([
            f'<rect x="{card_x:.1f}" y="{pad_t:.1f}" width="{card_w:.1f}" height="122" rx="12" fill="{col_soft if i == n-1 else "var(--svg-elevated)"}" stroke="{col_stroke}" stroke-width="{2.2 if i == n-1 else 1.7}"/>',
            f'<text x="{card_x + 20:.1f}" y="{pad_t + 32:.1f}" font-size="15.5" font-weight="700" class="tabular-nums" fill="{col_stroke}">{esc(hz.get("phase", f"HORIZON 0{i+1}"))}</text>',
            f'<text x="{card_x + 20:.1f}" y="{pad_t + 64:.1f}" font-size="18" font-weight="700" fill="var(--text-primary)">{esc(hz["title"])}</text>',
            f'<text x="{card_x + 20:.1f}" y="{pad_t + 96:.1f}" font-size="15.5" font-weight="400" fill="var(--text-secondary)">{esc(hz.get("desc", ""))}</text>',
        ])
        if hz.get("kpi"):
            kw = max(120.0, estimate_px_width(hz["kpi"], 15.5) + 28.0)
            parts.extend([
                f'<rect x="{cx_mid - kw/2:.1f}" y="{wy - 42:.1f}" width="{kw:.1f}" height="30" rx="15" fill="var(--svg-surface)" stroke="{col_stroke}" stroke-width="1.8"/>',
                f'<text x="{cx_mid:.1f}" y="{wy - 22:.1f}" text-anchor="middle" font-size="15.5" font-weight="700" class="tabular-nums" fill="{col_stroke}">{esc(hz["kpi"])}</text>',
            ])

    curve_pts.append((width - pad_x - 24.0, pad_t + 148.0))
    s_path = smooth_catmull_bezier(curve_pts, tension=0.25)
    area_pts = f"{s_path} L {curve_pts[-1][0]:.1f} {base_y:.1f} L {curve_pts[0][0]:.1f} {base_y:.1f} Z"
    parts.extend([
        f'<path d="{area_pts}" fill="var(--accent-soft)" style="opacity:0.55;"/>',
        f'<path d="{s_path}" fill="none" stroke="var(--accent)" stroke-width="3.6"/>',
    ])
    for px, py in curve_pts[1:-1]:
        parts.append(f'<circle cx="{px:.1f}" cy="{py:.1f}" r="6.5" fill="var(--svg-surface)" stroke="var(--accent)" stroke-width="3"/>')

    parts.append("</svg>")
    return "".join(parts)


def swimlane_dag(
    lanes: Sequence[str],
    nodes: Sequence[dict[str, Any]],
    edges: Sequence[dict[str, Any]],
    width: int = 1560,
    height: int = 350,
) -> str:
    """Enterprise Cross-Role Orthogonal Swimlane DAG with Diamond HITL Governance Gates."""
    uid = short_uid(f"swim-{len(lanes)}-{len(nodes)}")
    n_lanes = max(2, len(lanes))
    hdr_w = 188.0
    pad_x, pad_y = 16.0, 12.0
    lane_h = (height - 2 * pad_y) / n_lanes
    max_col = max((int(nd.get("col", 0)) for nd in nodes), default=3)
    n_cols = max(2, max_col + 1)
    body_w = width - 2 * pad_x - hdr_w
    col_w = body_w / n_cols

    parts = [
        f'<svg viewBox="0 0 {width} {height}" class="w-full h-full overflow-visible" role="img" aria-label="跨角色协同与人工授权泳道图">',
        svg_defs_markers(uid),
    ]

    lane_tones = ["var(--accent-secondary)", "var(--accent)", "var(--accent-indigo)"]
    for li, lname in enumerate(lanes):
        ly = pad_y + li * lane_h
        ltone = lane_tones[li % len(lane_tones)]
        bg = "var(--svg-surface)" if li % 2 == 0 else "var(--svg-card)"
        parts.extend([
            f'<rect x="{pad_x:.1f}" y="{ly:.1f}" width="{width - 2*pad_x:.1f}" height="{lane_h:.1f}" fill="{bg}" stroke="var(--border-subtle)" stroke-width="1.2"/>',
            f'<rect x="{pad_x:.1f}" y="{ly:.1f}" width="{hdr_w:.1f}" height="{lane_h:.1f}" fill="var(--svg-elevated)" stroke="var(--border-strong)" stroke-width="1.4"/>',
            f'<line x1="{pad_x + 4:.1f}" y1="{ly + 8:.1f}" x2="{pad_x + 4:.1f}" y2="{ly + lane_h - 8:.1f}" stroke="{ltone}" stroke-width="4"/>',
            f'<text x="{pad_x + hdr_w/2 + 4:.1f}" y="{ly + lane_h/2 + 6:.1f}" text-anchor="middle" font-size="16.5" font-weight="700" fill="{ltone}">{esc(lname)}</text>',
        ])

    coords: dict[str, tuple[float, float, float, float, str]] = {}
    for nd in nodes:
        li = max(0, min(n_lanes - 1, int(nd.get("lane", 0))))
        ci = max(0, int(nd.get("col", 0)))
        cx = pad_x + hdr_w + (ci + 0.5) * col_w
        cy = pad_y + (li + 0.5) * lane_h
        kind = nd.get("kind", "step")
        nw = min(col_w * 0.76, max(168.0, estimate_px_width(nd["label"], 16.0) + 34.0))
        nh = min(lane_h * 0.68, 56.0)
        coords[nd["id"]] = (cx, cy, nw, nh, kind)

    for idx_e, ed in enumerate(edges):
        if ed.get("from") not in coords or ed.get("to") not in coords:
            continue
        x1, y1, w1, h1, _ = coords[ed["from"]]
        x2, y2, w2, h2, _ = coords[ed["to"]]
        if abs(y2 - y1) < 4.0:
            sx, sy = x1 + w1 / 2.0, y1
            tx, ty = x2 - w2 / 2.0 - 4.0, y2
            d_path = f"M {sx:.1f} {sy:.1f} L {tx:.1f} {ty:.1f}"
        elif abs(x2 - x1) < 8.0:
            dy = 1.0 if y2 > y1 else -1.0
            sx, sy = x1, y1 + dy * (h1 / 2.0)
            tx, ty = x2, y2 - dy * (h2 / 2.0 + 4.0)
            d_path = f"M {sx:.1f} {sy:.1f} L {tx:.1f} {ty:.1f}"
        else:
            sx, sy = x1 + w1 / 2.0, y1
            tx, ty = x2 - w2 / 2.0 - 4.0, y2
            d_path = ortho_elbow_path(sx, sy, tx, ty, r=10.0)
        is_hero = bool(ed.get("hero", idx_e == len(edges) - 1))
        cls_attr = ' class="svg-flow-line"' if is_hero else ""
        stroke = "var(--accent)" if is_hero else "var(--accent-secondary)"
        m_code = "acc" if is_hero else "sec"
        parts.append(f'<path d="{d_path}" fill="none" stroke="{stroke}" stroke-width="2.3"{cls_attr} marker-end="url(#arr-{m_code}-{uid})"/>')

    for nd in nodes:
        cx, cy, nw, nh, kind = coords[nd["id"]]
        if kind == "hitl":
            pts = f"{cx:.1f},{cy - nh*0.62:.1f} {cx + nw*0.54:.1f},{cy:.1f} {cx:.1f},{cy + nh*0.62:.1f} {cx - nw*0.54:.1f},{cy:.1f}"
            parts.extend([
                f'<polygon points="{pts}" fill="var(--accent-indigo-soft)" stroke="var(--accent-indigo)" stroke-width="2.2"/>',
                f'<text x="{cx:.1f}" y="{cy + 5.5:.1f}" text-anchor="middle" font-size="15.5" font-weight="700" fill="var(--accent-indigo)">{esc(nd["label"])}</text>',
            ])
        elif kind == "end":
            parts.extend([
                f'<rect x="{cx - nw/2:.1f}" y="{cy - nh/2:.1f}" width="{nw:.1f}" height="{nh:.1f}" rx="{nh/2:.1f}" fill="var(--accent-soft)" stroke="var(--border-highlight)" stroke-width="2.2"/>',
                f'<text x="{cx:.1f}" y="{cy + 5.5:.1f}" text-anchor="middle" font-size="16" font-weight="700" fill="var(--accent)">{esc(nd["label"])}</text>',
            ])
        else:
            parts.extend([
                f'<rect x="{cx - nw/2:.1f}" y="{cy - nh/2:.1f}" width="{nw:.1f}" height="{nh:.1f}" rx="9" fill="var(--svg-elevated)" stroke="var(--border-strong)" stroke-width="1.6"/>',
                f'<text x="{cx:.1f}" y="{cy + 5.5:.1f}" text-anchor="middle" font-size="16" font-weight="600" fill="var(--text-primary)">{esc(nd["label"])}</text>',
            ])

    parts.append("</svg>")
    return "".join(parts)




def multiplier_hammer(
    multiplier: str = "5.0x",
    headline: str = "端到端协同效能跨越式提升",
    baseline_label: str = "传统串行手工基线 (1x)",
    baseline_val: str = "15.0 min",
    baseline_pct: float = 20.0,
    hero_label: str = "智能体原生协同引擎",
    hero_val: str = "3.0 min (-80%)",
    hero_pct: float = 100.0,
    width: int = 940,
    height: int = 290,
) -> str:
    """Apple M-Series / Tesla Keynote Physical 1x-vs-Nx Multiplier Benchmark Hammer."""
    uid = short_uid(f"mult-{multiplier}-{headline}")
    left_w = 278.0
    bar_x = left_w + 34.0
    bar_max_w = width - bar_x - 32.0
    b_w = max(24.0, (max(4.0, min(100.0, float(baseline_pct))) / 100.0) * bar_max_w)
    h_w = max(48.0, (max(10.0, min(100.0, float(hero_pct))) / 100.0) * bar_max_w)

    return "".join([
        f'<svg viewBox="0 0 {width} {height}" class="w-full h-full overflow-visible" role="img" aria-label="基准倍率物理碾压对比图">',
        svg_defs_markers(uid),
        f'<rect x="14" y="18" width="{left_w:.1f}" height="{height - 36:.1f}" rx="16" fill="var(--accent-soft)" stroke="var(--border-highlight)" stroke-width="2.2"/>',
        f'<text x="{14 + left_w/2:.1f}" y="{height/2 + 6:.1f}" text-anchor="middle" font-size="68" font-weight="700" class="tabular-nums" fill="var(--accent)">{esc(multiplier)}</text>',
        f'<text x="{14 + left_w/2:.1f}" y="{height - 44:.1f}" text-anchor="middle" font-size="16" font-weight="600" fill="var(--text-primary)">{esc(headline)}</text>',
        f'<text x="{bar_x:.1f}" y="66" font-size="16" font-weight="500" fill="var(--text-muted)">{esc(baseline_label)}</text>',
        f'<text x="{bar_x + bar_max_w:.1f}" y="66" text-anchor="end" font-size="16.5" font-weight="600" class="tabular-nums" fill="var(--text-muted)">{esc(baseline_val)}</text>',
        f'<rect x="{bar_x:.1f}" y="80" width="{bar_max_w:.1f}" height="28" rx="14" fill="var(--svg-elevated)" stroke="var(--border-subtle)"/>',
        f'<rect x="{bar_x:.1f}" y="80" width="{b_w:.1f}" height="28" rx="14" fill="var(--border-strong)"/>',
        f'<text x="{bar_x:.1f}" y="168" font-size="17" font-weight="700" fill="var(--text-primary)">{esc(hero_label)}</text>',
        f'<text x="{bar_x + bar_max_w:.1f}" y="168" text-anchor="end" font-size="18" font-weight="700" class="tabular-nums" fill="var(--accent)">{esc(hero_val)}</text>',
        f'<rect x="{bar_x:.1f}" y="184" width="{bar_max_w:.1f}" height="36" rx="18" fill="var(--svg-elevated)" stroke="var(--border-subtle)"/>',
        f'<rect x="{bar_x:.1f}" y="184" width="{h_w:.1f}" height="36" rx="18" fill="var(--accent)"/>',
        f'<line x1="{bar_x + b_w + 8:.1f}" y1="94" x2="{bar_x + h_w - 8:.1f}" y2="94" stroke="var(--accent)" stroke-width="2" stroke-dasharray="5 4" marker-end="url(#arr-acc-{uid})"/>',
        "</svg>",
    ])


CHART_DISPATCH = {
    "keynote_pulse_wave": keynote_pulse_wave,
    "forest_plot": forest_plot,
    "kaplan_meier_step": kaplan_meier_step,
    "waterfall_bridge": waterfall_bridge,
    "quadrant_sweetspot": quadrant_sweetspot,
    "radar_polygon": radar_polygon,
    "sankey_flow": sankey_flow,
    "architecture_d1": architecture_d1,
    "agent_swarm_polar": agent_swarm_polar,
    "value_chain_porter": value_chain_porter,
    "scissors_divergence": scissors_divergence,
    "causal_kpi_tree": causal_kpi_tree,
    "workstation_copilot_ui": workstation_copilot_ui,
    "bar_cagr_bridge": bar_cagr_bridge,
    "marimekko_matrix": marimekko_matrix,
    "horizon_roadmap": horizon_roadmap,
    "swimlane_dag": swimlane_dag,
    "multiplier_hammer": multiplier_hammer,
}


def _reject_non_finite(obj: Any, path: str = "spec") -> None:
    if isinstance(obj, float) and (math.isnan(obj) or math.isinf(obj)):
        raise ValueError(f"Non-finite numeric value ({obj!r}) at {path} -> Fix: supply finite real numbers.")
    if isinstance(obj, dict):
        for k, v in obj.items():
            _reject_non_finite(v, f"{path}.{k}")
    elif isinstance(obj, (list, tuple)):
        for idx, v in enumerate(obj):
            _reject_non_finite(v, f"{path}[{idx}]")


def render_chart_spec(spec: dict[str, Any]) -> str:
    import inspect
    if not isinstance(spec, dict):
        raise ValueError(f"SVG chart spec must be a JSON object/dict, got {type(spec).__name__} -> Fix: pass {{\"type\": \"...\", ...}}.")
    _reject_non_finite(spec)
    kind = spec.get("type")
    if kind not in CHART_DISPATCH:
        raise ValueError(
            f"Unsupported SVG chart type: {kind!r} -> Fix: choose one of {sorted(CHART_DISPATCH)}."
        )
    fn = CHART_DISPATCH[kind]
    sig = inspect.signature(fn)
    valid_keys = set(sig.parameters.keys())
    params = {k: v for k, v in spec.items() if k != "type"}
    # Intuitive alias normalization for LLM resilience
    alias_map = {
        "waterfall_bridge": {"items": "steps"},
        "bar_cagr_bridge": {"items": "bars"},
        "forest_plot": {"items": "studies"},
        "horizon_roadmap": {"items": "horizons"},
        "marimekko_matrix": {"items": "columns"},
    }.get(kind, {})
    for src_k, dst_k in alias_map.items():
        if src_k in params and dst_k not in params:
            params[dst_k] = params.pop(src_k)
    # Strip optional decorative 'title'/'caption' when function has no title parameter
    for meta_k in ("title", "subtitle", "caption"):
        if meta_k in params and meta_k not in valid_keys:
            params.pop(meta_k)
    unknown = sorted(set(params.keys()) - valid_keys)
    if unknown:
        raise ValueError(
            f"Chart {kind!r} received unsupported parameter(s) {unknown} -> Fix: allowed signature is {kind}{sig}."
        )
    missing = [
        name for name, par in sig.parameters.items()
        if par.default is inspect.Parameter.empty and name not in params
    ]
    if missing:
        raise ValueError(
            f"Chart {kind!r} missing required parameter(s) {missing} -> Fix: provide required fields per {kind}{sig}."
        )
    return fn(**params)


def main() -> None:
    for stream in (sys.stdout, sys.stderr):
        reconf = getattr(stream, "reconfigure", None)
        if callable(reconf):
            try:
                reconf(encoding="utf-8")
            except Exception:
                pass
    parser = argparse.ArgumentParser(description="Compile parametric JSON chart specs into publication-grade dual-theme SVGs.")
    parser.add_argument("--spec", required=True, help="Path to JSON spec file or inline JSON string.")
    parser.add_argument("--out", help="Optional output .svg path.")
    args = parser.parse_args()

    raw = args.spec
    spec_text = raw if raw.strip().startswith("{") else Path(raw).read_text(encoding="utf-8")
    spec = json.loads(spec_text)
    svg_markup = render_chart_spec(spec)
    if args.out:
        Path(args.out).write_text(svg_markup, encoding="utf-8")
    else:
        sys.stdout.write(svg_markup + "\n")


if __name__ == "__main__":
    main()
