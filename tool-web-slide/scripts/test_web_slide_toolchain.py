#!/usr/bin/env python3
"""Deterministic unit, security, WCAG contrast, and live CDP headless E2E test suite for tool-web-slide (v4.0)."""

from __future__ import annotations
import argparse
import base64
import json
from pathlib import Path
import re
import struct
import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
import zipfile
import zlib

SCRIPT_DIR = Path(__file__).resolve().parent
SKILL_ROOT = SCRIPT_DIR.parent
sys.path.insert(0, str(SCRIPT_DIR))

import _cdp_host  # noqa: E402
import _ooxml_theme  # noqa: E402
import audit_deck  # noqa: E402
import build_standalone  # noqa: E402
import deck_text  # noqa: E402
import export_pptx  # noqa: E402
import svg_charts  # noqa: E402
import unpack_deck  # noqa: E402


def _srgb_to_linear(c: int) -> float:
    v = c / 255.0
    return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4


def _rel_luminance(hex_color: str) -> float:
    h = hex_color.lstrip("#")
    r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    return 0.2126 * _srgb_to_linear(r) + 0.7152 * _srgb_to_linear(g) + 0.0722 * _srgb_to_linear(b)


def wcag_contrast(fg: str, bg: str) -> float:
    l1, l2 = _rel_luminance(fg), _rel_luminance(bg)
    if l1 < l2:
        l1, l2 = l2, l1
    return (l1 + 0.05) / (l2 + 0.05)


MINIMAL_THEME_XML = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<a:theme xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" name="Office Theme">
  <a:themeElements>
    <a:clrScheme name="Office">
      <a:dk1><a:srgbClr val="000000"/></a:dk1>
      <a:lt1><a:srgbClr val="FFFFFF"/></a:lt1>
      <a:dk2><a:srgbClr val="111111"/></a:dk2>
      <a:lt2><a:srgbClr val="EEEEEE"/></a:lt2>
      <a:accent1><a:srgbClr val="005EB8"/></a:accent1>
      <a:accent2><a:srgbClr val="00B5E2"/></a:accent2>
      <a:accent3><a:srgbClr val="4338CA"/></a:accent3>
      <a:accent4><a:srgbClr val="805500"/></a:accent4>
      <a:accent5><a:srgbClr val="165E54"/></a:accent5>
      <a:accent6><a:srgbClr val="006A85"/></a:accent6>
      <a:hlink><a:srgbClr val="005EB8"/></a:hlink>
      <a:folHlink><a:srgbClr val="4338CA"/></a:folHlink>
    </a:clrScheme>
    <a:fontScheme name="Office">
      <a:majorFont><a:latin typeface="Calibri"/><a:ea typeface=""/></a:majorFont>
      <a:minorFont><a:latin typeface="Calibri"/><a:ea typeface=""/></a:minorFont>
    </a:fontScheme>
  </a:themeElements>
