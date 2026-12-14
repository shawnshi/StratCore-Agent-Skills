#!/usr/bin/env python3
"""
Parametric Publication-Grade SVG Geometry Engine for tool-web-slide (v4.0 Keynote × Consulting Edition, 25 Native + External Bridge Generators).
Enhancements in v3.6:
1. Industrial Vector <defs> Marker Library (incl. ER Crow's Foot markers) + Orthogonal Rounded Elbow Routing.
2. Calm Peripheral Motion Discipline: restricts .svg-flow-line strictly to primary value trunks (solid structural pins elsewhere).
3. True Port-Stacking & Flow-Conserving Sankey, Negative-Safe Waterfall Bridge, Data-Driven Smooth Scissors Divergence,
   1D Label Collision Relaxation (kaplan_meier_step & quadrant_sweetspot), and 2-Line CJK Auto-Wrap.
4. Full 25-Generator Coverage: adds deployment_topology, pyramid_hierarchy, mind_map_radial, er_schema,
   sequence_diagram, gantt_schedule, and burndown_chart; upgrades swimlane_dag (BPMN gateways, edge labels,
   loopback routing), horizon_roadmap (dates + wrapping), architecture_d1 (block wrap), and agent_swarm_polar.
"""

from __future__ import annotations
import argparse
import hashlib
import html
import itertools
import json
import math
from pathlib import Path
import re
import sys
from typing import Any, Sequence

if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
import _svg_consulting  # noqa: E402

_XML_CTRL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")
_NONFINITE_STRS = frozenset({"nan", "+nan", "-nan", "inf", "+inf", "-inf", "infinity", "+infinity", "-infinity"})
_UID_COUNTER = itertools.count(1)


def esc(text: Any) -> str:
    cleaned = _XML_CTRL_RE.sub("", str(text))
    return html.escape(cleaned, quote=True)


def short_uid(seed: str) -> str:
    digest = hashlib.md5(seed.encode("utf-8"), usedforsecurity=False).hexdigest()[:6]
    return f"{digest}{next(_UID_COUNTER):x}"


def _num(val: Any, default: float = 0.0, path: str = "value") -> float:
    if val is None or isinstance(val, bool):
        return float(default)
    if isinstance(val, str):
        if val.strip().lower() in _NONFINITE_STRS:
            raise ValueError(f"Non-finite numeric value ({val!r}) at {path} -> Fix: supply finite real numbers.")
    try:
        out = float(val)
    except (TypeError, ValueError):
        return float(default)
    if math.isnan(out) or math.isinf(out):
        raise ValueError(f"Non-finite numeric value ({val!r}) at {path} -> Fix: supply finite real numbers.")
    return out


def _as_list(val: Any) -> list[Any]:
    return list(val) if isinstance(val, (list, tuple)) else []


def _role_marker_code(role: str) -> str:
    r = str(role or "muted").strip().lower()
    if r in ("accent", "primary", "sweet", "hero"):
        return "acc"
    if r in ("secondary", "sec"):
        return "sec"
    if r == "indigo":
        return "ind"
    if r in ("rose", "alert", "risk", "exclude"):
        return "ros"
    return "mut"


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


def _role_palette(role: str) -> tuple[str, str, str]:
    """Map semantic role names to (soft_fill, stroke_color, text_color) CSS custom properties."""
    r = str(role or "muted").strip().lower()
    if r in ("accent", "primary", "sweet", "hero"):
        return ("var(--accent-soft)", "var(--accent)", "var(--accent)")
    if r in ("secondary", "sec"):
        return ("var(--accent-sec-soft)", "var(--accent-secondary)", "var(--accent-secondary)")
    if r == "indigo":
        return ("var(--accent-indigo-soft)", "var(--accent-indigo)", "var(--accent-indigo)")
    if r == "amber":
        return ("var(--accent-amber-soft)", "var(--accent-amber)", "var(--accent-amber)")
    if r in ("rose", "alert", "risk", "exclude"):
        return ("var(--accent-rose-soft)", "var(--accent-rose)", "var(--accent-rose)")
    return ("var(--svg-elevated)", "var(--border-strong)", "var(--text-secondary)")


def svg_defs_er_markers(uid: str) -> str:
    """Standardized Crow's Foot ER cardinality markers (1, N, 0..1, 0..N) aligned to light-dark semantic tokens."""
    items = []
    for code, col in (("sec", "var(--accent-secondary)"), ("acc", "var(--accent)")):
        items.extend([
            f'<marker id="er-one-{code}-{uid}" viewBox="0 0 16 14" refX="14" refY="7" markerWidth="14" markerHeight="12" orient="auto-start-reverse">'
            f'<path d="M 7 2 L 7 12 M 10.5 2 L 10.5 12" fill="none" stroke="{col}" stroke-width="1.8" stroke-linecap="round"/></marker>',
            f'<marker id="er-many-{code}-{uid}" viewBox="0 0 16 14" refX="14" refY="7" markerWidth="14" markerHeight="12" orient="auto-start-reverse">'
            f'<path d="M 4 7 L 14 2 M 4 7 L 14 7 M 4 7 L 14 12 M 3.5 2.5 L 3.5 11.5" fill="none" stroke="{col}" stroke-width="1.7" stroke-linecap="round"/></marker>',
            f'<marker id="er-zero-one-{code}-{uid}" viewBox="0 0 16 14" refX="14" refY="7" markerWidth="14" markerHeight="12" orient="auto-start-reverse">'
            f'<circle cx="4.5" cy="7" r="2.8" fill="var(--svg-surface)" stroke="{col}" stroke-width="1.6"/>'
            f'<path d="M 10.5 2 L 10.5 12" fill="none" stroke="{col}" stroke-width="1.8" stroke-linecap="round"/></marker>',
            f'<marker id="er-zero-many-{code}-{uid}" viewBox="0 0 16 14" refX="14" refY="7" markerWidth="14" markerHeight="12" orient="auto-start-reverse">'
            f'<circle cx="3.5" cy="7" r="2.5" fill="var(--svg-surface)" stroke="{col}" stroke-width="1.6"/>'
            f'<path d="M 6.5 7 L 14 2 M 6.5 7 L 14 7 M 6.5 7 L 14 12" fill="none" stroke="{col}" stroke-width="1.7" stroke-linecap="round"/></marker>',
        ])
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
    raw_dom = _as_list(domain)
    if len(raw_dom) >= 2:
        d_min, d_max = _num(raw_dom[0], 0.15, "domain[0]"), _num(raw_dom[1], 1.55, "domain[1]")
    else:
        d_min, d_max = 0.15, 1.55
    if d_min > d_max:
        d_min, d_max = d_max, d_min
    if d_max - d_min < 1e-6:
        d_max = d_min + 1.0
    null_v = _num(null_val, 1.0, "null_val")
    span = d_max - d_min
    plot_l, plot_r = 340.0, width - 205.0
    plot_w = plot_r - plot_l

    def x_pos(val: float) -> float:
        clamped = max(d_min, min(d_max, _num(val, null_v)))
        return plot_l + ((clamped - d_min) / span) * plot_w

    st_list = [s for s in _as_list(studies) if isinstance(s, dict)]
    rows_count = len(st_list) + (1 if isinstance(pooled, dict) and pooled else 0)
    top_y = 62.0
    bottom_y = height - 58.0
    row_step = (bottom_y - top_y) / max(1, rows_count)
    null_x = x_pos(null_v)
    clean_fl = str(favor_left).lstrip("◀◁ ").strip()
    clean_fr = str(favor_right).rstrip("▶▷ ").strip()

    parts = [
        f'<svg viewBox="0 0 {width} {height}" class="w-full h-full overflow-visible" role="img" aria-label="森林图统计分析">',
        svg_defs_markers(uid),
        f'<text x="18" y="32" font-size="16" font-weight="600" fill="var(--text-muted)">亚组 / 观测队列</text>',
        f'<text x="{null_x:.1f}" y="30" text-anchor="middle" font-size="15.5" font-weight="600" fill="var(--accent-indigo)">无效线 ({null_v:.1f})</text>',
        f'<text x="{width - 16}" y="32" text-anchor="end" font-size="16" font-weight="600" fill="var(--text-muted)">{esc(metric_label)}</text>',
        f'<line x1="18" y1="45" x2="{width - 16}" y2="45" stroke="var(--border-subtle)" stroke-width="1.5"/>',
        f'<line x1="{null_x:.1f}" y1="45" x2="{null_x:.1f}" y2="{bottom_y:.1f}" stroke="var(--accent-indigo)" stroke-width="2.2" stroke-dasharray="5 4"/>',
        f'<line x1="{plot_l:.1f}" y1="{bottom_y:.1f}" x2="{plot_r:.1f}" y2="{bottom_y:.1f}" stroke="var(--border-strong)" stroke-width="2"/>',
    ]

    raw_ticks = [d_min, d_max]
    if d_min <= null_v <= d_max:
        raw_ticks.insert(1, null_v)
        if null_v > d_min + span * 0.15:
            raw_ticks.insert(1, round((d_min + null_v) / 2.0, 2))
    seen_tick_xs: list[float] = []
    seen_tick_lbls: set[str] = set()
    for tick in raw_ticks:
        tlbl = f"{tick:.2f}"
        tx = x_pos(tick)
        if tlbl in seen_tick_lbls or any(abs(tx - sx) < 34.0 for sx in seen_tick_xs):
            continue
        seen_tick_lbls.add(tlbl)
        seen_tick_xs.append(tx)
        parts.append(f'<line x1="{tx:.1f}" y1="{bottom_y:.1f}" x2="{tx:.1f}" y2="{bottom_y + 6:.1f}" stroke="var(--border-strong)" stroke-width="1.8"/>')
        parts.append(f'<text x="{tx:.1f}" y="{bottom_y + 24:.1f}" text-anchor="middle" font-size="15.5" font-weight="400" class="tabular-nums" fill="var(--text-muted)">{tlbl}</text>')

    if null_x - 14.0 > plot_l + 8.0:
        parts.extend([
            f'<line x1="{null_x - 14:.1f}" y1="{height - 13:.1f}" x2="{plot_l + 8:.1f}" y2="{height - 13:.1f}" stroke="var(--accent)" stroke-width="1.8" marker-end="url(#arr-acc-{uid})"/>',
            f'<text x="{(plot_l + null_x)/2:.1f}" y="{height - 20:.1f}" text-anchor="middle" font-size="15.5" font-weight="600" fill="var(--accent)">{esc(clean_fl)}</text>',
        ])
    if plot_r - 8.0 > null_x + 14.0:
        parts.extend([
            f'<line x1="{null_x + 14:.1f}" y1="{height - 13:.1f}" x2="{plot_r - 8:.1f}" y2="{height - 13:.1f}" stroke="var(--border-strong)" stroke-width="1.6" marker-end="url(#arr-mut-{uid})"/>',
            f'<text x="{(null_x + plot_r)/2:.1f}" y="{height - 20:.1f}" text-anchor="middle" font-size="15.5" font-weight="400" fill="var(--text-muted)">{esc(clean_fr)}</text>',
        ])

    for idx, st in enumerate(st_list):
        cy = top_y + (idx + 0.5) * row_step
        est = _num(st.get("est"), null_v)
        low = _num(st.get("low"), est)
        high = _num(st.get("high"), est)
        if low > high:
            low, high = high, low
        sx, lx, hx = x_pos(est), x_pos(low), x_pos(high)
        box_sz = max(4.0, _num(st.get("size"), 13.0))
        val_txt = st.get("text") or f"{est:.2f} [{low:.2f} - {high:.2f}]"
        parts.extend([
            f'<text x="18" y="{cy + 6:.1f}" font-size="16.5" font-weight="600" fill="var(--text-primary)">{esc(st.get("name", f"Study {idx + 1}"))}</text>',
            f'<line x1="{lx:.1f}" y1="{cy:.1f}" x2="{hx:.1f}" y2="{cy:.1f}" stroke="var(--accent)" stroke-width="2.8"/>',
            f'<line x1="{lx:.1f}" y1="{cy - 5:.1f}" x2="{lx:.1f}" y2="{cy + 5:.1f}" stroke="var(--accent)" stroke-width="2.2"/>',
            f'<line x1="{hx:.1f}" y1="{cy - 5:.1f}" x2="{hx:.1f}" y2="{cy + 5:.1f}" stroke="var(--accent)" stroke-width="2.2"/>',
            f'<rect x="{sx - box_sz/2:.1f}" y="{cy - box_sz/2:.1f}" width="{box_sz:.1f}" height="{box_sz:.1f}" rx="2" fill="var(--accent)"/>',
            f'<text x="{width - 16}" y="{cy + 6:.1f}" text-anchor="end" font-size="16" font-weight="500" class="tabular-nums" fill="var(--text-secondary)">{esc(val_txt)}</text>',
        ])

    if isinstance(pooled, dict) and pooled:
        cy = top_y + (len(st_list) + 0.52) * row_step
        est = _num(pooled.get("est"), null_v)
        low = _num(pooled.get("low"), est)
        high = _num(pooled.get("high"), est)
        if low > high:
            low, high = high, low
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
    x_max_safe = max(1.0, _num(x_max, 24.0, "x_max"))

    def xp(x: float) -> float:
        return pad_l + (max(0.0, min(x_max_safe, _num(x, 0.0))) / x_max_safe) * pw

    def yp(y: float) -> float:
        return pad_t + (1.0 - max(0.0, min(100.0, _num(y, 0.0))) / 100.0) * ph

    parts = [f'<svg viewBox="0 0 {width} {height}" class="w-full h-full overflow-visible" role="img" aria-label="阶梯累积曲线">']

    for y_tick in (0, 25, 50, 75, 100):
        gy = yp(y_tick)
        parts.append(f'<line x1="{pad_l:.1f}" y1="{gy:.1f}" x2="{pad_l + pw:.1f}" y2="{gy:.1f}" stroke="var(--border-subtle)" stroke-width="1.2" stroke-dasharray="4 4"/>')
        parts.append(f'<text x="{pad_l - 12:.1f}" y="{gy + 5.5:.1f}" text-anchor="end" font-size="15.5" font-weight="400" class="tabular-nums" fill="var(--text-muted)">{y_tick}%</text>')

    for step_i in range(5):
        xv = (x_max_safe / 4.0) * step_i
        gx = xp(xv)
        lbl = f"{int(xv)}" if xv == int(xv) else f"{xv:.1f}"
        parts.append(f'<text x="{gx:.1f}" y="{pad_t + ph + 26:.1f}" text-anchor="middle" font-size="15.5" font-weight="400" class="tabular-nums" fill="var(--text-muted)">{lbl}</text>')

    parts.extend([
        f'<line x1="{pad_l:.1f}" y1="{pad_t:.1f}" x2="{pad_l:.1f}" y2="{pad_t + ph:.1f}" stroke="var(--border-strong)" stroke-width="2"/>',
        f'<line x1="{pad_l:.1f}" y1="{pad_t + ph:.1f}" x2="{pad_l + pw:.1f}" y2="{pad_t + ph:.1f}" stroke="var(--border-strong)" stroke-width="2"/>',
        f'<text x="{pad_l + pw/2:.1f}" y="{height - 8}" text-anchor="middle" font-size="16" font-weight="600" fill="var(--text-secondary)">{esc(x_label)}</text>',
        f'<text x="18" y="{pad_t - 12:.1f}" font-size="16" font-weight="600" fill="var(--text-secondary)">{esc(y_label)}</text>',
    ])

    valid_series: list[tuple[dict[str, Any], list[tuple[float, float]]]] = []
    for s in _as_list(series):
        if not isinstance(s, dict):
            continue
        raw_pts = _as_list(s.get("points"))
        parsed_pts: list[tuple[float, float]] = []
        for pt in raw_pts:
            if isinstance(pt, (list, tuple)) and len(pt) >= 2:
                parsed_pts.append((_num(pt[0], 0.0), _num(pt[1], 0.0)))
        if parsed_pts:
            valid_series.append((s, parsed_pts))
    raw_end_ys = [yp(pts[-1][1]) for _, pts in valid_series]
    dodged_ys = dodge_y_positions(raw_end_ys, min_gap=26.0, y_min=pad_t + 10.0, y_max=pad_t + ph - 6.0)

    for idx_s, (s, pts) in enumerate(valid_series):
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
            f'{esc(s.get("name", f"Series {idx_s + 1}"))} ({pts[-1][1]:g}%)</text>'
        )

    if stat_badge:
        sb_w = max(242.0, estimate_px_width(stat_badge, 16.0) + 32.0)
        bx = max(pad_l + 8.0, pad_l + pw - sb_w - 10.0)
        by = pad_t + 8
        parts.extend([
            f'<rect x="{bx:.1f}" y="{by:.1f}" width="{sb_w:.1f}" height="36" rx="8" fill="var(--accent-soft)" stroke="var(--border-highlight)" stroke-width="1.5"/>',
            f'<text x="{bx + sb_w / 2.0:.1f}" y="{by + 24:.1f}" text-anchor="middle" font-size="16" font-weight="700" class="tabular-nums" fill="var(--accent)">{esc(stat_badge)}</text>',
        ])

    parts.append("</svg>")
    return "".join(parts)


