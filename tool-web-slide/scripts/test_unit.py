#!/usr/bin/env python3
"""
Fast Pure-Python Unit Test Suite for tool-web-slide (v4.0).

Runs all non-browser/non-Node unit tests from `test_web_slide_toolchain.py` alongside direct checks
for `_deck_dom`, `sync_tokens`, and single-source theme tokens in ~1-2 seconds.
"""

from __future__ import annotations
from pathlib import Path
import re
import sys
import tempfile
import unittest

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import _cdp_host  # noqa: E402
import _deck_compile  # noqa: E402
import _deck_dom  # noqa: E402
import _deck_evidence  # noqa: E402
import _deck_ir  # noqa: E402
import _ooxml_theme  # noqa: E402
import export_sources_xlsx  # noqa: E402
import svg_charts  # noqa: E402
import sync_from_xlsx  # noqa: E402
import sync_tokens  # noqa: E402
import verify_sources  # noqa: E402
from test_web_slide_toolchain import WebSlideToolchainTests  # noqa: E402


class FastArchitectureUnitTests(unittest.TestCase):
    def test_token_parity_and_theme_loading(self) -> None:
        res = sync_tokens.verify_theme_token_parity()
        self.assertTrue(res["ok"], f"Token parity errors: {res['errors']}")
        self.assertEqual(res["checkedPairs"], 6)
        self.assertIn(("swiss", "dark"), _ooxml_theme.OOXML_THEMES)
        self.assertIn(("magazine", "light"), _ooxml_theme.OOXML_THEMES)

    def test_deck_dom_shared_primitives(self) -> None:
        html = (
            '<!doctype html><html lang="zh-CN" data-theme="swiss">'
            "<head><title>Deck Title</title></head><body>"
            '<svg><title>Ignored SVG Title</title></svg>'
            '<section class="slide" data-slide-id="s1"><section class="callout">Inner</section>'
            '<span class="slide-num">01 / 02</span></section>'
            "</body></html>"
        )
        attrs, title = _deck_dom.extract_head_meta(html)
        self.assertEqual(title, "Deck Title")
        self.assertEqual(attrs.get("data-theme"), "swiss")
        secs = _deck_dom.extract_slide_sections(html)
        self.assertEqual(len(secs), 1)
        self.assertIn("Inner", secs[0])
        h1 = _deck_dom.extract_slide_hashes(html)
        h2 = _deck_dom.extract_slide_hashes(html.replace("01 / 02", "99 / 99"))
        self.assertEqual(h1, h2)
        self.assertGreater(_deck_dom.estimate_optical_units("医疗底座MW"), 4.0)

    def test_deck_ir_validation_and_tdr_bridge(self) -> None:
        ir = {
            "schemaVersion": "4.0.0",
            "title": "IR Fast Check",
            "theme": "swiss",
            "themeMode": "dark",
            "slides": [
                {"id": "ir-cover", "layout": "hero", "role": "cover", "title": "战略汇报"},
                {
                    "id": "ir-body", "layout": "split", "role": "content",
                    "title": "语义层重构医院数据调度效率并压降成本达 40%",
                    "blocks": [
                        {"kind": "kpi", "value": "-40%", "label": "接口改造成本"},
                        {"kind": "table", "headers": ["维度", "目标"], "rows": [["延迟", "40 ms"]]},
                    ],
                },
            ],
        }
        self.assertEqual(_deck_ir.validate_deck_ir(ir), [])
        slides_html = _deck_ir.ir_to_html_slides(ir)
        self.assertEqual(len(slides_html), 2)
        self.assertIn("-40%", slides_html[1])
        svg_tdr = svg_charts.render_chart_spec({
            "type": "tdr_diagram",
            "diagram": {
                "template_type": "architecture",
                "components": [{"id": "c1", "label": "Client", "type": "channel"}, {"id": "s1", "label": "Core", "type": "service"}],
                "connections": [{"from": "c1", "to": "s1", "label": "gRPC", "flow": "control"}],
            },
        })
        self.assertIn("var(--svg-card)", svg_tdr)
        self.assertNotIn("#", re.sub(r"url\(#[^)]+\)", "", svg_tdr))

    def test_v41_evidence_calc_compile_da_ssrf_and_consulting_charts(self) -> None:
        # 1) Safe AST calc evaluation & malicious payload rejection
        val = _deck_evidence.safe_eval_calc("(rev-after - rev-base) ÷ rev-base × 100", {"rev-base": 200.0, "rev-after": 290.0})
        self.assertAlmostEqual(val, 45.0, places=3)
        with self.assertRaises(ValueError):
            _deck_evidence.safe_eval_calc("__import__('os').system('echo x')", {})

        # 2) Headline `all()` metric reconciliation, A-04 count-word, A-09 template monotony, B-05 echo
        missing = _deck_evidence.extract_unreconciled_headline_metrics(
            "语义层在 2026 年压降接口成本 45% 并缩短上线周期 60%",
            "接口改造成本下降 45%，覆盖三甲院区",
        )
        self.assertEqual(missing, ["60%"])
        self.assertIsNotNone(_deck_evidence.check_title_count_mismatch("构建三大治理支柱打通院内数据闭环", [4]))
        self.assertIsNone(_deck_evidence.check_title_count_mismatch("构建三大治理支柱打通院内数据闭环", [3]))
        streaks = _deck_evidence.detect_title_template_streaks([
            (1, "s1", "通过统一语义网关实现临床检索提速"),
            (2, "s2", "通过证据网格审计实现质控闭环追踪"),
            (3, "s3", "通过双模解耦底座实现信创平滑迁移"),
        ])
        self.assertEqual(len(streaks), 1)
        echo = _deck_evidence.check_split_chart_number_echo(
            "核心指标分别为 18%、52%、96% 与 150 家医院",
            "18% 52% 96% 150",
        )
        self.assertIsNotNone(echo)

        # 3) SSRF guard blocks file://, localhost, loopback, and cloud metadata IPs
        for blocked_url in (
            "file:///C:/Windows/win.ini",
            "ftp://example.com/data.csv",
            "http://localhost:8080/secret",
            "http://127.0.0.1:9222/json",
            "http://169.254.169.254/latest/meta-data/",
        ):
            with self.assertRaises(verify_sources.UnsafeSourceUrlError):
                verify_sources.validate_public_http_url(blocked_url)

        # 4) Consulting SVG generators (bar_table, dumbbell_gap, estimate_model, marks/outline)
        for spec in (
            {
                "type": "bar_table",
                "columns": [{"header": "响应耗时", "unit": "ms"}, {"header": "质控达标", "unit": "%"}, {"header": "结论", "kind": "status"}],
                "rows": [
                    {"label": "行业中位", "cells": [180, 72, {"status": "watch", "text": "基准"}], "benchmark": True},
                    {"label": "示范总院", "cells": [42, 96, {"status": "pass", "text": "领先"}], "highlight": True},
                ],
            },
            {
                "type": "dumbbell_gap",
                "unit": "%",
                "rows": [
                    {"label": "病历甲级率", "from": 82.0, "to": 97.5, "highlight": True},
                    {"label": "入组准确率", "from": 74.0, "to": 93.0},
                ],
            },
            {
                "type": "estimate_model",
                "unit": "万元",
                "calc": "vol * price - fixed",
                "base_result": 340.0,
                "drivers": [
                    {"id": "vol", "label": "年调用规模", "value": 100, "low": 80, "high": 130, "unit": "万次"},
                    {"id": "price", "label": "单次节省", "value": 5.0, "low": 4.0, "high": 6.0, "unit": "元"},
                    {"id": "fixed", "label": "年运维成本", "value": 160, "low": 140, "high": 200, "unit": "万元"},
                ],
            },
            {
                "type": "bar_cagr_bridge",
                "unit": "家",
                "cagr_badge": "CAGR +68%",
                "bars": [{"label": "2024", "value": 20}, {"label": "2025", "value": 48}, {"label": "2026", "value": 96}],
                "outline": {"labels": ["2024", "2025"], "n": 1, "caption": "试点期"},
                "marks": [{"label": "2026", "n": 2, "note": "放量期"}],
            },
        ):
            svg_out = svg_charts.render_chart_spec(spec)
            self.assertTrue(svg_out.startswith("<svg "))
            self.assertNotIn("#", re.sub(r"url\(#[^)]+\)", "", svg_out))

        # 5) Compile CP-01..04 & Decision Audit DA-01..07 negative + positive gates & XLSX live formulas
        bad_cp_errs, _ = _deck_compile.audit_compile_protocol(
            {"variant": "restyle", "units": [{"id": "u1", "kind": "condition", "text": "仅限三级医院", "critical": True, "slideIds": []}], "check": {"criticalUnits": 1, "preserved": 0}},
            {"s1": "content"},
            set(),
        )
        self.assertTrue(any("[CP-01]" in msg for _, msg in bad_cp_errs))
        self.assertTrue(any("[CP-04]" in msg for _, msg in bad_cp_errs))

        ir_v41 = {
            "schemaVersion": "4.1.0",
            "title": "医院智能体立项留存稿",
            "deliveryMode": "leave-behind",
            "storyline": {
                "governingThought": "分两期推进临床语义层可在预算红线内实现年内回本",
                "execSummary": [{"id": "e1", "claim": "首期聚焦病历质控压降返修成本", "slideIds": ["s-body"]}],
                "nextSteps": [{"action": "启动三科室灰度试点", "owner": "信息处", "timing": "Q1"}],
            },
            "sources": [
                {"id": "src-his", "name": "院内 HIS 2026 运营台账", "kind": "internal", "tier": "T1"},
                {"id": "src-calc", "name": "项目组财务模型", "kind": "derived"},
            ],
            "dataPoints": [
                {"id": "dp-base", "label": "既有年返修成本", "value": 400, "unit": "万元", "sourceId": "src-his", "locator": "Sheet1!B4"},
                {"id": "dp-rate", "label": "质控拦截压降率", "value": 0.45, "unit": "ratio", "sourceId": "src-his", "locator": "Sheet1!B5"},
                {"id": "dp-cost", "label": "首年实施总投入", "value": 80, "unit": "万元", "sourceId": "src-his", "locator": "Sheet1!B6"},
                {
                    "id": "dp-net", "label": "首年净节约额", "value": 100, "unit": "万元", "sourceId": "src-calc",
                    "derivedFrom": ["dp-base", "dp-rate", "dp-cost"],
                    "calc": "dp-base * dp-rate - dp-cost",
                    "estimate": True,
                    "assumptions": ["假定三个重点科室按期完成质控规则上线", "已扣除首年驻场运维成本"],
                },
            ],
            "decisionAudit": {
                "constraints": [{"item": "年度信息化专项预算上限 100 万元", "reflected": True, "slideIds": ["s-body"]}],
                "alternatives": [{"option": "仅采购纯规则引擎升级包", "why": "无法覆盖自由文本病历，净节约仅 28 万元", "triage": "body", "slideIds": ["s-body"]}],
                "failureThreshold": {"driver": "临床采纳与拦截率", "threshold": "低于 20% 时首年净收益转负", "triage": "body", "slideIds": ["s-body"]},
                "consistency": {"holds": True},
                "cases": {"base": "净节约 100 万元", "stress": "采纳率打七折时净节约 46 万元", "holdsInStress": True, "slideIds": ["s-body"]},
                "gates": [
                    {"metric": "试点科室医生日均采纳率", "threshold": ">= 65%", "when": "上线第 6 周", "response": "低于阈值暂停扩面并调优提示词", "slideIds": ["s-end"]},
                    {"metric": "单份病历质控响应P95耗时", "threshold": "<= 1500 ms", "when": "压测验收节点", "response": "超标则回退异步批处理模式", "slideIds": ["s-end"]},
                ],
            },
            "slides": [
                {"id": "s-cover", "layout": "hero", "role": "cover", "title": "临床语义层立项决策汇报"},
                {
                    "id": "s-body", "layout": "estimate-model", "role": "content", "evidence": "required",
                    "title": "分期建设临床语义层首年即可实现净节约 100 万元",
                    "basis": [
                        {"label": "返修基线", "point": {"dataRef": "dp-base"}},
                        {"op": "×", "label": "压降率", "point": {"dataRef": "dp-rate"}},
                        {"op": "−", "label": "首年投入", "point": {"dataRef": "dp-cost"}},
                        {"op": "=", "label": "首年净节约", "point": {"dataRef": "dp-net"}, "highlight": True},
                    ],
                    "blocks": [
                        {"kind": "kpi", "value": {"dataRef": "dp-net"}, "label": "基准情景首年净节约", "sublabel": "压力情景仍净省 46 万元"},
                        {"kind": "chart", "spec": {"type": "waterfall_bridge", "steps": [{"label": "毛节约", "value": 180, "kind": "total"}, {"label": "实施成本", "value": -80, "kind": "loss"}, {"label": "净收益", "value": 100, "kind": "total"}]}},
                    ],
                },
                {"id": "s-end", "layout": "hero", "role": "closing", "title": "严守两道量化闸门分步释放临床质控红利"},
            ],
        }
        self.assertEqual(_deck_ir.validate_deck_ir(ir_v41), [])
        gov_v41 = _deck_evidence.extract_governance_payload(ir_v41)
        self.assertIsNotNone(gov_v41)
        assert gov_v41 is not None
        ev_e, ev_w = _deck_evidence.audit_governance_evidence(gov_v41, ["s-cover", "s-body", "s-end"])
        cp_e, cp_w = _deck_compile.audit_compile_and_decision(gov_v41, {"s-cover": "cover", "s-body": "content", "s-end": "closing"}, "leave-behind")
        self.assertEqual(ev_e + cp_e, [])
        self.assertEqual(ev_w + cp_w, [])

        # Verify IR -> PPTX zero "[...] Diagram" fallback and XLSX live formulas
        ir_chart_check = dict(ir_v41)
        ir_chart_check["slides"] = [
            {
                "id": "s-diag", "layout": "bar-table", "role": "content", "title": "全院区多指标对标",
                "blocks": [{"kind": "chart", "spec": {"type": "bar_table", "columns": [{"header": "耗时", "unit": "ms"}], "rows": [{"label": "总院", "cells": [42]}]}}],
            }
        ]
        pptx_payload = _deck_ir.ir_to_pptx_payload(ir_chart_check, _ooxml_theme.OOXML_THEMES[("swiss", "dark")])
        dumped_payload = json.dumps(pptx_payload, ensure_ascii=False) if "json" in globals() else str(pptx_payload)
        self.assertNotIn("Diagram", dumped_payload)

        with tempfile.TemporaryDirectory() as tmpd:
            ir_p = Path(tmpd) / "v41.json"
            xlsx_p = Path(tmpd) / "v41-sources.xlsx"
            import json as _json
            ir_p.write_text(_json.dumps(ir_v41, ensure_ascii=False), encoding="utf-8")
            meta_x = export_sources_xlsx.export_sources_workbook(ir_p, xlsx_p)
            self.assertEqual(meta_x["calculatedFormulas"], 1)
            from openpyxl import load_workbook
            wb = load_workbook(xlsx_p, data_only=False)
            self.assertIn("Calculations", wb.sheetnames)
            calc_ws = wb["Calculations"]
            formulas = [str(calc_ws.cell(row=r, column=3).value) for r in range(5, calc_ws.max_row + 1)]
            self.assertTrue(any(f.startswith("=") and "*" in f and "-" in f for f in formulas), f"Expected live Excel formula, got {formulas}")
            wb.close()

    def test_v42_modular_pagination_storyline_charts_and_xlsx_sync(self) -> None:
        import json as _json
        from openpyxl import load_workbook

        # 1) 4 new consulting charts + architecture_d1 lifecycle tags
        for cspec in (
            {
                "type": "stacked_bar_100",
                "categories": ["2024", "2025", "2026E"],
                "series": [
                    {"name": "结构化病历", "values": [25, 52, 78], "role": "accent"},
                    {"name": "传统录入", "values": [75, 48, 22], "role": "muted"},
                ],
            },
            {
                "type": "multi_line",
                "x_ticks": ["Q1", "Q2", "Q3", "Q4"],
                "forecast_from": 2,
                "target_band": [80, 95],
                "unit": "%",
                "series": [
                    {"name": "乐观情景", "values": [62, 74, 86, 94], "role": "accent"},
                    {"name": "基准情景", "values": [62, 70, 79, 85], "role": "secondary"},
                    {"name": "压力情景", "values": [62, 64, 68, 71], "role": "rose", "dashed": True},
                ],
            },
            {
                "type": "grouped_bar",
                "categories": ["门急诊", "住院病区", "重症医学"],
                "unit": "%",
                "benchmark_value": 85.0,
                "series": [
                    {"name": "改造前", "values": [61, 68, 54], "role": "muted"},
                    {"name": "改造后", "values": [91, 95, 89], "role": "accent"},
                ],
            },
            {
                "type": "cost_curve",
                "levers": [
                    {"label": "语音病历", "width": 50, "cost": -110},
                    {"label": "事中质控", "width": 35, "cost": -65},
                    {"label": "专网扩容", "width": 20, "cost": 40},
                ],
            },
            {
                "type": "architecture_d1",
                "layers": [
                    {
                        "code": "L2",
                        "title": "语义编排层",
                        "blocks": [
                            {"label": "临床语义引擎", "lifecycle": "build"},
                            {"label": "集成总线适配器", "lifecycle": "wrap"},
                        ],
                    },
                    {
                        "code": "L1",
                        "title": "核心记账底座",
                        "blocks": [
                            {"label": "核心账务库", "lifecycle": "retain"},
                            {"label": "旧版前置机", "lifecycle": "retire"},
                        ],
                    },
                ],
                "coupling_indices": [],
            },
        ):
            out_svg = svg_charts.render_chart_spec(cspec)
            self.assertTrue(out_svg.startswith("<svg "), cspec["type"])

        # 2) Modular $include + traversal block + overflow pagination + autoExecSummary + XLSX reverse sync
        with tempfile.TemporaryDirectory() as tmpd:
            troot = Path(tmpd)
            sec_dir = troot / "shards"
            sec_dir.mkdir()
            rows_10 = [[f"科室-{i:02d}", f"{90 + (i % 9)}%"] for i in range(1, 11)]
            (sec_dir / "ws1.json").write_text(
                _json.dumps([
                    {
                        "id": "s-overflow",
                        "layout": "table1-scorecard",
                        "role": "content",
                        "sectionId": "sec-1",
                        "title": "十个试点科室全部完成结构化质控上线",
                        "blocks": [{"kind": "table", "headers": ["科室", "达标率"], "rows": rows_10}],
                    },
                    {
                        "id": "s-tabs",
                        "layout": "role-pitch",
                        "role": "content",
                        "sectionId": "sec-2",
                        "title": "分角色价值主张覆盖院领导与信息部门实现净收益 260万元",
                        "basis": [
                            {"label": "业务量", "point": {"dataRef": "dp-vol"}},
                            {"op": "×", "label": "单价", "point": {"dataRef": "dp-unit"}},
                            {"op": "−", "label": "成本", "point": {"dataRef": "dp-fixed"}},
                            {"op": "=", "label": "净收益", "point": {"dataRef": "dp-net"}, "highlight": True},
                        ],
                        "blocks": [
                            {
                                "kind": "tabs",
                                "tabs": [
                                    {"id": "t1", "label": "院长视角", "bullets": ["全院质控闭环"]},
                                    {"id": "t2", "label": "信息科视角", "bullets": ["标准接口收敛"]},
                                ],
                            }
                        ],
                    },
                ], ensure_ascii=False),
                encoding="utf-8",
            )
            bad_ir = troot / "bad.json"
            bad_ir.write_text(_json.dumps({"title": "Bad", "slides": [{"$include": "../outside.json"}]}), encoding="utf-8")
            with self.assertRaises(ValueError):
                _deck_ir.load_deck_ir_file(bad_ir, allowed_root=troot)

            root_ir = {
                "schemaVersion": "4.2.0",
                "title": "模块化战略测算汇报",
                "theme": "swiss",
                "themeMode": "light",
                "deliveryMode": "leave-behind",
                "storyline": {
                    "governingThought": "分两阶段推进临床语义层可在首年实现 260万元净收益",
                    "autoExecSummary": True,
                    "sections": [
                        {"id": "sec-1", "label": "01 科室基线"},
                        {"id": "sec-2", "label": "02 价值测算"},
                    ],
                    "execSummary": [
                        {"id": "e1", "sectionId": "sec-1", "claim": "十个试点科室达标率稳定在 90% 以上", "slideIds": ["s-overflow"]},
                        {"id": "e2", "sectionId": "sec-2", "claim": "双角色协同可在首年释放可观净收益", "slideIds": ["s-tabs"]},
                    ],
                },
                "sources": [
                    {"id": "src-1", "name": "医院运营台账", "kind": "internal", "tier": "T1"},
                    {"id": "src-d", "name": "模型推导", "kind": "derived"},
                ],
                "dataPoints": [
                    {"id": "dp-vol", "label": "调用量", "value": 90, "unit": "万次", "sourceId": "src-1", "locator": "表1"},
                    {"id": "dp-unit", "label": "单次节约", "value": 4, "unit": "元", "sourceId": "src-1", "locator": "表2"},
                    {"id": "dp-fixed", "label": "固定成本", "value": 100, "unit": "万元", "sourceId": "src-1", "locator": "表3"},
                    {
                        "id": "dp-net", "label": "首年净收益", "value": 260, "unit": "万元",
                        "sourceId": "src-d", "estimate": True, "derivedFrom": ["dp-vol", "dp-unit", "dp-fixed"],
                        "calc": "dp-vol * dp-unit - dp-fixed",
                        "assumptions": ["首年覆盖十个核心临床科室"],
                        "range": {"low": 180, "high": 340, "basis": "调用量上下浮动"},
                    },
                ],
                "slides": [
                    {"id": "s-cover", "layout": "hero", "role": "cover", "title": "临床语义层首年价值测算"},
                    {"$include": "shards/ws1.json"},
                    {"id": "s-close", "layout": "hero", "role": "closing", "title": "按双周里程碑推进首批科室投产"},
                ],
            }
            ir_file = troot / "root_ir.json"
            ir_file.write_text(_json.dumps(root_ir, ensure_ascii=False, indent=2), encoding="utf-8")
            loaded_ir = _deck_ir.load_deck_ir_file(ir_file, allowed_root=troot)
            self.assertEqual(_deck_ir.validate_deck_ir(loaded_ir), [])

            expanded_ir = _deck_ir.expand_ir_pagination_and_storyline(loaded_ir)
            html_slides = _deck_ir.ir_to_html_slides(expanded_ir)
            joined_html = "\n".join(html_slides)
            # Cover + autoExecSummary + s-overflow(1/2) + s-overflow-cont-2(2/2) + s-tabs + Closing = 6 HTML slides
            self.assertEqual(len(html_slides), 6)
            self.assertIn("科室-10", joined_html, "Row 10 must never be silently truncated")
            self.assertIn("c-section-tracker", joined_html, "Section breadcrumb tracker must render in leave-behind mode")
            self.assertIn('data-page-role="exec-summary"', joined_html)

            # IR PPTX mode expands 2-tab `s-tabs` into 2 slides -> 7 PPTX slides total
            pptx_payload = _deck_ir.ir_to_pptx_payload(expanded_ir, _ooxml_theme.OOXML_THEMES[("swiss", "light")])
            self.assertEqual(len(pptx_payload["slides"]), 7)

            # Export XLSX -> edit `dp-vol` from 90 to 110 -> sync back -> `dp-net` recomputes to 110*4 - 100 = 340
            xlsx_file = troot / "root-sources.xlsx"
            export_sources_xlsx.export_sources_workbook(ir_file, xlsx_file)
            wb = load_workbook(xlsx_file, data_only=False)
            ws_c = wb["Calculations"]
            updated_cell = False
            for r_i in range(5, ws_c.max_row + 1):
                if ws_c.cell(row=r_i, column=1).value == "dp-vol":
                    ws_c.cell(row=r_i, column=3).value = 110
                    updated_cell = True
            self.assertTrue(updated_cell)
            wb.save(xlsx_file)
            wb.close()

            synced_ir, sync_rep = sync_from_xlsx.sync_ir_from_workbook(loaded_ir, xlsx_file)
            self.assertEqual(len(sync_rep["changedInputs"]), 1)
            dp_after = {d["id"]: d["value"] for d in synced_ir["dataPoints"]}
            self.assertEqual(dp_after["dp-vol"], 110)
            self.assertEqual(dp_after["dp-net"], 340)

    def test_svg_projection_primitives_tspan_and_ooxml_custgeom(self) -> None:
        sample_svg = (
            '<svg viewBox="0 0 800 400" xmlns="http://www.w3.org/2000/svg">'
            '<rect x="20" y="20" width="240" height="120" rx="10" fill="none" stroke="var(--accent)" stroke-dasharray="6 4"/>'
            '<ellipse cx="400" cy="80" rx="50" ry="30" fill="none" stroke="var(--accent-indigo)"/>'
            '<polyline points="30,200 90,180 150,210" fill="none" stroke="var(--accent-rose)" stroke-dasharray="3 3"/>'
            '<path d="M 40 320 C 140 240, 260 240, 360 300 A 40 40 0 0 1 440 300 L 440 360 L 40 360 Z" fill="var(--accent-soft)" style="opacity:0.45;"/>'
            '<text x="140" y="70" text-anchor="middle" font-size="16" fill="var(--text-primary)">'
            '<tspan x="140" dy="0">临床底座</tspan>'
            '<tspan x="140" dy="22" fill="var(--accent)" font-weight="700">+48%</tspan>'
            '</text>'
            '</svg>'
        )
        elems = _deck_ir._project_svg_to_pptx_elements(sample_svg, (60.0, 140.0, 800.0, 400.0), "ut_svg_1")
        kinds = [e["kind"] for e in elems]
        self.assertIn("panel", kinds)
        self.assertIn("oval", kinds)
        self.assertIn("line", kinds)
        self.assertIn("cust_path", kinds)
        self.assertIn("text", kinds)

        hollow_rect = next(e for e in elems if e["kind"] == "panel")
        self.assertTrue(hollow_rect["noFill"])
        self.assertEqual(hollow_rect.get("dash"), "6 4")

        hollow_oval = next(e for e in elems if e["kind"] == "oval")
        self.assertTrue(hollow_oval["noFill"])
        self.assertEqual(hollow_oval["borderRole"], "accent3")

        cust_p = next(e for e in elems if e["kind"] == "cust_path")
        self.assertFalse(cust_p["noFill"])
        self.assertTrue(cust_p["noStroke"])
        cmd_ops = [c[0] for c in cust_p["cmds"]]
        self.assertIn("C", cmd_ops)
        self.assertIn("Z", cmd_ops)

        txt_el = next(e for e in elems if e["kind"] == "text")
        self.assertEqual(len(txt_el["runs"]), 2)
        self.assertTrue(txt_el["runs"][0]["breakAfter"])
        self.assertEqual(txt_el["runs"][1]["colorRole"], "accent1")
        self.assertTrue(txt_el["runs"][1]["bold"])

        # Verify _ooxml_theme custGeom + noFill + noStroke + grpSp XML injection
        raw_slide_xml = (
            b'<?xml version="1.0" encoding="UTF-8"?>'
            b'<p:sld xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
            b'xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main">'
            b'<p:cSld><p:spTree>'
            b'<p:sp><p:nvSpPr><p:cNvPr id="10" name="wsmeta_grp=g1;cpath=914400,457200:M0,457200C300000,0,600000,0,914400,457200Z;nostroke=1__CustPath 1"/>'
            b'<p:cNvSpPr/><p:nvPr/></p:nvSpPr>'
            b'<p:spPr><a:xfrm><a:off x="914400" y="914400"/><a:ext cx="914400" cy="457200"/></a:xfrm>'
            b'<a:prstGeom prst="rect"><a:avLst/></a:prstGeom><a:solidFill><a:schemeClr val="accent1"/></a:solidFill>'
            b'<a:ln w="12700"><a:solidFill><a:schemeClr val="tx2"/></a:solidFill></a:ln></p:spPr></p:sp>'
            b'<p:sp><p:nvSpPr><p:cNvPr id="11" name="wsmeta_grp=g1;nofill=1__Panel 2"/>'
            b'<p:cNvSpPr/><p:nvPr/></p:nvSpPr>'
            b'<p:spPr><a:xfrm><a:off x="914400" y="914400"/><a:ext cx="914400" cy="457200"/></a:xfrm>'
            b'<a:prstGeom prst="roundRect"><a:avLst/></a:prstGeom>'
            b'<a:ln w="12700"><a:solidFill><a:schemeClr val="accent1"/></a:solidFill></a:ln></p:spPr></p:sp>'
            b'</p:spTree></p:cSld></p:sld>'
        )
        dom = _ooxml_theme.parse_safe_ooxml_xml(raw_slide_xml, "slide1.xml")
        self.assertTrue(_ooxml_theme.group_tagged_slide_shapes(dom))
        out_xml = dom.toxml(encoding="utf-8").decode("utf-8")
        self.assertIn("<a:custGeom>", out_xml)
        self.assertIn("<a:cubicBezTo>", out_xml)
        self.assertIn("<a:close/>", out_xml)
        self.assertIn("<p:grpSp>", out_xml)
        self.assertIn("<a:ln><a:noFill/></a:ln>", out_xml)
        self.assertNotIn("wsmeta_", out_xml)