</a:theme>"""


SAMPLE_CHART_SPECS: list[dict] = [
    {"type": "keynote_pulse_wave"},
    {"type": "forest_plot", "studies": [{"name": "队列 A", "est": 0.62, "low": 0.45, "high": 0.82}], "pooled": {"est": 0.65, "low": 0.50, "high": 0.80}},
    {"type": "kaplan_meier_step", "series": [{"name": "干预组", "role": "primary", "points": [[0, 100], [12, 86], [24, 78]]}]},
    {"type": "waterfall_bridge", "steps": [{"label": "基线", "value": 100, "kind": "total"}, {"label": "增量", "value": 35, "kind": "gain"}, {"label": "终值", "value": 135, "kind": "total"}]},
    {"type": "quadrant_sweetspot", "items": [{"name": "临床语义层", "x": 72, "y": 84, "role": "sweet"}]},
    {"type": "radar_polygon", "axes": ["语义治理", "实时推理", "审计闭环"], "baseline_scores": [35, 40, 30], "target_scores": [88, 92, 95]},
    {"type": "sankey_flow", "columns": [[{"id": "s1", "label": "门诊源"}], [{"id": "t1", "label": "结构化入湖"}]], "links": [{"source": "s1", "target": "t1", "value": 1.0}]},
    {"type": "architecture_d1", "layers": [{"code": "L3", "title": "智能体编排层", "blocks": ["工作流", "证据链"]}, {"code": "L2", "title": "医疗语义层", "blocks": ["MSL", "术语映射"]}, {"code": "L1", "title": "核心业务底座", "blocks": ["HIS", "EMR"]}]},
    {"type": "agent_swarm_polar", "hub_title": "协同中枢", "hub_sub": "状态路由", "agents": [{"name": "病历质控", "latency": "120ms"}, {"name": "循证核验", "latency": "180ms"}, {"name": "医保合规", "latency": "95ms"}]},
    {"type": "value_chain_porter", "support_bars": [{"title": "统一语义治理", "desc": "全院主索引与术语对齐"}], "primary_steps": [{"title": "接诊", "sub": "伴随采集"}, {"title": "诊疗", "sub": "循证校验"}, {"title": "随访", "sub": "闭环管理"}], "mode": "digital_loop"},
    {"type": "scissors_divergence"},
    {"type": "causal_kpi_tree", "left_cards": [{"title": "结构化病历生成", "desc": "压降文书耗时"}], "mid_title": "临床过程指标", "mid_bullets": ["病历甲级率提升", "平均住院日缩短"], "right_title": "绩效考核核心得分", "right_items": ["CMI 值跃升", "时间消耗指数优化"]},
    {"type": "workstation_copilot_ui"},
    {"type": "bar_cagr_bridge", "bars": [{"label": "2024", "value": 42}, {"label": "2025", "value": 68}, {"label": "2026E", "value": 105}], "cagr_badge": "CAGR +58%"},
    {"type": "marimekko_matrix", "columns": [{"name": "核心医院", "share": 60, "segments": [{"label": "底座", "value": 55, "role": "sweet"}, {"label": "智能体", "value": 45, "role": "indigo"}]}, {"name": "区域医共体", "share": 40, "segments": [{"label": "协同", "value": 100, "role": "secondary"}]}]},
    {"type": "horizon_roadmap", "horizons": [{"phase": "H1", "title": "底座解耦", "desc": "统一数据标准", "kpi": "100% 映射"}, {"phase": "H2", "title": "智能体闭环", "desc": "人机协同签章", "kpi": "3.2x 提效"}]},
    {"type": "swimlane_dag", "lanes": ["临床医生", "专科智能体"], "nodes": [{"id": "n1", "lane": 0, "col": 0, "label": "发起接诊"}, {"id": "n2", "lane": 1, "col": 1, "label": "草案生成"}, {"id": "n3", "lane": 0, "col": 2, "label": "终审签章", "kind": "hitl"}], "edges": [{"from": "n1", "to": "n2"}, {"from": "n2", "to": "n3", "hero": True}]},
    {"type": "multiplier_hammer"},
    {"type": "deployment_topology", "zones": [{"id": "z1", "title": "DMZ 边界", "badge": "TLS 1.3", "nodes": [{"id": "gw", "label": "安全网关", "kind": "gateway", "ha": "HA"}]}, {"id": "z2", "title": "核心域", "nodes": [{"id": "srv", "label": "编排引擎", "kind": "cluster"}, {"id": "db", "label": "主数据仓库", "kind": "db"}]}], "links": [{"from": "gw", "to": "srv", "label": "mTLS", "bidirectional": True}, {"from": "srv", "to": "db", "hero": True}]},
    {"type": "pyramid_hierarchy", "tiers": [{"label": "临床自智决策", "metric": "Top", "desc": "多智能体协同"}, {"label": "规则拦截", "metric": "L2", "desc": "禁忌校验"}, {"label": "语义底座", "metric": "L1", "desc": "主索引对齐"}]},
    {"type": "mind_map_radial", "root": "智能体底座", "root_sub": "1+X 演进", "branches": [{"title": "临床协同", "children": ["语音查房", "病历质控"]}, {"title": "运营风控", "children": ["DRG 预警", "床位调度"]}]},
    {"type": "er_schema", "entities": [{"id": "e1", "name": "PATIENT", "fields": [{"name": "mpi_id", "type": "UUID", "key": "PK"}]}, {"id": "e2", "name": "VISIT", "fields": [{"name": "visit_id", "type": "UUID", "key": "PK"}, {"name": "mpi_id", "type": "UUID", "key": "FK"}]}], "relations": [{"from": "e1", "to": "e2", "cardinality": "1:N", "label": "1:N 归档"}]},
    {"type": "sequence_diagram", "participants": ["工作站", "智能体", "EMR"], "messages": [{"from": "工作站", "to": "智能体", "label": "触发查房", "kind": "sync", "activate": True}, {"from": "智能体", "to": "EMR", "label": "落库草稿", "kind": "async"}]},
    {"type": "gantt_schedule", "time_labels": ["M1", "M2", "M3", "M4"], "today_pos": 2.0, "tasks": [{"id": "t1", "label": "底座联调", "start": 0, "end": 2, "progress": 100}, {"id": "t2", "label": "验收冻结", "start": 2, "end": 2, "milestone": True}], "dependencies": [{"from": "t1", "to": "t2"}]},
    {"type": "burndown_chart", "labels": ["D1", "D2", "D3", "D4", "D5"], "actual": [100, 82, 58, None, None], "forecast": [None, None, 58, 28, 0]},
    {"type": "bar_table", "columns": [{"header": "响应耗时", "unit": "ms"}, {"header": "评估", "kind": "status"}], "rows": [{"label": "行业中位", "cells": [180, {"status": "watch", "text": "基线"}], "benchmark": True}, {"label": "示范院区", "cells": [42, {"status": "pass", "text": "达标"}], "highlight": True}]},
    {"type": "dumbbell_gap", "unit": "%", "rows": [{"label": "病历甲级率", "from": 81.0, "to": 97.2, "highlight": True}, {"label": "入组准确率", "from": 73.5, "to": 92.8}]},
    {"type": "estimate_model", "unit": "万元", "calc": "vol * save - cost", "base_result": 140.0, "drivers": [{"id": "vol", "label": "年处方调用", "value": 60, "low": 45, "high": 75, "unit": "万次"}, {"id": "save", "label": "单次节约", "value": 4.0, "low": 3.2, "high": 4.8, "unit": "元"}, {"id": "cost", "label": "年运维支出", "value": 100, "low": 85, "high": 120, "unit": "万元"}]},
    {"type": "stacked_bar_100", "categories": ["2024", "2025", "2026E"], "series": [{"name": "结构化病历", "values": [24, 51, 76], "role": "accent"}, {"name": "手工文书", "values": [76, 49, 24], "role": "muted"}]},
    {"type": "multi_line", "x_ticks": ["2024", "2025", "2026E", "2027E"], "forecast_from": 2, "unit": "%", "series": [{"name": "标杆队列", "values": [64, 78, 89, 95], "role": "accent"}, {"name": "行业中位", "values": [60, 65, 70, 74], "role": "secondary"}, {"name": "保守基线", "values": [58, 60, 62, 63], "role": "muted", "dashed": True}]},
    {"type": "grouped_bar", "categories": ["门诊", "住院", "重症"], "unit": "%", "benchmark_value": 85.0, "series": [{"name": "上线前", "values": [62, 69, 55], "role": "muted"}, {"name": "上线后", "values": [91, 95, 88], "role": "accent"}]},
    {"type": "cost_curve", "levers": [{"label": "语音查房", "width": 45, "cost": -115}, {"label": "内涵质控", "width": 30, "cost": -60}, {"label": "边缘算力", "width": 20, "cost": 35}]},
]


class WebSlideToolchainTests(unittest.TestCase):
    def test_01_cli_help_entrypoints(self) -> None:
        for script_name in (
            "build_standalone.py", "deck_text.py", "unpack_deck.py",
            "svg_charts.py", "audit_deck.py", "export_pptx.py",
            "export_sources_xlsx.py", "sync_from_xlsx.py", "verify_sources.py", "doctor.py",
        ):
            res = subprocess.run(
                [sys.executable, str(SCRIPT_DIR / script_name), "--help"],
                capture_output=True,
                text=True,
                timeout=15,
            )
            self.assertEqual(res.returncode, 0, f"{script_name} --help failed: {res.stderr}")

    def test_02_all_25_svg_charts_and_edge_guards(self) -> None:
        self.assertEqual(len(svg_charts.CHART_DISPATCH), 32)
        seen_types = set()

        def _assert_clean_svg(svg: str, tag: str) -> None:
            self.assertTrue(svg.startswith("<svg ") and svg.endswith("</svg>"), tag)
            self.assertNotIn("赋能", svg, f"Banned buzzword in {tag}")
            self.assertNotIn("智慧", svg, f"Banned buzzword in {tag}")
            self.assertNotRegex(svg, r"#[0-9a-fA-F]{3,8}\b", f"Hardcoded hex color in {tag}")
            self.assertNotRegex(svg, r"\brgba?\s*\(", f"Hardcoded rgb color in {tag}")
            for fs_str in re.findall(r'font-size="([\d.]+)"', svg):
                self.assertGreaterEqual(float(fs_str), 15.5, f"{tag} emitted font-size={fs_str} < 15.5")
            root_el = ET.fromstring(svg)
            for t_el in root_el.iter("text"):
                txt = "".join(t_el.itertext())
                self.assertNotRegex(txt, r"[➔→➡⟶]", f"Unicode arrow glyph in {tag} <text>: {txt!r}")

        for spec in SAMPLE_CHART_SPECS:
            seen_types.add(spec["type"])
            svg = svg_charts.render_chart_spec(spec)
            _assert_clean_svg(svg, spec["type"])
        self.assertEqual(seen_types, set(svg_charts.CHART_DISPATCH.keys()))

        # Edge cases: <3 radar axes, empty coupling_indices, 1-point scissors
        svg_r = svg_charts.render_chart_spec({"type": "radar_polygon", "axes": ["单维"], "baseline_scores": [20], "target_scores": [80]})
        self.assertIn("<polygon", svg_r)
        svg_a = svg_charts.render_chart_spec({"type": "architecture_d1", "layers": [{"title": "L1", "blocks": ["核心主数据索引模块", "高吞吐异步事件总线", "标准化医疗协议网关", "院内异构算力调度池", "术语本体对齐服务", "全链路审计追踪引擎"]}], "coupling_indices": []})
        _assert_clean_svg(svg_a, "architecture_d1_6blocks")
        svg_s = svg_charts.render_chart_spec({"type": "scissors_divergence", "upper_points": [55], "lower_points": [30]})
        self.assertIn("<svg", svg_s)

        # Upgraded swimlane_dag (BPMN start/xor/and/or/subprocess/event + edge labels + loopback)
        svg_swim = svg_charts.render_chart_spec({
            "type": "swimlane_dag",
            "lanes": ["临床医师", "智能体中枢", "底座归档"],
            "nodes": [
                {"id": "s", "lane": 0, "col": 0, "label": "开始接诊", "kind": "start"},
                {"id": "p", "lane": 1, "col": 1, "label": "子流程抽取", "kind": "subprocess"},
                {"id": "x", "lane": 0, "col": 2, "label": "排他分支", "kind": "xor"},
                {"id": "a", "lane": 1, "col": 2, "label": "并行质控", "kind": "and"},
                {"id": "o", "lane": 2, "col": 2, "label": "包容路由", "kind": "or"},
                {"id": "t", "lane": 2, "col": 1, "label": "定时归档", "kind": "event"},
            ],
            "edges": [
                {"from": "s", "to": "p", "label": "触发"},
                {"from": "p", "to": "x"},
                {"from": "x", "to": "p", "label": "回退补充"},
                {"from": "x", "to": "a"},
                {"from": "a", "to": "o"},
                {"from": "o", "to": "t", "hero": True},
            ],
        })
        _assert_clean_svg(svg_swim, "swimlane_dag_bpmn")
        self.assertIn("回退补充", svg_swim)

        # Upgraded horizon_roadmap (date axis + long CJK desc wrap)
        svg_hz = svg_charts.render_chart_spec({
            "type": "horizon_roadmap",
            "horizons": [
                {"phase": "H1", "title": "底座解耦", "desc": "实现存量临床信息系统与医疗语义层的无损并行挂接与实时校验", "kpi": "100% 对齐", "date": "2026 Q1"},
                {"phase": "H2", "title": "多智能体协同", "desc": "构建专科病历质控与 DRG 事中风控闭环", "kpi": "3.5x 提效", "date": "2026 Q4"},
            ],
        })
        _assert_clean_svg(svg_hz, "horizon_roadmap_dates")
        self.assertIn("2026 Q1", svg_hz)

        # New generator edge cases & alias normalization
        _assert_clean_svg(svg_charts.render_chart_spec({
            "type": "deployment_topology",
            "groups": [{"id": "z1", "title": "核心区", "nodes": [{"id": "n1", "label": "节点1"}, {"id": "n2", "label": "节点2"}, {"id": "n3", "label": "节点3"}, {"id": "n4", "label": "节点4", "kind": "db"}]}],
            "connections": [{"from": "n1", "to": "n4", "bidirectional": True, "dashed": True, "label": "JDBC"}],
        }), "deployment_topology_4nodes_alias")

        _assert_clean_svg(svg_charts.render_chart_spec({
            "type": "pyramid_hierarchy",
            "items": [
                {"label": "顶层战略决策与全院临床自智调度中枢", "metric": "T1", "desc": "超长塔尖防截断测试"},
                {"label": "二层规则引擎", "desc": "实时校验"},
                {"label": "三层语义层", "desc": "术语对齐"},
                {"label": "四层主索引", "desc": "数据清洗"},
                {"label": "五层算力底座", "desc": "硬件支撑"},
            ],
        }), "pyramid_5tiers_alias")

        _assert_clean_svg(svg_charts.render_chart_spec({
            "type": "mind_map_radial",
            "root": "右向思维导图",
            "layout": "right",
            "items": [{"title": "空分支"}, {"title": "含子项分支", "children": [{"label": "子项A"}, "子项B"]}],
        }), "mind_map_right_alias")

        _assert_clean_svg(svg_charts.render_chart_spec({
            "type": "er_schema",
            "tables": [
                {"id": "a", "name": "A", "fields": ["id (PK)"]},
                {"id": "b", "name": "B", "fields": [{"name": "id", "type": "INT", "key": "PK"}]},
                {"id": "c", "name": "C", "fields": [{"name": "id", "type": "INT", "key": "PK"}]},
                {"id": "d", "name": "D", "fields": [{"name": "id", "type": "INT", "key": "PK"}]},
                {"id": "e", "name": "E", "fields": [{"name": "id", "type": "INT", "key": "PK"}]},
            ],
            "edges": [
                {"from": "a", "to": "b", "cardinality": "1:1"},
                {"from": "b", "to": "c", "cardinality": "N:M"},
                {"from": "a", "to": "e", "cardinality": "0:N"},
            ],
        }), "er_schema_5entities_alias")

        _assert_clean_svg(svg_charts.render_chart_spec({
            "type": "sequence_diagram",
            "actors": ["A", "B", "C"],
            "steps": [
                {"from": "A", "to": "B", "label": "同步调用", "kind": "sync", "activate": True},
                {"from": "B", "to": "B", "label": "自检", "kind": "self"},
                {"from": "B", "to": "C", "label": "异步通知", "kind": "async"},
                {"from": "C", "to": "A", "label": "返回结果", "kind": "return"},
            ],
            "fragments": [{"kind": "alt", "label": "校验通过", "start_step": 1, "end_step": 3}],
        }), "sequence_all_kinds_alias")

        _assert_clean_svg(svg_charts.render_chart_spec({
            "type": "gantt_schedule",
            "items": [{"id": "g1", "label": "任务1", "start": 1, "end": 4, "progress": 50}, {"id": "g2", "label": "里程碑", "start": 4, "end": 4, "milestone": True}],
            "dependencies": [{"from": "g1", "to": "g2"}],
        }), "gantt_alias")

        _assert_clean_svg(svg_charts.render_chart_spec({
            "type": "burndown_chart",
            "days": ["W1", "W2", "W3", "W4"],
            "points": [80, 60, 45, 10],
            "scope_total": 80,
        }), "burndown_alias")

        # Negative assertions: non-dict and NaN/Inf rejected
        with self.assertRaises(ValueError):
            svg_charts.render_chart_spec(["not-a-dict"])  # type: ignore[arg-type]
        with self.assertRaises(ValueError):
            svg_charts.render_chart_spec({"type": "multiplier_hammer", "hero_pct": float("nan")})
        with self.assertRaises(ValueError):
            svg_charts.render_chart_spec({"type": "multiplier_hammer", "hero_pct": float("inf")})

    def test_03_void_tags_do_not_corrupt_parsers(self) -> None:
        slides_fragment = """
        <section class="slide" data-slide-id="cover-void" data-layout="hero" data-page-role="cover" data-time="01:00" data-notes="开场逐字稿。">
          <div class="keynote-bg-layer keynote-bg-stage bg-preset-aurora"></div>
          <div class="canvas-card center">
            <span class="eyebrow-pill c-badge is-accent"><span>STAGE 01</span><br><span>LAUNCH</span></span>
            <h1 class="stage-keynote-title is-single-line">医疗语义底座驱动全院智能体协同跃升</h1>
            <p class="text-base t-secondary">第一行说明<br>第二行说明<hr></p>
          </div>
          <footer class="meta-row"><span class="t-muted">架构组</span><span class="source-note">来源：内部基线<br></span><span class="slide-num">01 / 02</span></footer>
        </section>
        <section class="slide" data-slide-id="split-chart" data-layout="split" data-page-role="content" data-evidence="required" data-time="01:30" data-notes="核心架构拆解口径。">
          <header class="c-header">
            <div class="eyebrow-rule">ARCHITECTURE</div>
            <h1>统一医疗语义层打通临床路径并压降跨系统集成损耗</h1>
          </header>
          <div class="canvas-card is-grid-split">
            <div class="stage-open space-y-3">
              <div class="c-open-row"><span class="font-semibold t-primary">主索引对齐<br>实时校验</span><span class="c-metric-hammer-sm">3.2x</span></div>
              <section class="callout"><p class="text-sm t-secondary">内嵌子 section 标签不截断外层幻灯片。</p></section>
            </div>
            <div class="stage-open svg-stage">
              <script type="application/json" data-svg-chart>{"type": "marimekko_matrix", "columns": [{"name": "核心临床", "share": 65, "segments": [{"label": "语义层", "value": 60, "role": "sweet"}, {"label": "证据链", "value": 40, "role": "indigo"}]}, {"name": "运营管理", "share": 35, "segments": [{"label": "精细化", "value": 100, "role": "secondary"}]}]}</script>
            </div>
          </div>
          <footer class="meta-row"><span class="t-muted">战略咨询</span><span class="source-note">Source: 2026 标杆医院实测数据</span><span class="slide-num">02 / 02</span></footer>
        </section>
        """
        with tempfile.TemporaryDirectory() as tmp:
            tpath = Path(tmp)
            frag_file = tpath / "slides.html"
            frag_file.write_text(slides_fragment, encoding="utf-8")
            out_html = tpath / "deck.html"

            ns = argparse.Namespace(
                spec=None,
                slides_html=str(frag_file),
                project_dir=None,
                title="语义层与架构演进 & 实证",
                lang="zh-CN",
                theme="winning-clinical",
                theme_mode="dark",
                design_css=None,
                cover_bg_dark=None,
                cover_bg_light=None,
                closing_bg_dark=None,
                closing_bg_light=None,
            )
            inputs = build_standalone.load_build_inputs(ns)
            build_standalone.compile_deck(inputs, mode="standalone", out_path=out_html)

            compiled = out_html.read_text(encoding="utf-8")
            self.assertIn("layout-hero", compiled)
            self.assertIn("layout-split", compiled)

            # Audit static AST + MWG 1.0 + 5:7 split chart container width math (zero false-positive eff_px warning)
            qa = audit_deck.audit_html(out_html, dual_audit=True)
            self.assertEqual(qa["slideCount"], 2)
            self.assertEqual(qa["errors"], [], f"Unexpected audit errors: {qa['errors']}")
            self.assertEqual(qa["warnings"], [], f"Unexpected audit warnings: {qa['warnings']}")
            self.assertEqual(qa["mwgCompliance"]["passedGates"], 8)

            # deck_text extraction preserves nested eyebrow spans and nested <section>
            ext = deck_text.extract_deck(out_html)
            self.assertEqual(len(ext.slides), 2)
            self.assertEqual(ext.deck_title, "语义层与架构演进 & 实证")
            self.assertTrue(any("STAGE 01" in e and "LAUNCH" in e for e in ext.slides[0]["eyebrows"]))

            # export_pptx _SlideStructureParser state machine does not leak across void tags
            sp = export_pptx._SlideStructureParser()
            sp.feed(compiled)
            self.assertEqual(len(sp.slide_extras), 2)
            self.assertEqual(sp.footer_org, "架构组")
            self.assertIn("3.2x", sp.slide_extras[1]["hammers"])
            self.assertTrue(sp.slide_extras[1]["has_svg_or_demo"])

            # Round-trip unpack -> duplicate -> clean -> recompile
            work_dir = tpath / "unpacked"
            manifest = unpack_deck.unpack_html_deck(out_html, work_dir)
            self.assertEqual(manifest["title"], "语义层与架构演进 & 实证")
            unpack_deck.duplicate_slide(work_dir, "split-chart", "split-chart-copy", None)
            orphan = work_dir / "src" / "media" / "orphan.webp"
            orphan.parent.mkdir(parents=True, exist_ok=True)
            orphan.write_bytes(b"RIFF0000WEBPVP8 ")
            removed = unpack_deck.clean_orphans(work_dir)
            self.assertIn("orphan.webp", removed["removedMedia"])

            ns2 = argparse.Namespace(
                spec=None, slides_html=None, project_dir=str(work_dir),
                title="Presentation", lang="zh-CN", theme="swiss", theme_mode="dark",
                design_css=None, cover_bg_dark=None, cover_bg_light=None, closing_bg_dark=None, closing_bg_light=None,
            )
            inp2 = build_standalone.load_build_inputs(ns2)
            self.assertEqual(inp2["theme"], "winning-clinical")
            out_html2 = tpath / "rebuilt.html"
            build_standalone.compile_deck(inp2, mode="standalone", out_path=out_html2)
            ext2 = deck_text.extract_deck(out_html2)
            self.assertEqual(len(ext2.slides), 3)

    def test_04_security_path_traversal_zipslip_xxe_and_script_escape(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tpath = Path(tmp)
            secret_png = tpath / "secret.png"
            secret_png.write_bytes(b"\x89PNG\r\n\x1a\nsecret")
            sub = tpath / "sub"
            sub.mkdir()
            inside_svg = sub / "ok.svg"
            inside_svg.write_text('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10"></svg>', encoding="utf-8")

            with self.assertRaises(ValueError):
                build_standalone.inline_local_media('<img src="../secret.png" alt="x">', sub)

            safe_inlined = build_standalone.inline_local_media("<img src='ok.svg' alt='ok'>", sub)
            self.assertIn("data:image/svg+xml;base64,", safe_inlined)

            # Config-surface path traversal guards: stageBgs, --spec slide strings, --project-dir slides & stylesheet
            outside_slide = tpath / "outside_slide.html"
            outside_slide.write_text('<section class="slide" data-slide-id="x"></section>', encoding="utf-8")
            outside_css = tpath / "outside.css"
            outside_css.write_text("body { color: red; }", encoding="utf-8")

            with self.assertRaises(ValueError):
                build_standalone.merge_stage_bgs({}, {"cover_dark": "../secret.png"}, sub)

            bad_spec_slides = sub / "bad_slides_spec.json"
            bad_spec_slides.write_text(json.dumps({"title": "X", "slides": ["../outside_slide.html"]}), encoding="utf-8")
            with self.assertRaises(ValueError):
                build_standalone.load_build_inputs(
                    argparse.Namespace(
                        spec=str(bad_spec_slides), slides_html=None, project_dir=None,
                        title="X", lang="zh-CN", theme="swiss", theme_mode="dark", design_css=None,
                        cover_bg_dark=None, cover_bg_light=None, closing_bg_dark=None, closing_bg_light=None,
                    )
                )

            proj_evil = sub / "proj"
            (proj_evil / "src" / "slides").mkdir(parents=True)
            (proj_evil / "deck.config.json").write_text(
                json.dumps({"title": "X", "slides": {"directory": "src/slides", "order": ["../../../outside_slide.html"]}}),
                encoding="utf-8",
            )
            with self.assertRaises(ValueError):
                build_standalone.load_build_inputs(
                    argparse.Namespace(
                        spec=None, slides_html=None, project_dir=str(proj_evil),
                        title="X", lang="zh-CN", theme="swiss", theme_mode="dark", design_css=None,
                        cover_bg_dark=None, cover_bg_light=None, closing_bg_dark=None, closing_bg_light=None,
                    )
                )

            (proj_evil / "src" / "slides" / "01.html").write_text(
                '<section class="slide" data-slide-id="ok" data-layout="hero"></section>', encoding="utf-8"
            )
            (proj_evil / "deck.config.json").write_text(
                json.dumps({
                    "title": "X",
                    "slides": {"directory": "src/slides", "order": ["01.html"]},
                    "designSystem": {"stylesheet": "../../outside.css"},
                }),
                encoding="utf-8",
            )
            with self.assertRaises(ValueError):
                build_standalone.load_build_inputs(
                    argparse.Namespace(
                        spec=None, slides_html=None, project_dir=str(proj_evil),
                        title="X", lang="zh-CN", theme="swiss", theme_mode="dark", design_css=None,
                        cover_bg_dark=None, cover_bg_light=None, closing_bg_dark=None, closing_bg_light=None,
                    )
                )

            # apply_theme.js valid OOXML update + Zip-Slip rejection + Expat XXE rejection (plain, >4096B comment, UTF-16)
            node_bin = export_pptx.shutil.which("node")
            self.assertIsNotNone(node_bin, "Node.js is required for apply_theme.js tests")
            theme_json = tpath / "theme.json"
            theme_json.write_text(
                json.dumps(export_pptx.OOXML_THEMES[("winning-clinical", "dark")]),
                encoding="utf-8",
            )

            valid_pptx = tpath / "valid.pptx"
            with zipfile.ZipFile(valid_pptx, "w") as zf:
                zf.writestr("ppt/theme/theme1.xml", MINIMAL_THEME_XML)
            res_ok = subprocess.run(
                [node_bin, str(SCRIPT_DIR / "apply_theme.js"), str(valid_pptx), str(theme_json)],
                capture_output=True,
                text=True,
                timeout=15,
            )
            self.assertEqual(res_ok.returncode, 0, f"apply_theme.js failed: {res_ok.stderr}")
            with zipfile.ZipFile(valid_pptx, "r") as zf:
                updated_xml = zf.read("ppt/theme/theme1.xml").decode("utf-8")
            self.assertIn('val="38E8FF"', updated_xml)
            self.assertIn('val="080C1F"', updated_xml)
            self.assertIn('typeface="Microsoft YaHei"', updated_xml)

            evil_zip = tpath / "zipslip.pptx"
            with zipfile.ZipFile(evil_zip, "w") as zf:
                zf.writestr("ppt/theme/theme1.xml", MINIMAL_THEME_XML)
                zf.writestr("../escaped.txt", "pwned")
            res_slip = subprocess.run(
                [node_bin, str(SCRIPT_DIR / "apply_theme.js"), str(evil_zip), str(theme_json)],
                capture_output=True,
                text=True,
                timeout=15,
            )
            self.assertNotEqual(res_slip.returncode, 0)
            self.assertFalse((tpath.parent / "escaped.txt").exists())

            xxe_payloads: list[tuple[str, bytes]] = [
                (
                    "plain-xxe",
                    b'<?xml version="1.0"?><!DOCTYPE foo [<!ENTITY xxe "boom">]><a:theme xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">&xxe;</a:theme>',
                ),
                (
                    "padded-8kb-xxe",
                    b'<?xml version="1.0"?><!--' + (b"A" * 8192) + b'--><!DOCTYPE foo [<!ENTITY xxe "boom">]><a:theme xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">&xxe;</a:theme>',
                ),
                (
                    "utf16-xxe",
                    '<?xml version="1.0" encoding="UTF-16"?><!DOCTYPE foo [<!ENTITY xxe "boom">]><a:theme xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">&xxe;</a:theme>'.encode("utf-16"),
                ),
            ]
            for label, payload_bytes in xxe_payloads:
                xxe_zip = tpath / f"{label}.pptx"
                with zipfile.ZipFile(xxe_zip, "w") as zf:
                    zf.writestr("ppt/theme/theme1.xml", payload_bytes)
                res_xxe = subprocess.run(
                    [node_bin, str(SCRIPT_DIR / "apply_theme.js"), str(xxe_zip), str(theme_json)],
                    capture_output=True,
                    text=True,
                    timeout=15,
                )
                self.assertNotEqual(res_xxe.returncode, 0, f"{label} should have been blocked")

    def test_05_schema_design_tokens_and_wcag_contrast(self) -> None:
        comp = json.loads((SKILL_ROOT / "references/components.json").read_text(encoding="utf-8"))

        def css_classes(rel: str) -> set[str]:
            raw = (SKILL_ROOT / rel).read_text(encoding="utf-8")
            stripped = re.sub(r"/\*.*?\*/", "", raw, flags=re.S)
            self.assertNotIn("forced-color-adjust: none", stripped, f"{rel} must not use forced-color-adjust: none")
            return {c.replace("\\", "") for c in re.findall(r"\.((?:[a-zA-Z0-9_-]|\\.)+)", stripped)}

        core_c = css_classes("assets/core.css")
        mag_c = css_classes("assets/magazine.css")
        win_c = css_classes("assets/winning.css")

        self.assertEqual(set(comp["themes"]["swiss"]["classes"]) - core_c, set())
        self.assertEqual(set(comp["themes"]["magazine"]["classes"]) - (mag_c | core_c), set())
        self.assertEqual(set(comp["themes"]["winning-clinical"]["classes"]) - (win_c | core_c), set())
        all_defined_or_dynamic = core_c | mag_c | win_c | {"is-print-clone"}
        self.assertEqual(set(comp["runtimeClasses"]) - all_defined_or_dynamic, set())

        win_raw = (SKILL_ROOT / "assets/winning.css").read_text(encoding="utf-8")
        self.assertIn("--card-border: CanvasText;", win_raw)

        # Winning Clinical v4.0 Dual-Stage Optical Palette WCAG 2.2 AA/AAA assertions
        # 1) Dark stage (#080c1f canvas, #101736 card, #172148 elevated): AAA text (>=7.0) & accents
        for dark_surf in ("#080c1f", "#101736", "#172148"):
            self.assertGreaterEqual(wcag_contrast("#f8faff", dark_surf), 7.0)
            self.assertGreaterEqual(wcag_contrast("#d4e0f7", dark_surf), 7.0)
            self.assertGreaterEqual(wcag_contrast("#9eb3dc", dark_surf), 7.0)
            self.assertGreaterEqual(wcag_contrast("#38e8ff", dark_surf), 10.0)
            self.assertGreaterEqual(wcag_contrast("#a8a6ff", dark_surf), 7.0)
            self.assertGreaterEqual(wcag_contrast("#7e92c9", dark_surf), 3.0)
        self.assertGreaterEqual(wcag_contrast("#5ca8ff", "#101736"), 4.5)
        self.assertGreaterEqual(wcag_contrast("#ffc83d", "#101736"), 7.0)
        self.assertGreaterEqual(wcag_contrast("#ff8598", "#101736"), 4.5)
        self.assertGreaterEqual(wcag_contrast("#050b1d", "#38e8ff"), 10.0)
        self.assertGreaterEqual(wcag_contrast("#ffffff", "#0d65f2"), 4.5)
        self.assertGreaterEqual(wcag_contrast("#ffc83d", "#101e5a"), 7.0)
        self.assertGreaterEqual(wcag_contrast("#f8faff", "#101e5a"), 10.0)
        self.assertGreaterEqual(wcag_contrast("#2ee5c8", "#082830"), 4.5)
        self.assertGreaterEqual(wcag_contrast("#ffc83d", "#2b2009"), 4.5)
        self.assertGreaterEqual(wcag_contrast("#ff8598", "#361024"), 4.5)
        self.assertGreaterEqual(wcag_contrast("#ffffff", "#7f1d2d"), 4.5)

        # 2) Light 4-plane porcelain stage (#f6f9fe canvas, #ffffff card, #ebf2fc well): bidirectional AA/AAA
        for light_surf in ("#f6f9fe", "#ffffff", "#ebf2fc"):
            self.assertGreaterEqual(wcag_contrast("#0b162c", light_surf), 15.0)
            self.assertGreaterEqual(wcag_contrast("#243556", light_surf), 10.0)
            self.assertGreaterEqual(wcag_contrast("#4b5c7b", light_surf), 4.5)
            self.assertGreaterEqual(wcag_contrast("#526588", light_surf), 3.0)
            for iso_acc in ("#0b57d0", "#00668c", "#483ce0", "#8a5300", "#b42318", "#006b4f"):
                self.assertGreaterEqual(wcag_contrast(iso_acc, light_surf), 4.5)
        for solid_bg in ("#0b57d0", "#00668c", "#483ce0", "#b42318", "#006b4f", "#a22016"):
            self.assertGreaterEqual(wcag_contrast("#ffffff", solid_bg), 4.5)
        self.assertGreaterEqual(wcag_contrast("#006b4f", "#e6f6f0"), 4.5)
        self.assertGreaterEqual(wcag_contrast("#8a5300", "#fff4e2"), 4.5)
        self.assertGreaterEqual(wcag_contrast("#b42318", "#fdecec"), 4.5)
        self.assertGreaterEqual(wcag_contrast("#0b57d0", "#e7f0ff"), 4.5)
        self.assertGreaterEqual(wcag_contrast("#fff0b3", "#0842a0"), 7.0)
        self.assertGreaterEqual(wcag_contrast("#ffffff", "#0842a0"), 7.0)

        # Magazine & Swiss WCAG 2.2 AA assertions (text >= 4.5:1, control borders >= 3.0:1)
        self.assertGreaterEqual(wcag_contrast("#ec6e80", "#2a2521"), 4.5)
        self.assertGreaterEqual(wcag_contrast("#ec6e80", "#151311"), 4.5)
        self.assertGreaterEqual(wcag_contrast("#8a2d3c", "#f5f1e8"), 4.5)
        self.assertGreaterEqual(wcag_contrast("#6b4423", "#f5f1e8"), 4.5)
        self.assertGreaterEqual(wcag_contrast("#9a8f83", "#2a2521"), 3.0)
        self.assertGreaterEqual(wcag_contrast("#685f55", "#f5f1e8"), 3.0)
        self.assertGreaterEqual(wcag_contrast("#38bdf8", "#181b24"), 4.5)
        self.assertGreaterEqual(wcag_contrast("#002fa7", "#f3f4f6"), 4.5)
        self.assertGreaterEqual(wcag_contrast("#0369a1", "#f3f4f6"), 4.5)
        self.assertGreaterEqual(wcag_contrast("#5c6b7a", "#f3f4f6"), 3.0)
        self.assertGreaterEqual(wcag_contrast("#8a96a3", "#181b24"), 3.0)

    def test_06_c_err_01_negative_gates_and_mwg_motion(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tpath = Path(tmp)
            spec = {
                "title": "门禁负向验证",
                "theme": "swiss",
                "themeMode": "dark",
                "slides": [
                    {
                        "id": "gate-cover",
                        "layout": "hero",
                        "role": "cover",
                        "time": "01:00",
                        "notes": "备注。",
                        "html": '<div class="canvas-card center"><h1 class="stage-keynote-title is-single-line">架构收敛测试</h1></div>',
                    }
                ],
            }
            spec_file = tpath / "spec.json"
            spec_file.write_text(json.dumps(spec, ensure_ascii=False), encoding="utf-8")
            bad_css = tpath / "bad_motion.css"
            bad_css.write_text("@keyframes rogueSpin { to { rotate: 360deg; } } .rogue { animation: rogueSpin 1s infinite; }", encoding="utf-8")

            ns = argparse.Namespace(
                spec=str(spec_file), slides_html=None, project_dir=None,
                title="门禁负向验证", lang="zh-CN", theme="swiss", theme_mode="dark",
                design_css=str(bad_css), cover_bg_dark=None, cover_bg_light=None, closing_bg_dark=None, closing_bg_light=None,
            )
            out_html = tpath / "deck.html"
            build_standalone.compile_deck(build_standalone.load_build_inputs(ns), mode="standalone", out_path=out_html)

            # MWG-MOTION-01 must detect unguarded @keyframes in custom CSS despite core.css having prefers-reduced-motion
            qa_motion = audit_deck.audit_html(out_html)
            self.assertEqual(qa_motion["mwgCompliance"]["passedGates"], 7)
            self.assertTrue(any("MWG-MOTION-01" in w for w in qa_motion["warnings"]))

            # Missing --baseline file must fail per C-ERR-01
            qa_base = audit_deck.audit_html(out_html, baseline_path=tpath / "missing_baseline.html")
            self.assertFalse(qa_base["passed"])
            self.assertFalse(qa_base["baseline"]["enabled"])
            self.assertTrue(any("[BASELINE-ERROR]" in e for e in qa_base["errors"]))

            # Missing browser binary when --dom-probe is requested must fail per C-ERR-01
            qa_probe_fail = audit_deck.audit_html(
                out_html,
                dom_probe=True,
                browser_override=str(tpath / "nonexistent_chrome.exe"),
            )
            self.assertFalse(qa_probe_fail["passed"])
            self.assertTrue(any("[DOM-PROBE-ERROR]" in e for e in qa_probe_fail["errors"]))

            # Missing browser binary in export_pptx rasterizer must raise RuntimeError per C-ERR-01
            with self.assertRaises(RuntimeError):
                export_pptx.rasterize_slide_visuals(out_html, [0], browser_override=str(tpath / "nonexistent_chrome.exe"))

    def test_07_live_cdp_dom_probe_screenshots_overflow_and_2x_crop(self) -> None:
        browser = _cdp_host.find_chromium_binary()
        self.assertIsNotNone(browser, "Installed Chrome/Edge binary required on host for live CDP E2E test")

        with tempfile.TemporaryDirectory() as tmp:
            tpath = Path(tmp)
            spec_clean = {
                "title": "CDP 真实渲染几何验收",
                "theme": "winning-clinical",
                "themeMode": "dark",
                "slides": [
                    {
                        "id": "hero-open",
                        "layout": "hero",
                        "role": "cover",
                        "time": "01:00",
                        "notes": "开场逐字稿口径。",
                        "html": (
                            '<div class="keynote-bg-layer keynote-bg-stage bg-preset-aurora"></div>'
                            '<div class="canvas-card center">'
                            '<span class="eyebrow-pill c-badge is-accent">WINEX CLINICAL</span>'
                            '<h1 class="stage-keynote-title is-single-line">从表单系统迈向医疗语义层与多智能体协同临床底座</h1>'
                            '<p class="text-base t-secondary mt-3">零第三方依赖原生 CDP 几何探针与双场色板闭环实证</p>'
                            '</div>'
                            '<footer class="meta-row"><span class="t-muted">战略咨询部</span><span class="slide-num">01 / 02</span></footer>'
                        ),
                    },
                    {
                        "id": "arch-proof",
                        "layout": "split",
                        "role": "content",
                        "evidence": "required",
                        "time": "01:30",
                        "notes": "核心架构页讲稿。",
                        "html": (
                            '<header class="c-header"><div class="eyebrow-rule">EVIDENCE MESH</div>'
                            '<h1>医疗语义层耦合证据链审计实现临床辅助决策全链路可追溯</h1></header>'
                            '<div class="canvas-card is-grid-split">'
                            '<div class="stage-open space-y-3">'
                            '<div class="c-open-row"><span class="font-semibold t-primary">主索引实时归一</span><span class="c-metric-hammer-sm">5.0x</span></div>'
                            '<div class="c-case-card"><div class="case-avatar">协</div><div class="case-info"><div class="case-name">标杆三甲医院临床验证</div><div class="case-scene">病历内涵质控与循证核验</div><div class="case-result">文书耗时下降 42%，拦截率达 99.2%</div></div></div>'
                            '</div>'
                            '<div class="stage-open svg-stage">'
                            '<script type="application/json" data-svg-chart>{"type": "multiplier_hammer"}</script>'
                            '</div>'
                            '</div>'
                            '<footer class="meta-row"><span class="t-muted">战略咨询部</span><span class="source-note">Source: 标杆医院阶段验收回执</span><span class="slide-num">02 / 02</span></footer>'
                        ),
                    },
                ],
            }
            spec_file = tpath / "clean_spec.json"
            spec_file.write_text(json.dumps(spec_clean, ensure_ascii=False), encoding="utf-8")
            clean_html = tpath / "clean_deck.html"
            ns = argparse.Namespace(
                spec=str(spec_file), slides_html=None, project_dir=None,
                title="CDP 真实渲染几何验收", lang="zh-CN", theme="winning-clinical", theme_mode="dark",
                design_css=None, cover_bg_dark=None, cover_bg_light=None, closing_bg_dark=None, closing_bg_light=None,
            )
            build_standalone.compile_deck(build_standalone.load_build_inputs(ns), mode="standalone", out_path=clean_html)

            shots_dir = tpath / "shots"
            qa_live = audit_deck.audit_html(
                clean_html,
                dual_audit=True,
                dom_probe=True,
                screenshots_dir=shots_dir,
                slide_spec="1-2",
                strict=True,
            )
            self.assertTrue(qa_live["domProbeExecuted"])
            self.assertEqual(qa_live["errors"], [], f"Live strict QA failed: {qa_live['errors']} | warns={qa_live['warnings']}")
            self.assertTrue(qa_live["passed"])
            self.assertEqual(len(qa_live["screenshots"]), 2)

            shot1 = Path(qa_live["screenshots"][0]).read_bytes()
            self.assertEqual(shot1[:8], b"\x89PNG\r\n\x1a\n")
            w_px, h_px = struct.unpack(">II", shot1[16:24])
            self.assertEqual((w_px, h_px), (1920, 1080))

            # Verify 2x cropped visual rasterization for PPTX bridge
            crops = export_pptx.rasterize_slide_visuals(clean_html, [1])
            self.assertIn(1, crops)
            self.assertTrue(crops[1]["dataUri"].startswith("image/png;base64,"))
            crop_bytes = base64.b64decode(crops[1]["dataUri"].split(",", 1)[1])
            self.assertEqual(crop_bytes[:8], b"\x89PNG\r\n\x1a\n")
            cw_px, ch_px = struct.unpack(">II", crop_bytes[16:24])
            self.assertGreater(cw_px, 1200)  # 2x scale crop of ~971px column -> >1800px physical width
            self.assertGreater(ch_px, 400)

            # Verify live DOM probe catches real vertical clipping on overflowing slide
            overflow_spec = {
                "title": "溢出捕获测试",
                "theme": "swiss",
                "themeMode": "dark",
                "slides": [
                    {
                        "id": "overflow-slide",
                        "layout": "split",
                        "role": "content",
                        "time": "01:00",
                        "notes": "测试溢出。",
                        "html": (
                            '<header class="c-header"><h1>超长内容块触发真实浏览器垂直滚动高度溢出拦截验证</h1></header>'
                            '<div class="canvas-card"><div class="surface-card p-8" style="min-height: 1500px;">超高内容块</div></div>'
                            '<footer class="meta-row"><span class="t-muted">QA</span><span class="slide-num">01 / 01</span></footer>'
                        ),
                    }
                ],
            }
            ov_spec_file = tpath / "ov.json"
            ov_spec_file.write_text(json.dumps(overflow_spec, ensure_ascii=False), encoding="utf-8")
            ov_html = tpath / "ov.html"
            ns_ov = argparse.Namespace(
                spec=str(ov_spec_file), slides_html=None, project_dir=None,
                title="溢出捕获测试", lang="zh-CN", theme="swiss", theme_mode="dark",
                design_css=None, cover_bg_dark=None, cover_bg_light=None, closing_bg_dark=None, closing_bg_light=None,
            )
            build_standalone.compile_deck(build_standalone.load_build_inputs(ns_ov), mode="standalone", out_path=ov_html)
            qa_ov = audit_deck.audit_html(ov_html, dom_probe=True)
            self.assertFalse(qa_ov["passed"])
            self.assertTrue(any("[DOM-BOX]" in e for e in qa_ov["errors"]), f"Expected [DOM-BOX] error, got: {qa_ov['errors']}")

    @staticmethod
    def _decode_png_center_rgb(png_bytes: bytes) -> tuple[int, int, int]:
        pos = 8
        idat = bytearray()
        w = h = ct = 0
        while pos < len(png_bytes):
            ln = struct.unpack(">I", png_bytes[pos : pos + 4])[0]
            tag = png_bytes[pos + 4 : pos + 8]
            data = png_bytes[pos + 8 : pos + 8 + ln]
            if tag == b"IHDR":
                w, h, _bd, ct = struct.unpack(">IIBB", data[:10])
            elif tag == b"IDAT":
                idat.extend(data)
            pos += 12 + ln
        raw = zlib.decompress(bytes(idat))
        bpp = 4 if ct == 6 else 3
        stride = w * bpp
        prev = bytearray(stride)
        idx = 0
        for y in range(h):
            ft = raw[idx]
            idx += 1
            row = bytearray(raw[idx : idx + stride])
            idx += stride
            if ft == 1:
                for i in range(bpp, stride):
                    row[i] = (row[i] + row[i - bpp]) & 0xFF
            elif ft == 2:
                for i in range(stride):
                    row[i] = (row[i] + prev[i]) & 0xFF
            elif ft == 3:
                for i in range(stride):
                    a = row[i - bpp] if i >= bpp else 0
                    row[i] = (row[i] + ((a + prev[i]) >> 1)) & 0xFF
            elif ft == 4:
                for i in range(stride):
                    a = row[i - bpp] if i >= bpp else 0
                    b = prev[i]
                    c = prev[i - bpp] if i >= bpp else 0
                    p = a + b - c
                    pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                    pr = a if (pa <= pb and pa <= pc) else (b if pb <= pc else c)
                    row[i] = (row[i] + pr) & 0xFF
            prev = row
            if y == h // 2:
                cx = (w // 2) * bpp
                return (row[cx], row[cx + 1], row[cx + 2])
        raise AssertionError("Failed to decode center PNG pixel")

    @staticmethod
    def _make_solid_png(w: int, h: int, r: int, g: int, b: int) -> bytes:
        def chunk(tag: bytes, payload: bytes) -> bytes:
            return struct.pack(">I", len(payload)) + tag + payload + struct.pack(">I", zlib.crc32(tag + payload) & 0xFFFFFFFF)

        raw = b"".join(b"\x00" + bytes([r, g, b]) * w for _ in range(h))
        return (
            b"\x89PNG\r\n\x1a\n"
            + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw))
            + chunk(b"IEND", b"")
        )

    def test_08_cdp_raster_pixel_fidelity_and_theme_override(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            spec = {
                "title": "Pixel & Theme Override Probe",
                "theme": "swiss",
                "themeMode": "dark",
                "slides": [
                    {
                        "id": "s1", "layout": "hero", "role": "cover", "time": "01:00", "notes": "n1",
                        "html": '<div class="canvas-card center"><h1 class="stage-keynote-title">Cover</h1></div>',
                    },
                    {
                        "id": "s2", "layout": "split", "role": "content", "time": "01:00", "notes": "n2",
                        "html": (
                            '<header class="c-header"><h1>第二页绿色图表真实像素验证测试标题</h1></header>'
                            '<div class="canvas-card is-grid-split"><div class="surface-card p-6"><p>说明</p></div>'
                            '<div class="svg-stage"><svg viewBox="0 0 800 500" width="800" height="500">'
                            '<rect width="800" height="500" fill="#00ff00"/></svg></div></div>'
                        ),
                    },
                    {
                        "id": "s3", "layout": "split", "role": "content", "time": "01:00", "notes": "n3",
                        "html": (
                            '<header class="c-header"><h1>第三页红色图表防串帧残影验证标题</h1></header>'
                            '<div class="canvas-card is-grid-split"><div class="surface-card p-6"><p>说明</p></div>'
                            '<div class="svg-stage"><svg viewBox="0 0 800 500" width="800" height="500">'
                            '<rect width="800" height="500" fill="#ff0000"/></svg></div></div>'
                        ),
                    },
                    {
                        "id": "s4", "layout": "split", "role": "content", "time": "01:00", "notes": "n4",
                        "html": (
                            '<header class="c-header"><h1>第四页主题模式覆写语义变量同步测试</h1></header>'
                            '<div class="canvas-card is-grid-split"><div class="surface-card p-6"><p>说明</p></div>'
                            '<div class="svg-stage"><svg viewBox="0 0 800 500" width="800" height="500">'
                            '<rect width="800" height="500" fill="var(--svg-surface)"/></svg></div></div>'
                        ),
                    },
                ],
            }
            sf = t / "spec.json"
            sf.write_text(json.dumps(spec, ensure_ascii=False), encoding="utf-8")
            hf = t / "deck.html"
            ns = argparse.Namespace(
                spec=str(sf), slides_html=None, project_dir=None, title="Pixel Probe",
                lang="zh-CN", theme="swiss", theme_mode="dark", design_css=None,
                cover_bg_dark=None, cover_bg_light=None, closing_bg_dark=None, closing_bg_light=None,
            )
            build_standalone.compile_deck(build_standalone.load_build_inputs(ns), mode="standalone", out_path=hf)

            crops = export_pptx.rasterize_slide_visuals(hf, [1, 2])
            rgb2 = self._decode_png_center_rgb(base64.b64decode(crops[1]["dataUri"].split(",", 1)[1]))
            rgb3 = self._decode_png_center_rgb(base64.b64decode(crops[2]["dataUri"].split(",", 1)[1]))
            self.assertGreater(rgb2[1], 220, f"Slide 2 expected bright green, got {rgb2}")
            self.assertLess(rgb2[0], 30, f"Slide 2 expected low red, got {rgb2}")
            self.assertGreater(rgb3[0], 220, f"Slide 3 expected bright red, got {rgb3}")
            self.assertLess(rgb3[1], 30, f"Slide 3 expected zero green ghosting from Slide 2, got {rgb3}")

            light_crops = export_pptx.rasterize_slide_visuals(hf, [3], mode_override="light")
            rgb4_light = self._decode_png_center_rgb(base64.b64decode(light_crops[3]["dataUri"].split(",", 1)[1]))
            self.assertGreater(min(rgb4_light), 200, f"Light mode override did not flip --svg-surface: {rgb4_light}")

    def test_09_deck_text_footer_isolation_and_ooxml_clrmap(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            html = """<!doctype html><html data-theme="winning-clinical" data-theme-mode="dark"><head><title>T</title></head><body>
            <section class="slide" data-slide-id="s1" data-layout="hero" data-page-role="cover">
              <div class="canvas-card center"><h1>主标题</h1></div>
              <footer class="meta-row"><span class="t-muted">战略咨询部</span><span class="slide-num">01 / 02</span></footer>
            </section>
            <section class="slide" data-slide-id="s2" data-layout="split" data-page-role="content">
              <header><h1>第二页因果判断标题压降跨系统集成损耗</h1></header>
              <div class="canvas-card"><h3>小节标题</h3><p>正文段落</p></div>
              <footer class="meta-row"><span class="t-muted">战略咨询部</span><span class="source-note">来源：实测<br></span><span class="slide-num">02 / 02</span></footer>
            </section>
            </body></html>"""
            hp = t / "t.html"
            hp.write_text(html, encoding="utf-8")
            ext = deck_text.extract_deck(hp)
            self.assertEqual(ext.footer_org, "战略咨询部")
            self.assertEqual(ext.slides[0]["blocks"], [])
            self.assertEqual(ext.slides[1]["blocks"], ["### 小节标题", "正文段落"])
            self.assertEqual(ext.slides[1]["sources"], ["来源：实测"])

            # Verify winning-clinical v4.0 dark & light palette parity with assets/winning.css
            win_css = (SKILL_ROOT / "assets" / "winning.css").read_text(encoding="utf-8").lower()
            self.assertIn("--accent: #38e8ff;", win_css)
            self.assertIn("--accent-secondary: #5ca8ff;", win_css)
            self.assertEqual(_ooxml_theme.OOXML_THEMES[("winning-clinical", "dark")]["colors"]["accent1"], "38E8FF")
            self.assertEqual(_ooxml_theme.OOXML_THEMES[("winning-clinical", "dark")]["colors"]["accent2"], "5CA8FF")
            self.assertEqual(_ooxml_theme.OOXML_THEMES[("winning-clinical", "dark")]["colors"]["accent5"], "FF8598")
            self.assertEqual(_ooxml_theme.OOXML_THEMES[("winning-clinical", "light")]["colors"]["accent1"], "0B57D0")
            self.assertEqual(_ooxml_theme.OOXML_THEMES[("winning-clinical", "light")]["colors"]["accent5"], "B42318")

            # Verify _ooxml_theme inserts <a:ea>, flips <p:clrMap>, and blocks <a:srgbClr val="bg2"/>
            theme_no_ea = MINIMAL_THEME_XML.replace('<a:ea typeface=""/>', "")
            master_xml = '<p:sldMaster xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main"><p:clrMap bg1="lt1" tx1="dk1" bg2="lt2" tx2="dk2" accent1="accent1"/></p:sldMaster>'
            z_dark = t / "dark.pptx"
            with zipfile.ZipFile(z_dark, "w") as zf:
                zf.writestr("ppt/theme/theme1.xml", theme_no_ea)
                zf.writestr("ppt/slideMasters/slideMaster1.xml", master_xml)
            _ooxml_theme.apply_ooxml_theme(z_dark, _ooxml_theme.OOXML_THEMES[("winning-clinical", "dark")])
            with zipfile.ZipFile(z_dark, "r") as zf:
                t_out = zf.read("ppt/theme/theme1.xml").decode("utf-8")
                m_out = zf.read("ppt/slideMasters/slideMaster1.xml").decode("utf-8")
            self.assertIn('<a:ea typeface="Microsoft YaHei"/>', t_out)
            self.assertIn('bg1="dk1"', m_out)
            self.assertIn('tx1="lt1"', m_out)

            z_bad = t / "bad.pptx"
            with zipfile.ZipFile(z_bad, "w") as zf:
                zf.writestr("ppt/theme/theme1.xml", MINIMAL_THEME_XML)
                zf.writestr("ppt/slides/slide1.xml", '<p:sld xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"><a:srgbClr val="bg2"/></p:sld>')
            with self.assertRaises(RuntimeError):
                _ooxml_theme.apply_ooxml_theme(z_bad, _ooxml_theme.OOXML_THEMES[("swiss", "light")])

    def test_10_export_pptx_e2e_dom_and_template_modes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            png_b64 = base64.b64encode(self._make_solid_png(64, 48, 30, 120, 220)).decode("ascii")
            bento_cells = "".join(
                f'<div class="bento-cell bento-4x1 surface-card p-3"><div class="item-title">BENTO_{i:02d}</div><p class="text-xs t-secondary">指标项 {i}</p></div>'
                for i in range(1, 11)
            )
            spec = {
                "title": "PPTX 端到端全链路验证 & 测试",
                "theme": "swiss",
                "themeMode": "dark",
                "slides": [
                    {
                        "id": "cover", "layout": "hero", "role": "cover", "chapter": "Overview", "time": "01:00", "notes": "封面备注。",
                        "html": (
                            '<div class="canvas-card center">'
                            '<span class="eyebrow-pill c-badge is-accent">STAGE 01</span>'
                            '<h1 class="stage-keynote-title is-single-line">端到端网页幻灯片转原生可编辑演示文稿验证</h1>'
                            '</div>'
                            '<footer class="meta-row"><span class="t-muted">战略咨询 &amp; 架构组</span><span class="slide-num">01 / 05</span></footer>'
                        ),
                    },
                    {
                        "id": "split-img-svg", "layout": "split", "role": "content", "chapter": "Architecture", "evidence": "required", "time": "01:30", "notes": "图文混排备注。",
                        "html": (
                            '<header class="c-header"><div class="eyebrow-rule">HYBRID VISUAL</div>'
                            '<h1>语义卡片结合位图与参数化矢量图谱重构双栏视觉表现力</h1></header>'
                            '<div class="canvas-card is-grid-split">'
                            '<div class="stage-open space-y-3">'
                            '<div class="surface-card p-4"><h3>核心结论卡</h3><p class="text-sm t-secondary">保留标题与正文层级</p></div>'
                            f'<img src="data:image/png;base64,{png_b64}" alt="嵌入测试位图" style="width:180px;height:120px;"/>'
                            '</div>'
                            '<div class="stage-open svg-stage"><script type="application/json" data-svg-chart>{"type": "multiplier_hammer"}</script></div>'
                            '</div>'
                            '<footer class="meta-row"><span class="t-muted">战略咨询 &amp; 架构组</span><span class="source-note">Source: 内部基准实测</span><span class="slide-num">02 / 05</span></footer>'
                        ),
                    },
                    {
                        "id": "table-kpi", "layout": "table1-scorecard", "role": "content", "chapter": "Metrics", "time": "01:20", "notes": "表格备注。",
                        "html": (
                            '<header class="c-header"><h1>原生表格与关键数值指标在双轨导出下保持完整呈现</h1></header>'
                            '<div class="canvas-card is-grid-split">'
                            '<div class="surface-elevated p-5"><div class="c-metric-hammer">99.4%</div><p class="text-sm t-muted">自动化校验覆盖率</p></div>'
                            '<table class="c-table-editorial"><thead><tr><th>维度</th><th>基线</th><th>目标</th></tr></thead>'
                            '<tbody><tr><td>延迟</td><td>420 ms</td><td>45 ms</td></tr><tr><td>保真度</td><td>62%</td><td>98%</td></tr></tbody></table>'
                            '</div>'
                            '<footer class="meta-row"><span class="t-muted">战略咨询 &amp; 架构组</span><span class="slide-num">03 / 05</span></footer>'
                        ),
                    },
                    {
                        "id": "bento-10", "layout": "bento-summary", "role": "summary", "chapter": "Summary", "time": "01:00", "notes": "Bento十格备注。",
                        "html": (
                            '<header class="c-header"><h1>高密度十格总览墙验证零静默截断能力</h1></header>'
                            f'<div class="canvas-card layout-bento-summary flex-1 min-h-0"><div class="c-bento-grid">{bento_cells}</div></div>'
                            '<footer class="meta-row"><span class="t-muted">战略咨询 &amp; 架构组</span><span class="slide-num">04 / 05</span></footer>'
                        ),
                    },
                    {
                        "id": "role-tabs", "layout": "role-pitch", "role": "content", "chapter": "Overview", "time": "01:30", "notes": "双页签备注。",
                        "html": (
                            '<header class="c-header"><h1>交互式多角色页签在导出阶段自动展开为独立幻灯片</h1></header>'
                            '<div class="canvas-card flex-1" data-tabs>'
                            '<div class="c-tabs-bar" role="tablist">'
                            '<button type="button" class="c-tab-btn is-active" role="tab" aria-selected="true" data-tab-target="cio">院长/CIO视角</button>'
                            '<button type="button" class="c-tab-btn" role="tab" aria-selected="false" data-tab-target="cfo">财务/运营视角</button>'
                            '</div>'
                            '<div class="c-tab-panels">'
                            '<div class="c-tab-panel is-active" data-tab-panel="cio"><div class="surface-card p-6"><p>TAB_PANEL_CIO_CONTENT</p></div></div>'
                            '<div class="c-tab-panel" data-tab-panel="cfo"><div class="surface-card p-6"><p>TAB_PANEL_CFO_CONTENT</p></div></div>'
                            '</div></div>'
                            '<footer class="meta-row"><span class="t-muted">战略咨询 &amp; 架构组</span><span class="slide-num">05 / 05</span></footer>'
                        ),
                    },
                ],
            }
            sf = t / "e2e.json"
            sf.write_text(json.dumps(spec, ensure_ascii=False), encoding="utf-8")
            hf = t / "e2e.html"
            ns = argparse.Namespace(
                spec=str(sf), slides_html=None, project_dir=None, title="PPTX 端到端全链路验证 & 测试",
                lang="zh-CN", theme="swiss", theme_mode="dark", design_css=None,
                cover_bg_dark=None, cover_bg_light=None, closing_bg_dark=None, closing_bg_light=None,
            )
            build_standalone.compile_deck(build_standalone.load_build_inputs(ns), mode="standalone", out_path=hf)

            out_dom_dark = t / "dom_dark.pptx"
            out_dom_light = t / "dom_light.pptx"
            out_tpl = t / "tpl.pptx"

            export_pptx.export_to_pptx(hf, out_dom_dark)
            export_pptx.export_to_pptx(hf, out_dom_light, theme_override="winning-clinical", mode_override="light")
            export_pptx.export_to_pptx(hf, out_tpl, no_raster=True)

            for pptx_path, expect_dark in ((out_dom_dark, True), (out_dom_light, False), (out_tpl, True)):
                self.assertTrue(pptx_path.is_file() and pptx_path.stat().st_size > 10000)
                with zipfile.ZipFile(pptx_path, "r") as zf:
                    names = set(zf.namelist())
                    for name in names:
                        if name.endswith(".xml") or name.endswith(".rels"):
                            raw = zf.read(name)
                            ET.fromstring(raw)  # Must parse cleanly as valid XML
                            txt = raw.decode("utf-8", errors="replace")
                            self.assertIsNone(_ooxml_theme.BAD_SRGB_RE.search(txt), f"Invalid srgbClr in {name}")

                    master_txt = zf.read("ppt/slideMasters/slideMaster1.xml").decode("utf-8")
                    if expect_dark:
                        self.assertIn('bg1="dk1"', master_txt)
                    else:
                        self.assertIn('bg1="lt1"', master_txt)

                    # WS_STAGE layout (slideLayout1.xml) must NOT carry footer/slideNumber
                    layout1 = zf.read("ppt/slideLayouts/slideLayout1.xml").decode("utf-8")
                    self.assertNotIn("sldNum", layout1)

                    slide_files = sorted(n for n in names if re.match(r"^ppt/slides/slide\d+\.xml$", n))
                    all_slides_txt = "\n".join(zf.read(sn).decode("utf-8") for sn in slide_files)
                    self.assertNotIn("### ", all_slides_txt)
                    notes_txt = "\n".join(
                        zf.read(n).decode("utf-8") for n in names if re.match(r"^ppt/notesSlides/notesSlide\d+\.xml$", n)
                    )
                    self.assertIn("封面备注", notes_txt)

                    if pptx_path != out_tpl:
                        self.assertEqual(len(slide_files), 6, f"Expected 6 slides (5 + 1 expanded tab), got {len(slide_files)}")
                        for i in range(1, 11):
                            self.assertIn(f"BENTO_{i:02d}", all_slides_txt)
                        self.assertIn("TAB_PANEL_CIO_CONTENT", all_slides_txt)
                        self.assertIn("TAB_PANEL_CFO_CONTENT", all_slides_txt)
                        self.assertIn("99.4%", all_slides_txt)
                        self.assertIn("420 ms", all_slides_txt)
                        media_pngs = [n for n in names if n.startswith("ppt/media/") and n.endswith(".png")]
                        self.assertGreaterEqual(len(media_pngs), 2, "Expected both embedded <img> and rasterized SVG PNGs")
                        for mp in media_pngs:
                            self.assertEqual(zf.read(mp)[:8], b"\x89PNG\r\n\x1a\n")
                        # Cover slide must not leak footer org text into subtitle
                        cover_txt = zf.read("ppt/slides/slide1.xml").decode("utf-8")
                        self.assertNotIn("战略咨询", cover_txt)
                    else:
                        self.assertEqual(len(slide_files), 5)
                        for i in range(1, 11):
                            self.assertIn(f"BENTO_{i:02d}", all_slides_txt)
                        self.assertIn("99.4%", all_slides_txt)
                        self.assertIn("420 ms", all_slides_txt)

                with zipfile.ZipFile(out_dom_light, "r") as zf_light:
                    th_light = zf_light.read("ppt/theme/theme1.xml").decode("utf-8")
                    self.assertIn('val="0B57D0"', th_light)
                    self.assertIn('val="F6F9FE"', th_light)
                    self.assertIn('typeface="Microsoft YaHei"', th_light)

    @staticmethod
    def _decode_png_pixel_rgb(png_bytes: bytes, target_x: int, target_y: int) -> tuple[int, int, int]:
        assert png_bytes[:8] == b"\x89PNG\r\n\x1a\n"
        pos = 8
        w = h = ct = 0
        idat = bytearray()
        while pos < len(png_bytes):
            ln = struct.unpack(">I", png_bytes[pos : pos + 4])[0]
            tag = png_bytes[pos + 4 : pos + 8]
            data = png_bytes[pos + 8 : pos + 8 + ln]
            if tag == b"IHDR":
                w, h, _bd, ct = struct.unpack(">IIBB", data[:10])
            elif tag == b"IDAT":
                idat.extend(data)
            pos += 12 + ln
        raw = zlib.decompress(bytes(idat))
        bpp = 4 if ct == 6 else 3
        stride = w * bpp
        prev = bytearray(stride)
        idx = 0
        for y in range(h):
            ft = raw[idx]
            idx += 1
            row = bytearray(raw[idx : idx + stride])
            idx += stride
            if ft == 1:
                for i in range(bpp, stride):
                    row[i] = (row[i] + row[i - bpp]) & 0xFF
            elif ft == 2:
                for i in range(stride):
                    row[i] = (row[i] + prev[i]) & 0xFF
            elif ft == 3:
                for i in range(stride):
                    a = row[i - bpp] if i >= bpp else 0
                    row[i] = (row[i] + ((a + prev[i]) >> 1)) & 0xFF
            elif ft == 4:
                for i in range(stride):
                    a = row[i - bpp] if i >= bpp else 0
                    b = prev[i]
                    c = prev[i - bpp] if i >= bpp else 0
                    p = a + b - c
                    pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                    pr = a if (pa <= pb and pa <= pc) else (b if pb <= pc else c)
                    row[i] = (row[i] + pr) & 0xFF
            prev = row
            if y == target_y:
                px = target_x * bpp
                return (row[px], row[px + 1], row[px + 2])
        raise AssertionError(f"Pixel ({target_x}, {target_y}) out of PNG bounds ({w}x{h})")

    @staticmethod
    def _make_scene_png(
        w: int,
        h: int,
        bg_rgb: tuple[int, int, int],
        boxes: list[tuple[int, int, int, int, tuple[int, int, int], tuple[int, int, int] | None, int]],
    ) -> bytes:
        """Build a synthetic 24-bit PNG with axis-aligned filled/bordered rectangles for Scheme 1B tests."""
        def chunk(tag: bytes, payload: bytes) -> bytes:
            return struct.pack(">I", len(payload)) + tag + payload + struct.pack(">I", zlib.crc32(tag + payload) & 0xFFFFFFFF)

        bg_px = bytes(bg_rgb)
        buf = bytearray(bg_px * (w * h))
        for bx, by, bw, bh, fill_rgb, border_rgb, bw_px in boxes:
            x2 = min(w, bx + bw)
            y2 = min(h, by + bh)
            fill_b = bytes(fill_rgb)
            bdr_b = bytes(border_rgb) if border_rgb else fill_b
            for yy in range(max(0, by), y2):
                row_off = yy * w * 3
                is_tb_bdr = border_rgb is not None and (yy < by + bw_px or yy >= y2 - bw_px)
                if is_tb_bdr:
                    buf[row_off + bx * 3 : row_off + x2 * 3] = bdr_b * (x2 - bx)
                else:
                    if border_rgb is not None and bw_px > 0:
                        lx2 = min(x2, bx + bw_px)
                        rx1 = max(bx, x2 - bw_px)
                        buf[row_off + bx * 3 : row_off + lx2 * 3] = bdr_b * (lx2 - bx)
                        if rx1 > lx2:
                            buf[row_off + lx2 * 3 : row_off + rx1 * 3] = fill_b * (rx1 - lx2)
                        buf[row_off + rx1 * 3 : row_off + x2 * 3] = bdr_b * (x2 - rx1)
                    else:
                        buf[row_off + bx * 3 : row_off + x2 * 3] = fill_b * (x2 - bx)

        stride = w * 3
        raw = b"".join(b"\x00" + bytes(buf[y * stride : (y + 1) * stride]) for y in range(h))
        return (
            b"\x89PNG\r\n\x1a\n"
            + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw, level=1))
            + chunk(b"IEND", b"")
        )

    def test_11_hybrid_stitching_unification_table_and_grpsp(self) -> None:
        iframe_slide_doc = """<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><style>
        *{margin:0;padding:0;box-sizing:border-box;}
        html,body{width:1920px;height:1080px;overflow:hidden;font-family:"Microsoft YaHei",sans-serif;}
        section.slide{position:relative;width:1920px;height:1080px;background:linear-gradient(180deg,#ffffff 0%,#f7f4f3 100%);}
        .card{position:absolute;left:100px;top:240px;width:760px;height:420px;background:#ffffff;border:1.5px solid #e1b8b4;border-radius:16px;padding:24px;}
        .card h3{font-size:28px;color:#a31517;margin-bottom:16px;}
        ul.pts{list-style:none;display:flex;flex-direction:column;gap:14px;}
        ul.pts li{position:relative;padding-left:20px;font-size:21px;line-height:1.4;color:#333333;}
        ul.pts li::before{content:"";position:absolute;left:0;top:11px;width:8px;height:8px;border-radius:50%;background:#a31517;}
        ul.pts li strong{color:#a31517;font-weight:700;}
        </style></head><body><section class="slide active">
          <div class="card">
            <h3>多院区同质运行核心成效</h3>
            <ul class="pts">
              <li><strong>诊疗周转优化：</strong>平稳切换<strong>46个</strong>核心业务模块并打通日间闭环</li>
              <li><strong>服务连续协同：</strong>重构线上线下一体化流程，压降窗口排队耗时</li>
            </ul>
          </div>
        </section></body></html>"""
        iframe_b64 = base64.b64encode(iframe_slide_doc.encode("utf-8")).decode("ascii")

        hybrid_html = f"""<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8"><title>Hybrid Stitching &amp; Topology Probe</title>
        <style>
        *{{margin:0;padding:0;box-sizing:border-box;}}
        html,body{{width:1920px;height:1080px;overflow:hidden;font-family:"Microsoft YaHei",sans-serif;}}
        #deck{{position:fixed;inset:0;}}
        .slide{{position:absolute;left:0;top:0;width:1920px;height:1080px;display:none;background:#ffffff;}}
        .slide.active{{display:block;}}
        .canvas{{position:absolute;inset:0;}}
        .s13-col{{position:absolute;left:88px;top:180px;width:560px;height:520px;display:flex;flex-direction:column;border:1px solid #e9aaa5;border-radius:12px;background:#fffafa;overflow:hidden;}}
        .s13-head{{height:64px;background:#9e1919;color:#ffffff;font:700 24px/1 "Microsoft YaHei",sans-serif;display:flex;align-items:center;padding:0 18px;gap:8px;}}
        .s13-main{{padding:14px 16px;display:flex;flex-direction:column;gap:12px;flex:1;}}
        .s13-row{{background:#f8eeec;border-radius:8px;padding:10px 12px;}}
        .s13-rowtitle{{color:#a31517;font:700 21px/1.25 "Microsoft YaHei",sans-serif;}}
        .s13-row p{{margin-top:6px;color:#403533;font:18px/1.35 "Microsoft YaHei",sans-serif;}}
        .s13-request{{margin:0 16px 14px;padding:10px 12px;border-left:4px solid #bd3428;background:#fff3e4;color:#754c2a;font:700 18px/1.3 "Microsoft YaHei",sans-serif;}}
        .s13-results{{position:absolute;left:88px;top:760px;width:1744px;height:140px;display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:20px;}}
        .s13-result{{border-top:3px solid #bf3029;background:#fbf4f2;padding:12px 14px;}}
        .s13-result b{{color:#a31517;font:700 21px/1.2 "Microsoft YaHei",sans-serif;display:block;}}
        .s13-result p{{margin-top:6px;color:#403533;font:18px/1.32 "Microsoft YaHei",sans-serif;}}
        </style></head><body>
        <div id="overview"><section class="slide"><div class="canvas">THUMB_CLONE_IGNORE</div></section></div>
        <div id="deck">
          <section class="slide active" id="slide-1">
            <div class="canvas">
              <!-- Sibling p2h rounded badge + text -->
              <div data-n="Rounded Rectangle 61" style="position:absolute;left:110px;top:120px;width:128px;height:40px;border-radius:6px;background:rgb(163,21,23);"></div>
              <div data-n="TextBox 8" style="position:absolute;left:110px;top:120px;width:128px;height:40px;"><div style="display:flex;flex-direction:column;justify-content:center;align-items:center;width:100%;height:100%;white-space:nowrap;"><span style="font-size:22px;color:#ffffff;font-weight:700;">核心业务</span></div></div>

              <!-- Fragmented inline mixed-color/mixed-weight sentence + standalone comma + wrapped line -->
              <div data-n="TextBox 49" style="position:absolute;left:110px;top:240px;width:110px;height:28px;"><div style="white-space:nowrap;"><span style="font-size:22px;color:rgb(153,26,22);font-weight:700;">来院研究：</span></div></div>
              <div data-n="TextBox 50" style="position:absolute;left:220px;top:240px;width:220px;height:28px;"><div style="white-space:nowrap;"><span style="font-size:22px;color:rgb(42,29,27);">前置伦理与人遗审查</span></div></div>
              <div data-n="TextBox 55" style="position:absolute;left:420px;top:240px;width:24px;height:28px;"><div style="white-space:nowrap;"><span style="font-size:22px;color:rgb(42,29,27);">，</span></div></div>
              <div data-n="TextBox 56" style="position:absolute;left:444px;top:240px;width:158px;height:28px;"><div style="white-space:nowrap;"><span style="font-size:22px;color:rgb(153,26,22);font-weight:700;">原始数据不出院</span></div></div>
              <div data-n="TextBox 51" style="position:absolute;left:110px;top:274px;width:320px;height:28px;"><div style="white-space:nowrap;"><span style="font-size:22px;color:rgb(42,29,27);">院内加工、只带走结论</span></div></div>

              <!-- Negative guard: two text boxes separated by a physical vertical divider bar MUST NOT stitch -->
              <div data-n="TextBox 70" style="position:absolute;left:110px;top:900px;width:150px;height:28px;"><div style="white-space:nowrap;"><span style="font-size:22px;color:#a31517;font-weight:700;">医学信息中心</span></div></div>
              <div data-n="DividerBar" style="position:absolute;left:272px;top:898px;width:2px;height:30px;background:#cccccc;"></div>
              <div data-n="TextBox 71" style="position:absolute;left:290px;top:900px;width:150px;height:28px;"><div style="white-space:nowrap;"><span style="font-size:22px;color:#a31517;font-weight:700;">2026年12月</span></div></div>
            </div>
          </section>

          <section class="slide" id="slide-2">
            <div class="canvas">
              <div class="s13-col">
                <div class="s13-head"><span>01</span> 算力统筹与全院平台</div>
                <div class="s13-main">
                  <div class="s13-row">
                    <div class="s13-rowtitle">双活机房与承载空间</div>
                    <p>统筹两地三中心双活机房与链路，配置分级存储空间。</p>
                  </div>
                </div>
                <div class="s13-request">分期核定算力配置与物理空间。</div>
              </div>
              <div class="s13-results">
                <div class="s13-result"><b>底座更牢</b><p>保障多院区高可用运行与核心系统平滑演进。</p></div>
                <div class="s13-result"><b>链条更通</b><p>打通临床需求、高质量数据与模型概念验证闭环。</p></div>
                <div class="s13-result"><b>生态更强</b><p>形成院企校联合研发与科研成果合规转化机制。</p></div>
              </div>
            </div>
          </section>

          <section class="slide" id="slide-3">
            <div class="canvas">
              <iframe scrolling="no" src="data:text/html;charset=utf-8;base64,{iframe_b64}" style="position:absolute;inset:0;width:1920px;height:1080px;border:0"></iframe>
            </div>
          </section>
        </div></body></html>"""

        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            hf = t / "hybrid.html"
            pf = t / "hybrid.pptx"
            hf.write_text(hybrid_html, encoding="utf-8")
            export_pptx.export_to_pptx(hf, pf)

            ns = {
                "p": "http://schemas.openxmlformats.org/presentationml/2006/main",
                "a": "http://schemas.openxmlformats.org/drawingml/2006/main",
            }
            with zipfile.ZipFile(pf, "r") as zf:
                slide_files = sorted(n for n in zf.namelist() if re.match(r"^ppt/slides/slide\d+\.xml$", n))
                self.assertEqual(len(slide_files), 3, "Overview thumbnail clone must be ignored")
                for name in zf.namelist():
                    if name.endswith(".xml") or name.endswith(".rels"):
                        raw = zf.read(name)
                        ET.fromstring(raw)
                        txt = raw.decode("utf-8", errors="replace")
                        self.assertIsNone(_ooxml_theme.BAD_SRGB_RE.search(txt), f"Invalid srgbClr in {name}")
                        self.assertNotIn("wsgrp_", txt, f"Unstripped wsgrp_ tag leaked in {name}")

                # Slide 1 assertions: sibling badge unified + 5 fragmented TextBoxes stitched + divider guard
                s1 = ET.fromstring(zf.read("ppt/slides/slide1.xml"))
                s1_sps = s1.findall(".//p:sp", ns)
                badge_sps = [sp for sp in s1_sps if "核心业务" in "".join(x.text or "" for x in sp.findall(".//a:t", ns))]
                self.assertEqual(len(badge_sps), 1)
                self.assertIsNotNone(badge_sps[0].find(".//a:prstGeom[@prst='roundRect']", ns))
                self.assertIsNotNone(badge_sps[0].find(".//a:solidFill/a:srgbClr[@val='A31517']", ns))
                self.assertIsNotNone(badge_sps[0].find(".//a:normAutofit", ns))

                stitched_sps = [sp for sp in s1_sps if "来院研究" in "".join(x.text or "" for x in sp.findall(".//a:t", ns))]
                self.assertEqual(len(stitched_sps), 1, "All 5 inline/wrapped fragments must stitch into 1 TextBox")
                stitched_full = "".join(x.text or "" for x in stitched_sps[0].findall(".//a:t", ns))
                for piece in ("来院研究：", "前置伦理与人遗审查", "，", "原始数据不出院", "院内加工、只带走结论"):
                    self.assertIn(piece, stitched_full)
                # Must preserve both distinct run colors (991A16 crimson and 2A1D1B dark) inside the single paragraph
                run_colors = {c.attrib.get("val") for c in stitched_sps[0].findall(".//a:rPr//a:srgbClr", ns)}
                self.assertIn("991A16", run_colors)
                self.assertIn("2A1D1B", run_colors)

                # Negative assertion: divider bar prevents merging '医学信息中心' and '2026年12月'
                org_sps = [sp for sp in s1_sps if "医学信息中心" in "".join(x.text or "" for x in sp.findall(".//a:t", ns))]
                self.assertEqual(len(org_sps), 1)
                self.assertNotIn("2026年12月", "".join(x.text or "" for x in org_sps[0].findall(".//a:t", ns)))

                # Slide 2 assertions: <p:grpSp> composite group + unified .s13-row card_text + native <a:tbl> 3-col grid
                s2 = ET.fromstring(zf.read("ppt/slides/slide2.xml"))
                grps = s2.findall(".//p:grpSp", ns)
                self.assertGreaterEqual(len(grps), 1, "Composite .s13-col card must wrap in native <p:grpSp>")
                row_sps = [sp for sp in s2.findall(".//p:sp", ns) if "双活机房与承载空间" in "".join(x.text or "" for x in sp.findall(".//a:t", ns))]
                self.assertEqual(len(row_sps), 1)
                self.assertIn("统筹两地三中心", "".join(x.text or "" for x in row_sps[0].findall(".//a:t", ns)))
                self.assertIsNotNone(row_sps[0].find(".//a:solidFill/a:srgbClr[@val='F8EEEC']", ns))

                tbls = s2.findall(".//a:tbl", ns)
                self.assertEqual(len(tbls), 1, "Flat 3-col .s13-results CSS grid must promote to native <a:tbl>")
                self.assertEqual(len(tbls[0].findall("./a:tblGrid/a:gridCol", ns)), 3)
                tbl_txt = "".join(x.text or "" for x in tbls[0].findall(".//a:t", ns))
                self.assertIn("底座更牢", tbl_txt)
                self.assertIn("生态更强", tbl_txt)

                # Slide 3 assertions: decoded iframe + aggregated <ul> bullet list in single shape
                s3 = ET.fromstring(zf.read("ppt/slides/slide3.xml"))
                list_sps = [sp for sp in s3.findall(".//p:sp", ns) if "诊疗周转优化" in "".join(x.text or "" for x in sp.findall(".//a:t", ns))]
                self.assertEqual(len(list_sps), 1)
                self.assertIn("服务连续协同", "".join(x.text or "" for x in list_sps[0].findall(".//a:t", ns)))
                self.assertGreaterEqual(len(list_sps[0].findall(".//a:buChar", ns)), 2)

    def test_12_scheme_1b_picture1_auto_debox_inpaint_and_negative_guards(self) -> None:
        # Slide 1 Picture 1: light canvas (249,246,245) with 3 raster-baked boxes (NO DOM card divs!)
        # 1) Crimson pill (120, 260, 96x42, fill=#A31517)
        # 2) White bordered card (120, 340, 440x150, fill=#FFFFFF, border=#DF8E89 2px)
        # 3) White bordered icon+text card (640, 340, 440x150, fill=#FFFFFF, border=#DF8E89 2px) + crimson 40x40 icon at (664, 370)
        pic1_light = self._make_scene_png(
            1920,
            1080,
            (249, 246, 245),
            [
                (120, 260, 96, 42, (163, 21, 23), None, 0),
                (120, 340, 440, 150, (255, 255, 255), (223, 142, 137), 2),
                (640, 340, 440, 150, (255, 255, 255), (223, 142, 137), 2),
                (664, 370, 40, 40, (163, 21, 23), None, 0),
            ],
        )
        # Slide 2 Picture 1: dark cover background (122, 18, 20) -> negative guard must NOT debox!
        pic2_dark = self._make_scene_png(
            1920,
            1080,
            (122, 18, 20),
            [(100, 320, 600, 120, (140, 25, 28), None, 0)],
        )
        b64_light = base64.b64encode(pic1_light).decode("ascii")
        b64_dark = base64.b64encode(pic2_dark).decode("ascii")

        debox_html = f"""<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8"><title>Scheme 1B Debox E2E</title>
        <style>
        *{{margin:0;padding:0;box-sizing:border-box;}}
        html,body{{width:1920px;height:1080px;overflow:hidden;font-family:"Microsoft YaHei",sans-serif;}}
        #deck{{position:fixed;inset:0;}}
        .slide{{position:absolute;left:0;top:0;width:1920px;height:1080px;display:none;background:#ffffff;}}
        .slide.active{{display:block;}}
        .canvas{{position:absolute;inset:0;}}
        </style></head><body><div id="deck">
          <section class="slide active" id="slide-1">
            <div class="canvas">
              <div data-n="Picture 1" style="position:absolute;left:0;top:0;width:1920px;height:1080px;background-image:url('data:image/png;base64,{b64_light}');background-size:1920px 1080px;"></div>
              <div data-n="TextBox 1" style="position:absolute;left:142px;top:267px;width:52px;height:28px;"><div style="white-space:nowrap;text-align:center;"><span style="font-size:22px;color:#ffffff;font-weight:700;">1.0</span></div></div>
              <div data-n="TextBox 2" style="position:absolute;left:148px;top:364px;width:240px;height:30px;"><div style="white-space:nowrap;"><span style="font-size:24px;color:#a31517;font-weight:700;">临床信息整理</span></div></div>
              <div data-n="TextBox 3" style="position:absolute;left:148px;top:412px;width:360px;height:28px;"><div style="white-space:nowrap;"><span style="font-size:20px;color:#333333;">病情速览、病历摘要与用药时间线</span></div></div>
              <div data-n="TextBox 4" style="position:absolute;left:724px;top:376px;width:260px;height:32px;"><div style="white-space:nowrap;"><span style="font-size:24px;color:#a31517;font-weight:700;">患者服务闭环</span></div></div>
            </div>
          </section>
          <section class="slide" id="slide-2">
            <div class="canvas">
              <div data-n="Picture 1" style="position:absolute;left:0;top:0;width:1920px;height:1080px;background-image:url('data:image/png;base64,{b64_dark}');background-size:1920px 1080px;"></div>
              <div data-n="TextBox 1" style="position:absolute;left:120px;top:350px;width:500px;height:60px;"><div style="white-space:nowrap;"><span style="font-size:48px;color:#f5e6d8;font-weight:700;">战略规划封面深色保护验证</span></div></div>
            </div>
          </section>
        </div></body></html>"""

        ns = {
            "p": "http://schemas.openxmlformats.org/presentationml/2006/main",
            "a": "http://schemas.openxmlformats.org/drawingml/2006/main",
            "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
        }
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            hf = t / "debox.html"
            pf_on = t / "debox_on.pptx"
            pf_off = t / "debox_off.pptx"
            hf.write_text(debox_html, encoding="utf-8")

            export_pptx.export_to_pptx(hf, pf_on, no_debox=False)
            export_pptx.export_to_pptx(hf, pf_off, no_debox=True)

            with zipfile.ZipFile(pf_on, "r") as zf:
                s1 = ET.fromstring(zf.read("ppt/slides/slide1.xml"))
                s1_sps = s1.findall(".//p:sp", ns)

                # 1) Pill "1.0" reconstructed as native crimson A31517 shape with text
                pill_sps = [sp for sp in s1_sps if "1.0" in "".join(x.text or "" for x in sp.findall(".//a:t", ns))]
                self.assertEqual(len(pill_sps), 1)
                self.assertIsNotNone(pill_sps[0].find(".//a:solidFill/a:srgbClr[@val='A31517']", ns))

                # 2) Stacked text card reconstructed as single unified white FFFFFF shape with DF8E89 border
                card_sps = [sp for sp in s1_sps if "临床信息整理" in "".join(x.text or "" for x in sp.findall(".//a:t", ns))]
                self.assertEqual(len(card_sps), 1)
                self.assertIn("病情速览", "".join(x.text or "" for x in card_sps[0].findall(".//a:t", ns)))
                self.assertIsNotNone(card_sps[0].find(".//a:solidFill/a:srgbClr[@val='FFFFFF']", ns))
                self.assertIsNotNone(card_sps[0].find(".//a:ln/a:solidFill/a:srgbClr[@val='DF8E89']", ns))

                # 3) Icon+text card cropped 40x40 icon into independent <p:pic> and grouped via <p:grpSp>
                s1_grps = s1.findall(".//p:grpSp", ns)
                self.assertEqual(len(s1_grps), 1, "Icon+text raster card must reconstruct as <p:grpSp> with cropped icon")
                self.assertEqual(len(s1_grps[0].findall(".//p:pic", ns)), 1)
                self.assertIn("患者服务闭环", "".join(x.text or "" for x in s1_grps[0].findall(".//a:t", ns)))

                # 4) Verify Picture 1 media PNG was physically inpainted at pill center (168, 281) -> light (~249,246,245)
                rels = ET.fromstring(zf.read("ppt/slides/_rels/slide1.xml.rels"))
                rel_map = {rel.attrib["Id"]: rel.attrib["Target"] for rel in rels}
                top_pics = s1.findall("./p:cSld/p:spTree/p:pic", ns)
                self.assertEqual(len(top_pics), 1)
                blip_rid = top_pics[0].find(".//a:blip", ns).attrib[f"{{{ns['r']}}}embed"]
                media_target = "ppt/" + rel_map[blip_rid].lstrip("./").replace("../", "")
                inpainted_rgb = self._decode_png_pixel_rgb(zf.read(media_target), 168, 281)
                self.assertGreater(inpainted_rgb[0], 235, f"Expected pill erased to light bg, got {inpainted_rgb}")
                self.assertGreater(inpainted_rgb[1], 230, f"Expected pill erased to light bg, got {inpainted_rgb}")

                # 5) Negative guard: Slide 2 dark cover background must NOT be deboxed
                s2 = ET.fromstring(zf.read("ppt/slides/slide2.xml"))
                s2_filled_sps = [sp for sp in s2.findall(".//p:sp", ns) if sp.find(".//p:spPr/a:solidFill", ns) is not None]
                self.assertEqual(len(s2_filled_sps), 0, "Dark cover slide must not synthesize false-positive deboxed shapes")

            # 6) Negative guard: --no-debox preserves raw crimson pixel at (168, 281) and synthesizes 0 filled shapes
            with zipfile.ZipFile(pf_off, "r") as zf_off:
                s1_off = ET.fromstring(zf_off.read("ppt/slides/slide1.xml"))
                s1_off_filled = [sp for sp in s1_off.findall(".//p:sp", ns) if sp.find(".//p:spPr/a:solidFill", ns) is not None]
                self.assertEqual(len(s1_off_filled), 0)
                rels_off = ET.fromstring(zf_off.read("ppt/slides/_rels/slide1.xml.rels"))
                rel_map_off = {rel.attrib["Id"]: rel.attrib["Target"] for rel in rels_off}
                blip_rid_off = s1_off.find("./p:cSld/p:spTree/p:pic//a:blip", ns).attrib[f"{{{ns['r']}}}embed"]
                media_off = "ppt/" + rel_map_off[blip_rid_off].lstrip("./").replace("../", "")
                orig_rgb = self._decode_png_pixel_rgb(zf_off.read(media_off), 168, 281)
                self.assertGreater(orig_rgb[0], 140)
                self.assertLess(orig_rgb[1], 40, f"With no_debox=True, crimson pill pixel must remain untouched, got {orig_rgb}")

    def test_13_p0_p2_bullets_gradients_microcluster_charts_and_linter(self) -> None:
        """Verify P0-P2: raster bullet promotion, CSS/raster <a:gradFill>, micro-shape <p:grpSp> clustering, native <c:chart>, master chrome lifting, and OOXML linter."""
        ns = {
            "p": "http://schemas.openxmlformats.org/presentationml/2006/main",
            "a": "http://schemas.openxmlformats.org/drawingml/2006/main",
            "c": "http://schemas.openxmlformats.org/drawingml/2006/chart",
            "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
        }
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            # 1) Hybrid deck with:
            #    - Baked-in crimson bullet dots in Picture 1 next to floating bullet paragraphs
            #    - Multi-paragraph left block + trailing inline run on last line ("多模态与组学数据" + "分级存储")
            #    - CSS linear-gradient banner -> native <a:gradFill>
            #    - 6 tiny 6x6px micro-shapes clustered into a single <p:grpSp> icon
            #    - Repeating header bar across 4 slides -> lifted to WS_HYBRID_CHROME slideLayout
            bg_png = self._make_scene_png(
                1920,
                1080,
                (255, 255, 255),
                [
                    # Two crimson 6x6 bullet dots at x=120..126, y=310..316 and y=354..360
                    (120, 310, 6, 6, (191, 47, 39), None, 0),
                    (120, 354, 6, 6, (191, 47, 39), None, 0),
                ],
            )
            bg_b64 = base64.b64encode(bg_png).decode("ascii")
            micro_divs = "".join(
                f'<div style="position:absolute;left:{820 + (i % 3) * 10}px;top:{310 + (i // 3) * 10}px;width:6px;height:6px;background:#A31517"></div>'
                for i in range(6)
            )

            slide_one = f"""
            <section class="slide" style="position:relative;width:1920px;height:1080px;background:#FFFFFF;overflow:hidden;">
              <div style="position:absolute;left:0;top:16px;width:1920px;height:52px;background:#A31517"></div>
              <div style="position:absolute;left:0;top:0;width:1920px;height:1080px;background-image:url(data:image/png;base64,{bg_b64});background-size:100% 100%;"></div>
              <div style="position:absolute;left:138px;top:302px;width:420px;height:24px;font-size:20px;color:#333333;white-space:nowrap;">首条循证规则自动核验</div>
              <div style="position:absolute;left:138px;top:346px;width:420px;height:24px;font-size:20px;color:#333333;white-space:nowrap;">次条病历质控闭环追踪</div>
              <div style="position:absolute;left:100px;top:430px;width:540px;height:64px;border-radius:10px;background:linear-gradient(90deg, #A31517, #DF5B49);padding:14px 20px;color:#FFFFFF;font-size:22px;font-weight:700;">渐变横幅原生矢量化验证</div>
              <div style="position:absolute;left:100px;top:540px;width:210px;height:64px;font-size:20px;line-height:28px;color:#333333;"><div>第一段算力调度基座</div><div><b style="color:#991A16">多模态与组学数据</b></div></div>
              <div style="position:absolute;left:268px;top:568px;width:96px;height:24px;font-size:20px;color:#333333;white-space:nowrap;">分级存储</div>
              {micro_divs}
            </section>
            """
            other_slides = "".join(
                f'<section class="slide" style="position:relative;width:1920px;height:1080px;background:#FFFFFF;overflow:hidden;">'
                f'<div style="position:absolute;left:0;top:16px;width:1920px;height:52px;background:#A31517"></div>'
                f'<div style="position:absolute;left:100px;top:200px;width:400px;height:36px;font-size:24px;color:#222222;">常规章节页 {k}</div>'
                f'</section>'
                for k in range(2, 5)
            )
            hf_hyb = t / "p0_p2_hybrid.html"
            hf_hyb.write_text(
                f"<!DOCTYPE html><html><head><meta charset='utf-8'><title>Brand Deck</title></head><body style='margin:0'><div id='deck'>{slide_one}{other_slides}</div></body></html>",
                encoding="utf-8",
            )
            pf_hyb = t / "p0_p2_hybrid.pptx"
            export_pptx.export_to_pptx(hf_hyb, pf_hyb)

            lint_res = _ooxml_theme.lint_pptx_ooxml(pf_hyb)
            self.assertTrue(lint_res["clean"], f"Expected zero OOXML lint warnings, got {lint_res['warnings']}")

            with zipfile.ZipFile(pf_hyb, "r") as zf:
                s1 = ET.fromstring(zf.read("ppt/slides/slide1.xml"))
                # Raster bullet dots promoted to native <a:buChar> + <a:buClr val='BF2F27'>
                bu_clrs = s1.findall(".//a:pPr/a:buClr/a:srgbClr[@val='BF2F27']", ns)
                self.assertGreaterEqual(len(bu_clrs), 2, "Expected crimson raster bullet dots promoted to native <a:buClr>")
                # CSS linear-gradient promoted to native <a:gradFill>
                grad_fills = s1.findall(".//p:spPr/a:gradFill", ns)
                self.assertGreaterEqual(len(grad_fills), 1, "Expected native <a:gradFill> on linear-gradient banner")
                # Multi-paragraph last-line stitched "多模态与组学数据" + "分级存储" into same shape
                merged_sp = [
                    sp for sp in s1.findall(".//p:sp", ns)
                    if "多模态与组学数据" in "".join(x.text or "" for x in sp.findall(".//a:t", ns))
                    and "分级存储" in "".join(x.text or "" for x in sp.findall(".//a:t", ns))
                ]
                self.assertEqual(len(merged_sp), 1, "Expected trailing single-line run stitched onto multi-paragraph block's last line")
                # 6 micro-shapes clustered into a <p:grpSp>
                grps = s1.findall("./p:cSld/p:spTree/p:grpSp", ns)
                self.assertGreaterEqual(len(grps), 1, "Expected micro-shapes clustered into <p:grpSp>")
                # Repeating crimson header lifted into slideLayout2.xml
                layouts_xml = "\n".join(
                    zf.read(n).decode("utf-8") for n in zf.namelist() if n.startswith("ppt/slideLayouts/slideLayout") and n.endswith(".xml")
                )
                self.assertIn('val="A31517"', layouts_xml)
                # Brand palette injected into theme1.xml
                theme_xml = zf.read("ppt/theme/theme1.xml").decode("utf-8")
                self.assertIn('val="A31517"', theme_xml)

            # 2) Themed deck with `bar_cagr_bridge` and `architecture_d1` -> native <c:chart> & vector shapes
            themed_spec = {
                "title": "Native Chart & Vector Architecture Verification",
                "theme": "swiss",
                "themeMode": "light",
                "slides": [
                    {
                        "id": "chart-slide", "layout": "bar-cagr", "role": "content", "chapter": "Growth", "time": "01:00", "notes": "原生图表测试。",
                        "html": (
                            '<header class="c-header"><h1>参数化柱状图与分层架构图导出为原生可编辑对象</h1></header>'
                            '<div class="canvas-card is-grid-split">'
                            '<div class="stage-open svg-stage"><script type="application/json" data-svg-chart>'
                            '{"type":"bar_cagr_bridge","bars":[{"label":"2026","value":42},{"label":"2028","value":76},{"label":"2030","value":118}],"cagr_badge":"CAGR +68%"}'
                            '</script></div>'
                            '<div class="stage-open svg-stage"><script type="application/json" data-svg-chart>'
                            '{"type":"architecture_d1","layers":[{"code":"L2","title":"医疗语义层","blocks":["术语映射","主索引"]},{"code":"L1","title":"核心业务系统","blocks":["HIS","EMR"]}]}'
                            '</script></div>'
                            '</div>'
                            '<footer class="meta-row"><span class="t-muted">架构组</span><span class="slide-num">01 / 01</span></footer>'
                        ),
                    }
                ],
            }
            sf_th = t / "themed_chart.json"
            sf_th.write_text(json.dumps(themed_spec, ensure_ascii=False), encoding="utf-8")
            pf_th = t / "themed_chart.pptx"
            export_pptx.export_to_pptx(sf_th, pf_th)
            with zipfile.ZipFile(pf_th, "r") as zf_th:
                chart_parts = [n for n in zf_th.namelist() if n.startswith("ppt/charts/chart") and n.endswith(".xml")]
                self.assertEqual(len(chart_parts), 1, "Expected native OOXML chart1.xml for bar_cagr_bridge")
                s1_th = zf_th.read("ppt/slides/slide1.xml").decode("utf-8")
                self.assertIn("医疗语义层", s1_th, "Expected architecture_d1 decomposed into native editable text/shapes")

    def test_14_svg_charts_p0_p2_regression_guards(self) -> None:
        s1 = svg_charts.render_chart_spec({"type": "horizon_roadmap", "horizons": [{"horizon": "H1", "title": "A", "desc": "B"}]})
        s2 = svg_charts.render_chart_spec({"type": "horizon_roadmap", "horizons": [{"horizon": "H1", "title": "A", "desc": "B"}]})
        ids1 = set(re.findall(r'\bid="([^"]+)"', s1))
        ids2 = set(re.findall(r'\bid="([^"]+)"', s2))
        self.assertTrue(ids1 and ids2 and ids1.isdisjoint(ids2), f"Duplicate SVG IDs collided across charts: {ids1 & ids2}")

        rad_svg = svg_charts.render_chart_spec({
            "type": "radar_polygon",
            "axes": ["A1", "A2", "A3", "A4", "A5"],
            "baseline_scores": [40, 50, 60, 70, 80],
            "target_scores": [80, 90, 95, 85, 92],
        })
        ET.fromstring(rad_svg)
        self.assertNotIn("\x00", svg_charts.esc("bad\x00\x07\x0btxt"))

        with self.assertRaises(ValueError):
            svg_charts.render_chart_spec({
                "type": "bar_cagr_bridge",
                "bars": [{"label": "A", "value": "nan"}],
            })
        with self.assertRaises(ValueError):
            svg_charts.render_chart_spec({
                "type": "bar_cagr_bridge",
                "bars": [{"label": "B", "value": "inf"}],
            })
        neg_svg = svg_charts.render_chart_spec({
            "type": "bar_cagr_bridge",
            "bars": [{"label": "Base", "value": 40}, {"label": "Dip", "value": -12}, {"label": "End", "value": 28}],
            "cagr_badge": "Recovery",
        })
        ET.fromstring(neg_svg)
        self.assertNotIn("NaN", neg_svg)

        er_svg = svg_charts.render_chart_spec({
            "type": "er_schema",
            "entities": [
                {"id": "e1", "name": "Patient", "col": -2, "fields": None},
                {"id": "e2", "name": "Visit", "col": 1, "fields": ["+ visit_id", "patient_id"]},
            ],
            "relations": [{"src": "e1", "dst": "e1", "card": "1:N"}, {"src": "e1", "dst": "e2", "card": "1:N"}],
        })
        ET.fromstring(er_svg)

        sankey_svg = svg_charts.render_chart_spec({
            "type": "sankey_flow",
            "columns": [["N1"], ["N2"], ["N3"], ["N4"], ["N5"], ["N6"]],
            "links": [{"src": "N1", "dst": "N2", "value": -5}, {"src": "N2", "dst": "N1", "value": 10}, {"src": "N2", "dst": "N6", "value": 8}],
        })
        ET.fromstring(sankey_svg)

        gantt_svg = svg_charts.render_chart_spec({
            "type": "gantt_schedule",
            "time_labels": ["P1", "P2", "P3"],
            "today_pos": 99,
            "tasks": [{"name": "Swap", "start": 2, "end": 0, "progress": 1.5}],
        })
        ET.fromstring(gantt_svg)

        mind_svg = svg_charts.render_chart_spec({
            "type": "mind_map_radial",
            "layout": "right",
            "root": "Core",
            "branches": [{"title": "B1", "children": ["C1", {"title": "C2"}]}],
        })
        ET.fromstring(mind_svg)

    def test_15_build_unpack_text_and_apply_theme_regression(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            with self.assertRaises(ValueError):
                unpack_deck.renumber_slide_footers(t / "sub", {"slides": {"directory": "../outside", "order": ["x.html"]}})
            with self.assertRaises(ValueError):
                unpack_deck.renumber_slide_footers(t / "sub", {"slides": {"directory": "src/slides", "order": ["../../outside.html"]}})
            (t / "x.html").write_text("<html></html>", encoding="utf-8")
            with self.assertRaises(ValueError):
                unpack_deck.unpack_html_deck(t / "x.html", t / "out_project")

            raw_spec = {
                "title": "Escape & Units Test",
                "theme": "swiss",
                "themeMode": "light",
                "slides": [
                    {
                        "id": "unit-slide",
                        "layout": "split",
                        "role": "content",
                        "time": "01:00",
                        "notes": "Compare A > B in notes",
                        "html": (
                            '<header class="c-header"><h1>在2026年投入100万元建设数字底座与语义索引</h1></header>'
                            '<div class="canvas-card is-grid-split">'
                            '<div class="surface-card p-6"><p>金额 100 万元，年份 2026 年。</p><table><tr><td><section>nested</section></td></tr></table><p>AFTER_TABLE</p><template>HIDDEN_TPL</template></div>'
                            '<div class="svg-stage"><script type="application/json" data-svg-chart>{"type":"multiplier_hammer","caption":"SafeLabel"}</script></div>'
                            '</div>'
                            '<footer class="meta-row"><span class="t-muted">Org</span><span class="slide-num">01 / 01</span></footer>'
                        ),
                    }
                ],
            }
            bad_css = t / "case_escape.css"
            bad_css.write_text('/* </STYLE> */ .demo-case::before { content: "</STYLE><SCRIPT>"; }', encoding="utf-8")
            sf = t / "bom_spec.json"
            sf.write_bytes(b"\xef\xbb\xbf" + json.dumps(raw_spec, ensure_ascii=False).encode("utf-8"))
            hf = t / "out.html"
            ns = argparse.Namespace(
                spec=str(sf), slides_html=None, project_dir=None, title="Escape & Units Test",
                lang="zh-CN", theme="swiss", theme_mode="light", design_css=str(bad_css),
                cover_bg_dark=None, cover_bg_light=None, closing_bg_dark=None, closing_bg_light=None,
            )
            build_standalone.compile_deck(build_standalone.load_build_inputs(ns), mode="standalone", out_path=hf)
            compiled = hf.read_text(encoding="utf-8")
            self.assertIn("light-theme", compiled)
            self.assertIn("data-chart-b64=", compiled)
            self.assertNotIn("2026</span>", compiled)
            self.assertNotIn("content: \"</STYLE>", compiled)

            secs = unpack_deck.extract_slide_sections(compiled)
            self.assertEqual(len(secs), 1)
            self.assertIn("Compare A", secs[0])

            ext = deck_text.extract_deck(hf)
            self.assertEqual(len(ext.slides), 1)
            joined_blocks = "\n".join(ext.slides[0]["blocks"])
            self.assertNotIn("HIDDEN_TPL", joined_blocks)
            self.assertIn("AFTER_TABLE", joined_blocks)
            self.assertTrue(any("nested" in cell for tbl in ext.slides[0]["tables"] for row in tbl for cell in row))

            # Verify apply_theme.js tolerates UTF-8 BOM JSON
            theme_json = t / "bom_theme.json"
            theme_json.write_bytes(b"\xef\xbb\xbf" + json.dumps(_ooxml_theme.OOXML_THEMES[("swiss", "light")]).encode("utf-8"))
            z_bom = t / "bom.pptx"
            with zipfile.ZipFile(z_bom, "w") as zf:
                zf.writestr("ppt/theme/theme1.xml", MINIMAL_THEME_XML)
            res = subprocess.run(
                ["node", str(SCRIPT_DIR / "apply_theme.js"), str(z_bom), str(theme_json)],
                capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=20,
            )
            self.assertEqual(res.returncode, 0, f"apply_theme.js failed on BOM JSON: {res.stderr}")

    def test_16_audit_deck_and_cdp_host_regression(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            # 1) Empty deck dual score must be 0.0 (not 100.0)
            aud_empty = audit_deck.DeckASTAuditor()
            sc_empty = audit_deck.compute_dual_lens_scorecard(aud_empty, "<html></html>")
            self.assertEqual(sc_empty["overallScore"], 0.0)

            # 2) light-dark() & var(--accent, #2563eb) allowed; white / oklch() flagged; hidden button ok; dup SVG ID flagged
            base_slides = [
                {
                    "id": f"s-{k}",
                    "layout": "split",
                    "role": "content",
                    "time": "01:00",
                    "notes": "n",
                    "html": (
                        '<header class="c-header"><h1>第零阶段架构治理通过统一语义基线压降跨院集成摩擦</h1></header>'
                        '<div class="canvas-card is-grid-split">'
                        '<div class="surface-card p-4" style="color: var(--accent, #2563eb); background: light-dark(#fff, #000);">'
                        '<div hidden="until-found"><button type="button">合法隐式文本</button></div>'
                        '</div>'
                        '<div class="stage-open" inert><button type="button">合法惰性按钮</button></div>'
                        '</div>'
                        '<footer class="meta-row"><span class="t-muted">Org</span><span class="slide-num">01 / 08</span></footer>'
                    ),
                }
                for k in range(1, 9)
            ]
            base_spec = {"title": "Baseline Deck", "theme": "swiss", "themeMode": "dark", "slides": base_slides}
            base_sf = t / "base.json"
            base_sf.write_text(json.dumps(base_spec, ensure_ascii=False), encoding="utf-8")
            base_hf = t / "base.html"
            ns_b = argparse.Namespace(
                spec=str(base_sf), slides_html=None, project_dir=None, title="Baseline Deck",
                lang="zh-CN", theme="swiss", theme_mode="dark", design_css=None,
                cover_bg_dark=None, cover_bg_light=None, closing_bg_dark=None, closing_bg_light=None,
            )
            build_standalone.compile_deck(build_standalone.load_build_inputs(ns_b), mode="standalone", out_path=base_hf)
            qa_clean = audit_deck.audit_html(base_hf)
            self.assertFalse(any("MWG-A11Y-03" in e for e in qa_clean["errors"]), f"False A11Y-03 on hidden/inert button: {qa_clean['errors']}")
            self.assertFalse(any("Hardcoded color" in e for e in qa_clean["errors"]), f"False color error on light-dark/var fallback: {qa_clean['errors']}")

            bad_slides = list(base_slides) + [
                {
                    "id": "s-new-bad",
                    "layout": "split",
                    "role": "content",
                    "time": "01:00",
                    "notes": "n",
                    "html": (
                        '<header class="c-header"><h1>新增缺陷页验证基线不掩盖色值与重复标识</h1></header>'
                        '<div class="canvas-card">'
                        '<p style="color: oklch(0.7 0.2 150);">坏色值</p>'
                        '<svg viewBox="0 0 200 100"><defs><marker id="dupA"/></defs></svg>'
                        '<svg viewBox="0 0 200 100"><defs><marker id="dupA"/></defs></svg>'
                        '</div>'
                        '<footer class="meta-row"><span class="t-muted">Org</span><span class="slide-num">09 / 09</span></footer>'
                    ),
                }
            ]
            bad_spec = {"title": "Modified Deck", "theme": "swiss", "themeMode": "dark", "slides": bad_slides}
            bad_sf = t / "bad.json"
            bad_sf.write_text(json.dumps(bad_spec, ensure_ascii=False), encoding="utf-8")
            bad_hf = t / "bad.html"
            ns_m = argparse.Namespace(
                spec=str(bad_sf), slides_html=None, project_dir=None, title="Modified Deck",
                lang="zh-CN", theme="swiss", theme_mode="dark", design_css=None,
                cover_bg_dark=None, cover_bg_light=None, closing_bg_dark=None, closing_bg_light=None,
            )
            build_standalone.compile_deck(build_standalone.load_build_inputs(ns_m), mode="standalone", out_path=bad_hf)
            qa_diff = audit_deck.audit_html(bad_hf, baseline_path=base_hf)
            self.assertTrue(any("oklch" in e for e in qa_diff["errors"]), f"Expected oklch error, got {qa_diff['errors']}")
            self.assertTrue(any("[SVG-DUP-ID]" in e for e in qa_diff["errors"]), f"Expected [SVG-DUP-ID] error, got {qa_diff['errors']}")

    def test_17_export_pptx_and_ooxml_theme_p0_p2_regression(self) -> None:
        # 1) _inject_grad_fill_on_shape removes blipFill & places gradFill before a:effectLst
        sp_xml = (
            '<p:sp xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" '
            'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">'
            '<p:spPr><a:blipFill/><a:effectLst/></p:spPr>'
            '<p:txBody><a:bodyPr/><a:p><a:pPr><a:buClrTx/><a:buChar char="•"/><a:defRPr/></a:pPr><a:r><a:t>X</a:t></a:r></a:p></p:txBody>'
            '</p:sp>'
        )
        dom = _ooxml_theme.parse_safe_ooxml_xml(sp_xml.encode("utf-8"), "test_sp.xml")
        sp_el = dom.documentElement
        self.assertTrue(_ooxml_theme._inject_grad_fill_on_shape(dom, sp_el, "112233", "445566", 90))
        self.assertTrue(_ooxml_theme._inject_bullet_colors_on_shape(dom, sp_el, "0:AABBCC"))
        sp_pr_tags = [c.tagName for c in sp_el.getElementsByTagName("p:spPr")[0].childNodes if getattr(c, "nodeType", 0) == 1]
        self.assertNotIn("a:blipFill", sp_pr_tags)
        self.assertLess(sp_pr_tags.index("a:gradFill"), sp_pr_tags.index("a:effectLst"))
        p_pr_tags = [c.tagName for c in sp_el.getElementsByTagName("a:pPr")[0].childNodes if getattr(c, "nodeType", 0) == 1]
        self.assertNotIn("a:buClrTx", p_pr_tags)
        self.assertLess(p_pr_tags.index("a:buClr"), p_pr_tags.index("a:buChar"))

        # 2) Non-contiguous groupId runs merge cleanly
        grp_xml = (
            '<p:sld xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">'
            '<p:cSld><p:spTree>'
            '<p:sp><p:nvSpPr><p:cNvPr id="2" name="wsgrp_g1__A"/><p:cNvSpPr/><p:nvPr/></p:nvSpPr><p:spPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="100" cy="100"/></a:xfrm></p:spPr></p:sp>'
            '<p:sp><p:nvSpPr><p:cNvPr id="3" name="Divider"/><p:cNvSpPr/><p:nvPr/></p:nvSpPr><p:spPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="10" cy="10"/></a:xfrm></p:spPr></p:sp>'
            '<p:sp><p:nvSpPr><p:cNvPr id="4" name="wsgrp_g1__B"/><p:cNvSpPr/><p:nvPr/></p:nvSpPr><p:spPr><a:xfrm><a:off x="50" y="50"/><a:ext cx="100" cy="100"/></a:xfrm></p:spPr></p:sp>'
            '</p:spTree></p:cSld></p:sld>'
        )
        gdom = _ooxml_theme.parse_safe_ooxml_xml(grp_xml.encode("utf-8"), "grp.xml")
        self.assertTrue(_ooxml_theme.group_tagged_slide_shapes(gdom))
        grps = gdom.getElementsByTagName("p:grpSp")
        self.assertEqual(len(grps), 1)
        self.assertEqual(len(grps[0].getElementsByTagName("p:sp")), 2)

    def test_18_browser_runtime_js_and_icon_smoke(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            spec = {
                "title": "Runtime JS Smoke",
                "theme": "swiss",
                "themeMode": "dark",
                "slides": [
                    {
                        "id": "s1", "layout": "hero", "role": "cover", "time": "01:00", "notes": "N1",
                        "html": (
                            '<div class="canvas-card center">'
                            '<i data-lucide="constructor"></i>'
                            '<i data-lucide="bar chart"></i>'
                            '<h1 class="stage-keynote-title is-single-line">浏览器运行时边界条件与图标兜底验证</h1>'
                            '</div>'
                        ),
                    },
                    {
                        "id": "s2", "layout": "split", "role": "content", "time": "01:00", "notes": "N2",
                        "html": '<header class="c-header"><h1>第二页用于验证总览空格选页不发生过冲</h1></header><div class="canvas-card"><p>Content</p></div>',
                    },
                ],
            }
            sf = t / "rt.json"
            sf.write_text(json.dumps(spec, ensure_ascii=False), encoding="utf-8")
            hf = t / "rt.html"
            ns = argparse.Namespace(
                spec=str(sf), slides_html=None, project_dir=None, title="Runtime JS Smoke",
                lang="zh-CN", theme="swiss", theme_mode="dark", design_css=None,
                cover_bg_dark=None, cover_bg_light=None, closing_bg_dark=None, closing_bg_light=None,
            )
            build_standalone.compile_deck(build_standalone.load_build_inputs(ns), mode="standalone", out_path=hf)

            with _cdp_host.CDPSession(width=1920, height=1080, scale=1.0) as sess:
                total = sess.load_html_file(hf)
                self.assertEqual(total, 2)
                state = sess.eval_js(
                    """(() => {
                      const cSvg = document.querySelector('[data-lucide="constructor"]');
                      const bSvg = document.querySelector('[data-lucide="bar chart"]');
                      window.goToSlide(Number.NaN, { fromSearch: true });
                      const afterNaN = document.querySelector('.slide.active')?.getAttribute('data-slide-id');
                      window.goToSlide(-1, { fromSearch: true });
                      const afterNeg = document.querySelector('.slide.active')?.getAttribute('data-slide-id');
                      window.goToSlide(0, { fromSearch: true });
                      window.toggleOverview();
                      const s0 = document.querySelector('.slide');
                      s0.focus();
                      s0.dispatchEvent(new KeyboardEvent('keydown', { key: ' ', bubbles: true, cancelable: true }));
                      const afterSpace = document.querySelector('.slide.active')?.getAttribute('data-slide-id');
                      return {
                        ready: window.__DECK_READY,
                        err: window.__DECK_ERROR,
                        cTag: cSvg ? cSvg.tagName.toLowerCase() : null,
                        bHasSafeClass: bSvg ? bSvg.classList.contains('lucide-bar-chart') : false,
                        afterNaN,
                        afterNeg,
                        afterSpace,
                      };
                    })()"""
                )
                self.assertTrue(state["ready"], f"Deck failed ready: {state['err']}")
                self.assertEqual(state["cTag"], "svg")
                self.assertTrue(state["bHasSafeClass"])
                self.assertEqual(state["afterNaN"], "s1")
                self.assertEqual(state["afterNeg"], "s2")
                self.assertEqual(state["afterSpace"], "s1")

    def test_19_p0_delivery_modes_storyline_english_and_archetypes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            # 1) Stage mode: tight 4-box budget, allows concise non-verb title cleanly, weights 0.3/0.7
            stage_spec = {
                "title": "Stage Delivery Test",
                "theme": "swiss",
                "themeMode": "dark",
                "deliveryMode": "stage",
                "slides": [
                    {
                        "id": "st-cover", "layout": "hero", "role": "cover", "time": "01:00", "notes": "N1",
                        "html": '<div class="canvas-card center"><h1 class="stage-keynote-title is-single-line">极简发布会舞台测试</h1></div>',
                    },
                    {
                        "id": "st-punchy", "layout": "split", "role": "content", "time": "01:00", "notes": "N2",
                        "html": (
                            '<header class="c-header"><h1>一秒直达结果</h1></header>'
                            '<div class="canvas-card is-grid-split">'
                            '<div class="stage-open"><div class="c-hammer-mega">5x</div></div>'
                            '<div class="stage-open"><p class="t-secondary">极简舞台文案</p></div>'
                            '</div>'
                            '<footer class="meta-row"><span class="t-muted">舞台组</span><span class="slide-num">02 / 02</span></footer>'
                        ),
                    },
                ],
            }
            sf_st = t / "stage.json"
            sf_st.write_text(json.dumps(stage_spec, ensure_ascii=False), encoding="utf-8")
            hf_st = t / "stage.html"
            ns_st = argparse.Namespace(
                spec=str(sf_st), slides_html=None, project_dir=None, title="Stage", lang="zh-CN",
                theme="swiss", theme_mode="dark", design_css=None,
                cover_bg_dark=None, cover_bg_light=None, closing_bg_dark=None, closing_bg_light=None,
            )
            build_standalone.compile_deck(build_standalone.load_build_inputs(ns_st), mode="standalone", out_path=hf_st)
            qa_st = audit_deck.audit_html(hf_st, dual_audit=True)
            self.assertFalse(any("<20 Action Title" in w for w in qa_st["warnings"]), f"Stage mode should exempt short h1: {qa_st['warnings']}")
            self.assertEqual(qa_st["dualAudit"]["deliveryMode"], "stage")

            # Verify unpack_deck preserves deliveryMode round-trip
            unpacked_dir = t / "unpacked_stage"
            unpack_cfg = unpack_deck.unpack_html_deck(hf_st, unpacked_dir)
            self.assertEqual(unpack_cfg.get("deliveryMode"), "stage")

            # 2) Leave-behind + English Action Title + Data-Reconcile + Source Quality + Archetype Monotony
            lb_spec = {
                "title": "Executive Leave-Behind",
                "theme": "swiss",
                "themeMode": "light",
                "deliveryMode": "leave-behind",
                "slides": [
                    {
                        "id": "lb-1", "layout": "split", "role": "content", "evidence": "required", "time": "01:00", "notes": "N1",
                        "html": (
                            '<header class="c-header"><h1>Semantic layer cuts integration cost by 42% across nodes</h1></header>'
                            '<div class="canvas-card is-grid-split"><div class="surface-card p-4"><p>Verified cost cut across all sites (excluding legacy lab).</p></div><div class="stage-open svg-stage"><script type="application/json" data-svg-chart>{"type":"bar_cagr_bridge","bars":[{"label":"B","value":100},{"label":"T","value":58}],"cagr_badge":"-42%"}</script></div></div>'
                            '<div class="c-assumption-strip"><span>口径：三甲试点院区均值</span></div>'
                            '<footer class="meta-row"><span class="t-muted">Advisory</span><span class="source-note" data-source-tier="audited">Source: 2026 Hospital Benchmark Audit</span><span class="slide-num">01 / 03</span></footer>'
                        ),
                    },
                    {
                        "id": "lb-2", "layout": "comparison", "role": "content", "evidence": "required", "time": "01:00", "notes": "N2",
                        "html": (
                            '<header class="c-header"><h1>自动化调度压降夜间等待时长达 65% 并稳定核心队列</h1></header>'
                            '<div class="canvas-card is-grid-split"><div class="surface-card p-4"><p>核心任务队列按时完成，但未列出具体对比百分比。</p></div><div class="surface-card p-4"><p>流程闭环完成。</p></div></div>'
                            '<footer class="meta-row"><span class="t-muted">Advisory</span><span class="source-note">内部估算</span><span class="slide-num">02 / 03</span></footer>'
                        ),
                    },
                    {
                        "id": "lb-3", "layout": "biostat-split", "role": "content", "time": "01:00", "notes": "N3",
                        "html": (
                            '<header class="c-header"><h1>Overview: legacy architecture gaps slow clinical response</h1></header>'
                            '<div class="canvas-card is-grid-biostat"><div class="stage-open"><p class="t-secondary">Manual routing latency analysis across departments.</p></div><div class="stage-open"><p class="t-secondary">Baseline observation summary.</p></div></div>'
                            '<footer class="meta-row"><span class="t-muted">Advisory</span><span class="slide-num">03 / 03</span></footer>'
                        ),
                    },
                ],
            }
            sf_lb = t / "lb.json"
            sf_lb.write_text(json.dumps(lb_spec, ensure_ascii=False), encoding="utf-8")
            hf_lb = t / "lb.html"
            ns_lb = argparse.Namespace(
                spec=str(sf_lb), slides_html=None, project_dir=None, title="LB", lang="en",
                theme="swiss", theme_mode="light", design_css=None,
                cover_bg_dark=None, cover_bg_light=None, closing_bg_dark=None, closing_bg_light=None,
            )
            build_standalone.compile_deck(build_standalone.load_build_inputs(ns_lb), mode="standalone", out_path=hf_lb)
            qa_lb = audit_deck.audit_html(hf_lb, dual_audit=True)
            self.assertFalse(any("Undefined CSS class" in w and "c-assumption-strip" in w for w in qa_lb["warnings"]))
            self.assertTrue(any("[Data-Reconcile]" in w and "lb-2" in w for w in qa_lb["warnings"]), f"Expected Data-Reconcile on lb-2: {qa_lb['warnings']}")
            self.assertTrue(any("[Evidence-Quality]" in w and "lb-2" in w for w in qa_lb["warnings"]), f"Expected vague source warning on lb-2: {qa_lb['warnings']}")
            self.assertTrue(any("[Leave-Behind-Rigor]" in w and "lb-2" in w for w in qa_lb["warnings"]), f"Expected tier/year warning on lb-2: {qa_lb['warnings']}")
            self.assertTrue(any("visualArchetype='split-2col'" in w for w in qa_lb["warnings"]), f"Expected 3-slide visualArchetype streak warning: {qa_lb['warnings']}")
            sd_lb = qa_lb["dualAudit"]["storylineDiagnostics"]
            self.assertEqual(sd_lb["englishTitles"], 2)
            self.assertGreaterEqual(sd_lb["reconciledMetricSlides"], 1)
            self.assertGreaterEqual(sd_lb["unreconciledMetricSlides"], 1)
            self.assertEqual(sd_lb["archetypeStreaks"], 1)

    def test_20_p1_pptx_14_native_charts_and_step_magic_move(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            spec = {
                "title": "P1 Native Charts + Steps + Magic Move",
                "theme": "swiss",
                "themeMode": "dark",
                "slides": [
                    {
                        "id": "p1-step-scissors", "layout": "biostat-split", "role": "content", "time": "01:00", "notes": "S1",
                        "html": (
                            '<header class="c-header"><h1>剪刀差曲线与瀑布图实现原生图表与矢量形状双向导出</h1></header>'
                            '<div class="canvas-card is-grid-split">'
                            '<div class="stage-open space-y-3">'
                            '<div class="surface-highlight p-4" data-morph-id="hero-kpi" data-step="1"><div class="c-metric-hammer">99.2%</div><p class="text-sm t-secondary">Step 1 锚点</p></div>'
                            '<div class="stage-open svg-stage" data-step="2"><script type="application/json" data-svg-chart>{"type":"waterfall_bridge","steps":[{"label":"基线","value":100,"kind":"start"},{"label":"提效","value":35,"kind":"gain"},{"label":"终值","value":135,"kind":"total"}],"unit":"分"}</script></div>'
                            '</div>'
                            '<div class="stage-open svg-stage"><script type="application/json" data-svg-chart>{"type":"scissors_divergence","upper_points":[20,40,70,95],"lower_points":[20,35,30,22],"x_ticks":["T0","T1","T2","T3"]}</script></div>'
                            '</div>'
                            '<footer class="meta-row"><span class="t-muted">工程组</span><span class="slide-num">01 / 03</span></footer>'
                        ),
                    },
                    {
                        "id": "p1-quad-mekko", "layout": "quadrant-sweetspot", "role": "content", "time": "01:00", "notes": "S2",
                        "html": (
                            '<header class="c-header"><h1>象限甜点与利润池矩阵保持可编辑分组并支持跨页形变</h1></header>'
                            '<div class="canvas-card is-grid-split">'
                            '<div class="stage-open svg-stage"><script type="application/json" data-svg-chart>{"type":"quadrant_sweetspot","items":[{"name":"优先域","x":78,"y":84,"role":"sweet"},{"name":"长尾域","x":24,"y":28,"role":"muted"}]}</script></div>'
                            '<div class="stage-open space-y-3">'
                            '<div class="surface-highlight p-3" data-morph-id="hero-kpi"><div class="c-metric-hammer-sm">99.2%</div></div>'
                            '<div class="stage-open svg-stage"><script type="application/json" data-svg-chart>{"type":"marimekko_matrix","columns":[{"name":"核心","share":60,"segments":[{"label":"A","value":70,"role":"sweet"},{"label":"B","value":30,"role":"indigo"}]},{"name":"外围","share":40,"segments":[{"label":"C","value":100,"role":"secondary"}]}]}</script></div>'
                            '</div>'
                            '</div>'
                            '<footer class="meta-row"><span class="t-muted">工程组</span><span class="slide-num">02 / 03</span></footer>'
                        ),
                    },
                    {
                        "id": "p1-gantt", "layout": "gantt-schedule", "role": "content", "time": "01:00", "notes": "S3",
                        "html": (
                            '<header class="c-header"><h1>甘特排期里程碑菱形与进度条拆解为原生矢量组合</h1></header>'
                            '<div class="canvas-card"><div class="stage-open svg-stage"><script type="application/json" data-svg-chart>{"type":"gantt_schedule","time_labels":["W1","W2","W3","W4"],"tasks":[{"id":"t1","label":"语义底座联调","start":0,"end":2.5,"progress":80,"role":"accent"},{"id":"m1","label":"上线里程碑","start":3,"end":3,"milestone":true,"role":"indigo"}]}</script></div></div>'
                            '<footer class="meta-row"><span class="t-muted">工程组</span><span class="slide-num">03 / 03</span></footer>'
                        ),
                    },
                ],
            }
            sf = t / "p1.json"
            sf.write_text(json.dumps(spec, ensure_ascii=False), encoding="utf-8")
            hf = t / "p1.html"
            ns = argparse.Namespace(
                spec=str(sf), slides_html=None, project_dir=None, title="P1", lang="zh-CN",
                theme="swiss", theme_mode="dark", design_css=None,
                cover_bg_dark=None, cover_bg_light=None, closing_bg_dark=None, closing_bg_light=None,
            )
            build_standalone.compile_deck(build_standalone.load_build_inputs(ns), mode="standalone", out_path=hf)

            pf = t / "p1.pptx"
            export_pptx.export_to_pptx(hf, pf)
            lint_res = _ooxml_theme.lint_pptx_ooxml(pf)
            self.assertTrue(lint_res["clean"], f"Expected clean OOXML lint on P1 deck, got {lint_res['warnings']}")

            with zipfile.ZipFile(pf, "r") as zf:
                names = zf.namelist()
                chart_parts = [n for n in names if n.startswith("ppt/charts/chart") and n.endswith(".xml")]
                png_parts = [n for n in names if n.startswith("ppt/media/") and n.endswith(".png")]
                self.assertGreaterEqual(len(chart_parts), 1, "Expected native <c:chart> for scissors_divergence")
                self.assertEqual(len(png_parts), 0, f"Expected all 5 P1 charts as native chart/shapes with 0 PNG fallback, got {png_parts}")
                all_slides_xml = "\n".join(
                    zf.read(n).decode("utf-8") for n in names if re.match(r"^ppt/slides/slide\d+\.xml$", n)
                )
                self.assertIn("优先域", all_slides_xml)
                self.assertIn("语义底座联调", all_slides_xml)

            with _cdp_host.CDPSession(width=1920, height=1080, scale=1.0) as sess:
                sess.load_html_file(hf)
                rt = sess.eval_js(
                    """(async () => {
                      const s1 = document.querySelectorAll('.slide')[0];
                      const s2 = document.querySelectorAll('.slide')[1];
                      const st1 = s1.querySelector('[data-step="1"]');
                      const st2 = s1.querySelector('[data-step="2"]');
                      const initPending = st1.classList.contains('is-step-pending') && st2.classList.contains('is-step-pending');
                      window.nextSlide();
                      const after1 = { sid: document.querySelector('.slide.active')?.dataset.slideId, r1: st1.classList.contains('is-step-revealed'), p2: st2.classList.contains('is-step-pending') };
                      window.nextSlide();
                      const after2 = { sid: document.querySelector('.slide.active')?.dataset.slideId, r2: st2.classList.contains('is-step-revealed') };
                      window.nextSlide();
                      const t0 = Date.now();
                      while (Date.now() - t0 < 1500) {
                        if (document.querySelector('.slide.active')?.dataset.slideId === 'p1-quad-mekko' &&
                            s1.querySelector('[data-morph-id]').style.viewTransitionName === '' &&
                            s2.querySelector('[data-morph-id]').style.viewTransitionName === '') break;
                        await new Promise(r => setTimeout(r, 60));
                      }
                      const after3 = document.querySelector('.slide.active')?.dataset.slideId;
                      const morphClean = (s1.querySelector('[data-morph-id]').style.viewTransitionName === '') && (s2.querySelector('[data-morph-id]').style.viewTransitionName === '');
                      window.prevSlide();
                      await new Promise(r => setTimeout(r, 600));
                      const afterBack = { sid: document.querySelector('.slide.active')?.dataset.slideId, r2: st2.classList.contains('is-step-revealed') };
                      return { ready: window.__DECK_READY, err: window.__DECK_ERROR, initPending, after1, after2, after3, morphClean, afterBack };
                    })()"""
                )
                self.assertTrue(rt["ready"], f"P1 runtime error: {rt['err']}")
                self.assertTrue(rt["initPending"])
                self.assertEqual(rt["after1"]["sid"], "p1-step-scissors")
                self.assertTrue(rt["after1"]["r1"] and rt["after1"]["p2"])
                self.assertEqual(rt["after2"]["sid"], "p1-step-scissors")
                self.assertTrue(rt["after2"]["r2"])
                self.assertEqual(rt["after3"], "p1-quad-mekko")
                self.assertTrue(rt["morphClean"], "Expected viewTransitionName cleaned after Magic Move transition")
                self.assertEqual(rt["afterBack"]["sid"], "p1-step-scissors")
                self.assertTrue(rt["afterBack"]["r2"], "Expected backward nav to reveal all slide steps")

    def test_21_p2_full_bleed_archetypes_and_embedded_font(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            png_b64 = base64.b64encode(self._make_solid_png(32, 18, 15, 35, 65)).decode("ascii")
            font_file = t / "custom-display.woff2"
            font_file.write_bytes(b"wOF2" + b"\x00" * 48)
            bad_font = t / "bad.txt"
            bad_font.write_text("not a font", encoding="utf-8")

            spec = {
                "title": "P2 Stage Media & Font Deck",
                "theme": "magazine",
                "themeMode": "dark",
                "deliveryMode": "editorial",
                "slides": [
                    {
                        "id": "fb-media", "layout": "full-bleed-media", "role": "content", "time": "01:00", "notes": "M1",
                        "html": (
                            f'<img class="bleed-media-layer" src="data:image/png;base64,{png_b64}" alt="全幅实景"/>'
                            '<div class="bleed-scrim-bottom"></div>'
                            '<div class="bleed-caption-panel"><div class="eyebrow-rule">STAGE PHOTO</div><h1>零页框全出血影像舞台</h1><p class="t-secondary">视觉直击现场。</p></div>'
                        ),
                    },
                    {
                        "id": "split-bleed", "layout": "split-photo-bleed", "role": "content", "time": "01:00", "notes": "M2",
                        "html": (
                            f'<div class="split-bleed-visual"><img src="data:image/png;base64,{png_b64}" alt="半幅实景"/></div>'
                            '<div class="split-bleed-copy"><div class="eyebrow-rule">SPLIT MEDIA</div><h1>社论级无框半出血对照</h1><p class="t-secondary">保留充足负空间与强对比标题。</p></div>'
                        ),
                    },
                    {
                        "id": "blackout", "layout": "blackout-statement", "role": "breather", "time": "00:45", "notes": "M3",
                        "html": '<h1 class="blackout-claim">Less Chrome, Clearer Judgment</h1>',
                    },
                ],
            }
            sf = t / "p2.json"
            sf.write_text(json.dumps(spec, ensure_ascii=False), encoding="utf-8")
            hf = t / "p2.html"
            ns = argparse.Namespace(
                spec=str(sf), slides_html=None, project_dir=None, title="P2", lang="zh-CN",
                theme="magazine", theme_mode="dark", design_css=None,
                embed_heading_font=str(font_file), embed_font_family="CustomEditorial",
                cover_bg_dark=None, cover_bg_light=None, closing_bg_dark=None, closing_bg_light=None,
            )
            build_standalone.compile_deck(build_standalone.load_build_inputs(ns), mode="standalone", out_path=hf)
            compiled = hf.read_text(encoding="utf-8")
            self.assertIn("@font-face", compiled)
            self.assertIn("font-family: 'CustomEditorial'", compiled)
            self.assertIn("data:font/woff2;base64,", compiled)

            qa = audit_deck.audit_html(hf, dual_audit=True, dom_probe=True, strict=True)
            self.assertTrue(qa["passed"], f"Expected strict PASS on P2 layouts, errors={qa['errors']} warns={qa['warnings']}")
            self.assertGreaterEqual(qa["dualAudit"]["overallScore"], 90.0)

            with self.assertRaises(ValueError):
                build_standalone.build_embedded_font_css(bad_font, "BadFont", "")

    def test_22_cut1_external_js_and_svg_path_polygon_pptx_fidelity(self) -> None:
        import shutil
        node_bin = shutil.which("node")
        self.assertIsNotNone(node_bin)
        js_dir = SCRIPT_DIR / "js"
        for js_name in ("dom_extract.js", "p2h_debox.js", "pptx_render.js", "dom_probe.js"):
            p = js_dir / js_name
            self.assertTrue(p.is_file(), f"Missing extracted JS module: {p}")
            chk = subprocess.run([node_bin, "--check", str(p)], capture_output=True, text=True, timeout=15)
            self.assertEqual(chk.returncode, 0, f"node --check failed for {js_name}: {chk.stderr}")

        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            spec = {
                "title": "SVG Path and Polygon PPTX Fidelity",
                "theme": "swiss",
                "themeMode": "dark",
                "slides": [
                    {
                        "id": "path-road-dag", "layout": "horizon-roadmap", "role": "content", "time": "01:00", "notes": "Path fidelity",
                        "html": (
                            '<header class="c-header"><h1>路线图曲率与泳道正交依赖连线还原为可编辑箭头</h1></header>'
                            '<div class="canvas-card is-grid-split">'
                            '<div class="stage-open svg-stage"><script type="application/json" data-svg-chart>'
                            '{"type":"horizon_roadmap","horizons":[{"horizon":"H1","title":"筑底","desc":"A"},{"horizon":"H2","title":"扩展","desc":"B"},{"horizon":"H3","title":"自智","desc":"C"}]}'
                            '</script></div>'
                            '<div class="stage-open svg-stage"><script type="application/json" data-svg-chart>'
                            '{"type":"swimlane_dag","lanes":["临床","引擎"],"nodes":[{"id":"n1","lane":0,"label":"触发"},{"id":"n2","lane":1,"label":"决策"}],"edges":[{"from":"n1","to":"n2"}]}'
                            '</script></div>'
                            '</div><footer class="meta-row"><span class="t-muted">QA</span><span class="slide-num">01 / 02</span></footer>'
                        ),
                    },
                    {
                        "id": "poly-porter-gantt", "layout": "pathway", "role": "content", "time": "01:00", "notes": "Polygon chevron + dependency path",
                        "html": (
                            '<header class="c-header"><h1>价值链五边形箭尾与甘特依赖连线正确映射几何形状</h1></header>'
                            '<div class="canvas-card is-grid-split">'
                            '<div class="stage-open svg-stage"><script type="application/json" data-svg-chart>'
                            '{"type":"value_chain_porter","support_bars":[{"title":"底座"}],"primary_steps":[{"title":"感知"},{"title":"执行"}]}'
                            '</script></div>'
                            '<div class="stage-open svg-stage"><script type="application/json" data-svg-chart>'
                            '{"type":"gantt_schedule","time_labels":["W1","W2","W3"],"tasks":[{"id":"t1","label":"准备","start":0,"end":1,"role":"accent"},{"id":"t2","label":"切换","start":1,"end":2,"role":"indigo"}],"dependencies":[{"from":"t1","to":"t2"}]}'
                            '</script></div>'
                            '</div><footer class="meta-row"><span class="t-muted">QA</span><span class="slide-num">02 / 02</span></footer>'
                        ),
                    },
                ],
            }
            sf = t / "cut1_svg.json"
            sf.write_text(json.dumps(spec, ensure_ascii=False), encoding="utf-8")
            hf = t / "cut1_svg.html"
            ns = argparse.Namespace(
                spec=str(sf), slides_html=None, project_dir=None, title="Cut1 SVG", lang="zh-CN",
                theme="swiss", theme_mode="dark", design_css=None,
                cover_bg_dark=None, cover_bg_light=None, closing_bg_dark=None, closing_bg_light=None,
            )
            build_standalone.compile_deck(build_standalone.load_build_inputs(ns), mode="standalone", out_path=hf)
            pf = t / "cut1_svg.pptx"
            export_pptx.export_to_pptx(hf, pf)
            lint_res = _ooxml_theme.lint_pptx_ooxml(pf)
            self.assertTrue(lint_res["clean"], f"Unexpected lint warnings: {lint_res['warnings']}")
            with zipfile.ZipFile(pf, "r") as zf:
                s1 = zf.read("ppt/slides/slide1.xml").decode("utf-8")
                s2 = zf.read("ppt/slides/slide2.xml").decode("utf-8")
                self.assertIn('prst="line"', s1, "Expected sampled/orthogonal <path> edges exported as <a:prstGeom prst='line'> on slide 1")
                self.assertIn('prst="homePlate"', s2, "Expected 5-vertex value_chain_porter margin polygon mapped to homePlate chevron")

    def test_23_cut2_single_source_tokens_and_shared_deck_dom(self) -> None:
        sync_mod = __import__("sync_tokens")
        res = sync_mod.verify_theme_token_parity()
        self.assertTrue(res["ok"], f"Theme token parity check failed: {res['errors']}")
        self.assertEqual(res["checkedPairs"], 6)
        cli = subprocess.run([sys.executable, str(SCRIPT_DIR / "sync_tokens.py"), "--check"], capture_output=True, text=True, timeout=15)
        self.assertEqual(cli.returncode, 0, cli.stderr)

        dom_mod = __import__("_deck_dom")
        sample = (
            '<!doctype html><html lang="en" data-theme="magazine"><head><title>Master Title</title></head>'
            '<body><svg><title>Chart Sub</title></svg>'
            '<section class="slide" data-slide-id="a1"><section class="nested">Body</section><span class="slide-num">01 / 05</span></section>'
            '</body></html>'
        )
        attrs, title = dom_mod.extract_head_meta(sample)
        self.assertEqual(attrs["data-theme"], "magazine")
        self.assertEqual(title, "Master Title")
        self.assertEqual(len(dom_mod.extract_slide_sections(sample)), 1)
        self.assertEqual(dom_mod.extract_slide_hashes(sample), dom_mod.extract_slide_hashes(sample.replace("01 / 05", "09 / 12")))

    def test_24_cut3_deck_ir_dual_backend_and_tdr_bridge(self) -> None:
        from unittest import mock

        deck_ir_mod = __import__("_deck_ir")
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            ir_doc = {
                "schemaVersion": "4.0.0",
                "title": "DeckIR v4 Dual Backend Verification",
                "lang": "zh-CN",
                "theme": "swiss",
                "themeMode": "light",
                "deliveryMode": "leave-behind",
                "footer": "架构研究院",
                "slides": [
                    {
                        "id": "ir-hero", "layout": "hero", "role": "cover", "chapter": "Overview",
                        "time": "01:00", "notes": "开场白。",
                        "title": "声明式中间表示驱动双端同源交付",
                        "subtitle": "Web Stage + Zero-Browser PPTX",
                    },
                    {
                        "id": "ir-chart-tbl", "layout": "split", "role": "content", "chapter": "Metrics",
                        "evidence": "required", "source": "2026 标杆医院实测数据集", "sourceTier": "audited",
                        "time": "01:30", "notes": "核心实测数据与对比表格。",
                        "eyebrow": "PERFORMANCE",
                        "title": "统一语义引擎压降接口改造成本达 45% 并提升并发能力",
                        "assumptions": ["口径：三甲医院样本均值 (N=12)", "不含硬件一次性采购"],
                        "blocks": [
                            {"kind": "table", "headers": ["指标", "改造前", "改造后"], "rows": [["改造成本降幅", "基准", "-45%"], ["平均响应", "380 ms", "42 ms"]]},
                            {"kind": "chart", "spec": {"type": "bar_cagr_bridge", "bars": [{"label": "2025", "value": 100}, {"label": "2026", "value": 55}], "cagr_badge": "-45%"}},
                        ],
                    },
                ],
            }
            self.assertEqual(deck_ir_mod.validate_deck_ir(ir_doc), [])
            ir_file = t / "deck.ir.json"
            ir_file.write_text(json.dumps(ir_doc, ensure_ascii=False), encoding="utf-8")

            # Backend 1: Compile DeckIR -> Standalone HTML and strict-audit
            out_html = t / "ir_deck.html"
            ns = argparse.Namespace(
                spec=None, ir=str(ir_file), slides_html=None, project_dir=None, title="IR", lang="zh-CN",
                theme="swiss", theme_mode="light", design_css=None,
                cover_bg_dark=None, cover_bg_light=None, closing_bg_dark=None, closing_bg_light=None,
            )
            build_standalone.compile_deck(build_standalone.load_build_inputs(ns), mode="standalone", out_path=out_html)
            qa = audit_deck.audit_html(out_html, dual_audit=True, dom_probe=True, strict=True)
            self.assertTrue(qa["passed"], f"DeckIR HTML strict QA failed: {qa['errors']} warns={qa['warnings']}")
            self.assertEqual(qa["dualAudit"]["deliveryMode"], "leave-behind")

            # Backend 2: Direct DeckIR -> Native PPTX WITHOUT invoking Chromium CDP
            out_pptx = t / "ir_deck.pptx"
            with mock.patch.object(_cdp_host, "CDPSession", side_effect=AssertionError("ir mode must not launch Chromium CDP")):
                export_pptx.export_to_pptx(ir_file, out_pptx, layout_mode="ir")
            self.assertTrue(out_pptx.is_file())
            lint_ir = _ooxml_theme.lint_pptx_ooxml(out_pptx)
            self.assertTrue(lint_ir["clean"], f"Unexpected lint warnings on IR PPTX: {lint_ir['warnings']}")
            with zipfile.ZipFile(out_pptx, "r") as zf:
                names = zf.namelist()
                self.assertGreaterEqual(len([n for n in names if n.startswith("ppt/charts/chart")]), 1, "Expected native <c:chart> from DeckIR")
                s2_xml = zf.read("ppt/slides/slide2.xml").decode("utf-8")
                self.assertIn("<a:tbl>", s2_xml, "Expected native <a:tbl> from DeckIR")

            # Bridge check: technical-diagram-renderer shared SVG output
            tdr_svg = svg_charts.render_chart_spec({
                "type": "tdr_diagram",
                "diagram": {
                    "template_type": "architecture",
                    "components": [
                        {"id": "ui", "label": "Clinical UI", "type": "channel"},
                        {"id": "api", "label": "API Gateway", "type": "edge"},
                        {"id": "db", "label": "Patient Store", "type": "database"},
                    ],
                    "connections": [
                        {"from": "ui", "to": "api", "label": "HTTPS", "flow": "control"},
                        {"from": "api", "to": "db", "label": "SQL", "flow": "data"},
                    ],
                },
            })
            self.assertIn("<svg", tdr_svg)
            self.assertIn("Clinical UI", tdr_svg)
            self.assertIn("var(--svg-card)", tdr_svg)

    def test_25_v4_polish_ir_media_flag_precedence_and_doctor(self) -> None:
        from unittest import mock
        import _deck_ir as deck_ir_mod

        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            # 1) Create a minimal valid 1x1 PNG asset for full-bleed-media IR test
            png_path = t / "stage.png"
            png_path.write_bytes(
                base64.b64decode(
                    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR4nGP4z8DwHwAFAAH/iZk9HQAAAABJRU5ErkJggg=="
                )
            )
            ir_doc = {
                "schemaVersion": "4.0.0",
                "title": "Polish Verification Deck",
                "lang": "zh-CN",
                "theme": "swiss",
                "themeMode": "dark",
                "deliveryMode": "stage",
                "slides": [
                    {
                        "id": "bleed-hero",
                        "layout": "full-bleed-media",
                        "role": "content",
                        "chapter": "Stage",
                        "time": "01:00",
                        "notes": "全出血图片舞台。",
                        "title": "实拍影像与底部渐变文字同屏呈现",
                        "subtitle": "零浏览器直出嵌入媒体验证",
                        "blocks": [{"kind": "media", "src": "stage.png", "alt": "Stage Photo", "caption": "Fig 1"}],
                    },
                    {
                        "id": "blackout-claim",
                        "layout": "blackout-statement",
                        "role": "content",
                        "chapter": "Claim",
                        "time": "00:45",
                        "notes": "纯黑停顿断言。",
                        "title": "全链路语义同源消除了双端漂移",
                        "subtitle": "Zero-Drift Single Source",
                        "blocks": [{"kind": "text", "paragraphs": ["Core assertion"]}],
                    },
                ],
            }
            ir_file = t / "polish_ir.json"
            ir_file.write_text(json.dumps(ir_doc, ensure_ascii=False), encoding="utf-8")

            # Flag precedence: --layout-mode ir with no_raster=True MUST keep ir mode & skip Chromium
            out_pptx = t / "polish_ir.pptx"
            with mock.patch.object(_cdp_host, "CDPSession", side_effect=AssertionError("ir mode must not launch CDP")):
                export_pptx.export_to_pptx(ir_file, out_pptx, layout_mode="ir", no_raster=True)
            self.assertTrue(out_pptx.is_file())
            self.assertTrue(_ooxml_theme.lint_pptx_ooxml(out_pptx)["clean"])
            with zipfile.ZipFile(out_pptx, "r") as zf:
                names = zf.namelist()
                self.assertTrue(any(n.startswith("ppt/media/") for n in names), f"Missing embedded IR media in {names}")

            # 2) Fail-fast DeckIR validation in build_standalone.load_build_inputs
            bad_ir = dict(ir_doc, slides=[{
                "id": "bad-slide", "layout": "split", "role": "content", "title": "Bad",
                "blocks": [{"kind": "invalid_widget"}],
            }])
            bad_ir_file = t / "bad_ir.json"
            bad_ir_file.write_text(json.dumps(bad_ir, ensure_ascii=False), encoding="utf-8")
            ns_bad = argparse.Namespace(
                spec=None, ir=str(bad_ir_file), slides_html=None, project_dir=None,
                title="Bad", lang="zh-CN", theme="swiss", theme_mode="dark", design_css=None,
                cover_bg_dark=None, cover_bg_light=None, closing_bg_dark=None, closing_bg_light=None,
            )
            with self.assertRaises(ValueError):
                build_standalone.load_build_inputs(ns_bad)

            # 3) tdr_diagram renders obstacle-avoiding route_points as orthogonal <path>
            fake_sem = type("FakeSem", (), {"prepare_diagram": staticmethod(lambda tpl, d: d)})()
            fake_lay = type("FakeLay", (), {
                "apply_auto_layout": staticmethod(lambda d, tpl: {
                    "width": 800, "height": 400, "title": "Route Test",
                    "nodes": [
                        {"id": "a", "x": 40, "y": 40, "width": 120, "height": 50, "label": "A", "type": "service"},
                        {"id": "b", "x": 500, "y": 240, "width": 120, "height": 50, "label": "B", "type": "database"},
                    ],
                    "arrows": [
                        {"source": "a", "target": "b", "flow": "control", "label": "RPC", "route_points": [[160, 65], [320, 65], [320, 265], [500, 265]]},
                    ],
                })
            })()
            with mock.patch.dict(sys.modules, {"_tdr_semantic_diagrams": fake_sem, "_tdr_layout_engine": fake_lay}):
                routed_svg = svg_charts.tdr_diagram({"template_type": "architecture"})
            self.assertIn('<path d="M 160.0 65.0 L 320.0 65.0 L 320.0 265.0 L 500.0 265.0"', routed_svg)
            self.assertIn("marker-end=", routed_svg)

            # 4) unpack_deck preserves custom stylesheet filename alongside embedded-heading-font.css
            deck_html = (
                '<!doctype html><html lang="zh-CN" data-theme="swiss"><head><title>Font Roundtrip</title>'
                '<style data-web-slide-asset="embedded-heading-font.css">@font-face{font-family:"Hero";src:url("data:font/woff2;base64,d09GMg==")}</style>'
                '<style data-web-slide-asset="custom-brand.css">.brand-accent{letter-spacing:0.02em;}</style>'
                '</head><body><main id="deck"><section class="slide" data-slide-id="s1"><h1>Hi</h1></section></main></body></html>'
            )
            html_file = t / "font_deck.html"
            html_file.write_text(deck_html, encoding="utf-8")
            unpacked_dir = t / "unpacked"
            cfg = unpack_deck.unpack_html_deck(html_file, unpacked_dir)
            self.assertEqual(cfg["designSystem"]["stylesheet"], "src/custom-brand.css")
            css_saved = (unpacked_dir / "src" / "custom-brand.css").read_text(encoding="utf-8")
            self.assertIn(".brand-accent", css_saved)
            self.assertIn("@font-face", css_saved)

            # 5) Engineering doctor.py gate passes cleanly
            self.assertEqual(deck_ir_mod.validate_deck_ir(ir_doc), [])
            doc_res = subprocess.run(
                [sys.executable, str(SCRIPT_DIR / "doctor.py")],
                cwd=str(SKILL_ROOT),
                capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=30,
            )
            self.assertEqual(doc_res.returncode, 0, f"doctor.py failed:\n{doc_res.stdout}\n{doc_res.stderr}")

    def test_26_v41_tri_output_html_pptx_xlsx_and_cross_zero_waterfall(self) -> None:
        from openpyxl import load_workbook

        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            ir_v41 = {
                "schemaVersion": "4.1.0",
                "title": "临床语义层立项与敏感性审计",
                "lang": "zh-CN",
                "theme": "swiss",
                "themeMode": "light",
                "deliveryMode": "leave-behind",
                "footer": "医疗数智化战略组",
                "storyline": {
                    "governingThought": "分期落地临床语义层可在百万预算上限内实现首年净节约 100 万元",
                    "execSummary": [
                        {"id": "es-1", "claim": "首期聚焦病历质控可净节约 100 万元并在压力情景下保持正收益", "slideIds": ["s-bridge", "s-model", "s-bench"]},
                    ],
                    "nextSteps": [
                        {"action": "完成三科室基线采集与灰度发布", "owner": "信息处", "timing": "2027-Q1"},
                    ],
                },
                "sources": [
                    {"id": "s-his", "name": "2026 院内质控运营审计台账", "kind": "internal", "tier": "T1"},
                    {"id": "s-mod", "name": "立项财务测算模型", "kind": "derived"},
                ],
                "dataPoints": [
                    {"id": "dp-gross", "label": "年化返修毛节约", "value": 180, "unit": "万元", "sourceId": "s-his", "locator": "Audit!C4", "range": {"low": 140, "high": 220, "basis": "高低采纳率区间"}},
                    {"id": "dp-capex", "label": "首期实施与驻场成本", "value": 80, "unit": "万元", "sourceId": "s-his", "locator": "Audit!C5", "range": {"low": 70, "high": 95, "basis": "招标报价上下限"}},
                    {
                        "id": "dp-net", "label": "首年净节约", "value": 100, "unit": "万元", "sourceId": "s-mod",
                        "derivedFrom": ["dp-gross", "dp-capex"],
                        "calc": "dp-gross - dp-capex",
                        "estimate": True,
                        "assumptions": ["首期覆盖心内、呼吸、普外三科室", "含首年驻场调优费用"],
                    },
                ],
                "decisionAudit": {
                    "constraints": [{"item": "年度预算封顶 100 万元且不改动核心 HIS 表结构", "reflected": True, "slideIds": ["s-model"]}],
                    "alternatives": [{"option": "维持人工抽检 + 传统正则质控", "why": "内涵缺陷漏检率超 40%，净节约不足 25 万元", "triage": "body", "slideIds": ["s-bench"]}],
                    "failureThreshold": {"driver": "临床缺陷拦截采纳率", "threshold": "采纳率低于 38% 时首年无法收回实施成本", "triage": "body", "slideIds": ["s-model"]},
                    "consistency": {"holds": True},
                    "cases": {"base": "净节约 100 万元", "stress": "压力情景净节约 45 万元", "holdsInStress": True, "slideIds": ["s-model"]},
                    "gates": [
                        {"metric": "灰度科室医生采纳率", "threshold": ">= 65%", "when": "第 6 周末", "response": "未达标暂停扩面并复盘提示词", "slideIds": ["s-close"]},
                        {"metric": "质控推理 P95 延迟", "threshold": "<= 1200 ms", "when": "上线前压测", "response": "超标切换诊后异步质控队列", "slideIds": ["s-close"]},
                    ],
                },
                "slides": [
                    {
                        "id": "s-cover", "layout": "hero", "role": "cover", "time": "00:45", "notes": "开场锚定立项核心命题。",
                        "title": "临床语义层立项投资与边界审计", "subtitle": "可审计 ROI 与双情景压力测试",
                    },
                    {
                        "id": "s-bridge", "layout": "biostat-split", "role": "content", "evidence": "required",
                        "source": "2026 院内质控运营审计台账", "sourceTier": "primary",
                        "time": "01:15", "notes": "展示跨零轴瀑布归因与首年净节约构成。",
                        "title": "扣除首期投入 80 万元后首年仍可实现净节约 100 万元",
                        "blocks": [
                            {
                                "kind": "chart",
                                "spec": {
                                    "type": "waterfall_bridge",
                                    "unit": "万",
                                    "steps": [
                                        {"label": "初期投入", "value": -80, "kind": "total"},
                                        {"label": "返修压降", "value": 180, "kind": "gain"},
                                        {"label": "首年净值", "value": 100, "kind": "total"},
                                    ],
                                },
                            },
                            {"kind": "kpi", "value": {"dataRef": "dp-net"}, "label": "基准情景首年净节约", "sublabel": "毛节约 180 万元抵扣 80 万元总投入"},
                        ],
                    },
                    {
                        "id": "s-model", "layout": "estimate-model", "role": "content", "evidence": "required",
                        "time": "01:30", "notes": "展示驱动因子区间与龙卷风敏感性振幅。",
                        "title": "年化毛节约规模是决定净收益突破 100 万元的首要敏感因子",
                        "assumptions": ["基准情景净节约 100 万元；压力情景净节约 45 万元；采纳率临界阈值 38%"],
                        "blocks": [
                            {
                                "kind": "chart",
                                "spec": {
                                    "type": "estimate_model",
                                    "result_ref": "dp-net",
                                    "drivers": [
                                        {"id": "dp-gross", "label": "年化毛节约", "point": {"dataRef": "dp-gross"}},
                                        {"id": "dp-capex", "label": "首期总投入", "point": {"dataRef": "dp-capex"}},
                                    ],
                                },
                            },
                        ],
                    },
                    {
                        "id": "s-bench", "layout": "bar-table", "role": "content", "evidence": "required",
                        "source": "2026 院内质控运营审计台账", "sourceTier": "audited",
                        "time": "01:20", "notes": "对标传统正则替代方案与示范科室实测表现。",
                        "title": "临床语义层在内控拦截率上达到 92% 显著优于传统规则基线",
                        "blocks": [
                            {
                                "kind": "chart",
                                "spec": {
                                    "type": "bar_table",
                                    "columns": [{"header": "内涵拦截率", "unit": "%"}, {"header": "净节约", "unit": "万"}, {"header": "评估", "kind": "status"}],
                                    "rows": [
                                        {"label": "传统正则方案", "cells": [57, 25, {"status": "watch", "text": "替代基线"}], "benchmark": True},
                                        {"label": "临床语义层", "cells": [92, 100, {"status": "pass", "text": "推荐方案"}], "highlight": True},
                                    ],
                                },
                            }
                        ],
                    },
                    {
                        "id": "s-close", "layout": "hero", "role": "closing", "time": "00:45", "notes": "明确两道实施闸门与责任人。",
                        "title": "以采纳率 65% 与延迟 1200ms 双闸门受控推进首期落地",
                        "subtitle": "Gate 1: 第6周采纳率 >=65% · Gate 2: P95 延迟 <=1200 ms",
                    },
                ],
            }
            ir_file = t / "v41_golden.json"
            ir_file.write_text(json.dumps(ir_v41, ensure_ascii=False, indent=2), encoding="utf-8")
            html_out = t / "v41_golden.html"
            xlsx_out = t / "v41_golden-sources.xlsx"
            pptx_ir_out = t / "v41_golden_ir.pptx"
            pptx_dom_out = t / "v41_golden_dom.pptx"

            build_res = subprocess.run(
                [sys.executable, str(SCRIPT_DIR / "build_standalone.py"), "--ir", str(ir_file), "--out", str(html_out), "--emit-sources-xlsx", str(xlsx_out)],
                cwd=str(SKILL_ROOT), capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=45,
            )
            self.assertEqual(build_res.returncode, 0, f"build_standalone failed:\n{build_res.stdout}\n{build_res.stderr}")
            self.assertTrue(html_out.is_file())
            self.assertTrue(xlsx_out.is_file())

            qa = audit_deck.audit_html(html_out, dual_audit=True, dom_probe=True, strict=True)
            self.assertTrue(qa["passed"], f"Golden v4.1 strict QA failed: errors={qa['errors']} warns={qa['warnings']}")
            self.assertGreaterEqual(qa["dualAudit"]["overallScore"], 90.0)

            # Verify XLSX live formula & sheets
            wb = load_workbook(xlsx_out, data_only=False)
            self.assertIn("Calculations", wb.sheetnames)
            self.assertIn("Sources", wb.sheetnames)

            # Verify both IR-mode and DOM-mode PPTX exports produce transparent waterfall base (<a:noFill/>) & 0 "[...] Diagram"
            export_pptx.export_to_pptx(ir_file, pptx_ir_out, layout_mode="ir")
            export_pptx.export_to_pptx(html_out, pptx_dom_out, layout_mode="dom")
            for p_out in (pptx_ir_out, pptx_dom_out):
                lint_p = _ooxml_theme.lint_pptx_ooxml(p_out)
                self.assertTrue(lint_p["clean"], f"PPTX OOXML lint warnings on {p_out.name}: {lint_p['warnings']}")
                with zipfile.ZipFile(p_out, "r") as zf:
                    chart_xmls = [zf.read(n).decode("utf-8") for n in zf.namelist() if n.startswith("ppt/charts/chart") and n.endswith(".xml")]
                    self.assertGreaterEqual(len(chart_xmls), 1)
                    self.assertTrue(any("<a:noFill/>" in cx and "invertIfNegative" in cx for cx in chart_xmls))
                    slide_xmls = "\n".join(zf.read(n).decode("utf-8") for n in zf.namelist() if re.match(r"^ppt/slides/slide\d+\.xml$", n))
                    self.assertNotIn("] Diagram", slide_xmls)

    def test_27_v42_presenter_paper_pagination_charts_exec_and_xlsx_sync(self) -> None:
        from openpyxl import load_workbook

        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            shards = t / "shards"
            shards.mkdir()
            ten_rows = [[f"临床科室-{i:02d}", f"{88 + (i % 10)}%", "已闭环"] for i in range(1, 11)]
            (shards / "ops.json").write_text(
                json.dumps([
                    {
                        "id": "s-ten-depts",
                        "layout": "table1-scorecard",
                        "role": "content",
                        "sectionId": "sec-a",
                        "evidence": "required",
                        "source": "2026 院内质控运行审计台账",
                        "sourceTier": "audited",
                        "time": "01:20",
                        "notes": "展示全部十个科室明细，验证零静默截断自动续页。",
                        "title": "首批十个临床科室全部达成病历内涵质控闭环运行",
                        "blocks": [
                            {"kind": "table", "headers": ["科室名称", "内涵达标率", "验收状态"], "rows": ten_rows}
                        ],
                    },
                    {
                        "id": "s-charts-tabs",
                        "layout": "biostat-split",
                        "role": "content",
                        "sectionId": "sec-b",
                        "evidence": "required",
                        "source": "2026 医院财务与信息中心联合测算",
                        "sourceTier": "primary",
                        "time": "01:30",
                        "notes": "验证新定量母图、多页签 IR 展开与 Excel 反向回写。",
                        "title": "临床语义层推动结构化占比升至 76% 并创造净收益",
                        "basis": [
                            {"label": "年调用量", "point": {"dataRef": "dp-calls"}},
                            {"op": "×", "label": "单次节省", "point": {"dataRef": "dp-save"}},
                            {"op": "−", "label": "固定运维", "point": {"dataRef": "dp-ops"}},
                            {"op": "=", "label": "年化净收益", "point": {"dataRef": "dp-net-v42"}, "highlight": True},
                        ],
                        "blocks": [
                            {
                                "kind": "chart",
                                "spec": {
                                    "type": "stacked_bar_100",
                                    "categories": ["2024", "2025", "2026E"],
                                    "series": [
                                        {"name": "结构化生成", "values": [24, 52, 76], "role": "accent"},
                                        {"name": "人工补录", "values": [76, 48, 24], "role": "muted"},
                                    ],
                                },
                            },
                            {
                                "kind": "tabs",
                                "tabs": [
                                    {"id": "tb-cio", "label": "信息中心口径", "bullets": ["收敛异构点对点接口并保障主索引一致"]},
                                    {"id": "tb-cfo", "label": "财务运营口径", "bullets": ["严控两道量化闸门确保首年现金流回正"]},
                                ],
                            },
                        ],
                    },
                    {
                        "id": "s-cost-curve",
                        "layout": "bar-cagr",
                        "role": "content",
                        "sectionId": "sec-b",
                        "evidence": "required",
                        "source": "2026 全院 TCO 边际成本拆解底稿",
                        "sourceTier": "audited",
                        "time": "01:15",
                        "notes": "按单位边际净节约排序三大举措与基准压力双情景。",
                        "title": "优先落地负边际成本举措可在压力情景下守住正向回报",
                        "assumptions": ["基准情景净收益稳健为正；压力情景（采纳率 50%）仍维持盈亏平衡以上"],
                        "blocks": [
                            {
                                "kind": "chart",
                                "spec": {
                                    "type": "cost_curve",
                                    "levers": [
                                        {"label": "语音病历", "width": 45, "cost": -120},
                                        {"label": "医保预审", "width": 35, "cost": -75},
                                        {"label": "算力扩容", "width": 20, "cost": 30},
                                    ],
                                },
                            }
                        ],
                    },
                ], ensure_ascii=False, indent=2),
                encoding="utf-8",
            )

            ir_v42 = {
                "schemaVersion": "4.2.0",
                "title": "临床语义层投资决策留存报告",
                "theme": "swiss",
                "themeMode": "light",
                "deliveryMode": "leave-behind",
                "footer": "医疗数智化战略组",
                "storyline": {
                    "governingThought": "分阶段部署临床语义层可在不触碰核心记账库前提下实现首年正向净收益",
                    "autoExecSummary": True,
                    "sections": [
                        {"id": "sec-a", "label": "01 试点实证"},
                        {"id": "sec-b", "label": "02 经济测算"},
                    ],
                    "execSummary": [
                        {"id": "ex-1", "sectionId": "sec-a", "claim": "首批十个科室已跑通内涵质控闭环", "slideIds": ["s-ten-depts"]},
                        {"id": "ex-2", "sectionId": "sec-b", "claim": "优先抓取负边际成本杠杆可对冲采纳率波动", "slideIds": ["s-charts-tabs", "s-cost-curve"]},
                    ],
                    "nextSteps": [
                        {"action": "冻结十科室基线台账", "owner": "医务处", "timing": "W2"},
                        {"action": "完成首期采纳率闸门评审", "owner": "信息中心", "timing": "W6"},
                    ],
                },
                "sources": [
                    {"id": "src-ops", "name": "2026 院内质控与财务台账", "kind": "internal", "tier": "T1", "published": "2026-08"},
                    {"id": "src-calc", "name": "财务模型推导", "kind": "derived"},
                ],
                "dataPoints": [
                    {"id": "dp-calls", "label": "年化调用量", "value": 80, "unit": "万次", "sourceId": "src-ops", "locator": "表A-1"},
                    {"id": "dp-save", "label": "单次净省", "value": 4, "unit": "元", "sourceId": "src-ops", "locator": "表A-2"},
                    {"id": "dp-ops", "label": "年运维费", "value": 100, "unit": "万元", "sourceId": "src-ops", "locator": "表A-3"},
                    {
                        "id": "dp-net-v42", "label": "年化净收益", "value": 220, "unit": "万元",
                        "sourceId": "src-calc", "estimate": True,
                        "derivedFrom": ["dp-calls", "dp-save", "dp-ops"],
                        "calc": "dp-calls * dp-save - dp-ops",
                        "assumptions": ["首年覆盖十个重点住院与门诊科室"],
                        "range": {"low": 140, "high": 300, "basis": "调用量 60~100 万次敏感性区间"},
                    },
                ],
                "decisionAudit": {
                    "constraints": [{"item": "首期固定运维支出不超过 100 万元", "reflected": True, "slideIds": ["s-charts-tabs"]}],
                    "alternatives": [{"option": "手工点对点正则修补", "why": "维护成本随科室线性膨胀且拦截率低", "triage": "body", "slideIds": ["s-cost-curve"]}],
                    "failureThreshold": {"driver": "年化调用量", "threshold": "低于 25 万次时净收益转负", "triage": "body", "slideIds": ["s-cost-curve"]},
                    "consistency": {"holds": True},
                    "cases": {"base": "基准调用 80 万次净收益可观", "stress": "压力调用 50 万次仍保持盈亏平衡以上", "holdsInStress": True, "slideIds": ["s-cost-curve"]},
                    "gates": [
                        {"metric": "临床签章采纳率", "threshold": ">=65%", "when": "第6周", "response": "未达标暂停扩科", "slideIds": ["s-close"]},
                        {"metric": "推理 P95 延迟", "threshold": "<=1200ms", "when": "第4周", "response": "启用边缘缓存降级", "slideIds": ["s-close"]},
                    ],
                },
                "slides": [
                    {"id": "s-cover", "layout": "hero", "role": "cover", "time": "00:45", "notes": "开场点明核心投资论断。", "title": "临床语义层分期投资与边际成本审计"},
                    {"$include": "shards/ops.json"},
                    {"id": "s-close", "layout": "hero", "role": "closing", "time": "00:45", "notes": "收官明确双闸门：第6周采纳率 >=65%，第4周延迟 <=1200ms。", "title": "严守采纳率 65% 与延迟 1200ms 双闸门推进首期投产"},
                ],
            }

            ir_path = t / "v42_deck.json"
            html_path = t / "v42_deck.html"
            xlsx_path = t / "v42_deck-sources.xlsx"
            pptx_ir_path = t / "v42_deck_ir.pptx"
            ir_path.write_text(json.dumps(ir_v42, ensure_ascii=False, indent=2), encoding="utf-8")

            b_res = subprocess.run(
                [sys.executable, str(SCRIPT_DIR / "build_standalone.py"), "--ir", str(ir_path), "--out", str(html_path), "--emit-sources-xlsx", str(xlsx_path)],
                cwd=str(SKILL_ROOT), capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=45,
            )
            self.assertEqual(b_res.returncode, 0, f"v4.2 build failed:\n{b_res.stdout}\n{b_res.stderr}")

            compiled_txt = html_path.read_text(encoding="utf-8")
            self.assertIn("临床科室-10", compiled_txt)
            self.assertIn("c-section-tracker", compiled_txt)
            self.assertIn("220万元", compiled_txt)

            qa = audit_deck.audit_html(html_path, dual_audit=True, dom_probe=True, strict=True)
            self.assertTrue(qa["passed"], f"v4.2 strict QA failed: errors={qa['errors']} warns={qa['warnings']}")
            # Cover + autoExecSummary + s-ten-depts(1/2) + s-ten-depts-cont-2(2/2) + s-charts-tabs + s-cost-curve + Closing = 7 HTML slides
            self.assertEqual(qa["slideCount"], 7)

            # Live browser probe: verify HUD auto-hide flag, Paper Editorial light leave-behind zero shadow, and `?presenter=1` console
            with _cdp_host.CDPSession(width=1920, height=1080, scale=1.0) as sess:
                sess.set_reduced_motion(True)
                sess.load_html_file(html_path)
                live_checks = sess.eval_js("""(() => {
                    const card = document.querySelector('.surface-card, .surface-highlight');
                    const cs = card ? getComputedStyle(card) : null;
                    document.body.classList.add('is-hud-idle');
                    const hudCs = getComputedStyle(document.getElementById('hud'));
                    return {
                      autoHide: Boolean(window.__HUD_AUTO_HIDE),
                      hudIdleOpacity: hudCs.opacity,
                      hudIdlePointer: hudCs.pointerEvents,
                      cardShadow: cs ? cs.boxShadow : '',
                      cardRadius: cs ? cs.borderRadius : '',
                      deckBg: getComputedStyle(document.getElementById('deck')).backgroundColor
                    };
                })()""")
                self.assertTrue(live_checks["autoHide"])
                self.assertEqual(live_checks["hudIdleOpacity"], "0")
                self.assertEqual(live_checks["hudIdlePointer"], "none")
                self.assertEqual(live_checks["cardShadow"], "none")
                self.assertEqual(live_checks["cardRadius"], "0px")
                self.assertEqual(live_checks["deckBg"], "rgb(255, 255, 255)")

                pres_url = html_path.resolve().as_uri() + "?presenter=1#slide-2"
                sess.eval_js("window.__CDP_PRE_NAV = 'pre_pres';")
                sess.call("Page.navigate", {"url": pres_url})
                for _ in range(80):
                    st = sess.eval_js("({ pre: window.__CDP_PRE_NAV, rdy: Boolean(window.__DECK_READY) })")
                    if isinstance(st, dict) and st.get("pre") != "pre_pres" and st.get("rdy"):
                        break
                    time.sleep(0.05)
                has_pres = sess.eval_js("Boolean(document.getElementById('presenter-bar') && document.getElementById('presenter-notes-pane') && document.body.classList.contains('is-presenter-view'))")
                self.assertTrue(has_pres, "Expected ?presenter=1 to mount Dual-Screen Presenter Console")

            # Edit `dp-calls` in XLSX from 80 -> 100 and run `sync_from_xlsx.py` CLI to rebuild IR + HTML + PPTX!
            wb = load_workbook(xlsx_path, data_only=False)
            ws_c = wb["Calculations"]
            for r_i in range(5, ws_c.max_row + 1):
                if ws_c.cell(row=r_i, column=1).value == "dp-calls":
                    ws_c.cell(row=r_i, column=3).value = 100
            wb.save(xlsx_path)
            wb.close()

            synced_ir_out = t / "v42_synced.json"
            sync_res = subprocess.run(
                [
                    sys.executable, str(SCRIPT_DIR / "sync_from_xlsx.py"),
                    "--ir", str(ir_path), "--xlsx", str(xlsx_path),
                    "--out-ir", str(synced_ir_out),
                    "--rebuild-html", str(html_path),
                    "--rebuild-pptx", str(pptx_ir_path),
                    "--refresh-xlsx",
                ],
                cwd=str(SKILL_ROOT), capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60,
            )
            self.assertEqual(sync_res.returncode, 0, f"sync_from_xlsx failed:\n{sync_res.stdout}\n{sync_res.stderr}")
            # 100 * 4 - 100 = 300万元!
            rebuilt_html_txt = html_path.read_text(encoding="utf-8")
            self.assertIn("300万元", rebuilt_html_txt)

            lint_p = _ooxml_theme.lint_pptx_ooxml(pptx_ir_path)
            self.assertTrue(lint_p["clean"], f"v4.2 PPTX OOXML lint warnings: {lint_p['warnings']}")
            with zipfile.ZipFile(pptx_ir_path, "r") as zf:
                pptx_slides = [n for n in zf.namelist() if re.match(r"^ppt/slides/slide\d+\.xml$", n)]
                # 7 HTML slides + 1 expanded second tab in IR mode = 8 PPTX slides!
                self.assertEqual(len(pptx_slides), 8)
                th_xml = zf.read("ppt/theme/theme1.xml").decode("utf-8")
                self.assertIn('typeface="Segoe UI"', th_xml)
                all_p_txt = "\n".join(zf.read(n).decode("utf-8") for n in pptx_slides)
                self.assertIn("300万元", all_p_txt)
                self.assertIn("信息中心口径", all_p_txt)
                self.assertIn("财务运营口径", all_p_txt)

    def test_28_dom_pptx_optical_parity_and_pill_wrap_guard(self) -> None:
        if not _cdp_host.find_chromium_binary():
            self.skipTest("No local Chromium/Edge binary available for live CDP DOM test")
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            html_file = t / "optical_parity.html"
            out_pptx = t / "optical_parity.pptx"
            html_file.write_text(
                """<!doctype html>
<html lang="zh-CN" data-theme="swiss" data-theme-mode="dark" data-deck-width="1920" data-deck-height="1080">
<head>
<meta charset="utf-8">
<title>Optical Parity Deck</title>
<style>
:root {
  --bg-primary: #090A0E;
  --svg-card: #141720;
  --text-primary: #F8FAFC;
  --text-muted: #94A3B8;
  --accent: #2DD4BF;
  --accent-secondary: #38BDF8;
  --accent-indigo: #A5B4FC;
  --accent-amber: #F59E0B;
  --accent-rose: #FB7185;
  --cover-stage-bg: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 1920 1080'%3E%3Crect width='1920' height='1080' fill='%23050B16'/%3E%3Ccircle cx='960' cy='540' r='260' fill='none' stroke='%232DD4BF' stroke-width='4'/%3E%3C/svg%3E");
}
* { box-sizing: border-box; }
body { margin: 0; background: var(--bg-primary); color: var(--text-primary); font-family: 'Microsoft YaHei', sans-serif; }
.slide { position: relative; width: 1920px; height: 1080px; padding: 48px 70px; display: none; flex-direction: column; }
.slide.active { display: flex; }
.keynote-bg-stage { position: absolute; inset: 0; background-image: var(--cover-stage-bg); z-index: 0; }
.cover-fg { position: relative; z-index: 1; margin: auto; text-align: center; }
.stage-keynote-title { font-size: 84px; line-height: 1.1; font-weight: 800; margin: 0; }
.eyebrow-pill { display: inline-flex; align-items: center; padding: 4px 12px; border-radius: 999px; border: 1px solid var(--accent); font-size: 16px; line-height: 1.2; }
.eink-card { background: #EAE8DF; color: #181B20; border: 1px solid #B8B5AA; border-radius: 12px; padding: 16px 20px; width: 720px; }
.eink-card p { color: #181B20; font-size: 18px; margin: 0; }
.eink-card .hl { color: #0B6B63; font-weight: 700; }
.nav-row { display: flex; gap: 8px; position: absolute; top: 36px; right: 70px; }
.nav-pill { padding: 3px 10px; border-radius: 999px; border: 1px solid #334155; font-size: 13px; width: 130px; text-align: center; }
</style>
</head>
<body>
<section class="slide active" data-page-role="cover" data-chapter="开场" data-foot="" data-notes="Cover note">
  <div class="keynote-bg-stage"></div>
  <div class="cover-fg">
    <h1 class="stage-keynote-title">Make Value Matter</h1>
    <div style="margin-top:20px;"><span class="eyebrow-pill">ACT 01 · 实战祛魅</span></div>
  </div>
</section>
<section class="slide" data-page-role="content" data-chapter="第一幕" data-foot="Source: Alpha Report 2026" data-notes="Body 1 note">
  <div class="nav-row"><span class="nav-pill">01 实战祛魅</span><span class="nav-pill">02 医疗范式破局</span></div>
  <h1 style="font-size:40px; line-height:1.2; margin:36px 0 20px 0; max-width:1200px;">躬身入局</h1>
  <div class="eink-card"><p>墨水屏对比度测试 <span class="hl">确定性根基</span></p></div>
</section>
<section class="slide" data-page-role="content" data-chapter="第二幕" data-foot="Source: Beta Benchmark 2026" data-notes="Body 2 note">
  <h1 style="font-size:40px; line-height:1.2; margin:0;">第二页独立页脚验证标题</h1>
</section>
</body>
</html>""",
                encoding="utf-8",
            )

            export_pptx.export_to_pptx(html_file, out_pptx, layout_mode="dom")
            lint_rep = _ooxml_theme.lint_pptx_ooxml(out_pptx)
            self.assertTrue(lint_rep["clean"], f"Optical parity PPTX lint warnings: {lint_rep['warnings']}")

            with zipfile.ZipFile(out_pptx, "r") as zf:
                theme_xml = zf.read("ppt/theme/theme1.xml").decode("utf-8")
                self.assertIn('val="2DD4BF"', theme_xml, "Expected live :root --accent #2DD4BF merged into theme1.xml")

                s1_xml = zf.read("ppt/slides/slide1.xml").decode("utf-8")
                self.assertIn("<p:pic>", s1_xml, "Expected rasterized SVG cover backdrop on slide 1")
                self.assertIn('wrap="none"', s1_xml, "Expected single-line heading/pill wrap=none on slide 1")
                self.assertNotIn("Alpha Report", s1_xml)

                s2_xml = zf.read("ppt/slides/slide2.xml").decode("utf-8")
                self.assertIn('val="EAE8DF"', s2_xml, "Expected inverted light surface fill EAE8DF preserved")
                self.assertIn('val="181B20"', s2_xml, "Expected dark ink text 181B20 preserved on light card")
                self.assertIn('val="0B6B63"', s2_xml, "Expected teal highlight 0B6B63 preserved on light card")
                self.assertIn("Source: Alpha Report 2026", s2_xml)

                s3_xml = zf.read("ppt/slides/slide3.xml").decode("utf-8")
                self.assertIn("Source: Beta Benchmark 2026", s3_xml)
                self.assertNotIn("Alpha Report", s3_xml)

    def test_29_svg_three_step_primitives_hybrid_overlay_and_custgeom(self) -> None:
        if not _cdp_host.find_chromium_binary():
            self.skipTest("No local Chromium/Edge binary available for live CDP SVG E2E test")
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            b64_arch = base64.urlsafe_b64encode(b'{"type":"architecture_d1"}').decode("ascii")
            themed_html = t / "svg_three_step.html"
            themed_pptx = t / "svg_three_step.pptx"
            themed_html.write_text(
                f"""<!doctype html>
<html lang="zh-CN" data-theme="swiss" data-theme-mode="dark" data-deck-width="1920" data-deck-height="1080">
<head>
<meta charset="utf-8">
<title>SVG Three-Step Pipeline Verification</title>
<style>
:root {{
  --bg-primary: #090A0E;
  --svg-card: #141720;
  --svg-elevated: #1C202E;
  --svg-surface: #0F1219;
  --text-primary: #F8FAFC;
  --text-secondary: #CBD5E1;
  --text-muted: #94A3B8;
  --border-strong: #475569;
  --border-subtle: #334155;
  --accent: #2DD4BF;
  --accent-soft: rgba(45, 212, 191, 0.22);
  --accent-secondary: #38BDF8;
  --accent-indigo: #A5B4FC;
  --accent-indigo-soft: rgba(165, 180, 252, 0.16);
  --accent-amber: #F59E0B;
  --accent-rose: #FB7185;
}}
* {{ box-sizing: border-box; }}
body {{ margin: 0; background: var(--bg-primary); color: var(--text-primary); font-family: 'Microsoft YaHei', sans-serif; }}
.slide {{ position: relative; width: 1920px; height: 1080px; padding: 48px 70px; display: none; flex-direction: column; }}
.slide.active {{ display: flex; }}
.cls-zone-box {{ fill: none; stroke: #F59E0B; stroke-width: 2.5px; stroke-dasharray: 8 5; }}
.cls-fo-node {{ background: #1E293B; border: 1.5px solid #38BDF8; border-radius: 8px; color: #F8FAFC; padding: 8px 12px; font-size: 16px; font-weight: 600; text-align: center; }}
</style>
</head>
<body>
<section class="slide active" data-page-role="content" data-chapter="Step1And3" data-notes="Vector primitives & custGeom">
  <h1 style="font-size:36px; margin:0 0 24px 0;">空心虚线框与三次贝塞尔曲线还原为原生几何路径</h1>
  <div class="svg-stage" style="width:1680px; height:760px;">
    <svg data-chart-b64="{b64_arch}" viewBox="0 0 1680 760" width="1680" height="760">
      <rect class="cls-zone-box" x="30" y="30" width="520" height="280" rx="14"/>
      <ellipse cx="740" cy="120" rx="90" ry="44" fill="none" stroke="var(--accent-indigo)" stroke-width="2.2"/>
      <polyline points="620,240 720,210 830,255" fill="none" stroke="var(--accent-rose)" stroke-width="2.4" stroke-dasharray="4 3"/>
      <path d="M 80 560 C 260 410, 520 670, 780 480 A 90 90 0 0 1 980 480 L 980 650 L 80 650 Z" fill="var(--accent-soft)"/>
      <path d="M 80 560 C 260 410, 520 670, 780 480" fill="none" stroke="var(--accent)" stroke-width="3.5"/>
      <text x="290" y="135" text-anchor="middle" font-size="20" fill="var(--text-primary)">
        <tspan x="290" dy="0">信创隔离域</tspan>
        <tspan x="290" dy="28" fill="var(--accent)" font-weight="700">零丢框映射 +99%</tspan>
      </text>
    </svg>
  </div>
</section>
<section class="slide" data-page-role="content" data-chapter="Step2Hybrid" data-notes="Transparent PNG underlay + foreignObject overlay">
  <h1 style="font-size:36px; margin:0 0 24px 0;">复杂渐变滤镜与外部块标签自动执行图文分层组</h1>
  <div class="svg-stage" style="width:1600px; height:720px;">
    <svg viewBox="0 0 1600 720" width="1600" height="720">
      <defs>
        <linearGradient id="sankeyGrad" x1="0%" y1="0%" x2="100%" y2="0%">
          <stop offset="0%" stop-color="var(--accent)" stop-opacity="0.75"/>
          <stop offset="100%" stop-color="var(--accent-indigo)" stop-opacity="0.75"/>
        </linearGradient>
      </defs>
      <path d="M 180 180 C 560 180, 640 360, 1020 360 L 1020 470 C 640 470, 560 290, 180 290 Z" fill="url(#sankeyGrad)"/>
      <text x="160" y="140" font-size="22" font-weight="700" fill="var(--text-primary)">临床数据源头节点</text>
      <foreignObject x="1040" y="370" width="260" height="76">
        <div xmlns="http://www.w3.org/1999/xhtml" class="cls-fo-node">证据网格审批网关</div>
      </foreignObject>
    </svg>
  </div>
</section>
</body>
</html>""",
                encoding="utf-8",
            )
            export_pptx.export_to_pptx(themed_html, themed_pptx, layout_mode="dom")
            lint_themed = _ooxml_theme.lint_pptx_ooxml(themed_pptx)
            self.assertTrue(lint_themed["clean"], f"Themed 3-step SVG PPTX lint warnings: {lint_themed['warnings']}")

            with zipfile.ZipFile(themed_pptx, "r") as zf:
                s1 = zf.read("ppt/slides/slide1.xml").decode("utf-8")
                self.assertIn("<a:custGeom>", s1, "Expected Step 3 <a:custGeom> on slide 1")
                self.assertIn("<a:cubicBezTo>", s1, "Expected <a:cubicBezTo> on slide 1")
                self.assertIn("<a:close/>", s1, "Expected <a:close/> on filled area path on slide 1")
                self.assertIn("<a:noFill/>", s1, "Expected explicit <a:noFill/> on hollow stroke shapes on slide 1")
                self.assertIn('prst="ellipse"', s1, "Expected <ellipse> mapped to native ellipse AutoShape")
                self.assertIn('val="dash"', s1, "Expected dashed stroke preserved on hollow zone box")
                self.assertIn('val="accent4"', s1, "Expected CSS class #F59E0B matched to theme slot accent4")
                self.assertIn("信创隔离域", s1)
                self.assertIn("零丢框映射 +99%", s1)
                self.assertIn("<p:grpSp>", s1)

                s2 = zf.read("ppt/slides/slide2.xml").decode("utf-8")
                self.assertIn("<p:pic>", s2, "Expected transparent PNG underlay on slide 2")
                self.assertIn("临床数据源头节点", s2, "Expected SVG <text> lifted to native editable TextBox on slide 2")
                self.assertIn("证据网格审批网关", s2, "Expected SVG <foreignObject> lifted to native editable TextBox on slide 2")
                self.assertIn("<p:grpSp>", s2, "Expected PNG underlay and lifted TextBoxes grouped into <p:grpSp>")

                media_files = sorted(n for n in zf.namelist() if n.startswith("ppt/media/") and n.endswith(".png"))
                self.assertGreaterEqual(len(media_files), 1)
                png_raw = zf.read(media_files[0])
                ihdr_ct = png_raw[25]
                self.assertEqual(ihdr_ct, 6, "Expected RGBA colorType=6 transparent PNG underlay")

            # Also verify unthemed hybrid_dom pipeline (`p2h_debox.js`) lifts <foreignObject> + <text> over transparent PNG
            unthemed_html = t / "hybrid_mermaid.html"
            unthemed_pptx = t / "hybrid_mermaid.pptx"
            unthemed_html.write_text(
                """<!doctype html>
<html lang="zh-CN">
<head><meta charset="utf-8"><title>Hybrid Mermaid SVG</title>
<style>
:root { --node-bdr: #005EB8; --node-bg: #EFF6FF; }
body { margin: 0; background: #FFFFFF; }
section.slide { position: relative; width: 1920px; height: 1080px; background: #FFFFFF; padding: 60px; box-sizing: border-box; }
.m-node { fill: var(--node-bg); stroke: var(--node-bdr); stroke-width: 2px; }
</style></head>
<body>
<section class="slide active">
  <h2 style="font-size:36px; color:#0F172A;">外部流程图节点文字抽离测试</h2>
  <svg viewBox="0 0 900 320" style="width:900px; height:320px;">
    <rect class="m-node" x="40" y="80" width="260" height="100" rx="10"/>
    <foreignObject x="50" y="95" width="240" height="70">
      <div xmlns="http://www.w3.org/1999/xhtml" style="font-size:20px; font-weight:700; color:#0F172A; text-align:center;">院内语义路由网关</div>
    </foreignObject>
    <path d="M 300 130 C 400 130, 440 130, 540 130" fill="none" stroke="#005EB8" stroke-width="3"/>
    <rect class="m-node" x="540" y="80" width="260" height="100" rx="10"/>
    <text x="670" y="138" text-anchor="middle" font-size="20" font-weight="700" fill="#005EB8">临床审计账本落盘</text>
  </svg>
</section>
</body></html>""",
                encoding="utf-8",
            )
            export_pptx.export_to_pptx(unthemed_html, unthemed_pptx, layout_mode="dom")
            lint_hyb = _ooxml_theme.lint_pptx_ooxml(unthemed_pptx)
            self.assertTrue(lint_hyb["clean"], f"Hybrid Mermaid PPTX lint warnings: {lint_hyb['warnings']}")
            with zipfile.ZipFile(unthemed_pptx, "r") as zf_h:
                sh1 = zf_h.read("ppt/slides/slide1.xml").decode("utf-8")
                self.assertIn("院内语义路由网关", sh1)
                self.assertIn("临床审计账本落盘", sh1)
                self.assertIn("<p:grpSp>", sh1)

            # Verify zero-browser `--layout-mode ir` emits `<a:custGeom>` on horizon_roadmap
            ir_file = t / "ir_custgeom.json"
            ir_pptx = t / "ir_custgeom.pptx"
            ir_file.write_text(
                json.dumps(
                    {
                        "schemaVersion": "4.2.0",
                        "title": "IR CustGeom Verification",
                        "theme": "swiss",
                        "themeMode": "dark",
                        "slides": [
                            {
                                "id": "s-road",
                                "layout": "horizon-roadmap",
                                "role": "content",
                                "title": "三阶段路线图在零浏览器模式下输出原生贝塞尔曲线",
                                "blocks": [
                                    {
                                        "kind": "chart",
                                        "spec": {
                                            "type": "horizon_roadmap",
                                            "horizons": [
                                                {"horizon": "H1", "title": "语义打底", "desc": "统一主索引"},
                                                {"horizon": "H2", "title": "编排扩面", "desc": "专科智能体"},
                                            ],
                                        },
                                    }
                                ],
                            }
                        ],
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            export_pptx.export_to_pptx(ir_file, ir_pptx, layout_mode="ir")
            with zipfile.ZipFile(ir_pptx, "r") as zf_ir:
                sir1 = zf_ir.read("ppt/slides/slide1.xml").decode("utf-8")
                self.assertIn("<a:custGeom>", sir1)
                self.assertIn("<a:cubicBezTo>", sir1)

    def test_30_winning_clinical_v4_dual_stage_components_paper_and_pptx(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            spec = {
                "title": "Winning Clinical v4.0 Dual-Stage Audit",
                "theme": "winning-clinical",
                "themeMode": "dark",
                "deliveryMode": "hybrid",
                "slides": [
                    {
                        "id": "wc-cover",
                        "layout": "hero",
                        "role": "cover",
                        "chapter": "Opening",
                        "time": "01:00",
                        "notes": "开场演讲备注。",
                        "html": (
                            '<div class="keynote-bg-layer keynote-bg-stage bg-preset-aurora"></div>'
                            '<div class="keynote-bg-overlay"></div>'
                            '<div class="canvas-card layout-hero center">'
                            '<span class="eyebrow-pill c-badge is-accent">WINEX × WINGPT · 数智底座</span>'
                            '<h1 class="stage-keynote-title is-single-line">构建临床智能体驱动的 <span class="c-hero-gradient">零摩擦医疗现场</span></h1>'
                            '</div>'
                            '<footer class="meta-row"><span class="t-muted">医疗数智化战略组</span><span class="slide-num">01 / 02</span></footer>'
                        ),
                    },
                    {
                        "id": "wc-boardroom",
                        "layout": "tri-grid",
                        "role": "content",
                        "chapter": "Value",
                        "evidence": "required",
                        "time": "01:30",
                        "notes": "董事会实证页备注。",
                        "html": (
                            '<header class="c-header">'
                            '<div class="c-tracker"><span>ACT 01</span><span class="sep">/</span><span class="active">临床效能实证</span></div>'
                            '<h1>临床语义层协同专科智能体将甲级病历达标率拉升 31.4% 并缩短书写耗时</h1>'
                            '<p class="c-governing-sub">覆盖三甲示范院区全住院病区，严格遵循医生终审签章确权闭环</p>'
                            '</header>'
                            '<div class="canvas-card layout-tri-grid flex-1 min-h-0 flex flex-col gap-4">'
                            '<div class="c-kpi-group">'
                            '<div class="c-kpi"><div class="c-kpi-value">98.6<span>%</span></div><div class="c-kpi-label">内涵质控甲级病历率</div><span class="c-delta-pill">+31.4% 跃迁</span></div>'
                            '</div>'
                            '<div class="c-pillars">'
                            '<div class="c-pillar"><div class="c-pillar-title">事中伴随校验</div><div class="c-pillar-body">毫秒级拦截诊断与医嘱冲突</div></div>'
                            '<div class="c-pillar highlight"><div class="c-pillar-title">医生终审签章</div><div class="c-pillar-body">保障法定临床医疗责任边界</div></div>'
                            '</div>'
                            '<div class="c-proof-banner"><span class="c-proof-tag">SO WHAT</span><span>在不改动核心记账库前提下，<strong class="c-proof-gold">首年释放临床有效工时 4.2 万小时</strong>。</span></div>'
                            '</div>'
                            '<footer class="meta-row"><span class="t-muted">医疗数智化战略组</span><span class="source-note" data-source-tier="audited">Source: 2026 示范三甲医院病案质控审计台账</span><span class="slide-num">02 / 02</span></footer>'
                        ),
                    },
                ],
            }
            sf = t / "wc_v4.json"
            sf.write_text(json.dumps(spec, ensure_ascii=False), encoding="utf-8")
            hf_dark = t / "wc_v4_dark.html"
            ns_dark = argparse.Namespace(
                spec=str(sf), slides_html=None, project_dir=None, title="Winning Clinical v4.0",
                lang="zh-CN", theme="winning-clinical", theme_mode="dark", delivery_mode="hybrid",
                design_css=None, cover_bg_dark=None, cover_bg_light=None, closing_bg_dark=None, closing_bg_light=None,
            )
            build_standalone.compile_deck(build_standalone.load_build_inputs(ns_dark), mode="standalone", out_path=hf_dark)
            qa_dark = audit_deck.audit_html(hf_dark, dual_audit=True, strict=True, dom_probe=False)
            self.assertEqual(qa_dark["errors"], [], f"Audit errors on winning-clinical v4.0: {qa_dark['errors']}")
            self.assertEqual(qa_dark["warnings"], [], f"Audit warnings on winning-clinical v4.0: {qa_dark['warnings']}")

            ext_wc = deck_text.extract_deck(hf_dark)
            s2_md = "\n".join(ext_wc.slides[1]["blocks"])
            self.assertIn("+31.4% 跃迁", s2_md)
            self.assertIn("首年释放临床有效工时", s2_md)

            if not _cdp_host.find_chromium_binary():
                return

            # Verify leave-behind light paper mode strips shadows & border-radius on c-pillar and c-proof-banner
            spec_lb = dict(spec, themeMode="light", deliveryMode="leave-behind")
            sf_lb = t / "wc_v4_lb.json"
            sf_lb.write_text(json.dumps(spec_lb, ensure_ascii=False), encoding="utf-8")
            hf_lb = t / "wc_v4_lb.html"
            ns_lb = argparse.Namespace(
                spec=str(sf_lb), slides_html=None, project_dir=None, title="Winning Clinical v4.0 Paper",
                lang="zh-CN", theme="winning-clinical", theme_mode="light", delivery_mode="leave-behind",
                design_css=None, cover_bg_dark=None, cover_bg_light=None, closing_bg_dark=None, closing_bg_light=None,
            )
            build_standalone.compile_deck(build_standalone.load_build_inputs(ns_lb), mode="standalone", out_path=hf_lb)
            with _cdp_host.CDPSession(width=1920, height=1080, scale=1.0) as sess:
                sess.set_reduced_motion(True)
                sess.load_html_file(hf_lb)
                sess.goto_slide_sync(1)
                paper_probe = sess.eval_js("""(() => {
                    const p = document.querySelector('.c-pillar');
                    const b = document.querySelector('.c-proof-banner');
                    const pcs = p ? getComputedStyle(p) : null;
                    const bcs = b ? getComputedStyle(b) : null;
                    return {
                      pShadow: pcs ? pcs.boxShadow : '',
                      pRadius: pcs ? pcs.borderRadius : '',
                      bShadow: bcs ? bcs.boxShadow : '',
                      bRadius: bcs ? bcs.borderRadius : '',
                    };
                })()""")
                self.assertEqual(paper_probe["pShadow"], "none")
                self.assertEqual(paper_probe["pRadius"], "0px")
                self.assertEqual(paper_probe["bShadow"], "none")
                self.assertEqual(paper_probe["bRadius"], "0px")

            # Verify dark & light PPTX exports preserve v4.0 OOXML palettes and clean geometry
            pptx_dark = t / "wc_v4_dark.pptx"
            pptx_light = t / "wc_v4_light.pptx"
            export_pptx.export_to_pptx(hf_dark, pptx_dark, layout_mode="dom")
            export_pptx.export_to_pptx(hf_dark, pptx_light, mode_override="light", layout_mode="dom")
            self.assertTrue(_ooxml_theme.lint_pptx_ooxml(pptx_dark)["clean"])
            self.assertTrue(_ooxml_theme.lint_pptx_ooxml(pptx_light)["clean"])
            with zipfile.ZipFile(pptx_dark, "r") as zfd:
                thd = zfd.read("ppt/theme/theme1.xml").decode("utf-8")
                s2d = zfd.read("ppt/slides/slide2.xml").decode("utf-8")
                self.assertIn('val="38E8FF"', thd)
                self.assertIn('val="080C1F"', thd)
                self.assertIn("SO WHAT", s2d)
                self.assertIn("+31.4% 跃迁", s2d)
            with zipfile.ZipFile(pptx_light, "r") as zfl:
                thl = zfl.read("ppt/theme/theme1.xml").decode("utf-8")
                s2l = zfl.read("ppt/slides/slide2.xml").decode("utf-8")
                self.assertIn('val="0B57D0"', thl)
                self.assertIn('val="0842A0"', s2l, "Expected inverted royal-blue proof banner fill preserved in light mode PPTX")
                self.assertIn('val="FFF0B3"', s2l, "Expected pale-gold proof highlight preserved on dark proof banner in light mode PPTX")


if __name__ == "__main__":
    _cdp_host.configure_utf8_stdio()
    unittest.main(verbosity=2)