def waterfall_bridge(
    steps: Sequence[dict[str, Any]],
    unit: str = "",
    marks: Sequence[dict[str, Any]] | None = None,
    outline: dict[str, Any] | None = None,
    width: int = 940,
    height: int = 360,
) -> str:
    pad_l, pad_r, pad_t, pad_b = 56.0, 32.0, 52.0, 62.0
    pw, ph = width - pad_l - pad_r, height - pad_t - pad_b

    running = 0.0
    bars = []
    vals_seen = [0.0]
    for idx_st, st in enumerate(_as_list(steps)):
        if not isinstance(st, dict):
            continue
        kind = str(st.get("kind") or "gain")
        v = _num(st.get("value"), 0.0, f"steps[{idx_st}].value")
        if kind == "total":
            start, end = 0.0, v
            running = v
        else:
            start, end = running, running + v
            running = end
        bars.append({"label": str(st.get("label", f"Step {idx_st + 1}")), "value": v, "start": start, "end": end, "kind": kind})
        vals_seen.extend([start, end])

    raw_min, raw_max = min(vals_seen), max(vals_seen)
    span_raw = max(1e-6, raw_max - min(0.0, raw_min))
    v_min = min(0.0, raw_min - (span_raw * 0.14 if raw_min < 0 else 0.0))
    v_max = max(raw_max * 1.16, span_raw * 0.16) if (raw_max > 0 or raw_min < 0) else 1.0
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

    bar_boxes: dict[str, tuple[float, float, float, float]] = {}
    for idx, b in enumerate(bars):
        cx = pad_l + (idx + 0.5) * slot_w
        bx = cx - bar_w / 2.0
        y1, y2 = yp(b["start"]), yp(b["end"])
        top_y, bot_y = min(y1, y2), max(y1, y2)
        if abs(b["end"] - b["start"]) < 1e-9:
            bh = 6.0
            top_y = y1 - 3.0
            bot_y = y1 + 3.0
        else:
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

        bar_boxes[b["label"]] = (bx, top_y, bx + bar_w, bot_y)
        if idx < len(bars) - 1:
            nx = pad_l + (idx + 1.5) * slot_w - bar_w / 2.0
            conn_y = yp(b["end"])
            parts.append(
                f'<line x1="{bx + bar_w:.1f}" y1="{conn_y:.1f}" x2="{nx:.1f}" y2="{conn_y:.1f}" '
                f'stroke="var(--border-strong)" stroke-width="1.6" stroke-dasharray="4 3"/>'
            )

    if marks or outline:
        parts.append(_svg_consulting.render_bar_annotations(bar_boxes, marks=marks, outline=outline))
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
    for idx_it, it in enumerate(_as_list(items)):
        if not isinstance(it, dict):
            continue
        cx = xp(_num(it.get("x"), 50.0, f"items[{idx_it}].x"))
        cy = yp(_num(it.get("y"), 50.0, f"items[{idx_it}].y"))
        r = max(6.0, _num(it.get("r"), 26.0, f"items[{idx_it}].r"))
        role = it.get("role", "sweet")
        if role == "sweet":
            stroke, fill, dash, fw = "var(--accent)", "var(--accent-soft)", "", "700"
        elif role == "secondary":
            stroke, fill, dash, fw = "var(--accent-secondary)", "var(--accent-sec-soft)", "", "600"
        elif role == "indigo":
            stroke, fill, dash, fw = "var(--accent-indigo)", "var(--accent-indigo-soft)", "", "600"
        else:
            stroke, fill, dash, fw = "var(--text-muted)", "var(--svg-elevated)", ' stroke-dasharray="4 3"', "400"

        nm = str(it.get("name", f"Item {idx_it + 1}"))
        tw = estimate_px_width(nm, 16.0)
        cand_below = cy + r + 20.0
        cand_above = cy - r - 9.0
        y_lo, y_hi = pad_t + 18.0, pad_t + ph - 6.0
        candidates = [
            cand_below, cand_above,
            cand_below + 22.0, cand_above - 22.0,
            cand_below + 44.0, cand_above - 44.0,
            cand_below + 66.0, cand_above - 66.0,
        ]
        lbl_y = max(y_lo, min(y_hi, cand_below))
        for cy_cand in candidates:
            cy_clamped = max(y_lo, min(y_hi, cy_cand))
            if not any(abs(cx - px) < (tw + ptw) * 0.52 and abs(cy_clamped - py) < 20.0 for px, py, ptw in placed_labels):
                lbl_y = cy_clamped
                break
        placed_labels.append((cx, lbl_y, tw))

        parts.extend([
            f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{r:.1f}" fill="{fill}" stroke="{stroke}" stroke-width="2.2"{dash}/>',
            f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="5.5" fill="{stroke}"/>',
            f'<text x="{cx:.1f}" y="{lbl_y:.1f}" text-anchor="middle" font-size="16" font-weight="{fw}" fill="var(--text-primary)">{esc(nm)}</text>',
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
    ms_val = max(1e-6, _num(max_score, 100.0, "max_score"))
    axes_list = [str(a) for a in _as_list(axes)]
    while len(axes_list) < 3:
        axes_list.append(f"维度 {len(axes_list) + 1}")
    n = len(axes_list)
    b_list = _as_list(baseline_scores)
    t_list = _as_list(target_scores)
    b_scores = [_num(b_list[i], 0.0) if i < len(b_list) else 0.0 for i in range(n)]
    t_scores = [_num(t_list[i], 0.0) if i < len(t_list) else 0.0 for i in range(n)]

    def polar_xy(score: float, idx: int, *, clamp: bool = True) -> tuple[float, float]:
        angle = -math.pi / 2.0 + (2.0 * math.pi * idx) / n
        sc = _num(score, 0.0)
        if clamp:
            sc = max(0.0, min(ms_val, sc))
        else:
            sc = max(0.0, sc)
        r = (sc / ms_val) * radius
        return cx + r * math.cos(angle), cy + r * math.sin(angle)

    parts = [f'<svg viewBox="0 0 {width} {height}" class="w-full h-full overflow-visible" role="img" aria-label="多维能力雷达图">']

    for level in (0.25, 0.5, 0.75, 1.0):
        ring_pts = " ".join(f"{polar_xy(ms_val * level, i)[0]:.1f},{polar_xy(ms_val * level, i)[1]:.1f}" for i in range(n))
        parts.append(f'<polygon points="{ring_pts}" fill="none" stroke="var(--border-subtle)" stroke-width="1.3"/>')

    for i, label in enumerate(axes_list):
        ex, ey = polar_xy(ms_val, i)
        lx, ly = polar_xy(ms_val * 1.22, i, clamp=False)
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
    cols_list = [_as_list(c) for c in _as_list(columns)]
    col_n = max(2, len(cols_list))
    max_node_w_fit = max(48.0, (width - 2 * pad_x - 36.0 * (col_n - 1)) / col_n)
    node_w = min(286.0, (width - 2 * pad_x) * 0.24, max_node_w_fit)
    col_gap = max(24.0, (width - 2 * pad_x - col_n * node_w) / (col_n - 1))
    avail_h = height - 2 * pad_y

    node_box: dict[str, tuple[float, float, float, float, str, int]] = {}
    rendered_nodes: list[tuple[float, float, float, float, str, dict[str, Any]]] = []
    parts = [f'<svg viewBox="0 0 {width} {height}" class="w-full h-full overflow-visible" role="img" aria-label="全链路流向桑基图">']

    for c_idx, col in enumerate(cols_list):
        dict_nodes = [n for n in col if isinstance(n, dict)]
        if not dict_nodes:
            continue
        cx = pad_x + c_idx * (node_w + col_gap)
        weights = [max(0.1, _num(n.get("weight"), 1.0)) for n in dict_nodes]
        total_w = sum(weights) or 1.0
        n_nodes = len(dict_nodes)
        gap_y = 18.0 if n_nodes <= 4 else max(6.0, min(14.0, (avail_h * 0.20) / max(1, n_nodes - 1)))
        usable_h = max(36.0, avail_h - gap_y * max(0, n_nodes - 1))
        min_h = min(56.0, usable_h / max(1, n_nodes) * 0.72)
        raw_heights = [max(min_h, (w_val / total_w) * usable_h) for w_val in weights]
        scale_h = min(1.0, usable_h / max(1e-6, sum(raw_heights)))
        cur_y = pad_y
        for n, raw_nh in zip(dict_nodes, raw_heights):
            nh = raw_nh * scale_h
            role = str(n.get("role") or "primary")
            nid = str(n.get("id") or f"c{c_idx}-n{len(rendered_nodes)}")
            node_box[nid] = (cx, cur_y, node_w, nh, role, c_idx)
            rendered_nodes.append((cx, cur_y, node_w, nh, role, n))
            cur_y += nh + gap_y

    valid_links = []
    for lk in _as_list(links):
        if not isinstance(lk, dict):
            continue
        sid, tid = lk.get("source"), lk.get("target")
        if sid in node_box and tid in node_box:
            val = _num(lk.get("value", lk.get("ratio")), 0.5)
            if val > 0.0:
                valid_links.append((lk, val))

    out_sum: dict[str, float] = {}
    in_sum: dict[str, float] = {}
    for lk, val in valid_links:
        out_sum[lk["source"]] = out_sum.get(lk["source"], 0.0) + val
        in_sum[lk["target"]] = in_sum.get(lk["target"], 0.0) + val

    out_cursor: dict[str, float] = {nid: 0.0 for nid in node_box}
    in_cursor: dict[str, float] = {nid: 0.0 for nid in node_box}

    primary_candidates = [
        (idx_l, val)
        for idx_l, (lk, val) in enumerate(valid_links)
        if lk.get("active", True) and node_box[lk["target"]][4] != "exclude"
    ]
    hero_link_idx = max(primary_candidates, key=lambda item: item[1])[0] if primary_candidates else -1

    for idx_l, (lk, val) in enumerate(valid_links):
        sid, tid = lk["source"], lk["target"]
        sx, sy, sw, sh, _, sc_idx = node_box[sid]
        tx, ty, tw, th, t_role, tc_idx = node_box[tid]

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
        if sc_idx >= tc_idx or x2 < x1 + 4.0:
            arc_y = max(8.0, min(sy, ty) - 22.0)
            path_d = f"M {x1:.1f} {y1:.1f} C {x1 + 36:.1f} {arc_y:.1f}, {x2 - 36:.1f} {arc_y:.1f}, {x2:.1f} {y2:.1f}"
        else:
            path_d = f"M {x1:.1f} {y1:.1f} C {mx:.1f} {y1:.1f}, {mx:.1f} {y2:.1f}, {x2:.1f} {y2:.1f}"
        if t_role == "exclude":
            stroke = "var(--accent-rose)"
        elif t_role == "indigo":
            stroke = "var(--accent-indigo)"
        elif lk.get("active", True):
            stroke = "var(--accent)"
        else:
            stroke = "var(--border-strong)"

        parts.append(
            f'<path d="{path_d}" '
            f'fill="none" stroke="{stroke}" style="stroke-opacity: var(--svg-band-opacity, 0.22);" stroke-width="{band:.1f}"/>'
        )
        if idx_l == hero_link_idx:
            parts.append(
                f'<path d="{path_d}" '
                f'fill="none" stroke="var(--accent)" stroke-width="2.4" class="svg-flow-line"/>'
            )

    for nx, ny, nw, nh, role, meta in rendered_nodes:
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
            f'<text x="{nx + nw/2:.1f}" y="{ny + nh/2 - (7 if meta.get("sub") else -6):.1f}" text-anchor="middle" font-size="17.5" font-weight="700" fill="var(--text-primary)">{esc(meta.get("label", meta.get("id", "")))}</text>',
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
    layer_list = [l for l in _as_list(layers) if isinstance(l, dict)]
    actual_n = len(layer_list)
    n_layers = max(3, actual_n)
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
    left_list = _as_list(left_items)
    right_list = _as_list(right_items)
    for idx_i, l_txt in enumerate(left_list):
        slot_h = pil_inner_h / max(1, len(left_list))
        iy = pil_inner_top + idx_i * slot_h + 6.0
        ih = slot_h - 14.0
        parts.extend([
            f'<rect x="20" y="{iy:.1f}" width="{pil_w - 24:.1f}" height="{ih:.1f}" rx="8" fill="var(--svg-surface)" stroke="var(--border-subtle)" stroke-width="1.3"/>',
            f'<text x="{8 + pil_w/2:.1f}" y="{iy + ih/2 + 5.5:.1f}" text-anchor="middle" font-size="15.5" font-weight="500" fill="var(--text-primary)">{esc(l_txt)}</text>',
        ])
    for idx_i, r_txt in enumerate(right_list):
        slot_h = pil_inner_h / max(1, len(right_list))
        iy = pil_inner_top + idx_i * slot_h + 6.0
        ih = slot_h - 14.0
        parts.extend([
            f'<rect x="{width - 8 - pil_w + 12:.1f}" y="{iy:.1f}" width="{pil_w - 24:.1f}" height="{ih:.1f}" rx="8" fill="var(--svg-surface)" stroke="var(--border-subtle)" stroke-width="1.3"/>',
            f'<text x="{width - 8 - pil_w/2:.1f}" y="{iy + ih/2 + 5.5:.1f}" text-anchor="middle" font-size="15.5" font-weight="500" fill="var(--text-primary)">{esc(r_txt)}</text>',
        ])

    c_indices = [int(_num(c, -1)) for c in _as_list(coupling_indices) if 0 <= int(_num(c, -1)) < actual_n]
    for idx, lyr in enumerate(layer_list):
        ly = pad_y + idx * (layer_h + gap_y)
        cy = ly + layer_h / 2.0
        is_core = idx in c_indices
        is_bottom = idx == actual_n - 1
        l_stroke = "var(--border-highlight)" if is_core else "var(--border-subtle)"
        l_fill = "var(--accent-soft)" if is_core else "var(--svg-surface)"

        parts.append(f'<rect x="{main_x:.1f}" y="{ly:.1f}" width="{main_w:.1f}" height="{layer_h:.1f}" rx="10" fill="{l_fill}" stroke="{l_stroke}" stroke-width="1.8"/>')
        parts.append(f'<text x="{main_x + 16:.1f}" y="{cy - 4:.1f}" font-size="15.5" font-weight="700" class="tabular-nums" fill="var(--accent)">{esc(lyr.get("code", f"L{actual_n - idx}"))}</text>')
        parts.append(f'<text x="{main_x + 16:.1f}" y="{cy + 16:.1f}" font-size="16.5" font-weight="700" fill="var(--text-primary)">{esc(lyr.get("title", f"Layer {idx + 1}"))}</text>')

        # Solid architectural pins with vector arrowheads (no peripheral marching-ants distraction!)
        parts.extend([
            f'<line x1="{8 + pil_w:.1f}" y1="{cy:.1f}" x2="{main_x - 3:.1f}" y2="{cy:.1f}" stroke="var(--accent-secondary)" stroke-width="2" marker-start="url(#dot-sec-{uid})" marker-end="url(#arr-sec-{uid})"/>',
            f'<line x1="{width - 8 - pil_w:.1f}" y1="{cy:.1f}" x2="{main_x + main_w + 3:.1f}" y2="{cy:.1f}" stroke="var(--accent-indigo)" stroke-width="2" marker-start="url(#dot-ind-{uid})" marker-end="url(#arr-ind-{uid})"/>',
        ])

        blocks = _as_list(lyr.get("blocks"))
        if blocks:
            blk_area_x = main_x + 182.0
            blk_area_w = main_w - 196.0
            blk_gap = 10.0
            bw = (blk_area_w - blk_gap * (len(blocks) - 1)) / len(blocks)
            bh = layer_h - 14.0
            by = ly + 7.0
            blk_fw = "600" if is_core else "500"
            max_u = max(5.2, (bw - 20.0) / 16.0)
            lifecycle_map = {
                "retain": ("var(--svg-elevated)", "var(--border-strong)", "", "保留", "var(--text-muted)"),
                "wrap": ("var(--accent-sec-soft)", "var(--accent-secondary)", "", "封装", "var(--accent-secondary)"),
                "build": ("var(--accent-soft)", "var(--accent)", "", "新建", "var(--accent)"),
                "retire": ("var(--accent-rose-soft)", "var(--accent-rose)", ' stroke-dasharray="5 3"', "退役", "var(--accent-rose)"),
            }
            for b_i, b_raw in enumerate(blocks):
                bx = blk_area_x + b_i * (bw + blk_gap)
                if isinstance(b_raw, dict):
                    b_txt = str(b_raw.get("label") or b_raw.get("title") or "")
                    lc_key = str(b_raw.get("lifecycle") or b_raw.get("status") or "").strip().lower()
                else:
                    b_txt = str(b_raw)
                    lc_key = ""
                b_fill, b_stroke, b_dash, lc_badge, lc_col = lifecycle_map.get(
                    lc_key, ("var(--svg-elevated)", "var(--border-strong)", "", "", "")
                )
                parts.append(f'<rect x="{bx:.1f}" y="{by:.1f}" width="{bw:.1f}" height="{bh:.1f}" rx="7" fill="{b_fill}" stroke="{b_stroke}" stroke-width="1.5"{b_dash}/>')
                if lc_badge:
                    tag_w = 50.0
                    parts.extend([
                        f'<rect x="{bx + bw - tag_w - 5.0:.1f}" y="{by + 4.0:.1f}" width="{tag_w:.1f}" height="21" rx="4" fill="var(--svg-surface)" stroke="{b_stroke}" stroke-width="1"/>',
                        f'<text x="{bx + bw - tag_w / 2.0 - 5.0:.1f}" y="{by + 19.5:.1f}" text-anchor="middle" font-size="15.5" font-weight="700" fill="{lc_col}">{esc(lc_badge)}</text>',
                    ])
                b_lines = wrap_svg_lines(str(b_txt), max_units=max_u, max_lines=2)
                y_shift = 5.0 if lc_badge else 0.0
                if len(b_lines) == 1:
                    parts.append(f'<text x="{bx + bw/2:.1f}" y="{by + bh/2 + 5.5 + y_shift:.1f}" text-anchor="middle" font-size="16" font-weight="{blk_fw}" fill="var(--text-primary)">{esc(b_lines[0])}</text>')
                else:
                    line_gap = 20.0
                    start_ty = by + bh / 2.0 - line_gap * 0.5 + 5.0 + y_shift * 0.6
                    for li_b, ln_b in enumerate(b_lines):
                        parts.append(f'<text x="{bx + bw/2:.1f}" y="{start_ty + li_b * line_gap:.1f}" text-anchor="middle" font-size="15.5" font-weight="{blk_fw}" fill="var(--text-primary)">{esc(ln_b)}</text>')
                if is_bottom:
                    parts.append(f'<rect x="{bx + 18:.1f}" y="{by - 5:.1f}" width="14" height="5" rx="2" fill="var(--accent)"/>')
                    parts.append(f'<rect x="{bx + 40:.1f}" y="{by - 5:.1f}" width="14" height="5" rx="2" fill="var(--accent)"/>')

    if c_indices:
        i0, i1 = min(c_indices), max(c_indices)
        cy_top = pad_y + i0 * (layer_h + gap_y) - 3.0
        cy_bot = pad_y + i1 * (layer_h + gap_y) + layer_h + 3.0
        parts.append(
            f'<rect x="{main_x + 176:.1f}" y="{cy_top:.1f}" width="{main_w - 184:.1f}" height="{cy_bot - cy_top:.1f}" '
            f'rx="11" fill="none" stroke="var(--accent)" stroke-width="2.2" class="svg-flow-line"/>'
        )
        mid_seam = (cy_top + cy_bot) / 2.0 if i1 > i0 else (pad_y + i0 * (layer_h + gap_y) + layer_h + 6.0)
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
    ag_list = [a for a in _as_list(agents) if isinstance(a, dict)]
    n = max(3, len(ag_list))

    parts = [
        f'<svg viewBox="0 0 {width} {height}" class="w-full h-full overflow-visible" role="img" aria-label="多智能体协同拓扑">',
        svg_defs_markers(uid),
        f'<ellipse cx="{cx:.1f}" cy="{cy:.1f}" rx="{rx:.1f}" ry="{ry:.1f}" fill="none" stroke="var(--border-subtle)" stroke-width="1.4" class="svg-flow-line"/>',
    ]
    hub_req = max(62.0, max(estimate_px_width(hub_title, 18.0), estimate_px_width(hub_sub, 15.5)) * 0.56)
    hub_r = min(max(86.0, min(rx, ry) * 0.72), max(62.0, min(hub_req, min(rx, ry) * 0.72)))
    placed = []
    for i, ag in enumerate(ag_list):
        ang = -math.pi / 2.0 + (2.0 * math.pi * i) / n
        sub_txt = str(ag.get("latency", "") or "")
        name_lines = wrap_svg_lines(str(ag.get("name", f"Agent {i + 1}")), max_units=11.5, max_lines=2)
        max_name_w = max(estimate_px_width(ln, 16.5) for ln in name_lines)
        text_w = max(max_name_w, estimate_px_width(sub_txt, 15.5))
        cw = min(240.0, max(186.0, text_w + 36.0))
        ch = (64.0 if len(name_lines) == 1 else 82.0) if sub_txt else (46.0 if len(name_lines) == 1 else 66.0)

        raw_x = cx + rx * math.cos(ang)
        raw_y = cy + ry * math.sin(ang)
        ax = max(cw / 2.0 + 12.0, min(width - cw / 2.0 - 12.0, raw_x))
        ay = max(ch / 2.0 + 12.0, min(height - ch / 2.0 - 12.0, raw_y))
        placed.append((ax, ay, cw, ch, ag, name_lines))

        ux, uy = ax - cx, ay - cy
        dist = max(1.0, math.hypot(ux, uy))
        dx_u, dy_u = ux / dist, uy / dist
        t_box = min(
            (cw * 0.52) / max(1e-6, abs(dx_u)),
            (ch * 0.56) / max(1e-6, abs(dy_u)),
        )
        sx, sy = cx + dx_u * (hub_r + 4.0), cy + dy_u * (hub_r + 4.0)
        ex, ey = ax - dx_u * (t_box + 4.0), ay - dy_u * (t_box + 4.0)
        if (ex - sx) * dx_u + (ey - sy) * dy_u > 8.0:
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

    for ax, ay, cw, ch, ag, name_lines in placed:
        sub_txt = ag.get("latency", "")
        parts.append(f'<rect x="{ax - cw/2:.1f}" y="{ay - ch/2:.1f}" width="{cw:.1f}" height="{ch:.1f}" rx="10" fill="var(--svg-elevated)" stroke="var(--border-strong)" stroke-width="1.8"/>')
        if len(name_lines) == 1:
            parts.append(f'<text x="{ax:.1f}" y="{ay - (5 if sub_txt else -6):.1f}" text-anchor="middle" font-size="16.5" font-weight="600" fill="var(--text-primary)">{esc(name_lines[0])}</text>')
            if sub_txt:
                parts.append(f'<text x="{ax:.1f}" y="{ay + 18:.1f}" text-anchor="middle" font-size="15.5" font-weight="500" fill="var(--accent)">{esc(sub_txt)}</text>')
        else:
            top_ny = ay - (15.0 if sub_txt else 6.0)
            for li_n, ln_n in enumerate(name_lines):
                parts.append(f'<text x="{ax:.1f}" y="{top_ny + li_n * 21.0:.1f}" text-anchor="middle" font-size="16" font-weight="600" fill="var(--text-primary)">{esc(ln_n)}</text>')
            if sub_txt:
                parts.append(f'<text x="{ax:.1f}" y="{ay + 27:.1f}" text-anchor="middle" font-size="15.5" font-weight="500" fill="var(--accent)">{esc(sub_txt)}</text>')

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

    sup_bars = [b for b in _as_list(support_bars) if isinstance(b, dict)]
    prim_steps = [s for s in _as_list(primary_steps) if isinstance(s, dict)]
    sup_h = max(68.0, height * (0.43 if is_loop else 0.48))
    n_sup = max(1, len(sup_bars))
    bar_h = (sup_h - 6.0 * (n_sup - 1)) / n_sup
    body_w = (width - 196.0) if is_loop else (width - 440.0)

    parts.extend([
        f'<rect x="16" y="12" width="152" height="{sup_h:.1f}" rx="10" fill="var(--svg-elevated)" stroke="var(--border-subtle)" stroke-width="1.6"/>',
        f'<text x="92" y="{12 + sup_h/2 - 4:.1f}" text-anchor="middle" font-size="17" font-weight="700" fill="var(--text-secondary)">支撑活动</text>',
        f'<text x="92" y="{12 + sup_h/2 + 21:.1f}" text-anchor="middle" font-size="15.5" font-weight="400" fill="var(--text-muted)">{"数智底座" if is_loop else "职能条线"}</text>',
    ])

    for i, bar in enumerate(sup_bars):
        by = 12.0 + i * (bar_h + 6.0)
        b_fill = "var(--accent-soft)" if (is_loop and i == 0) else "var(--svg-surface)"
        b_stroke = "var(--border-highlight)" if (is_loop and i == 0) else "var(--border-subtle)"
        b_title = str(bar.get("title", f"Support {i + 1}"))
        desc_x = max(392.0, min(180.0 + body_w * 0.55, 200.0 + estimate_px_width(b_title, 16.0) + 22.0))
        parts.extend([
            f'<rect x="180" y="{by:.1f}" width="{body_w:.1f}" height="{bar_h:.1f}" rx="6" fill="{b_fill}" stroke="{b_stroke}"/>',
            f'<text x="200" y="{by + bar_h/2 + 5.5:.1f}" font-size="16" font-weight="600" fill="var(--text-primary)">{esc(b_title)}</text>',
            f'<text x="{desc_x:.1f}" y="{by + bar_h/2 + 5.5:.1f}" font-size="15.5" font-weight="400" fill="var(--text-secondary)">{esc(bar.get("desc", ""))}</text>',
        ])

    prim_y = 12.0 + sup_h + 14.0
    prim_h = max(62.0, height - prim_y - (44.0 if is_loop else 16.0))
    parts.extend([
        f'<rect x="16" y="{prim_y:.1f}" width="152" height="{prim_h:.1f}" rx="10" fill="{"var(--accent-soft)" if is_loop else "var(--svg-elevated)"}" stroke="var(--border-strong)" stroke-width="1.8"/>',
        f'<text x="92" y="{prim_y + prim_h/2 - 4:.1f}" text-anchor="middle" font-size="17" font-weight="700" fill="{"var(--accent)" if is_loop else "var(--accent-secondary)"}">基本活动</text>',
        f'<text x="92" y="{prim_y + prim_h/2 + 21:.1f}" text-anchor="middle" font-size="15.5" font-weight="400" fill="var(--text-muted)">{"闭环流转" if is_loop else "单向流转"}</text>',
    ])

    n_p = max(1, len(prim_steps))
    arrow_gap = 28.0
    step_w = (body_w - arrow_gap * (n_p - 1)) / n_p
    arr_code = "acc" if is_loop else "mut"
    arr_col = "var(--accent)" if is_loop else "var(--border-strong)"

    for idx, st in enumerate(prim_steps):
        sx = 180.0 + idx * (step_w + arrow_gap)
        s_stroke = "var(--accent)" if is_loop else "var(--border-subtle)"
        parts.extend([
            f'<rect x="{sx:.1f}" y="{prim_y:.1f}" width="{step_w:.1f}" height="{prim_h:.1f}" rx="10" fill="var(--svg-elevated)" stroke="{s_stroke}" stroke-width="1.7"/>',
            f'<text x="{sx + step_w/2:.1f}" y="{prim_y + prim_h/2 - 6:.1f}" text-anchor="middle" font-size="17" font-weight="700" fill="var(--text-primary)">{esc(st.get("title", f"Step {idx + 1}"))}</text>',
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
        if last_cx - first_cx > 24.0:
            loop_d = (
                f"M {last_cx:.1f} {prim_y + prim_h:.1f} L {last_cx:.1f} {ly - 10:.1f} "
                f"Q {last_cx:.1f} {ly:.1f} {last_cx - 10:.1f} {ly:.1f} "
                f"L {first_cx + 10:.1f} {ly:.1f} Q {first_cx:.1f} {ly:.1f} {first_cx:.1f} {ly - 10:.1f} "
                f"L {first_cx:.1f} {prim_y + prim_h + 4:.1f}"
            )
        else:
            x_r = first_cx + min(42.0, step_w * 0.25)
            x_l = first_cx - min(42.0, step_w * 0.25)
            loop_d = f"M {x_r:.1f} {prim_y + prim_h:.1f} L {x_r:.1f} {ly:.1f} L {x_l:.1f} {ly:.1f} L {x_l:.1f} {prim_y + prim_h + 4:.1f}"
        parts.extend([
            f'<path d="{loop_d}" fill="none" stroke="var(--accent)" stroke-width="2.6" class="svg-flow-line" marker-end="url(#arr-acc-{uid})"/>',
            f'<rect x="{width/2 - pill_w/2:.1f}" y="{ly - 17:.1f}" width="{pill_w:.1f}" height="34" rx="17" fill="var(--svg-surface)" stroke="var(--accent)" stroke-width="1.8"/>',
            f'<text x="{width/2:.1f}" y="{ly + 5.5:.1f}" text-anchor="middle" font-size="16" font-weight="600" fill="var(--accent)">{esc(loop_label)}</text>',
        ])
    else:
        wx = 180.0 + body_w + 16.0
        bot_p = prim_y + prim_h
        mid_p = (12.0 + bot_p) / 2.0
        parts.extend([
            f'<polygon points="{wx:.1f},12 {width - 54:.1f},12 {width - 14:.1f},{mid_p:.1f} {width - 54:.1f},{bot_p:.1f} {wx:.1f},{bot_p:.1f}" fill="var(--accent-indigo-soft)" stroke="var(--accent-indigo)" stroke-width="2.2"/>',
            f'<text x="{(wx + width - 34)/2:.1f}" y="{mid_p - 12:.1f}" text-anchor="middle" font-size="18" font-weight="700" fill="var(--accent-indigo)">{esc(margin_title)}</text>',
            f'<text x="{(wx + width - 34)/2:.1f}" y="{mid_p + 20:.1f}" text-anchor="middle" font-size="15.5" font-weight="500" fill="var(--text-primary)">{esc(margin_sub)}</text>',
        ])

    parts.append("</svg>")
    return "".join(parts)


def scissors_divergence(
    upper_label: str = "业务动态演进需求",
    upper_sub: str = "高频规则迭代 · 全域实时协同",
    lower_label: str = "传统固化架构有效支撑力",
    inflection_label: str = "上线即功能固化拐点",
    gap_callout: str = "僵化代码沦为发展阻累",
    x_label: str = "系统上线后演进周期 (T0 至 T+N 年)",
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
    u_raw = _as_list(upper_points)
    l_raw = _as_list(lower_points)
    u_vals = [_num(v, 0.0) for v in (u_raw if len(u_raw) > 0 else [18.0, 32.0, 56.0, 82.0, 96.0])]
    l_vals = [_num(v, 0.0) for v in (l_raw if len(l_raw) > 0 else [18.0, 32.0, 32.0, 25.0, 18.0])]
    if len(u_vals) == 1:
        u_vals = [u_vals[0], u_vals[0]]
    if len(l_vals) == 1:
        l_vals = [l_vals[0], l_vals[0]]
    n = min(len(u_vals), len(l_vals))
    u_vals, l_vals = u_vals[:n], l_vals[:n]

    pad_l, pad_r, pad_t, pad_b = 76.0, 85.0, 36.0, 54.0
    pw, ph = width - pad_l - pad_r, height - pad_t - pad_b
    v_lo = min(0.0, min(u_vals), min(l_vals))
    v_hi = max(100.0, max(u_vals), max(l_vals))
    v_span = max(1e-6, v_hi - v_lo)

    def xp(i: int) -> float:
        return pad_l + 22.0 + (i / max(1, n - 1)) * (pw - 22.0)

    def yp(val: float) -> float:
        return pad_t + (1.0 - (max(v_lo, min(v_hi, val)) - v_lo) / v_span) * ph

    u_xy = [(xp(i), yp(u_vals[i])) for i in range(n)]
    l_xy = [(xp(i), yp(l_vals[i])) for i in range(n)]
    inf_i = max(0, min(n - 2, int(_num(inflection_idx, 1))))
    gap_i = max(inf_i + 1, n - 2) if n >= 3 else max(0, n - 1)

    poly_pts = [f"{x:.1f},{y:.1f}" for x, y in u_xy[inf_i:]] + [f"{x:.1f},{y:.1f}" for x, y in reversed(l_xy[inf_i:])]
    u_path = smooth_catmull_bezier(u_xy)
    l_path = smooth_catmull_bezier(l_xy)
    call_w = max(296.0, estimate_px_width(gap_callout, 16.0) + 40.0)
    gx, gu_y, gl_y = u_xy[gap_i][0], u_xy[gap_i][1], l_xy[gap_i][1]
    g_mid_y = (gu_y + gl_y) / 2.0
    pill_x = max(pad_l + 8.0, min(width - call_w - 8.0, gx - call_w / 2.0))
    pill_cx = pill_x + call_w / 2.0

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
    ]
    if abs(gl_y - gu_y) > 20.0:
        y_top_g, y_bot_g = min(gu_y, gl_y) + 8.0, max(gu_y, gl_y) - 8.0
        parts.append(f'<line x1="{gx:.1f}" y1="{y_top_g:.1f}" x2="{gx:.1f}" y2="{y_bot_g:.1f}" stroke="var(--accent-indigo)" stroke-width="2" stroke-dasharray="4 3" marker-start="url(#arr-ind-{uid})" marker-end="url(#arr-ind-{uid})"/>')
    parts.extend([
        f'<rect x="{pill_x:.1f}" y="{g_mid_y - 20:.1f}" width="{call_w:.1f}" height="40" rx="20" fill="var(--svg-elevated)" stroke="var(--accent-indigo)" stroke-width="1.8"/>',
        f'<text x="{pill_cx:.1f}" y="{g_mid_y + 5.5:.1f}" text-anchor="middle" font-size="16" font-weight="700" fill="var(--accent-indigo)">{esc(gap_callout)}</text>',
    ])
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
    lc_list = [c for c in _as_list(left_cards) if isinstance(c, dict)]
    sx_f = width / 1600.0
    lx0 = 16.0 * sx_f
    lw = 484.0 * sx_f
    mx0 = 568.0 * sx_f
    mw = 444.0 * sx_f
    rx0 = 1088.0 * sx_f
    rw = 496.0 * sx_f
    nl = max(1, len(lc_list))
    lh = (height - 28.0 - 14.0 * (nl - 1)) / nl
    for i, lc in enumerate(lc_list):
        ly = 14.0 + i * (lh + 14.0)
        elbow = ortho_elbow_path(lx0 + lw, ly + lh / 2.0, mx0 - 6.0, height / 2.0, r=12.0)
        has_desc = bool(str(lc.get("desc", "")).strip())
        if lh >= 84.0 or not has_desc:
            t_y = ly + (lh * 0.38 if has_desc else lh * 0.56)
            d_y = ly + lh * 0.74
        else:
            t_y = ly + lh * 0.42
            d_y = ly + lh * 0.80
        parts.extend([
            f'<rect x="{lx0:.1f}" y="{ly:.1f}" width="{lw:.1f}" height="{lh:.1f}" rx="10" fill="var(--svg-elevated)" stroke="var(--border-strong)" stroke-width="1.8"/>',
            f'<text x="{lx0 + 20 * sx_f:.1f}" y="{t_y:.1f}" font-size="17.5" font-weight="700" fill="var(--accent)">{esc(lc.get("title", f"Factor {i + 1}"))}</text>',
        ])
        if has_desc and lh >= 48.0:
            parts.append(f'<text x="{lx0 + 20 * sx_f:.1f}" y="{d_y:.1f}" font-size="15.5" font-weight="400" fill="var(--text-primary)">{esc(lc.get("desc", ""))}</text>')
        parts.append(f'<path d="{elbow}" fill="none" stroke="var(--accent-secondary)" stroke-width="2.2" marker-end="url(#arr-sec-{uid})"/>')

    parts.extend([
        f'<rect x="{mx0:.1f}" y="24" width="{mw:.1f}" height="{height - 48:.1f}" rx="12" fill="var(--svg-surface)" stroke="var(--accent-secondary)" stroke-width="2"/>',
        f'<text x="{mx0 + mw/2:.1f}" y="62" text-anchor="middle" font-size="18" font-weight="700" fill="var(--accent-secondary)">{esc(mid_title)}</text>',
    ])
    for bi, btxt in enumerate(_as_list(mid_bullets)[:4]):
        parts.append(f'<text x="{mx0 + mw/2:.1f}" y="{100 + bi * 34:.1f}" text-anchor="middle" font-size="16" font-weight="500" fill="var(--text-primary)">• {esc(btxt)}</text>')

    parts.extend([
        f'<line x1="{mx0 + mw:.1f}" y1="{height/2:.1f}" x2="{rx0 - 6:.1f}" y2="{height/2:.1f}" stroke="var(--accent)" stroke-width="3" class="svg-flow-line" marker-end="url(#arr-acc-{uid})"/>',
        f'<rect x="{rx0:.1f}" y="16" width="{rw:.1f}" height="{height - 32:.1f}" rx="14" fill="var(--accent-soft)" stroke="var(--border-highlight)" stroke-width="2.4"/>',
        f'<text x="{rx0 + rw/2:.1f}" y="54" text-anchor="middle" font-size="18.5" font-weight="700" fill="var(--accent)">{esc(right_title)}</text>',
    ])
    for ri, rtxt in enumerate(_as_list(right_items)[:3]):
        ry = 74.0 + ri * 48.0
        parts.extend([
            f'<rect x="{rx0 + 26 * sx_f:.1f}" y="{ry:.1f}" width="{rw - 52 * sx_f:.1f}" height="39" rx="7" fill="var(--svg-elevated)" stroke="var(--border-strong)"/>',
            f'<text x="{rx0 + rw/2:.1f}" y="{ry + 25.5:.1f}" text-anchor="middle" font-size="16" font-weight="600" fill="var(--text-primary)">{esc(rtxt)}</text>',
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

    sx = width / 940.0
    sy = height / 355.0
    v_svg = "".join(f'<text x="{54 * sx:.1f}" y="{(196 + i*24) * sy:.1f}" font-size="15.5" font-weight="400" fill="var(--text-secondary)">{esc(ln)}</text>' for i, ln in enumerate(v_lines))
    d_svg = "".join(f'<text x="{328 * sx:.1f}" y="{(148 + i*24) * sy:.1f}" font-size="16" font-weight="600" fill="var(--text-primary)">{esc(ln)}</text>' for i, ln in enumerate(d_lines))
    a_svg = "".join(f'<text x="{658 * sx:.1f}" y="{(184 + i*24) * sy:.1f}" font-size="15.5" font-weight="400" fill="var(--text-primary)">{esc(ln)}</text>' for i, ln in enumerate(a_lines))

    return (
        f'<svg viewBox="0 0 {width} {height}" class="w-full h-full overflow-visible" role="img" aria-label="临床工作站三栏协同微界面">'
        f'<rect x="{12 * sx:.1f}" y="{8 * sy:.1f}" width="{width - 24 * sx:.1f}" height="{height - 16 * sy:.1f}" rx="12" fill="var(--svg-surface)" stroke="var(--border-strong)" stroke-width="2"/>'
        f'<rect x="{12 * sx:.1f}" y="{8 * sy:.1f}" width="{width - 24 * sx:.1f}" height="{40 * sy:.1f}" rx="12" fill="var(--svg-elevated)"/>'
        f'<circle cx="{34 * sx:.1f}" cy="{28 * sy:.1f}" r="5" fill="var(--border-strong)"/>'
        f'<circle cx="{52 * sx:.1f}" cy="{28 * sy:.1f}" r="5" fill="var(--accent-secondary)"/>'
        f'<circle cx="{70 * sx:.1f}" cy="{28 * sy:.1f}" r="5" fill="var(--accent)"/>'
        f'<text x="{width/2:.1f}" y="{34 * sy:.1f}" text-anchor="middle" font-size="15.5" font-weight="600" fill="var(--text-secondary)">{esc(window_title)}</text>'
        f'<rect x="{28 * sx:.1f}" y="{62 * sy:.1f}" width="{256 * sx:.1f}" height="{height - 88 * sy:.1f}" rx="10" fill="var(--svg-elevated)" stroke="var(--border-subtle)"/>'
        f'<text x="{44 * sx:.1f}" y="{94 * sy:.1f}" font-size="16.5" font-weight="700" fill="var(--accent-secondary)">{esc(left_title)}</text>'
        f'<path d="M {48*sx:.1f} {128*sy:.1f} L {66*sx:.1f} {110*sy:.1f} L {84*sx:.1f} {142*sy:.1f} L {102*sx:.1f} {104*sy:.1f} L {120*sx:.1f} {146*sy:.1f} L {138*sx:.1f} {116*sy:.1f} L {156*sx:.1f} {136*sy:.1f} L {174*sx:.1f} {110*sy:.1f} L {192*sx:.1f} {132*sy:.1f} H {262*sx:.1f}" fill="none" stroke="var(--accent)" stroke-width="2.6"/>'
        f'<rect x="{42 * sx:.1f}" y="{164 * sy:.1f}" width="{228 * sx:.1f}" height="{84 * sy:.1f}" rx="6" fill="var(--svg-surface)"/>'
        f'{v_svg}'
        f'<rect x="{298 * sx:.1f}" y="{62 * sy:.1f}" width="{316 * sx:.1f}" height="{height - 88 * sy:.1f}" rx="10" fill="var(--accent-soft)" stroke="var(--border-highlight)" stroke-width="2"/>'
        f'<text x="{316 * sx:.1f}" y="{94 * sy:.1f}" font-size="16.5" font-weight="700" fill="var(--accent)">{esc(center_title)}</text>'
        f'<rect x="{314 * sx:.1f}" y="{114 * sy:.1f}" width="{284 * sx:.1f}" height="{122 * sy:.1f}" rx="6" fill="var(--svg-surface)" stroke="var(--border-subtle)"/>'
        f'{d_svg}'
        f'<text x="{328 * sx:.1f}" y="{216 * sy:.1f}" font-size="15.5" font-weight="400" fill="var(--text-muted)">结构化字段已完成映射校验</text>'
        f'<rect x="{314 * sx:.1f}" y="{252 * sy:.1f}" width="{284 * sx:.1f}" height="{46 * sy:.1f}" rx="8" fill="var(--accent)"/>'
        f'<text x="{456 * sx:.1f}" y="{281 * sy:.1f}" text-anchor="middle" font-size="16" font-weight="700" fill="var(--btn-contrast)">{esc(cta_label)}</text>'
        f'<rect x="{628 * sx:.1f}" y="{62 * sy:.1f}" width="{284 * sx:.1f}" height="{height - 88 * sy:.1f}" rx="10" fill="var(--svg-elevated)" stroke="{r_color}" stroke-width="1.8"/>'
        f'<text x="{646 * sx:.1f}" y="{94 * sy:.1f}" font-size="16.5" font-weight="700" fill="{r_color}">{esc(right_title)}</text>'
        f'<rect x="{644 * sx:.1f}" y="{114 * sy:.1f}" width="{252 * sx:.1f}" height="{138 * sy:.1f}" rx="8" fill="var(--svg-surface)" stroke="var(--border-strong)"/>'
        f'<text x="{658 * sx:.1f}" y="{150 * sy:.1f}" font-size="16" font-weight="700" fill="{r_color}">{esc(alert_title)}</text>'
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
    marks: Sequence[dict[str, Any]] | None = None,
    outline: dict[str, Any] | None = None,
    width: int = 920,
    height: int = 360,
) -> str:
    """McKinsey-grade Bar Series with Overhead CAGR / Delta Oval Callout Bracket."""
    uid = short_uid(f"cagr-{len(bars)}-{cagr_badge}")
    bar_list = [b for b in _as_list(bars) if isinstance(b, dict)]
    vals = [_num(b.get("value"), 0.0) for b in bar_list] or [100.0]
    v_min = min(0.0, min(vals) * 1.15)
    v_max = max(0.0, max(vals) * (1.32 if cagr_badge else 1.18))
    if v_max - v_min < 1e-6:
        v_max = v_min + 100.0
    v_span = v_max - v_min
    n = max(1, len(bar_list))

    parts = [
        f'<svg viewBox="0 0 {width} {height}" class="w-full h-full overflow-visible" role="img" aria-label="增长趋势与复合增长率对比图">',
        svg_defs_markers(uid),
    ]

    if orientation == "horizontal":
        pad_l, pad_r, pad_t, pad_b = 210.0, 110.0, (44.0 if cagr_badge else 28.0), 32.0
        pw, ph = width - pad_l - pad_r, height - pad_t - pad_b
        row_h = ph / n
        bh = min(40.0, row_h * 0.58)
        zero_x = pad_l + ((0.0 - v_min) / v_span) * pw
        parts.append(f'<line x1="{zero_x:.1f}" y1="{pad_t:.1f}" x2="{zero_x:.1f}" y2="{pad_t + ph:.1f}" stroke="var(--border-strong)" stroke-width="2"/>')
        if cagr_badge:
            pill_w = max(160.0, estimate_px_width(cagr_badge, 15.5) + 32.0)
            parts.extend([
                f'<rect x="{width - pill_w - 16:.1f}" y="8" width="{pill_w:.1f}" height="30" rx="15" fill="var(--accent-soft)" stroke="var(--accent)" stroke-width="1.8"/>',
                f'<text x="{width - pill_w/2 - 16:.1f}" y="28" text-anchor="middle" font-size="15.5" font-weight="700" class="tabular-nums" fill="var(--accent)">{esc(cagr_badge)}</text>',
            ])
        bar_boxes_h: dict[str, tuple[float, float, float, float]] = {}
        for i, b in enumerate(bar_list):
            cy = pad_t + (i + 0.5) * row_h
            v = _num(b.get("value"), 0.0)
            val_x = pad_l + ((v - v_min) / v_span) * pw
            bw = max(8.0, abs(val_x - zero_x))
            bx = zero_x if v >= 0 else (zero_x - bw)
            lbl_s = str(b.get("label", f"Bar {i + 1}"))
            bar_boxes_h[lbl_s] = (bx, cy - bh / 2.0, bx + bw, cy + bh / 2.0)
            role = b.get("role", "accent" if i == n - 1 else "secondary")
            fill, stroke, tcol = (
                ("var(--accent-soft)", "var(--accent)", "var(--accent)") if role == "accent"
                else (("var(--accent-indigo-soft)", "var(--accent-indigo)", "var(--accent-indigo)") if role == "indigo"
                      else ("var(--svg-elevated)", "var(--border-strong)", "var(--text-secondary)"))
            )
            val_lbl_x = (bx + bw + 12.0) if v >= 0 else (bx - 12.0)
            val_anchor = "start" if v >= 0 else "end"
            parts.extend([
                f'<text x="{pad_l - 14:.1f}" y="{cy + 5.5:.1f}" text-anchor="end" font-size="16" font-weight="600" fill="var(--text-primary)">{esc(lbl_s)}</text>',
                f'<rect x="{bx:.1f}" y="{cy - bh/2:.1f}" width="{bw:.1f}" height="{bh:.1f}" rx="6" fill="{fill}" stroke="{stroke}" stroke-width="2"/>',
                f'<text x="{val_lbl_x:.1f}" y="{cy + 6:.1f}" text-anchor="{val_anchor}" font-size="17" font-weight="700" class="tabular-nums" fill="{tcol}">{esc(f"{v:g}{unit}")}</text>',
            ])
        if marks or outline:
            parts.append(_svg_consulting.render_bar_annotations(bar_boxes_h, marks=marks, outline=outline))
        parts.append("</svg>")
        return "".join(parts)

    pad_l, pad_r, pad_t, pad_b = 54.0, 36.0, 62.0, 56.0
    pw, ph = width - pad_l - pad_r, height - pad_t - pad_b
    slot_w = pw / n
    bar_w = min(98.0, slot_w * 0.56)
    zero_y = pad_t + (1.0 - (0.0 - v_min) / v_span) * ph
    axis_bottom_y = pad_t + ph
    parts.append(f'<line x1="{pad_l:.1f}" y1="{zero_y:.1f}" x2="{pad_l + pw:.1f}" y2="{zero_y:.1f}" stroke="var(--border-strong)" stroke-width="2"/>')

    centers_x: list[float] = []
    tops_y: list[float] = []
    bar_boxes_v: dict[str, tuple[float, float, float, float]] = {}
    for i, b in enumerate(bar_list):
        cx = pad_l + (i + 0.5) * slot_w
        v = _num(b.get("value"), 0.0)
        val_y = pad_t + (1.0 - (v - v_min) / v_span) * ph
        bh = max(8.0, abs(val_y - zero_y))
        ty = (zero_y - bh) if v >= 0 else zero_y
        centers_x.append(cx)
        tops_y.append(ty)
        lbl_v = str(b.get("label", f"Bar {i + 1}"))
        bar_boxes_v[lbl_v] = (cx - bar_w / 2.0, ty, cx + bar_w / 2.0, ty + bh)
        role = b.get("role", "accent" if i == n - 1 else ("secondary" if i == n - 2 else "muted"))
        if role == "accent":
            fill, stroke, tcol = "var(--accent-soft)", "var(--accent)", "var(--accent)"
        elif role == "secondary":
            fill, stroke, tcol = "var(--accent-sec-soft)", "var(--accent-secondary)", "var(--accent-secondary)"
        elif role == "indigo":
            fill, stroke, tcol = "var(--accent-indigo-soft)", "var(--accent-indigo)", "var(--accent-indigo)"
        else:
            fill, stroke, tcol = "var(--svg-elevated)", "var(--border-strong)", "var(--text-secondary)"

        txt_y = (ty - 10.0) if v >= 0 else (ty + bh + 20.0)
        parts.extend([
            f'<rect x="{cx - bar_w/2:.1f}" y="{ty:.1f}" width="{bar_w:.1f}" height="{bh:.1f}" rx="6" fill="{fill}" stroke="{stroke}" stroke-width="2"/>',
            f'<text x="{cx:.1f}" y="{txt_y:.1f}" text-anchor="middle" font-size="17.5" font-weight="700" class="tabular-nums" fill="{tcol}">{esc(f"{v:g}{unit}")}</text>',
            f'<text x="{cx:.1f}" y="{axis_bottom_y + 28:.1f}" text-anchor="middle" font-size="16" font-weight="500" fill="var(--text-primary)">{esc(b.get("label", f"Bar {i + 1}"))}</text>',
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

    if marks or outline:
        parts.append(_svg_consulting.render_bar_annotations(bar_boxes_v, marks=marks, outline=outline))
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
    cols_list = [c for c in _as_list(columns) if isinstance(c, dict) and _num(c.get("share"), 25.0) > 0.0]
    total_w = sum(_num(c.get("share"), 25.0) for c in cols_list) or 100.0
    col_gap = 6.0
    usable_pw = pw - col_gap * max(0, len(cols_list) - 1)

    parts = [
        f'<svg viewBox="0 0 {width} {height}" class="w-full h-full overflow-visible" role="img" aria-label="不等宽市场份额与利润池矩阵">',
        f'<text x="{pad_l:.1f}" y="22" font-size="15.5" font-weight="600" fill="var(--text-muted)">{esc(y_label)}</text>',
        f'<text x="{pad_l + pw/2:.1f}" y="{height - 8:.1f}" text-anchor="middle" font-size="15.5" font-weight="600" fill="var(--text-muted)">{esc(x_label)}</text>',
    ]
    for y_pct in (0, 50, 100):
        yy = pad_t + (1.0 - y_pct / 100.0) * ph
        parts.append(f'<text x="{pad_l - 10:.1f}" y="{yy + 5:.1f}" text-anchor="end" font-size="15.5" font-weight="400" class="tabular-nums" fill="var(--text-muted)">{y_pct}%</text>')

    cur_x = pad_l
    for col_i, col in enumerate(cols_list):
        c_share = _num(col.get("share"), 25.0)
        cw = (c_share / total_w) * usable_pw
        share_pct = (c_share / total_w) * 100.0
        pct_str = f"{share_pct:.0f}%" if abs(share_pct - round(share_pct)) < 0.05 else f"{share_pct:.1f}%"
        segs = [s for s in _as_list(col.get("segments")) if isinstance(s, dict) and _num(s.get("value"), 50.0) > 0.0]
        seg_vals = [_num(s.get("value"), 50.0) for s in segs]
        seg_total = sum(seg_vals) or 100.0
        n_segs = len(segs)
        seg_gap = 3.0 if n_segs <= 8 else 1.5
        avail_col_h = max(12.0, ph - seg_gap * max(0, n_segs - 1))
        min_sh = min(12.0, avail_col_h / max(1, n_segs))
        raw_heights = [max(min_sh, (sv / seg_total) * avail_col_h) for sv in seg_vals]
        scale_h = min(1.0, avail_col_h / max(1e-6, sum(raw_heights)))
        cur_y = pad_t
        for s_idx, (seg, rsh) in enumerate(zip(segs, raw_heights)):
            sh = rsh * scale_h
            role = seg.get("role", "muted")
            if role == "sweet":
                fill, stroke, tcol = "var(--accent-soft)", "var(--accent)", "var(--accent)"
            elif role == "secondary":
                fill, stroke, tcol = "var(--accent-sec-soft)", "var(--accent-secondary)", "var(--accent-secondary)"
            elif role == "indigo":
                fill, stroke, tcol = "var(--accent-indigo-soft)", "var(--accent-indigo)", "var(--accent-indigo)"
            else:
                fill, stroke, tcol = "var(--svg-elevated)", "var(--border-subtle)", "var(--text-secondary)"

            parts.append(f'<rect x="{cur_x:.1f}" y="{cur_y:.1f}" width="{cw:.1f}" height="{sh:.1f}" rx="5" fill="{fill}" stroke="{stroke}" stroke-width="1.7"/>')
            if cw >= 92.0 and sh >= 36.0:
                parts.append(f'<text x="{cur_x + cw/2:.1f}" y="{cur_y + sh/2 + 5.5:.1f}" text-anchor="middle" font-size="15.5" font-weight="600" fill="{tcol}">{esc(seg.get("label", f"Seg {s_idx + 1}"))}</text>')
            cur_y += sh + seg_gap

        parts.extend([
            f'<text x="{cur_x + cw/2:.1f}" y="{pad_t + ph + 24:.1f}" text-anchor="middle" font-size="16" font-weight="600" fill="var(--text-primary)">{esc(col.get("name", f"Col {col_i + 1}"))}</text>',
            f'<text x="{cur_x + cw/2:.1f}" y="{pad_t - 8:.1f}" text-anchor="middle" font-size="15.5" font-weight="600" class="tabular-nums" fill="var(--accent-secondary)">{pct_str}</text>',
        ])
        cur_x += cw + col_gap

    parts.append("</svg>")
    return "".join(parts)


def horizon_roadmap(
    horizons: Sequence[dict[str, Any]],
    width: int = 1560,
    height: int = 340,
) -> str:
    """Three-Horizon S-Curve Strategic Wave & Milestone Roadmap (with auto-wrap and optional timeframe axis)."""
    uid = short_uid(f"hz-{len(horizons)}")
    hz_list = [h for h in _as_list(horizons) if isinstance(h, dict)]
    n = max(2, len(hz_list))
    has_dates = any(hz.get("date") or hz.get("timeframe") for hz in hz_list)
    pad_x, pad_t, pad_b = 28.0, 16.0, (44.0 if has_dates else 24.0)
    col_w = (width - 2 * pad_x) / n
    base_y = height - pad_b

    parts = [
        f'<svg viewBox="0 0 {width} {height}" class="w-full h-full overflow-visible" role="img" aria-label="三波次战略演进路线图">',
        svg_defs_markers(uid),
        f'<line x1="{pad_x:.1f}" y1="{base_y:.1f}" x2="{width - pad_x:.1f}" y2="{base_y:.1f}" stroke="var(--border-strong)" stroke-width="2" marker-end="url(#arr-acc-{uid})"/>',
    ]

    curve_pts = [(pad_x + 24.0, base_y - 26.0)]
    tones = [("var(--accent-secondary)", "var(--accent-sec-soft)"), ("var(--accent-indigo)", "var(--accent-indigo-soft)"), ("var(--accent)", "var(--accent-soft)")]

    for i, hz in enumerate(hz_list):
        cx0 = pad_x + i * col_w
        cx_mid = cx0 + col_w * 0.5
        col_stroke, col_soft = tones[min(i, len(tones) - 1)]
        if i > 0:
            parts.append(f'<line x1="{cx0:.1f}" y1="{pad_t:.1f}" x2="{cx0:.1f}" y2="{base_y:.1f}" stroke="var(--border-subtle)" stroke-width="1.5" stroke-dasharray="6 5"/>')

        wy = base_y - (26.0 + (i + 1) / n * max(36.0, base_y - (pad_t + 186.0)))
        curve_pts.append((cx_mid, wy))

        card_w = col_w - 36.0
        card_x = cx0 + 18.0
        desc_lines = wrap_svg_lines(hz.get("desc", ""), max_units=max(12.0, (card_w - 40.0) / 16.0), max_lines=2)
        card_h = 132.0 if len(desc_lines) > 1 else 120.0
        parts.extend([
            f'<rect x="{card_x:.1f}" y="{pad_t:.1f}" width="{card_w:.1f}" height="{card_h:.1f}" rx="12" fill="{col_soft if i == n-1 else "var(--svg-elevated)"}" stroke="{col_stroke}" stroke-width="{2.2 if i == n-1 else 1.7}"/>',
            f'<text x="{card_x + 20:.1f}" y="{pad_t + 30:.1f}" font-size="15.5" font-weight="700" class="tabular-nums" fill="{col_stroke}">{esc(hz.get("phase", f"HORIZON 0{i+1}"))}</text>',
            f'<text x="{card_x + 20:.1f}" y="{pad_t + 60:.1f}" font-size="18" font-weight="700" fill="var(--text-primary)">{esc(hz.get("title", f"Horizon {i + 1}"))}</text>',
        ])
        for d_idx, d_ln in enumerate(desc_lines):
            if d_ln:
                parts.append(f'<text x="{card_x + 20:.1f}" y="{pad_t + 90 + d_idx * 22:.1f}" font-size="15.5" font-weight="400" fill="var(--text-secondary)">{esc(d_ln)}</text>')
        if hz.get("kpi"):
            kw = max(120.0, estimate_px_width(hz["kpi"], 15.5) + 28.0)
            badge_y = max(pad_t + card_h + 6.0, wy - 44.0)
            if badge_y + 30.0 > wy - 8.0 and wy + 38.0 < base_y:
                badge_y = wy + 10.0
            parts.extend([
                f'<rect x="{cx_mid - kw/2:.1f}" y="{badge_y:.1f}" width="{kw:.1f}" height="30" rx="15" fill="var(--svg-surface)" stroke="{col_stroke}" stroke-width="1.8"/>',
                f'<text x="{cx_mid:.1f}" y="{badge_y + 20:.1f}" text-anchor="middle" font-size="15.5" font-weight="700" class="tabular-nums" fill="{col_stroke}">{esc(hz["kpi"])}</text>',
            ])
        date_txt = str(hz.get("date") or hz.get("timeframe") or "").strip()
        if date_txt:
            parts.extend([
                f'<line x1="{cx_mid:.1f}" y1="{base_y - 4:.1f}" x2="{cx_mid:.1f}" y2="{base_y + 5:.1f}" stroke="{col_stroke}" stroke-width="2"/>',
                f'<text x="{cx_mid:.1f}" y="{base_y + 26:.1f}" text-anchor="middle" font-size="15.5" font-weight="600" class="tabular-nums" fill="var(--text-secondary)">{esc(date_txt)}</text>',
            ])

    end_y_s = max(pad_t + 24.0, min(curve_pts[-1][1] - 12.0, base_y - 36.0))
    curve_pts.append((width - pad_x - 24.0, end_y_s))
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
    height: int = 360,
) -> str:
    """Enterprise Cross-Role Orthogonal Swimlane DAG with BPMN Gateways, Edge Labels & Loopback Detours."""
    uid = short_uid(f"swim-{len(lanes)}-{len(nodes)}")
    lane_list = _as_list(lanes)
    node_list = [nd for nd in _as_list(nodes) if isinstance(nd, dict)]
    edge_list = [ed for ed in _as_list(edges) if isinstance(ed, dict)]
    n_lanes = max(2, len(lane_list))
    hdr_w = 188.0
    pad_x, pad_y = 16.0, 14.0
    lane_h = (height - 2 * pad_y) / n_lanes
    max_col = max((max(0, int(_num(nd.get("col"), 0))) for nd in node_list), default=3)
    n_cols = max(2, max_col + 1)
    body_w = width - 2 * pad_x - hdr_w
    col_w = body_w / n_cols

    parts = [
        f'<svg viewBox="0 0 {width} {height}" class="w-full h-full overflow-visible" role="img" aria-label="跨角色协同与人工授权泳道图">',
        svg_defs_markers(uid),
    ]

    lane_tones = ["var(--accent-secondary)", "var(--accent)", "var(--accent-indigo)"]
    for li, lname in enumerate(lane_list):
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
    for idx_n, nd in enumerate(node_list):
        li = max(0, min(n_lanes - 1, int(_num(nd.get("lane"), 0))))
        ci = max(0, int(_num(nd.get("col"), 0)))
        cx = pad_x + hdr_w + (ci + 0.5) * col_w
        cy = pad_y + (li + 0.5) * lane_h
        kind = str(nd.get("kind", "step")).lower()
        extra_pad = 44.0 if kind in ("start", "event", "timer") else 34.0
        lbl_str = str(nd.get("label", nd.get("id", f"N{idx_n + 1}")))
        nid_str = str(nd.get("id") or f"n{idx_n}")
        nw = min(col_w * 0.78, max(164.0, estimate_px_width(lbl_str, 16.0) + extra_pad))
        nh = min(lane_h * 0.64, 54.0)
        coords[nid_str] = (cx, cy, nw, nh, kind)

    edge_labels: list[tuple[float, float, str, str]] = []
    for idx_e, ed in enumerate(edge_list):
        src_id, tgt_id = str(ed.get("from", "")), str(ed.get("to", ""))
        if src_id not in coords or tgt_id not in coords:
            continue
        x1, y1, w1, h1, _ = coords[src_id]
        x2, y2, w2, h2, _ = coords[tgt_id]
        is_hero = bool(ed.get("hero", idx_e == len(edge_list) - 1))
        cls_attr = ' class="svg-flow-line"' if is_hero else ""
        stroke = "var(--accent)" if is_hero else "var(--accent-secondary)"
        m_code = "acc" if is_hero else "sec"

        if src_id == tgt_id:
            loop_y = max(10.0, y1 - h1 / 2.0 - 20.0)
            lx_s = x1 + w1 * 0.22
            lx_e = x1 - w1 * 0.22
            d_path = f"M {lx_s:.1f} {y1 - h1/2:.1f} L {lx_s:.1f} {loop_y:.1f} L {lx_e:.1f} {loop_y:.1f} L {lx_e:.1f} {y1 - h1/2 - 4:.1f}"
            mid_x, mid_y = x1, loop_y
        elif x2 < x1 - 4.0:
            bot_cand = max(y1 + h1 / 2.0, y2 + h2 / 2.0) + 20.0
            top_cand = min(y1 - h1 / 2.0, y2 - h2 / 2.0) - 20.0
            if bot_cand <= height - 10.0:
                sy, ty = y1 + h1 / 2.0, y2 + h2 / 2.0 + 4.0
                det_y = bot_cand
                dy_s, dy_t = 1.0, -1.0
            else:
                sy, ty = y1 - h1 / 2.0, y2 - h2 / 2.0 - 4.0
                det_y = max(10.0, top_cand)
                dy_s, dy_t = -1.0, 1.0
            r_det = min(10.0, abs(x1 - x2) * 0.25, abs(det_y - sy) * 0.6)
            d_path = (
                f"M {x1:.1f} {sy:.1f} L {x1:.1f} {det_y - dy_s * r_det:.1f} "
                f"Q {x1:.1f} {det_y:.1f} {x1 - r_det:.1f} {det_y:.1f} "
                f"L {x2 + r_det:.1f} {det_y:.1f} "
                f"Q {x2:.1f} {det_y:.1f} {x2:.1f} {det_y + dy_t * r_det:.1f} L {x2:.1f} {ty:.1f}"
            )
            mid_x, mid_y = (x1 + x2) / 2.0, det_y
        elif abs(y2 - y1) < 4.0:
            sx, sy = x1 + w1 / 2.0, y1
            tx, ty = x2 - w2 / 2.0 - 4.0, y2
            d_path = f"M {sx:.1f} {sy:.1f} L {tx:.1f} {ty:.1f}"
            mid_x, mid_y = (sx + tx) / 2.0, (sy + ty) / 2.0 - 14.0
        elif abs(x2 - x1) < 8.0:
            dy = 1.0 if y2 > y1 else -1.0
            sx, sy = x1, y1 + dy * (h1 / 2.0)
            tx, ty = x2, y2 - dy * (h2 / 2.0 + 4.0)
            d_path = f"M {sx:.1f} {sy:.1f} L {tx:.1f} {ty:.1f}"
            mid_x, mid_y = (sx + tx) / 2.0, (sy + ty) / 2.0
        else:
            sx, sy = x1 + w1 / 2.0, y1
            tx, ty = x2 - w2 / 2.0 - 4.0, y2
            d_path = ortho_elbow_path(sx, sy, tx, ty, r=10.0)
            mid_x, mid_y = (sx + tx) / 2.0, (sy + ty) / 2.0

        parts.append(f'<path d="{d_path}" fill="none" stroke="{stroke}" stroke-width="2.3"{cls_attr} marker-end="url(#arr-{m_code}-{uid})"/>')
        ed_lbl = str(ed.get("label", "")).strip()
        if ed_lbl:
            edge_labels.append((mid_x, max(20.0, min(height - 18.0, mid_y)), ed_lbl, stroke))

    for idx_n, nd in enumerate(node_list):
        nid_str = str(nd.get("id") or f"n{idx_n}")
        lbl_str = str(nd.get("label", nid_str))
        cx, cy, nw, nh, kind = coords[nid_str]
        if kind in ("hitl", "xor", "gateway_xor", "and", "gateway_and", "or", "gateway_or"):
            if kind in ("and", "gateway_and"):
                g_fill, g_stroke = "var(--accent-sec-soft)", "var(--accent-secondary)"
            elif kind in ("or", "gateway_or"):
                g_fill, g_stroke = "var(--accent-soft)", "var(--accent)"
            else:
                g_fill, g_stroke = "var(--accent-indigo-soft)", "var(--accent-indigo)"
            pts = f"{cx:.1f},{cy - nh*0.62:.1f} {cx + nw*0.54:.1f},{cy:.1f} {cx:.1f},{cy + nh*0.62:.1f} {cx - nw*0.54:.1f},{cy:.1f}"
            parts.append(f'<polygon points="{pts}" fill="{g_fill}" stroke="{g_stroke}" stroke-width="2.2"/>')
            # Crisp vector BPMN gateway badge at top diamond vertex for XOR/AND/OR
            if kind in ("xor", "gateway_xor", "and", "gateway_and", "or", "gateway_or"):
                bx, by = cx, cy - nh * 0.62
                parts.append(f'<circle cx="{bx:.1f}" cy="{by:.1f}" r="9" fill="var(--svg-surface)" stroke="{g_stroke}" stroke-width="1.8"/>')
                if kind in ("xor", "gateway_xor"):
                    parts.append(f'<path d="M {bx-3.5:.1f} {by-3.5:.1f} L {bx+3.5:.1f} {by+3.5:.1f} M {bx+3.5:.1f} {by-3.5:.1f} L {bx-3.5:.1f} {by+3.5:.1f}" stroke="{g_stroke}" stroke-width="1.8" stroke-linecap="round"/>')
                elif kind in ("and", "gateway_and"):
                    parts.append(f'<path d="M {bx-4:.1f} {by:.1f} L {bx+4:.1f} {by:.1f} M {bx:.1f} {by-4:.1f} L {bx:.1f} {by+4:.1f}" stroke="{g_stroke}" stroke-width="1.8" stroke-linecap="round"/>')
                else:
                    parts.append(f'<circle cx="{bx:.1f}" cy="{by:.1f}" r="3.6" fill="none" stroke="{g_stroke}" stroke-width="1.8"/>')
            parts.append(f'<text x="{cx:.1f}" y="{cy + 5.5:.1f}" text-anchor="middle" font-size="15.5" font-weight="700" fill="{g_stroke}">{esc(lbl_str)}</text>')
        elif kind == "start":
            parts.extend([
                f'<rect x="{cx - nw/2:.1f}" y="{cy - nh/2:.1f}" width="{nw:.1f}" height="{nh:.1f}" rx="{nh/2:.1f}" fill="var(--accent-soft)" stroke="var(--accent)" stroke-width="2.2"/>',
                f'<circle cx="{cx - nw/2 + 20:.1f}" cy="{cy:.1f}" r="8" fill="var(--accent)"/>',
                f'<text x="{cx + 8:.1f}" y="{cy + 5.5:.1f}" text-anchor="middle" font-size="16" font-weight="700" fill="var(--accent)">{esc(lbl_str)}</text>',
            ])
        elif kind in ("event", "timer"):
            parts.extend([
                f'<rect x="{cx - nw/2:.1f}" y="{cy - nh/2:.1f}" width="{nw:.1f}" height="{nh:.1f}" rx="{nh/2:.1f}" fill="var(--svg-surface)" stroke="var(--accent-secondary)" stroke-width="2"/>',
                f'<rect x="{cx - nw/2 + 4:.1f}" y="{cy - nh/2 + 4:.1f}" width="{nw - 8:.1f}" height="{nh - 8:.1f}" rx="{(nh - 8)/2:.1f}" fill="var(--accent-sec-soft)" stroke="var(--accent-secondary)" stroke-width="1.3"/>',
                f'<text x="{cx:.1f}" y="{cy + 5.5:.1f}" text-anchor="middle" font-size="15.5" font-weight="600" fill="var(--accent-secondary)">{esc(lbl_str)}</text>',
            ])
        elif kind == "subprocess":
            parts.extend([
                f'<rect x="{cx - nw/2:.1f}" y="{cy - nh/2:.1f}" width="{nw:.1f}" height="{nh:.1f}" rx="9" fill="var(--svg-elevated)" stroke="var(--accent-indigo)" stroke-width="2"/>',
                f'<rect x="{cx - nw/2 + 4:.1f}" y="{cy - nh/2 + 4:.1f}" width="{nw - 8:.1f}" height="{nh - 8:.1f}" rx="6" fill="none" stroke="var(--border-subtle)" stroke-width="1.2"/>',
                f'<rect x="{cx + nw/2 - 22:.1f}" y="{cy + nh/2 - 14:.1f}" width="14" height="10" rx="2" fill="var(--svg-surface)" stroke="var(--accent-indigo)" stroke-width="1.2"/>',
                f'<path d="M {cx + nw/2 - 18:.1f} {cy + nh/2 - 9:.1f} H {cx + nw/2 - 12:.1f} M {cx + nw/2 - 15:.1f} {cy + nh/2 - 12:.1f} V {cy + nh/2 - 6:.1f}" stroke="var(--accent-indigo)" stroke-width="1.3"/>',
                f'<text x="{cx:.1f}" y="{cy + 5.0:.1f}" text-anchor="middle" font-size="16" font-weight="600" fill="var(--text-primary)">{esc(lbl_str)}</text>',
            ])
        elif kind == "end":
            parts.extend([
                f'<rect x="{cx - nw/2:.1f}" y="{cy - nh/2:.1f}" width="{nw:.1f}" height="{nh:.1f}" rx="{nh/2:.1f}" fill="var(--accent-soft)" stroke="var(--border-highlight)" stroke-width="3"/>',
                f'<text x="{cx:.1f}" y="{cy + 5.5:.1f}" text-anchor="middle" font-size="16" font-weight="700" fill="var(--accent)">{esc(lbl_str)}</text>',
            ])
        else:
            parts.extend([
                f'<rect x="{cx - nw/2:.1f}" y="{cy - nh/2:.1f}" width="{nw:.1f}" height="{nh:.1f}" rx="9" fill="var(--svg-elevated)" stroke="var(--border-strong)" stroke-width="1.6"/>',
                f'<text x="{cx:.1f}" y="{cy + 5.5:.1f}" text-anchor="middle" font-size="16" font-weight="600" fill="var(--text-primary)">{esc(lbl_str)}</text>',
            ])

    for mx, my, lbl_txt, st_col in edge_labels:
        pw_l = max(58.0, estimate_px_width(lbl_txt, 15.5) + 22.0)
        parts.extend([
            f'<rect x="{mx - pw_l/2:.1f}" y="{my - 13:.1f}" width="{pw_l:.1f}" height="26" rx="13" fill="var(--svg-surface)" stroke="{st_col}" stroke-width="1.5"/>',
            f'<text x="{mx:.1f}" y="{my + 5.5:.1f}" text-anchor="middle" font-size="15.5" font-weight="600" fill="var(--text-primary)">{esc(lbl_txt)}</text>',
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
    b_w = max(24.0, (max(4.0, min(100.0, _num(baseline_pct, 20.0))) / 100.0) * bar_max_w)
    h_w = max(48.0, (max(10.0, min(100.0, _num(hero_pct, 100.0))) / 100.0) * bar_max_w)

    elems = [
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
    ]
    if h_w - b_w > 18.0:
        elems.append(f'<line x1="{bar_x + b_w + 8:.1f}" y1="94" x2="{bar_x + h_w - 8:.1f}" y2="94" stroke="var(--accent)" stroke-width="2" stroke-dasharray="5 4" marker-end="url(#arr-acc-{uid})"/>')
    elems.append("</svg>")
    return "".join(elems)


def deployment_topology(
    zones: Sequence[dict[str, Any]],
    links: Sequence[dict[str, Any]] = (),
    width: int = 1560,
    height: int = 440,
) -> str:
    """Network-Partitioned System Integration & Deployment Topology (DMZ / VPC / HA / DB / Cluster)."""
    uid = short_uid(f"dep-{len(zones)}-{len(links)}")
    z_list = [z for z in _as_list(zones) if isinstance(z, dict)]
    lk_list = [lk for lk in _as_list(links) if isinstance(lk, dict)]
    n_z = max(1, len(z_list))
    pad_x, pad_y = 18.0, 14.0
    zone_gap = 34.0
    weights = [2.0 if len(_as_list(z.get("nodes"))) >= 4 else 1.25 for z in z_list] if z_list else [1.0]
    w_sum = sum(weights) or 1.0
    avail_w = width - 2 * pad_x - zone_gap * max(0, n_z - 1)
    zone_h = height - 2 * pad_y

    parts = [
        f'<svg viewBox="0 0 {width} {height}" class="w-full h-full overflow-visible" role="img" aria-label="系统集成与网络分区部署拓扑图">',
        svg_defs_markers(uid),
    ]

    node_box: dict[str, tuple[float, float, float, float, str, int]] = {}
    zone_bounds: list[tuple[float, float]] = []
    cur_zx = pad_x
    default_roles = ("secondary", "accent", "indigo")

    for zi, z in enumerate(z_list):
        zw = avail_w * (weights[zi] / w_sum)
        zone_bounds.append((cur_zx, cur_zx + zw))
        z_role = str(z.get("role") or default_roles[zi % len(default_roles)])
        z_soft, z_stroke, z_tcol = _role_palette(z_role)
        parts.extend([
            f'<rect x="{cur_zx:.1f}" y="{pad_y:.1f}" width="{zw:.1f}" height="{zone_h:.1f}" rx="14" fill="var(--svg-surface)" stroke="{z_stroke}" stroke-width="1.8" stroke-dasharray="7 5"/>',
            f'<rect x="{cur_zx:.1f}" y="{pad_y:.1f}" width="{zw:.1f}" height="42" rx="14" fill="{z_soft}" stroke="none"/>',
            f'<line x1="{cur_zx:.1f}" y1="{pad_y + 42:.1f}" x2="{cur_zx + zw:.1f}" y2="{pad_y + 42:.1f}" stroke="{z_stroke}" stroke-width="1.4"/>',
            f'<text x="{cur_zx + 16:.1f}" y="{pad_y + 27:.1f}" font-size="16.5" font-weight="700" fill="{z_tcol}">{esc(z.get("title", f"Zone {zi+1}"))}</text>',
        ])
        z_badge = str(z.get("badge", "")).strip()
        if z_badge:
            bw_p = max(72.0, estimate_px_width(z_badge, 15.5) + 20.0)
            bx_p = cur_zx + zw - bw_p - 12.0
            parts.extend([
                f'<rect x="{bx_p:.1f}" y="{pad_y + 8:.1f}" width="{bw_p:.1f}" height="26" rx="13" fill="var(--svg-surface)" stroke="{z_stroke}" stroke-width="1.3"/>',
                f'<text x="{bx_p + bw_p/2:.1f}" y="{pad_y + 26.5:.1f}" text-anchor="middle" font-size="15.5" font-weight="600" fill="{z_tcol}">{esc(z_badge)}</text>',
            ])

        z_nodes = [nd for nd in _as_list(z.get("nodes")) if isinstance(nd, dict)]
        if z_nodes:
            cols = 2 if len(z_nodes) >= 4 else 1
            rows = math.ceil(len(z_nodes) / cols)
            in_x = cur_zx + 16.0
            in_y = pad_y + 56.0
            in_w = zw - 32.0
            in_h = zone_h - 72.0
            c_gap = 16.0
            r_gap = 26.0
            nw = (in_w - c_gap * (cols - 1)) / cols
            nh = min(92.0, (in_h - r_gap * max(0, rows - 1)) / max(1, rows))
            tot_grid_h = rows * nh + max(0, rows - 1) * r_gap
            y_off = in_y + max(0.0, (in_h - tot_grid_h) / 2.0)

            for ni, nd in enumerate(z_nodes):
                rc, cc = divmod(ni, cols)
                nx = in_x + cc * (nw + c_gap)
                ny = y_off + rc * (nh + r_gap)
                n_kind = str(nd.get("kind", "service")).lower()
                n_role = str(nd.get("role") or z_role)
                n_soft, n_stroke, n_tcol = _role_palette(n_role)
                nid = str(nd.get("id") or f"z{zi}-n{ni}")
                node_box[nid] = (nx, ny, nw, nh, n_role, zi)

                if n_kind == "cluster":
                    parts.append(f'<rect x="{nx + 5:.1f}" y="{ny - 5:.1f}" width="{nw:.1f}" height="{nh:.1f}" rx="9" fill="var(--svg-card)" stroke="var(--border-strong)" stroke-width="1.2"/>')
                parts.append(f'<rect x="{nx:.1f}" y="{ny:.1f}" width="{nw:.1f}" height="{nh:.1f}" rx="9" fill="var(--svg-elevated)" stroke="{n_stroke}" stroke-width="1.8"/>')
                if n_kind == "db":
                    parts.append(f'<path d="M {nx:.1f} {ny + 11:.1f} Q {nx + nw/2:.1f} {ny + 19:.1f} {nx + nw:.1f} {ny + 11:.1f}" fill="none" stroke="{n_stroke}" stroke-width="1.6"/>')
                elif n_kind == "gateway":
                    parts.append(f'<rect x="{nx:.1f}" y="{ny:.1f}" width="6" height="{nh:.1f}" rx="3" fill="{n_stroke}"/>')

                ha_txt = str(nd.get("ha", "")).strip()
                sub_txt = str(nd.get("sub", "")).strip()
                lbl_lines = wrap_svg_lines(str(nd.get("label", nid)), max_units=max(6.5, (nw - (88.0 if ha_txt else 28.0)) / 16.0), max_lines=2)
                has_sub = bool(sub_txt)
                base_ty = ny + (nh / 2.0 - 6.0 if has_sub else nh / 2.0 + 5.5) - (8.0 if len(lbl_lines) > 1 else 0.0)
                text_x = nx + nw / 2.0
                for li_n, ln_n in enumerate(lbl_lines):
                    parts.append(f'<text x="{text_x:.1f}" y="{base_ty + li_n * 19.0:.1f}" text-anchor="middle" font-size="16" font-weight="700" fill="var(--text-primary)">{esc(ln_n)}</text>')
                if has_sub:
                    sub_y = min(ny + nh - 10.0, base_ty + len(lbl_lines) * 19.0 + 3.0)
                    parts.append(f'<text x="{text_x:.1f}" y="{sub_y:.1f}" text-anchor="middle" font-size="15.5" font-weight="400" fill="var(--text-secondary)">{esc(sub_txt)}</text>')
                if ha_txt:
                    hw_p = max(54.0, estimate_px_width(ha_txt, 15.5) + 14.0)
                    hx_p = nx + nw - hw_p - 6.0
                    hy_p = ny + 6.0
                    parts.extend([
                        f'<rect x="{hx_p:.1f}" y="{hy_p:.1f}" width="{hw_p:.1f}" height="22" rx="11" fill="{n_soft}" stroke="{n_stroke}" stroke-width="1.1"/>',
                        f'<text x="{hx_p + hw_p/2:.1f}" y="{hy_p + 16.5:.1f}" text-anchor="middle" font-size="15.5" font-weight="600" fill="{n_tcol}">{esc(ha_txt)}</text>',
                    ])

        cur_zx += zw + zone_gap

    def _overlaps_any_node(cx_p: float, cy_p: float, pw_p: float, ph_p: float = 28.0) -> bool:
        l, r, t, b = cx_p - pw_p / 2.0 - 6.0, cx_p + pw_p / 2.0 + 6.0, cy_p - ph_p / 2.0 - 4.0, cy_p + ph_p / 2.0 + 4.0
        for nx, ny, nw, nh, _, _ in node_box.values():
            if r > nx and l < nx + nw and b > ny and t < ny + nh:
                return True
        return False

    def _seg_hits_other_node(y_line: float, x_a: float, x_b: float, skip_ids: set[str]) -> bool:
        lx, rx = min(x_a, x_b), max(x_a, x_b)
        for nid_o, (nx, ny, nw, nh, _, _) in node_box.items():
            if nid_o in skip_ids:
                continue
            if rx > nx + 4.0 and lx < nx + nw - 4.0 and ny - 4.0 <= y_line <= ny + nh + 4.0:
                return True
        return False

    link_labels: list[tuple[float, float, str, str]] = []
    hero_used = False
    for idx_lk, lk in enumerate(lk_list):
        sid, tid = str(lk.get("from", "")), str(lk.get("to", ""))
        if sid not in node_box or tid not in node_box:
            continue
        sx, sy, sw, sh, _, s_zi = node_box[sid]
        tx, ty, tw, th, _, t_zi = node_box[tid]
        scx, scy = sx + sw / 2.0, sy + sh / 2.0
        tcx, tcy = tx + tw / 2.0, ty + th / 2.0
        is_hero = bool(lk.get("hero", False)) and not hero_used
        if is_hero:
            hero_used = True
        stroke = "var(--accent)" if is_hero else "var(--accent-secondary)"
        m_code = "acc" if is_hero else "sec"
        dash_attr = ' stroke-dasharray="6 4"' if lk.get("dashed") and not is_hero else ""
        cls_attr = ' class="svg-flow-line"' if is_hero else ""
        bi_attr = f' marker-start="url(#arr-{m_code}-{uid})"' if lk.get("bidirectional") else ""

        if abs(tcx - scx) >= 24.0:
            if tcx > scx:
                px1, py1 = sx + sw, scy
                px2, py2 = tx - 4.0, tcy
            else:
                px1, py1 = sx, scy
                px2, py2 = tx + tw + 4.0, tcy
            # If direct elbow passes over a sibling node, route vertically into the clear row-gutter channel
            if _seg_hits_other_node(py1, px1, (px1 + px2) / 2.0, {sid, tid}) or _seg_hits_other_node(py2, (px1 + px2) / 2.0, px2, {sid, tid}):
                ch_y = (pad_y + zone_h - 14.0) if (sy + sh / 2.0 > pad_y + zone_h * 0.55) else (pad_y + 56.0 + (zone_h - 72.0) * 0.5)
                exit_x = (sx + sw + 10.0) if tcx > scx else (sx - 10.0)
                enter_x = (tx - 12.0) if tcx > scx else (tx + tw + 12.0)
                if t_zi != s_zi:
                    if tcx > scx and t_zi > 0 and t_zi < len(zone_bounds):
                        enter_x = (zone_bounds[t_zi - 1][1] + zone_bounds[t_zi][0]) / 2.0
                    elif tcx < scx and t_zi + 1 < len(zone_bounds):
                        enter_x = (zone_bounds[t_zi][1] + zone_bounds[t_zi + 1][0]) / 2.0
                d_path = (
                    f"M {px1:.1f} {py1:.1f} L {exit_x:.1f} {py1:.1f} "
                    f"L {exit_x:.1f} {ch_y:.1f} L {enter_x:.1f} {ch_y:.1f} "
                    f"L {enter_x:.1f} {py2:.1f} L {px2:.1f} {py2:.1f}"
                )
                mx, my = (exit_x + enter_x) / 2.0, ch_y
            else:
                d_path = ortho_elbow_path(px1, py1, px2, py2, r=10.0)
                mx, my = (px1 + px2) / 2.0, (py1 + py2) / 2.0
        else:
            dy = 1.0 if tcy >= scy else -1.0
            px1, py1 = scx, sy + (sh if dy > 0 else 0.0)
            px2, py2 = tcx, ty + (0.0 if dy > 0 else th) - dy * 4.0
            d_path = f"M {px1:.1f} {py1:.1f} L {px2:.1f} {py2:.1f}"
            mx, my = (px1 + px2) / 2.0, (py1 + py2) / 2.0

        parts.append(
            f'<path d="{d_path}" fill="none" stroke="{stroke}" stroke-width="2.2"{dash_attr}{cls_attr}'
            f'{bi_attr} marker-end="url(#arr-{m_code}-{uid})"/>'
        )
        lbl_txt = str(lk.get("label", "")).strip()
        if lbl_txt:
            pw_est = max(68.0, estimate_px_width(lbl_txt, 15.5) + 22.0)
            cand_x, cand_y = mx, max(22.0, min(height - 18.0, my))
            if _overlaps_any_node(cand_x, cand_y, pw_est):
                # Snap to nearest inter-zone gutter if cross-zone
                gutter_cands = []
                for gi in range(len(zone_bounds) - 1):
                    gx_mid = (zone_bounds[gi][1] + zone_bounds[gi + 1][0]) / 2.0
                    gutter_cands.append(gx_mid)
                if gutter_cands:
                    cand_x = min(gutter_cands, key=lambda gx: abs(gx - mx))
                    cand_y = py2 if abs(cand_x - px2) < abs(cand_x - px1) else py1
            link_labels.append((cand_x, max(22.0, min(height - 18.0, cand_y)), lbl_txt, stroke))

    for mx, my, lbl_txt, st_col in link_labels:
        pw_l = max(68.0, estimate_px_width(lbl_txt, 15.5) + 22.0)
        parts.extend([
            f'<rect x="{mx - pw_l/2:.1f}" y="{my - 13:.1f}" width="{pw_l:.1f}" height="26" rx="13" fill="var(--svg-surface)" stroke="{st_col}" stroke-width="1.4"/>',
            f'<text x="{mx:.1f}" y="{my + 5.5:.1f}" text-anchor="middle" font-size="15.5" font-weight="600" fill="var(--text-primary)">{esc(lbl_txt)}</text>',
        ])

    parts.append("</svg>")
    return "".join(parts)


def pyramid_hierarchy(
    tiers: Sequence[dict[str, Any]],
    callout_header: str = "层级核心机制与治理抓手",
    width: int = 940,
    height: int = 410,
) -> str:
    """Geometric Multi-Tier Strategy Pyramid with Anti-Clipping Apex Callout Pins."""
    uid = short_uid(f"pyr-{len(tiers)}-{callout_header}")
    tier_list = [t for t in _as_list(tiers) if isinstance(t, dict)] or [{"label": "顶层战略北极星", "desc": "核心价值定位", "role": "accent"}]
    n = len(tier_list)
    pyr_left = 18.0
    pyr_w = width * 0.51
    pyr_cx = pyr_left + pyr_w / 2.0
    call_x = pyr_left + pyr_w + 36.0
    call_w = width - call_x - 16.0
    top_y = 48.0
    bot_y = height - 16.0
    gap = 7.0 if n <= 6 else 4.0
    total_h = bot_y - top_y
    tier_h = (total_h - gap * max(0, n - 1)) / max(1, n)

    parts = [
        f'<svg viewBox="0 0 {width} {height}" class="w-full h-full overflow-visible" role="img" aria-label="战略金字塔层级图">',
        svg_defs_markers(uid, include_rose=True),
        f'<text x="{call_x:.1f}" y="26" font-size="16" font-weight="700" fill="var(--text-muted)">{esc(callout_header)}</text>',
        f'<line x1="{call_x:.1f}" y1="36" x2="{width - 16:.1f}" y2="36" stroke="var(--border-subtle)" stroke-width="1.4"/>',
    ]

    default_roles = ("accent", "indigo", "secondary", "muted")
    for idx, t in enumerate(tier_list):
        y0 = top_y + idx * (tier_h + gap)
        y1 = y0 + tier_h
        frac0 = (y0 - top_y) / max(1.0, total_h)
        frac1 = (y1 - top_y) / max(1.0, total_h)
        hw0 = (pyr_w / 2.0) * frac0
        hw1 = (pyr_w / 2.0) * frac1

        role = str(t.get("role") or default_roles[min(idx, len(default_roles) - 1)])
        fill, stroke, tcol = _role_palette(role)
        dot_code = _role_marker_code(role)
        pts = f"{pyr_cx - hw0:.1f},{y0:.1f} {pyr_cx + hw0:.1f},{y0:.1f} {pyr_cx + hw1:.1f},{y1:.1f} {pyr_cx - hw1:.1f},{y1:.1f}"
        parts.append(f'<polygon points="{pts}" fill="{fill}" stroke="{stroke}" stroke-width="2"/>')

        mid_y = (y0 + y1) / 2.0
        avail_inner_w = max(0.0, (hw0 + hw1) - 24.0)
        lbl = str(t.get("label", f"Tier {idx + 1}"))
        metric = str(t.get("metric", "")).strip()
        lbl_w = estimate_px_width(lbl, 16.0)
        if lbl_w <= avail_inner_w and tier_h >= 24.0:
            ty_in = y0 + tier_h * (0.64 if idx == 0 else 0.52) + 5.0
            parts.append(f'<text x="{pyr_cx:.1f}" y="{ty_in:.1f}" text-anchor="middle" font-size="16" font-weight="700" fill="var(--text-primary)">{esc(lbl)}</text>')
        elif metric and estimate_px_width(metric, 15.5) <= avail_inner_w and tier_h >= 22.0:
            parts.append(f'<text x="{pyr_cx:.1f}" y="{y0 + tier_h * 0.66 + 4.0:.1f}" text-anchor="middle" font-size="15.5" font-weight="700" fill="{tcol}">{esc(metric)}</text>')

        right_edge_x = pyr_cx + (hw0 + hw1) / 2.0
        parts.append(
            f'<line x1="{right_edge_x + 2:.1f}" y1="{mid_y:.1f}" x2="{call_x - 10:.1f}" y2="{mid_y:.1f}" '
            f'stroke="{stroke}" stroke-width="1.8" marker-start="url(#dot-{dot_code}-{uid})"/>'
        )

        desc = str(t.get("desc", "")).strip()
        max_desc_lines = 2 if tier_h >= 62.0 else (1 if tier_h >= 40.0 else 0)
        desc_lines = wrap_svg_lines(desc, max_units=max(10.0, (call_w - 20.0) / 15.5), max_lines=max_desc_lines) if (desc and max_desc_lines > 0) else []
        title_line = f"{lbl} · {metric}" if metric else lbl
        if not desc_lines and desc and max_desc_lines == 0:
            title_line = f"{title_line} — {desc}"
            title_line = wrap_svg_lines(title_line, max_units=max(12.0, (call_w - 12.0) / 16.5), max_lines=1)[0]
        t_y = mid_y - (10.0 if len(desc_lines) >= 2 else (4.0 if desc_lines else -5.5))
        parts.append(f'<text x="{call_x:.1f}" y="{t_y:.1f}" font-size="16.5" font-weight="700" fill="{tcol}">{esc(title_line)}</text>')
        for dl_i, dl_txt in enumerate(desc_lines):
            dy_txt = min(height - 6.0, t_y + 22.0 + dl_i * 20.0)
            parts.append(f'<text x="{call_x:.1f}" y="{dy_txt:.1f}" font-size="15.5" font-weight="400" fill="var(--text-secondary)">{esc(dl_txt)}</text>')

    parts.append("</svg>")
    return "".join(parts)


def mind_map_radial(
    root: str,
    branches: Sequence[dict[str, Any]],
    root_sub: str = "",
    layout: str = "balanced",
    width: int = 1560,
    height: int = 440,
) -> str:
    """Multi-Level Organic Cubic-Bezier Mind Map (Balanced Bilateral or Right-Fanning)."""
    uid = short_uid(f"mm-{root}-{len(branches)}")
    b_list = [b for b in _as_list(branches) if isinstance(b, dict)]
    is_balanced = str(layout).lower() == "balanced" and len(b_list) >= 2
    root_w = min(280.0, max(196.0, max(estimate_px_width(root, 18.0), estimate_px_width(root_sub, 15.5)) + 48.0))
    root_h = 84.0 if root_sub else 62.0
    root_cx = width / 2.0 if is_balanced else 36.0 + root_w / 2.0
    root_cy = height / 2.0

    left_b: list[dict[str, Any]] = []
    right_b: list[dict[str, Any]] = []
    for idx, br in enumerate(b_list):
        if not is_balanced:
            right_b.append(br)
            continue
        side = str(br.get("side", "")).lower()
        if side == "left":
            left_b.append(br)
        elif side == "right":
            right_b.append(br)
        elif idx % 2 == 1:
            left_b.append(br)
        else:
            right_b.append(br)

    parts = [
        f'<svg viewBox="0 0 {width} {height}" class="w-full h-full overflow-visible" role="img" aria-label="多级发散思维导图">',
    ]

    default_roles = ("accent", "secondary", "indigo")
    pad_y = 20.0
    usable_h = height - 2 * pad_y

    def _child_label(ch: Any) -> str:
        if not isinstance(ch, dict):
            return str(ch)
        lbl = str(ch.get("label") or ch.get("title") or ch.get("name") or "")
        sub_c = _as_list(ch.get("children"))
        if sub_c:
            sub_lbls = [str(sc.get("label") or sc.get("title") or sc) if isinstance(sc, dict) else str(sc) for sc in sub_c[:2]]
            tail = f" ({' · '.join(sub_lbls)}{'…' if len(sub_c) > 2 else ''})"
            return f"{lbl}{tail}".strip()
        return lbl

    def _render_side(side_branches: list[dict[str, Any]], direction: int, role_offset: int) -> None:
        if not side_branches:
            return
        weights = [max(1, len(_as_list(br.get("children")))) for br in side_branches]
        w_sum = sum(weights) or 1
        cur_y = pad_y
        l1_cx = root_cx + direction * (250.0 if is_balanced else 340.0)
        l2_x = l1_cx + direction * (215.0 if is_balanced else 310.0)
        root_edge_x = root_cx + direction * (root_w / 2.0)

        for bi, br in enumerate(side_branches):
            band_h = usable_h * (weights[bi] / w_sum)
            b_cy = cur_y + band_h / 2.0
            role = str(br.get("role") or default_roles[(bi + role_offset) % len(default_roles)])
            fill, stroke, tcol = _role_palette(role)
            title_txt = str(br.get("title", f"分支 {bi+1}"))
            pw = min(230.0, max(142.0, estimate_px_width(title_txt, 16.5) + 34.0))
            ph = 44.0
            px = l1_cx - pw / 2.0
            py = b_cy - ph / 2.0
            l1_in_x = l1_cx - direction * (pw / 2.0)
            l1_out_x = l1_cx + direction * (pw / 2.0)

            mx1 = (root_edge_x + l1_in_x) / 2.0
            parts.append(
                f'<path d="M {root_edge_x:.1f} {root_cy:.1f} C {mx1:.1f} {root_cy:.1f}, {mx1:.1f} {b_cy:.1f}, {l1_in_x:.1f} {b_cy:.1f}" '
                f'fill="none" stroke="{stroke}" stroke-width="2.6"/>'
            )

            children = _as_list(br.get("children"))
            if children:
                n_ch = len(children)
                ch_step = max(14.0, min(38.0, (band_h - 12.0) / max(1, n_ch)))
                ch_top = b_cy - (ch_step * (n_ch - 1)) / 2.0
                for ci, ch in enumerate(children):
                    ch_lbl = _child_label(ch)
                    cy_leaf = max(22.0, min(height - 16.0, ch_top + ci * ch_step))
                    mx2 = (l1_out_x + l2_x) / 2.0
                    parts.extend([
                        f'<path d="M {l1_out_x:.1f} {b_cy:.1f} C {mx2:.1f} {b_cy:.1f}, {mx2:.1f} {cy_leaf:.1f}, {l2_x:.1f} {cy_leaf:.1f}" fill="none" stroke="{stroke}" stroke-width="1.6"/>',
                        f'<circle cx="{l2_x:.1f}" cy="{cy_leaf:.1f}" r="4.5" fill="{stroke}"/>',
                        f'<text x="{l2_x + direction * 12:.1f}" y="{cy_leaf + 5.5:.1f}" text-anchor="{"start" if direction > 0 else "end"}" font-size="15.5" font-weight="500" fill="var(--text-primary)">{esc(ch_lbl)}</text>',
                    ])

            parts.extend([
                f'<rect x="{px:.1f}" y="{py:.1f}" width="{pw:.1f}" height="{ph:.1f}" rx="12" fill="{fill}" stroke="{stroke}" stroke-width="2"/>',
                f'<text x="{l1_cx:.1f}" y="{b_cy + 5.5:.1f}" text-anchor="middle" font-size="16.5" font-weight="700" fill="{tcol}">{esc(title_txt)}</text>',
            ])
            cur_y += band_h

    _render_side(right_b, 1, 0)
    _render_side(left_b, -1, len(right_b))

    parts.extend([
        f'<rect x="{root_cx - root_w/2:.1f}" y="{root_cy - root_h/2:.1f}" width="{root_w:.1f}" height="{root_h:.1f}" rx="18" fill="var(--accent-soft)" stroke="var(--border-highlight)" stroke-width="2.6"/>',
        f'<text x="{root_cx:.1f}" y="{root_cy - (6 if root_sub else -6):.1f}" text-anchor="middle" font-size="18.5" font-weight="700" fill="var(--accent)">{esc(root)}</text>',
    ])
    if root_sub:
        parts.append(f'<text x="{root_cx:.1f}" y="{root_cy + 20:.1f}" text-anchor="middle" font-size="15.5" font-weight="500" fill="var(--text-primary)">{esc(root_sub)}</text>')

    parts.append("</svg>")
    return "".join(parts)


def er_schema(
    entities: Sequence[dict[str, Any]],
    relations: Sequence[dict[str, Any]] = (),
    width: int = 1560,
    height: int = 440,
) -> str:
    """Data Model & Entity-Relationship Diagram with PK/FK Badges and Crow's Foot Cardinality."""
    uid = short_uid(f"er-{len(entities)}-{len(relations)}")
    e_list = [e for e in _as_list(entities) if isinstance(e, dict)]
    rel_list = [r for r in _as_list(relations) if isinstance(r, dict)]
    n_e = max(1, len(e_list))
    has_explicit = any("col" in e or "row" in e for e in e_list)
    if has_explicit:
        max_c = max(1, max((max(0, int(_num(e.get("col"), 0))) for e in e_list), default=0) + 1)
        max_r = max(1, max((max(0, int(_num(e.get("row"), 0))) for e in e_list), default=0) + 1)
    else:
        max_r = 1 if n_e <= 4 else 2
        max_c = math.ceil(n_e / max_r)

    pad_x, pad_y = 20.0, 14.0
    max_rel_lbl_w = max(
        (estimate_px_width(str(r.get("label") or r.get("cardinality") or ""), 15.5) + 28.0 for r in rel_list),
        default=58.0,
    )
    gap_x = max(72.0, min(148.0, max_rel_lbl_w + 18.0)) if max_c <= 4 else 48.0
    gap_y = 40.0
    card_w = min(350.0, (width - 2 * pad_x - gap_x * max(0, max_c - 1)) / max(1, max_c))
    total_grid_w = max_c * card_w + max(0, max_c - 1) * gap_x
    start_x = (width - total_grid_w) / 2.0
    slot_h = (height - 2 * pad_y - gap_y * max(0, max_r - 1)) / max(1, max_r)

    parts = [
        f'<svg viewBox="0 0 {width} {height}" class="w-full h-full overflow-visible" role="img" aria-label="数据模型与实体关系 ER 图">',
        svg_defs_er_markers(uid),
    ]

    e_box: dict[str, tuple[float, float, float, float, int, int]] = {}
    default_roles = ("accent", "secondary", "indigo", "muted")

    for idx, ent in enumerate(e_list):
        if has_explicit:
            ci = max(0, int(_num(ent.get("col"), idx % max_c)))
            ri = max(0, int(_num(ent.get("row"), idx // max_c)))
        else:
            ri, ci = divmod(idx, max_c)
        all_fields = _as_list(ent.get("fields"))
        hdr_h = 38.0
        max_fit = max(1, min(6, int((slot_h - hdr_h - 10.0) // 23.0)))
        if len(all_fields) > max_fit and max_fit >= 2:
            fields = list(all_fields[: max_fit - 1]) + [f"... (+{len(all_fields) - (max_fit - 1)})"]
        else:
            fields = list(all_fields[:max_fit])
        row_h = min(28.0, max(23.0, (slot_h - hdr_h - 10.0) / max(1, len(fields))))
        card_h = min(slot_h, hdr_h + max(1, len(fields)) * row_h + 8.0)
        ex = start_x + ci * (card_w + gap_x)
        ey = pad_y + ri * (slot_h + gap_y) + (slot_h - card_h) / 2.0
        eid = str(ent.get("id") or f"ent-{idx}")
        e_box[eid] = (ex, ey, card_w, card_h, ci, ri)

        role = str(ent.get("role") or default_roles[idx % len(default_roles)])
        fill, stroke, tcol = _role_palette(role)
        parts.extend([
            f'<rect x="{ex:.1f}" y="{ey:.1f}" width="{card_w:.1f}" height="{card_h:.1f}" rx="10" fill="var(--svg-surface)" stroke="{stroke}" stroke-width="2"/>',
            f'<rect x="{ex:.1f}" y="{ey:.1f}" width="{card_w:.1f}" height="{hdr_h:.1f}" rx="10" fill="{fill}" stroke="none"/>',
            f'<line x1="{ex:.1f}" y1="{ey + hdr_h:.1f}" x2="{ex + card_w:.1f}" y2="{ey + hdr_h:.1f}" stroke="{stroke}" stroke-width="1.5"/>',
            f'<text x="{ex + 14:.1f}" y="{ey + 25:.1f}" font-size="16.5" font-weight="700" fill="{tcol}">{esc(ent.get("name", eid))}</text>',
        ])

        for fi, fld in enumerate(fields):
            fy = ey + hdr_h + 4.0 + fi * row_h
            if fi > 0:
                parts.append(f'<line x1="{ex + 10:.1f}" y1="{fy:.1f}" x2="{ex + card_w - 10:.1f}" y2="{fy:.1f}" stroke="var(--border-subtle)" stroke-width="1"/>')
            if isinstance(fld, dict):
                fname = str(fld.get("name", ""))
                ftype = str(fld.get("type", ""))
                fkey = str(fld.get("key", "")).upper()
            else:
                fname, ftype, fkey = str(fld), "", ""
            text_x = ex + 14.0
            if fkey:
                k_col = "var(--accent)" if fkey == "PK" else "var(--accent-indigo)"
                k_bg = "var(--accent-soft)" if fkey == "PK" else "var(--accent-indigo-soft)"
                parts.extend([
                    f'<rect x="{text_x:.1f}" y="{fy + 3:.1f}" width="32" height="{row_h - 6:.1f}" rx="4" fill="{k_bg}" stroke="{k_col}" stroke-width="1"/>',
                    f'<text x="{text_x + 16:.1f}" y="{fy + row_h/2 + 5:.1f}" text-anchor="middle" font-size="15.5" font-weight="700" fill="{k_col}">{esc(fkey)}</text>',
                ])
                text_x += 40.0
            parts.append(f'<text x="{text_x:.1f}" y="{fy + row_h/2 + 5:.1f}" font-size="15.5" font-weight="500" fill="var(--text-primary)">{esc(fname)}</text>')
            if ftype:
                parts.append(f'<text x="{ex + card_w - 12:.1f}" y="{fy + row_h/2 + 5:.1f}" text-anchor="end" font-size="15.5" font-weight="400" fill="var(--text-muted)">{esc(ftype)}</text>')

    def _card_markers(card_str: str, code: str) -> tuple[str, str]:
        c = str(card_str or "1:N").upper().replace(" ", "")
        parts_c = c.split(":", 1) if ":" in c else ["1", "N"]
        def _pick(sym: str) -> str:
            if "0" in sym and any(k in sym for k in ("N", "M", "*")):
                return f"url(#er-zero-many-{code}-{uid})"
            if "0" in sym:
                return f"url(#er-zero-one-{code}-{uid})"
            if any(k in sym for k in ("N", "M", "*")):
                return f"url(#er-many-{code}-{uid})"
            return f"url(#er-one-{code}-{uid})"
        return _pick(parts_c[0]), _pick(parts_c[1])

    rel_labels: list[tuple[float, float, str, str]] = []
    for ri_rel, rel in enumerate(rel_list):
        sid, tid = str(rel.get("from", "")), str(rel.get("to", ""))
        if sid not in e_box or tid not in e_box:
            continue
        sx, sy, sw, sh, sc, sr = e_box[sid]
        tx, ty, tw, th, tc, tr = e_box[tid]
        is_acc = ri_rel == 0
        m_code = "acc" if is_acc else "sec"
        stroke = "var(--accent)" if is_acc else "var(--accent-secondary)"
        m_start, m_end = _card_markers(rel.get("cardinality", "1:N"), m_code)

        if sid == tid:
            loop_out = sx + sw + 28.0
            y_a, y_b = sy + sh * 0.34, sy + sh * 0.68
            d_path = f"M {sx + sw:.1f} {y_a:.1f} L {loop_out:.1f} {y_a:.1f} L {loop_out:.1f} {y_b:.1f} L {sx + sw:.1f} {y_b:.1f}"
            mx, my = loop_out, (y_a + y_b) / 2.0
        elif sc != tc:
            if tc > sc:
                px1, py1, px2, py2 = sx + sw, sy + sh / 2.0, tx, ty + th / 2.0
            else:
                px1, py1, px2, py2 = sx, sy + sh / 2.0, tx + tw, ty + th / 2.0
            d_path = ortho_elbow_path(px1, py1, px2, py2, r=10.0)
            mx, my = (px1 + px2) / 2.0, (py1 + py2) / 2.0
        else:
            dy = 1.0 if tr >= sr else -1.0
            px1, py1 = sx + sw / 2.0, sy + (sh if dy > 0 else 0.0)
            px2, py2 = tx + tw / 2.0, ty + (0.0 if dy > 0 else th)
            d_path = f"M {px1:.1f} {py1:.1f} L {px2:.1f} {py2:.1f}"
            mx, my = (px1 + px2) / 2.0, (py1 + py2) / 2.0

        parts.append(
            f'<path d="{d_path}" fill="none" stroke="{stroke}" stroke-width="2.2" '
            f'marker-start="{m_start}" marker-end="{m_end}"/>'
        )
        lbl = str(rel.get("label") or rel.get("cardinality") or "").strip()
        if lbl:
            pw_est = max(54.0, estimate_px_width(lbl, 15.5) + 20.0)
            y_lbl = (my - 20.0) if (sc != tc and pw_est + 14.0 > gap_x) else my
            rel_labels.append((mx, max(22.0, min(height - 18.0, y_lbl)), lbl, stroke))

    for mx, my, lbl, st_col in rel_labels:
        pw_l = max(54.0, estimate_px_width(lbl, 15.5) + 20.0)
        parts.extend([
            f'<rect x="{mx - pw_l/2:.1f}" y="{my - 13:.1f}" width="{pw_l:.1f}" height="26" rx="13" fill="var(--svg-surface)" stroke="{st_col}" stroke-width="1.4"/>',
            f'<text x="{mx:.1f}" y="{my + 5.5:.1f}" text-anchor="middle" font-size="15.5" font-weight="600" fill="{st_col}">{esc(lbl)}</text>',
        ])

    parts.append("</svg>")
    return "".join(parts)


def sequence_diagram(
    participants: Sequence[dict[str, Any] | str],
    messages: Sequence[dict[str, Any]],
    fragments: Sequence[dict[str, Any]] = (),
    width: int = 1560,
    height: int = 450,
) -> str:
    """UML Sequence Diagram with Lifelines, Sync/Async/Return/Self Arrows, Activations & Alt/Loop Fragments."""
    uid = short_uid(f"seq-{len(participants)}-{len(messages)}")
    p_norms: list[dict[str, str]] = []
    default_roles = ("secondary", "accent", "indigo", "muted")
    p_list = _as_list(participants)
    m_list = [m for m in _as_list(messages) if isinstance(m, dict)]
    f_list = [f for f in _as_list(fragments) if isinstance(f, dict)]
    for idx, p in enumerate(p_list):
        if isinstance(p, dict):
            p_norms.append({
                "id": str(p.get("id") or p.get("label") or f"p{idx}"),
                "label": str(p.get("label") or p.get("id") or f"Actor {idx+1}"),
                "role": str(p.get("role") or default_roles[idx % len(default_roles)]),
            })
        else:
            p_norms.append({"id": str(p), "label": str(p), "role": default_roles[idx % len(default_roles)]})

    if not p_norms:
        p_norms = [{"id": "client", "label": "发起端", "role": "secondary"}, {"id": "server", "label": "服务端", "role": "accent"}]

    n_p = len(p_norms)
    pad_x = 34.0
    box_h = 44.0
    top_y = 14.0
    bot_box_y = height - box_h - 14.0
    life_top = top_y + box_h
    life_bot = bot_box_y
    slot_w = (width - 2 * pad_x) / n_p
    box_w = min(230.0, slot_w * 0.78)

    id_to_x: dict[str, float] = {}
    for idx, p in enumerate(p_norms):
        cx = pad_x + (idx + 0.5) * slot_w
        id_to_x[p["id"]] = cx
        id_to_x[str(idx)] = cx

    n_m = max(1, len(m_list))
    msg_top = life_top + 42.0
    msg_bot = life_bot - 22.0
    step_h = (msg_bot - msg_top) / max(1, n_m - 1) if n_m > 1 else 0.0

    def _msg_y(step_idx: int) -> float:
        return (msg_top + msg_bot) / 2.0 if n_m == 1 else msg_top + step_idx * step_h

    parts = [
        f'<svg viewBox="0 0 {width} {height}" class="w-full h-full overflow-visible" role="img" aria-label="系统交互时序图">',
        svg_defs_markers(uid),
    ]

    # 1. Lifelines behind fragments & messages
    for idx, p in enumerate(p_norms):
        cx = pad_x + (idx + 0.5) * slot_w
        parts.append(f'<line x1="{cx:.1f}" y1="{life_top:.1f}" x2="{cx:.1f}" y2="{life_bot:.1f}" stroke="var(--border-strong)" stroke-width="1.8" stroke-dasharray="6 5"/>')

    # 2. Combined Fragments (alt / loop / opt / par)
    for frag in f_list:
        s_i = max(0, min(n_m - 1, int(_num(frag.get("start_step"), 0))))
        e_i = max(s_i, min(n_m - 1, int(_num(frag.get("end_step"), n_m - 1))))
        tab_h = 24.0 if (n_m >= 7 and step_h < 46.0) else 28.0
        fy0 = _msg_y(s_i) - (tab_h + 10.0)
        if s_i > 0:
            fy0 = max(_msg_y(s_i - 1) + 8.0, fy0)
        fy1 = _msg_y(e_i) + 18.0
        fx0 = pad_x + 8.0
        fw = width - 2 * (pad_x + 8.0)
        fkind = str(frag.get("kind", "alt")).lower()
        flbl = str(frag.get("label", "")).strip()
        tab_w = max(62.0, estimate_px_width(fkind, 15.5) + 22.0)
        lbl_y_f = fy0 + (17.0 if tab_h < 28.0 else 20.0)
        parts.extend([
            f'<rect x="{fx0:.1f}" y="{fy0:.1f}" width="{fw:.1f}" height="{max(44.0, fy1 - fy0):.1f}" rx="10" fill="var(--accent-indigo-soft)" style="fill-opacity:0.45;" stroke="var(--accent-indigo)" stroke-width="1.6" stroke-dasharray="6 4"/>',
            f'<polygon points="{fx0:.1f},{fy0:.1f} {fx0 + tab_w:.1f},{fy0:.1f} {fx0 + tab_w:.1f},{fy0 + tab_h - 8:.1f} {fx0 + tab_w - 10:.1f},{fy0 + tab_h:.1f} {fx0:.1f},{fy0 + tab_h:.1f}" fill="var(--accent-indigo)" stroke="none"/>',
            f'<text x="{fx0 + (tab_w - 6)/2:.1f}" y="{lbl_y_f:.1f}" text-anchor="middle" font-size="15.5" font-weight="700" fill="var(--btn-contrast)">{esc(fkind)}</text>',
        ])
        if flbl:
            parts.append(f'<text x="{fx0 + tab_w + 12:.1f}" y="{lbl_y_f:.1f}" font-size="15.5" font-weight="600" fill="var(--accent-indigo)">[{esc(flbl)}]</text>')

    # 3. Messages & Activations
    for mi, msg in enumerate(m_list):
        f_key = str(msg.get("from", 0))
        t_key = str(msg.get("to", 0))
        if f_key not in id_to_x or t_key not in id_to_x:
            continue
        sx = id_to_x[f_key]
        tx = id_to_x[t_key]
        my = _msg_y(mi)
        mkind = str(msg.get("kind", "sync")).lower()
        mlbl = str(msg.get("label", ""))

        if msg.get("activate"):
            act_h = min(30.0, max(20.0, step_h * 0.60)) if step_h > 0 else 30.0
            parts.append(f'<rect x="{tx - 6:.1f}" y="{my:.1f}" width="12" height="{act_h:.1f}" rx="3" fill="var(--accent-soft)" stroke="var(--accent)" stroke-width="1.6"/>')

        if mkind == "self" or abs(tx - sx) < 2.0:
            loop_w = 56.0
            loop_h = min(28.0, max(20.0, step_h * 0.45)) if step_h > 0 else 24.0
            parts.append(
                f'<path d="M {sx:.1f} {my:.1f} L {sx + loop_w:.1f} {my:.1f} L {sx + loop_w:.1f} {my + loop_h:.1f} L {sx + 6:.1f} {my + loop_h:.1f}" '
                f'fill="none" stroke="var(--accent-indigo)" stroke-width="2" marker-end="url(#arr-ind-{uid})"/>'
            )
            lbl_x = sx + loop_w + 10.0
            anchor = "start"
            if lbl_x + estimate_px_width(mlbl, 15.5) > width - 16.0:
                lbl_x = sx - 12.0
                anchor = "end"
            parts.append(f'<text x="{lbl_x:.1f}" y="{my + loop_h/2 + 5:.1f}" text-anchor="{anchor}" font-size="15.5" font-weight="600" fill="var(--accent-indigo)">{esc(mlbl)}</text>')
        else:
            if mkind == "return":
                stroke, m_code, dash = "var(--accent-secondary)", "sec", ' stroke-dasharray="6 4"'
            elif mkind == "async":
                stroke, m_code, dash = "var(--accent-indigo)", "ind", ""
            else:
                stroke, m_code, dash = "var(--accent)", "acc", ""
            dir_s = 1.0 if tx > sx else -1.0
            parts.extend([
                f'<line x1="{sx:.1f}" y1="{my:.1f}" x2="{tx - dir_s * 5:.1f}" y2="{my:.1f}" stroke="{stroke}" stroke-width="2.2"{dash} marker-end="url(#arr-{m_code}-{uid})"/>',
                f'<text x="{(sx + tx)/2:.1f}" y="{my - 8:.1f}" text-anchor="middle" font-size="15.5" font-weight="600" fill="var(--text-primary)">{esc(mlbl)}</text>',
            ])

    # 4. Top & Bottom Participant Boxes
    for idx, p in enumerate(p_norms):
        cx = pad_x + (idx + 0.5) * slot_w
        fill, stroke, tcol = _role_palette(p["role"])
        for by in (top_y, bot_box_y):
            parts.extend([
                f'<rect x="{cx - box_w/2:.1f}" y="{by:.1f}" width="{box_w:.1f}" height="{box_h:.1f}" rx="10" fill="{fill}" stroke="{stroke}" stroke-width="2"/>',
                f'<text x="{cx:.1f}" y="{by + box_h/2 + 5.5:.1f}" text-anchor="middle" font-size="16" font-weight="700" fill="{tcol}">{esc(p["label"])}</text>',
            ])

    parts.append("</svg>")
    return "".join(parts)


def gantt_schedule(
    tasks: Sequence[dict[str, Any]],
    time_labels: Sequence[str] = (),
    today_pos: float | None = None,
    dependencies: Sequence[dict[str, Any]] = (),
    unit_label: str = "",
    width: int = 1560,
    height: int = 430,
) -> str:
    """Project Execution Gantt Chart with Progress Fills, Milestones, Today Line & Step Dependencies."""
    uid = short_uid(f"gantt-{len(tasks)}-{len(time_labels)}")
    t_list = [t for t in _as_list(tasks) if isinstance(t, dict)] or [{"id": "t1", "label": "阶段交付任务", "start": 0, "end": 3, "progress": 60, "role": "accent"}]
    pad_x, pad_t, pad_b = 18.0, 44.0, (34.0 if today_pos is not None else 22.0)
    label_w = 310.0
    plot_l = pad_x + label_w + 14.0
    plot_r = width - 28.0
    plot_w = plot_r - plot_l

    starts_raw = [_num(t.get("start"), 0.0) for t in t_list]
    ends_raw = [_num(t.get("end"), _num(t.get("start"), 1.0)) for t in t_list]
    raw_min = min(min(starts_raw), min(ends_raw))
    raw_max = max(max(starts_raw), max(ends_raw))
    if today_pos is not None:
        tp_v = _num(today_pos, 0.0)
        raw_min = min(raw_min, tp_v)
        raw_max = max(raw_max, tp_v)

    t_labels = list(time_labels)
    if t_labels and raw_min >= 0.0 and raw_max <= float(len(t_labels)):
        t_min, t_max = 0.0, float(len(t_labels))
        slot_mode = True
    else:
        t_min = min(0.0, raw_min)
        t_max = max(raw_max, t_min + 1.0)
        slot_mode = False
        if not t_labels:
            cnt_ticks = max(4, min(8, int(round(t_max - t_min)) or 6))
            t_labels = [f"T{i+1}" for i in range(cnt_ticks)]

    span = max(1e-6, t_max - t_min)

    def xp(val: float) -> float:
        return plot_l + ((float(val) - t_min) / span) * plot_w

    n_rows = len(t_list)
    row_h = min(56.0, (height - pad_t - pad_b) / max(1, n_rows))
    grid_bot = pad_t + n_rows * row_h

    parts = [
        f'<svg viewBox="0 0 {width} {height}" class="w-full h-full overflow-visible" role="img" aria-label="项目进度与里程碑甘特图">',
        svg_defs_markers(uid),
        f'<text x="{pad_x + 8:.1f}" y="29" font-size="16" font-weight="700" fill="var(--text-muted)">任务与关键工作包</text>',
        f'<line x1="{pad_x:.1f}" y1="{pad_t:.1f}" x2="{plot_r:.1f}" y2="{pad_t:.1f}" stroke="var(--border-strong)" stroke-width="1.6"/>',
    ]

    # Time axis ticks & vertical dashed gridlines
    n_lbl = max(1, len(t_labels))
    for i, tl in enumerate(t_labels):
        if slot_mode:
            gx = xp(float(i))
            cx_lbl = xp(float(i) + 0.5)
        else:
            gx = plot_l + (i / n_lbl) * plot_w
            cx_lbl = plot_l + ((i + 0.5) / n_lbl) * plot_w
        parts.extend([
            f'<line x1="{gx:.1f}" y1="{pad_t:.1f}" x2="{gx:.1f}" y2="{grid_bot:.1f}" stroke="var(--border-subtle)" stroke-width="1.2" stroke-dasharray="4 4"/>',
            f'<text x="{cx_lbl:.1f}" y="29" text-anchor="middle" font-size="15.5" font-weight="600" class="tabular-nums" fill="var(--text-secondary)">{esc(tl)}</text>',
        ])
    parts.append(f'<line x1="{plot_r:.1f}" y1="{pad_t:.1f}" x2="{plot_r:.1f}" y2="{grid_bot:.1f}" stroke="var(--border-subtle)" stroke-width="1.2"/>')

    task_box: dict[str, tuple[float, float, float]] = {}
    default_roles = ("accent", "secondary", "indigo")
    bar_h = min(28.0, row_h * 0.58)

    for idx, tk in enumerate(t_list):
        ry = pad_t + idx * row_h
        cy = ry + row_h / 2.0
        row_bg = "var(--svg-surface)" if idx % 2 == 0 else "var(--svg-card)"
        parts.append(f'<rect x="{pad_x:.1f}" y="{ry:.1f}" width="{plot_r - pad_x:.1f}" height="{row_h:.1f}" fill="{row_bg}" stroke="none"/>')
        parts.append(f'<line x1="{pad_x:.1f}" y1="{ry + row_h:.1f}" x2="{plot_r:.1f}" y2="{ry + row_h:.1f}" stroke="var(--border-subtle)" stroke-width="1"/>')

        lbl_lines = wrap_svg_lines(str(tk.get("label", f"任务 {idx+1}")), max_units=17.0, max_lines=1)
        parts.append(f'<text x="{pad_x + 8:.1f}" y="{cy + 5.5:.1f}" font-size="16" font-weight="600" fill="var(--text-primary)">{esc(lbl_lines[0])}</text>')

        st_raw = _num(tk.get("start"), 0.0)
        en_raw = _num(tk.get("end"), st_raw)
        st_v, en_v = min(st_raw, en_raw), max(st_raw, en_raw)
        is_ms = bool(tk.get("milestone", False)) or str(tk.get("role", "")).lower() == "milestone" or abs(en_v - st_v) < 1e-6
        role = "accent" if is_ms else str(tk.get("role") or default_roles[idx % len(default_roles)])
        fill, stroke, tcol = _role_palette(role)
        tid = str(tk.get("id") or f"task-{idx}")

        if is_ms:
            mx = xp(st_v)
            d_r = min(13.0, bar_h * 0.5)
            pts = f"{mx:.1f},{cy - d_r:.1f} {mx + d_r:.1f},{cy:.1f} {mx:.1f},{cy + d_r:.1f} {mx - d_r:.1f},{cy:.1f}"
            parts.append(f'<polygon points="{pts}" fill="var(--accent)" stroke="var(--svg-surface)" stroke-width="2"/>')
            ms_txt = str(tk.get("tag") or "里程碑")
            ms_x = mx + d_r + 10.0 if mx + 120.0 < plot_r else mx - d_r - 10.0
            ms_anchor = "start" if mx + 120.0 < plot_r else "end"
            parts.append(f'<text x="{ms_x:.1f}" y="{cy + 5.5:.1f}" text-anchor="{ms_anchor}" font-size="15.5" font-weight="700" fill="var(--accent)">{esc(ms_txt)}</text>')
            task_box[tid] = (mx - d_r, mx + d_r, cy)
        else:
            bx1 = xp(st_v)
            bx2 = max(bx1 + 18.0, xp(en_v))
            bw = bx2 - bx1
            prog = max(0.0, min(100.0, _num(tk.get("progress"), 0.0)))
            parts.append(f'<rect x="{bx1:.1f}" y="{cy - bar_h/2:.1f}" width="{bw:.1f}" height="{bar_h:.1f}" rx="7" fill="{fill}" stroke="{stroke}" stroke-width="1.8"/>')
            if prog > 0.0:
                pw_fill = max(8.0, bw * (prog / 100.0))
                parts.append(f'<rect x="{bx1:.1f}" y="{cy - bar_h/2:.1f}" width="{pw_fill:.1f}" height="{bar_h:.1f}" rx="7" fill="{stroke}" style="opacity:0.85;"/>')
            meta_txt = f"{int(round(prog))}%" if tk.get("progress") is not None else (f"{abs(en_v - st_v):g}{unit_label}" if unit_label else "")
            if meta_txt:
                m_w = estimate_px_width(meta_txt, 15.5)
                if bw >= m_w + 26.0:
                    if prog >= 75.0:
                        parts.append(f'<text x="{bx2 - 12:.1f}" y="{cy + 5.5:.1f}" text-anchor="end" font-size="15.5" font-weight="700" class="tabular-nums" fill="var(--btn-contrast)">{esc(meta_txt)}</text>')
                    else:
                        parts.append(f'<text x="{bx2 - 12:.1f}" y="{cy + 5.5:.1f}" text-anchor="end" font-size="15.5" font-weight="700" class="tabular-nums" fill="{tcol}">{esc(meta_txt)}</text>')
                elif bx2 + m_w + 18.0 <= plot_r:
                    parts.append(f'<text x="{bx2 + 10:.1f}" y="{cy + 5.5:.1f}" font-size="15.5" font-weight="700" class="tabular-nums" fill="{tcol}">{esc(meta_txt)}</text>')
                else:
                    parts.append(f'<text x="{bx1 - 10:.1f}" y="{cy + 5.5:.1f}" text-anchor="end" font-size="15.5" font-weight="700" class="tabular-nums" fill="{tcol}">{esc(meta_txt)}</text>')
            task_box[tid] = (bx1, bx2, cy)

    for dep in dependencies:
        fid, tid = str(dep.get("from", "")), str(dep.get("to", ""))
        if fid not in task_box or tid not in task_box:
            continue
        _, fx2, fcy = task_box[fid]
        tx1, _, tcy = task_box[tid]
        elbow = ortho_elbow_path(fx2, fcy, tx1 - 4.0, tcy, r=6.0)
        parts.append(f'<path d="{elbow}" fill="none" stroke="var(--accent-indigo)" stroke-width="1.8" marker-end="url(#arr-ind-{uid})"/>')

    if today_pos is not None:
        tx = xp(_num(today_pos, 0.0))
        tx_pill = max(pad_x + 44.0, min(width - 44.0, tx))
        parts.extend([
            f'<line x1="{tx:.1f}" y1="{pad_t:.1f}" x2="{tx:.1f}" y2="{grid_bot:.1f}" stroke="var(--accent)" stroke-width="2.2" stroke-dasharray="6 4"/>',
            f'<rect x="{tx_pill - 44:.1f}" y="{grid_bot + 4:.1f}" width="88" height="24" rx="12" fill="var(--accent-soft)" stroke="var(--accent)" stroke-width="1.4"/>',
            f'<text x="{tx_pill:.1f}" y="{grid_bot + 21:.1f}" text-anchor="middle" font-size="15.5" font-weight="700" fill="var(--accent)">当前节点</text>',
        ])

    parts.append("</svg>")
    return "".join(parts)


def burndown_chart(
    labels: Sequence[str],
    actual: Sequence[float | None],
    ideal: Sequence[float] | None = None,
    scope_total: float | None = None,
    forecast: Sequence[float | None] | None = None,
    y_label: str = "剩余工作量 (Story Points)",
    x_label: str = "迭代周期",
    status_badge: str = "",
    width: int = 940,
    height: int = 380,
) -> str:
    """Agile Sprint / Delivery Burndown Chart (Ideal Guideline vs Actual Burn + Forecast)."""
    lbls = [str(x) for x in _as_list(labels)] or ["D1", "D2", "D3", "D4", "D5"]
    n = max(2, len(lbls))
    act_vals = [_num(v, 0.0) if v is not None else None for v in _as_list(actual)]
    first_act = next((v for v in act_vals if v is not None), 100.0)
    top_scope = _num(scope_total, first_act) if scope_total is not None else first_act

    ideal_raw = _as_list(ideal) if ideal is not None else []
    if len(ideal_raw) >= 2:
        ideal_vals = [
            _num(ideal_raw[i], top_scope * (1.0 - i / max(1, n - 1)))
            if (i < len(ideal_raw) and ideal_raw[i] is not None)
            else top_scope * (1.0 - i / max(1, n - 1))
            for i in range(n)
        ]
    else:
        ideal_vals = [top_scope * (1.0 - i / max(1, n - 1)) for i in range(n)]

    fc_list = _as_list(forecast) if forecast else []
    all_nums = [v for v in ideal_vals] + [v for v in act_vals if v is not None]
    if fc_list:
        all_nums.extend(_num(v, 0.0) for v in fc_list if v is not None)
    v_min = min([0.0] + [v for v in all_nums if v < 0.0])
    v_max = max([v for v in all_nums if v > 0.0] + [1.0]) * 1.15
    v_span = max(1e-6, v_max - v_min)

    pad_l, pad_r, pad_t, pad_b = 76.0, 42.0, 52.0, 60.0
    pw, ph = width - pad_l - pad_r, height - pad_t - pad_b

    def xp(i: int) -> float:
        return pad_l + (i / max(1, n - 1)) * pw

    def yp(val: float) -> float:
        return pad_t + (1.0 - (max(v_min, min(v_max, _num(val, 0.0))) - v_min) / v_span) * ph

    parts = [f'<svg viewBox="0 0 {width} {height}" class="w-full h-full overflow-visible" role="img" aria-label="迭代燃尽趋势图">']

    tick_dec = v_span < 5.0
    for frac in (0.0, 0.25, 0.5, 0.75, 1.0):
        tick_v = v_min + v_span * frac
        gy = yp(tick_v)
        t_lbl = f"{tick_v:.1f}" if tick_dec else f"{tick_v:.0f}"
        parts.extend([
            f'<line x1="{pad_l:.1f}" y1="{gy:.1f}" x2="{pad_l + pw:.1f}" y2="{gy:.1f}" stroke="var(--border-subtle)" stroke-width="1.2" stroke-dasharray="4 4"/>',
            f'<text x="{pad_l - 12:.1f}" y="{gy + 5.5:.1f}" text-anchor="end" font-size="15.5" font-weight="400" class="tabular-nums" fill="var(--text-muted)">{t_lbl}</text>',
        ])

    parts.extend([
        f'<line x1="{pad_l:.1f}" y1="{pad_t:.1f}" x2="{pad_l:.1f}" y2="{pad_t + ph:.1f}" stroke="var(--border-strong)" stroke-width="2"/>',
        f'<line x1="{pad_l:.1f}" y1="{pad_t + ph:.1f}" x2="{pad_l + pw:.1f}" y2="{pad_t + ph:.1f}" stroke="var(--border-strong)" stroke-width="2"/>',
        f'<text x="18" y="28" font-size="16" font-weight="600" fill="var(--text-secondary)">{esc(y_label)}</text>',
        f'<text x="{pad_l + pw/2:.1f}" y="{height - 8:.1f}" text-anchor="middle" font-size="16" font-weight="600" fill="var(--text-secondary)">{esc(x_label)}</text>',
    ])

    step_lbl = max(1, math.ceil(n / 8))
    for i, lb in enumerate(lbls):
        if i % step_lbl == 0 or i == n - 1:
            parts.append(f'<text x="{xp(i):.1f}" y="{pad_t + ph + 26:.1f}" text-anchor="middle" font-size="15.5" font-weight="400" class="tabular-nums" fill="var(--text-muted)">{esc(lb)}</text>')

    ideal_pts = [(xp(i), yp(ideal_vals[i])) for i in range(n)]
    act_pts = [(i, xp(i), yp(v), v) for i, v in enumerate(act_vals[:n]) if v is not None]

    if len(act_pts) >= 2:
        poly = [f"{x:.1f},{y:.1f}" for _, x, y, _ in act_pts] + [f"{ideal_pts[i][0]:.1f},{ideal_pts[i][1]:.1f}" for i, _, _, _ in reversed(act_pts)]
        parts.append(f'<polygon points="{" ".join(poly)}" fill="var(--accent-soft)" style="opacity:0.45;"/>')

    ideal_d = " ".join(f"{'M' if i == 0 else 'L'} {x:.1f} {y:.1f}" for i, (x, y) in enumerate(ideal_pts))
    parts.append(f'<path d="{ideal_d}" fill="none" stroke="var(--text-muted)" stroke-width="2.4" stroke-dasharray="6 4"/>')

    has_fc = False
    if fc_list:
        fc_pts = [(xp(i), yp(_num(v, 0.0))) for i, v in enumerate(fc_list[:n]) if v is not None]
        if len(fc_pts) >= 2:
            has_fc = True
            fc_d = " ".join(f"{'M' if j == 0 else 'L'} {x:.1f} {y:.1f}" for j, (x, y) in enumerate(fc_pts))
            parts.append(f'<path d="{fc_d}" fill="none" stroke="var(--accent-indigo)" stroke-width="2.6" stroke-dasharray="5 4"/>')

    if act_pts:
        act_d = " ".join(f"{'M' if j == 0 else 'L'} {x:.1f} {y:.1f}" for j, (_, x, y, _) in enumerate(act_pts))
        parts.append(f'<path d="{act_d}" fill="none" stroke="var(--accent)" stroke-width="3.6"/>')
        for _, ax, ay, _ in act_pts:
            parts.append(f'<circle cx="{ax:.1f}" cy="{ay:.1f}" r="5" fill="var(--svg-surface)" stroke="var(--accent)" stroke-width="2.6"/>')
        last_i, last_x, last_y, last_v = act_pts[-1]
        callout_y = max(pad_t + 16.0, last_y - 14.0)
        parts.append(f'<text x="{last_x:.1f}" y="{callout_y:.1f}" text-anchor="{"end" if last_i == n - 1 else "middle"}" font-size="16" font-weight="700" class="tabular-nums" fill="var(--accent)">{last_v:g}</text>')

    badge_txt = str(status_badge).strip()
    if not badge_txt and act_pts:
        li, _, _, lv = act_pts[-1]
        delta = lv - ideal_vals[li]
        d_str = f"{delta:.1f}".rstrip("0").rstrip(".")
        if abs(delta) < 0.5:
            badge_txt = "按基线节奏收敛"
        elif delta < 0:
            badge_txt = f"领先基线 {d_str}"
        else:
            badge_txt = f"滞后基线 +{d_str}"
    bx_p = pad_l + pw
    if badge_txt:
        bw_p = max(144.0, estimate_px_width(badge_txt, 15.5) + 28.0)
        bx_p = pad_l + pw - bw_p
        parts.extend([
            f'<rect x="{bx_p:.1f}" y="12" width="{bw_p:.1f}" height="30" rx="15" fill="var(--accent-soft)" stroke="var(--border-highlight)" stroke-width="1.6"/>',
            f'<text x="{bx_p + bw_p/2:.1f}" y="32.5" text-anchor="middle" font-size="15.5" font-weight="700" class="tabular-nums" fill="var(--accent)">{esc(badge_txt)}</text>',
        ])

    # Compact Legend positioned clear of y_label and status_badge
    leg_span = 330.0 if has_fc else 230.0
    leg_x = max(pad_l + 24.0, 18.0 + estimate_px_width(y_label, 16.0) + 28.0)
    leg_y = 23.0
    if leg_x + leg_span > bx_p - 12.0:
        leg_x = max(pad_l + 8.0, bx_p - leg_span - 16.0)
    parts.extend([
        f'<line x1="{leg_x:.1f}" y1="{leg_y:.1f}" x2="{leg_x + 28:.1f}" y2="{leg_y:.1f}" stroke="var(--text-muted)" stroke-width="2.4" stroke-dasharray="6 4"/>',
        f'<text x="{leg_x + 36:.1f}" y="{leg_y + 5:.1f}" font-size="15.5" font-weight="500" fill="var(--text-muted)">理想基线</text>',
        f'<line x1="{leg_x + 114:.1f}" y1="{leg_y:.1f}" x2="{leg_x + 142:.1f}" y2="{leg_y:.1f}" stroke="var(--accent)" stroke-width="3.4"/>',
        f'<text x="{leg_x + 150:.1f}" y="{leg_y + 5:.1f}" font-size="15.5" font-weight="700" fill="var(--accent)">实际剩余</text>',
    ])
    if has_fc:
        parts.extend([
            f'<line x1="{leg_x + 226:.1f}" y1="{leg_y:.1f}" x2="{leg_x + 254:.1f}" y2="{leg_y:.1f}" stroke="var(--accent-indigo)" stroke-width="2.6" stroke-dasharray="5 4"/>',
            f'<text x="{leg_x + 262:.1f}" y="{leg_y + 5:.1f}" font-size="15.5" font-weight="600" fill="var(--accent-indigo)">趋势预测</text>',
        ])

    parts.append("</svg>")
    return "".join(parts)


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
    "deployment_topology": deployment_topology,
    "pyramid_hierarchy": pyramid_hierarchy,
    "mind_map_radial": mind_map_radial,
    "er_schema": er_schema,
    "sequence_diagram": sequence_diagram,
    "gantt_schedule": gantt_schedule,
    "burndown_chart": burndown_chart,
    "bar_table": _svg_consulting.bar_table,
    "dumbbell_gap": _svg_consulting.dumbbell_gap,
    "estimate_model": _svg_consulting.estimate_model,
    "stacked_bar_100": _svg_consulting.stacked_bar_100,
    "multi_line": _svg_consulting.multi_line,
    "grouped_bar": _svg_consulting.grouped_bar,
    "cost_curve": _svg_consulting.cost_curve,
}


def tdr_diagram(
    diagram: dict[str, Any],
    template_type: str = "",
    width: int = 1200,
    height: int = 440,
) -> str:
    """Render a diagram via sibling `technical-diagram-renderer` layout kernel using semantic SVG tokens."""
    import importlib.util

    tdr_scripts = Path(__file__).resolve().parent.parent.parent / "technical-diagram-renderer" / "scripts"
    sem_path = tdr_scripts / "semantic_diagrams.py"
    lay_path = tdr_scripts / "layout_engine.py"
    if not sem_path.is_file() or not lay_path.is_file():
        raise RuntimeError(
            f"Sibling skill technical-diagram-renderer not found at {tdr_scripts} -> Fix: install sibling skill or use built-in svg_charts generators."
        )

    def _load_mod(mod_name: str, file_p: Path) -> Any:
        if mod_name in sys.modules:
            return sys.modules[mod_name]
        spec = importlib.util.spec_from_file_location(mod_name, str(file_p))
        if spec is None or spec.loader is None:
            raise ImportError(f"Cannot load module {mod_name} from {file_p}")
        mod = importlib.util.module_from_spec(spec)
        sys.modules[mod_name] = mod
        spec.loader.exec_module(mod)
        return mod

    sem_mod = _load_mod("_tdr_semantic_diagrams", sem_path)
    lay_mod = _load_mod("_tdr_layout_engine", lay_path)

    tpl = str(template_type or diagram.get("template_type") or "architecture")
    prepared = sem_mod.prepare_diagram(tpl, diagram)
    laid = lay_mod.apply_auto_layout(prepared, tpl)

    nodes = [n for n in (laid.get("nodes") or []) if isinstance(n, dict)]
    arrows = [a for a in (laid.get("arrows") or []) if isinstance(a, dict)]
    vb_w = max(640.0, float(laid.get("width") or 960.0))
    vb_h = max(360.0, float(laid.get("height") or 600.0))
    uid = short_uid(f"tdr-{tpl}-{len(nodes)}")

    def _anchor(nd: dict[str, Any], port: str) -> tuple[float, float]:
        nx = float(nd.get("x") or 0.0)
        ny = float(nd.get("y") or 0.0)
        nw = float(nd.get("width") or 140.0)
        nh = float(nd.get("height") or 64.0)
        if port == "left":
            return nx, ny + nh / 2.0
        if port == "right":
            return nx + nw, ny + nh / 2.0
        if port == "top":
            return nx + nw / 2.0, ny
        return nx + nw / 2.0, ny + nh

    parts = [
        f'<svg viewBox="0 0 {vb_w:.0f} {vb_h:.0f}" class="w-full h-full overflow-visible" role="img" aria-label="{esc(laid.get("title") or tpl)}">',
        svg_defs_markers(uid),
    ]
    node_map = {str(n.get("id")): n for n in nodes if n.get("id")}
    for arr in arrows:
        src = node_map.get(str(arr.get("source") or arr.get("from") or ""))
        dst = node_map.get(str(arr.get("target") or arr.get("to") or ""))
        if not src or not dst:
            continue
        x1, y1 = _anchor(src, str(arr.get("source_port") or "bottom"))
        x2, y2 = _anchor(dst, str(arr.get("target_port") or "top"))
        flow = str(arr.get("flow") or "").lower()
        stroke = "var(--accent)" if flow == "control" else "var(--text-muted)"
        marker = f"url(#arr-acc-{uid})" if flow == "control" else f"url(#arr-mut-{uid})"

        route_pts: list[tuple[float, float]] = []
        for rp in arr.get("route_points") or ():
            if isinstance(rp, (list, tuple)) and len(rp) >= 2:
                route_pts.append((float(rp[0]), float(rp[1])))
            elif isinstance(rp, dict) and "x" in rp and "y" in rp:
                route_pts.append((float(rp["x"]), float(rp["y"])))

        if len(route_pts) >= 2:
            d_path = f"M {route_pts[0][0]:.1f} {route_pts[0][1]:.1f} " + " ".join(
                f"L {px:.1f} {py:.1f}" for px, py in route_pts[1:]
            )
            parts.append(
                f'<path d="{d_path}" fill="none" stroke="{stroke}" stroke-width="2" stroke-linejoin="round" marker-end="{marker}"/>'
            )
            mid_idx = max(0, (len(route_pts) - 2) // 2)
            mx = (route_pts[mid_idx][0] + route_pts[mid_idx + 1][0]) / 2.0
            my = (route_pts[mid_idx][1] + route_pts[mid_idx + 1][1]) / 2.0 - 6.0
        else:
            parts.append(
                f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" stroke="{stroke}" stroke-width="2" marker-end="{marker}"/>'
            )
            mx, my = (x1 + x2) / 2.0, (y1 + y2) / 2.0 - 6.0

        lbl = str(arr.get("label") or "").strip()
        if lbl:
            parts.append(
                f'<text x="{mx:.1f}" y="{my:.1f}" text-anchor="middle" font-size="15" font-weight="600" fill="var(--text-muted)">{esc(lbl)}</text>'
            )

    for nd in nodes:
        nx = float(nd.get("x") or 0.0)
        ny = float(nd.get("y") or 0.0)
        nw = max(96.0, float(nd.get("width") or 140.0))
        nh = max(48.0, float(nd.get("height") or 64.0))
        ntype = str(nd.get("type") or "").lower()
        stroke = "var(--accent)" if ntype in ("service", "edge", "channel") else "var(--border-strong)"
        parts.append(
            f'<rect x="{nx:.1f}" y="{ny:.1f}" width="{nw:.1f}" height="{nh:.1f}" rx="10" fill="var(--svg-card)" stroke="{stroke}" stroke-width="1.8"/>'
        )
        lbl = str(nd.get("label") or nd.get("id") or "")
        parts.append(
            f'<text x="{nx + nw / 2.0:.1f}" y="{ny + nh / 2.0 + 5.0:.1f}" text-anchor="middle" font-size="16" font-weight="600" fill="var(--text-primary)">{esc(lbl)}</text>'
        )

    parts.append("</svg>")
    return "".join(parts)


EXTERNAL_CHART_DISPATCH: dict[str, Any] = {
    "tdr_diagram": tdr_diagram,
}


def _reject_non_finite(obj: Any, path: str = "spec") -> None:
    if isinstance(obj, float) and (math.isnan(obj) or math.isinf(obj)):
        raise ValueError(f"Non-finite numeric value ({obj!r}) at {path} -> Fix: supply finite real numbers.")
    if isinstance(obj, str) and obj.strip().lower() in _NONFINITE_STRS:
        raise ValueError(f"Non-finite numeric string ({obj!r}) at {path} -> Fix: supply finite real numbers.")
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
    all_dispatch = {**CHART_DISPATCH, **EXTERNAL_CHART_DISPATCH}
    if kind not in all_dispatch:
        raise ValueError(
            f"Unsupported SVG chart type: {kind!r} -> Fix: choose one of {sorted(all_dispatch)}."
        )
    fn = all_dispatch[kind]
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
        "pyramid_hierarchy": {"items": "tiers", "levels": "tiers"},
        "mind_map_radial": {"children": "branches", "items": "branches"},
        "deployment_topology": {"groups": "zones", "edges": "links", "connections": "links"},
        "er_schema": {"tables": "entities", "edges": "relations", "links": "relations"},
        "sequence_diagram": {"actors": "participants", "steps": "messages"},
        "gantt_schedule": {"items": "tasks"},
        "burndown_chart": {"points": "actual", "days": "labels", "sprints": "labels"},
        "bar_table": {"items": "rows"},
        "dumbbell_gap": {"items": "rows"},
        "estimate_model": {"items": "drivers"},
        "stacked_bar_100": {"labels": "categories", "items": "series"},
        "multi_line": {"labels": "x_ticks", "items": "series"},
        "grouped_bar": {"labels": "categories", "items": "series"},
        "cost_curve": {"items": "levers", "bars": "levers"},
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