def load_fast_suite() -> unittest.TestSuite:
    suite = unittest.TestSuite()
    suite.addTests(unittest.defaultTestLoader.loadTestsFromTestCase(FastArchitectureUnitTests))
    fast_methods = [
        "test_01_cli_help_entrypoints",
        "test_02_all_25_svg_charts_and_edge_guards",
        "test_03_void_tags_do_not_corrupt_parsers",
        "test_04_security_path_traversal_zipslip_xxe_and_script_escape",
        "test_05_schema_design_tokens_and_wcag_contrast",
        "test_06_c_err_01_negative_gates_and_mwg_motion",
        "test_09_deck_text_footer_isolation_and_ooxml_clrmap",
        "test_14_svg_charts_p0_p2_regression_guards",
        "test_15_build_unpack_text_and_apply_theme_regression",
        "test_16_audit_deck_and_cdp_host_regression",
        "test_17_export_pptx_and_ooxml_theme_p0_p2_regression",
        "test_19_p0_delivery_modes_storyline_english_and_archetypes",
    ]
    for m in fast_methods:
        suite.addTest(WebSlideToolchainTests(m))
    return suite


if __name__ == "__main__":
    _cdp_host.configure_utf8_stdio()
    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(load_fast_suite())
    sys.exit(0 if result.wasSuccessful() else 1)
