#!/usr/bin/env python3
"""Deterministic unit, security, WCAG contrast, and live CDP headless E2E test suite for tool-web-slide (v3.3)."""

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
]


class WebSlideToolchainTests(unittest.TestCase):
    def test_01_cli_help_entrypoints(self) -> None:
        for script_name in ("build_standalone.py", "deck_text.py", "unpack_deck.py", "svg_charts.py", "audit_deck.py", "export_pptx.py"):
            res = subprocess.run(
                [sys.executable, str(SCRIPT_DIR / script_name), "--help"],
                capture_output=True,
                text=True,
                timeout=15,
            )
            self.assertEqual(res.returncode, 0, f"{script_name} --help failed: {res.stderr}")

    def test_02_all_18_svg_charts_and_edge_guards(self) -> None:
        self.assertEqual(len(svg_charts.CHART_DISPATCH), 18)
        seen_types = set()
        for spec in SAMPLE_CHART_SPECS:
            seen_types.add(spec["type"])
            svg = svg_charts.render_chart_spec(spec)
            self.assertTrue(svg.startswith("<svg ") and svg.endswith("</svg>"), spec["type"])
            self.assertNotIn("赋能", svg, f"Banned buzzword in {spec['type']}")
            self.assertNotIn("智慧", svg, f"Banned buzzword in {spec['type']}")
            for fs_str in re.findall(r'font-size="([\d.]+)"', svg):
                self.assertGreaterEqual(float(fs_str), 15.5, f"{spec['type']} emitted font-size={fs_str} < 15.5")
        self.assertEqual(seen_types, set(svg_charts.CHART_DISPATCH.keys()))

        # Edge cases: <3 radar axes, empty coupling_indices, 1-point scissors
        svg_r = svg_charts.render_chart_spec({"type": "radar_polygon", "axes": ["单维"], "baseline_scores": [20], "target_scores": [80]})
        self.assertIn("<polygon", svg_r)
        svg_a = svg_charts.render_chart_spec({"type": "architecture_d1", "layers": [{"title": "L1"}], "coupling_indices": []})
        self.assertIn("<svg", svg_a)
        svg_s = svg_charts.render_chart_spec({"type": "scissors_divergence", "upper_points": [55], "lower_points": [30]})
        self.assertIn("<svg", svg_s)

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
            self.assertIn('val="4DA3FF"', updated_xml)
            self.assertIn('val="121212"', updated_xml)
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

        # Winning Clinical (DESIGN.md v2.10.0) WCAG 2.2 AA assertions
        self.assertGreaterEqual(wcag_contrast("#005eb8", "#f2f6fa"), 4.5)
        self.assertGreaterEqual(wcag_contrast("#006a85", "#e6f6fa"), 4.5)
        self.assertGreaterEqual(wcag_contrast("#805500", "#fff4e5"), 4.5)
        self.assertGreaterEqual(wcag_contrast("#b42318", "#fdecec"), 4.5)
        self.assertGreaterEqual(wcag_contrast("#4da3ff", "#1e1e1e"), 4.5)
        self.assertGreaterEqual(wcag_contrast("#081426", "#4da3ff"), 4.5)
        self.assertGreaterEqual(wcag_contrast("#ffffff", "#1565c0"), 4.5)
        self.assertGreaterEqual(wcag_contrast("#5c6b7a", "#f2f6fa"), 3.0)
        self.assertGreaterEqual(wcag_contrast("#8a96a3", "#1e1e1e"), 3.0)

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

            # Verify winning-clinical dark & light palette parity with assets/winning.css
            win_css = (SKILL_ROOT / "assets" / "winning.css").read_text(encoding="utf-8").lower()
            self.assertIn("--accent-secondary: #67e8f9;", win_css)
            self.assertEqual(_ooxml_theme.OOXML_THEMES[("winning-clinical", "dark")]["colors"]["accent2"], "67E8F9")
            self.assertEqual(_ooxml_theme.OOXML_THEMES[("winning-clinical", "dark")]["colors"]["accent5"], "FDA4AF")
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
                    self.assertIn('val="005EB8"', th_light)
                    self.assertIn('typeface="Microsoft YaHei"', th_light)


if __name__ == "__main__":
    _cdp_host.configure_utf8_stdio()
    unittest.main(verbosity=2)
