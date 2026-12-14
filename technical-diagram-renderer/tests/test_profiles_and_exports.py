from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path


SKILL_ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = SKILL_ROOT / "scripts"
RENDERER = SCRIPTS / "render-diagram.py"
VALIDATOR = SCRIPTS / "validate-svg.py"


class ProfilesAndExportsTests(unittest.TestCase):
    def run_renderer(self, args: list[str]) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(RENDERER), *args],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )

    def test_web_slide_profile_emits_css_vars_scoped_ids_and_stage_font_floor(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            fixture = SKILL_ROOT / "fixtures" / "multi-agent-style5.json"
            base = root / "slide-diagram"
            res = self.run_renderer(
                [
                    "--type",
                    "agent",
                    "--profile",
                    "web-slide",
                    "--input",
                    str(fixture),
                    "--output",
                    str(base),
                    "--formats",
                    "svg,json",
                    "--validate",
                ]
            )
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
            report = json.loads(res.stdout)
            self.assertEqual(report["profile"], "web-slide")
            self.assertTrue(report["validation"]["checks"]["css_vars_only"])

            svg_root = ET.parse(base.with_suffix(".svg")).getroot()
            svg_id = svg_root.attrib.get("id", "")
            self.assertTrue(svg_id.startswith("tdr-"), svg_id)
            self.assertEqual(svg_root.attrib.get("data-color-mode"), "css-vars")
            style_el = next(el for el in svg_root.iter() if el.tag.endswith("style"))
            css_text = "".join(style_el.itertext())
            self.assertIn(f"#{svg_id} .node-title", css_text)
            self.assertIn("var(--svg-card)", base.with_suffix(".svg").read_text(encoding="utf-8"))

    def test_journal_single_profile_locks_89mm_panel_label_subscripts_and_consort_exclusion(self) -> None:
        study_flow = {
            "title": "CONSORT Cohort Selection (CO_{2} >= 10^{-3})",
            "steps": [
                {"id": "start", "type": "start", "label": "Screened (n = 1,240)"},
                {"id": "elig", "type": "decision", "label": "Eligible?"},
                {"id": "excl", "type": "exclusion", "label": "Excluded (n = 310)"},
                {"id": "enrolled", "type": "process", "label": "Enrolled (n = 930)"},
                {"id": "end", "type": "end", "label": "Analyzed (n = 912)"},
            ],
            "flows": [
                {"from": "start", "to": "elig"},
                {"from": "elig", "to": "excl", "label": "No"},
                {"from": "elig", "to": "enrolled", "label": "Yes"},
                {"from": "enrolled", "to": "end"},
            ],
        }
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            inp = root / "study.json"
            inp.write_text(json.dumps(study_flow, ensure_ascii=False), encoding="utf-8")
            base = root / "fig1a"
            res = self.run_renderer(
                [
                    "--type",
                    "flowchart",
                    "--profile",
                    "journal-single",
                    "--panel-label",
                    "a",
                    "--input",
                    str(inp),
                    "--output",
                    str(base),
                    "--formats",
                    "svg,json",
                    "--validate",
                ]
            )
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
            svg_text = base.with_suffix(".svg").read_text(encoding="utf-8")
            svg_root = ET.fromstring(svg_text)
            self.assertEqual(svg_root.attrib.get("width"), "89mm")
            self.assertTrue(svg_root.attrib.get("viewBox", "").startswith("0 0 336 "))
            self.assertIn('baseline-shift="sub"', svg_text)
            self.assertIn('baseline-shift="super"', svg_text)
            self.assertIn('class="panel-label">a</text>', svg_text)

    def test_text_clipping_is_caught_by_real_2d_text_bbox_validator(self) -> None:
        clipped_svg = (
            '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 120 80">'
            '<defs><style>.lbl { font-size: 16px; }</style></defs>'
            '<text x="95" y="40" class="lbl">OverflowingLabel</text>'
            "</svg>"
        )
        with tempfile.TemporaryDirectory() as temporary:
            svg_path = Path(temporary) / "clipped.svg"
            svg_path.write_text(clipped_svg, encoding="utf-8")
            res = subprocess.run(
                [sys.executable, str(VALIDATOR), str(svg_path)],
                capture_output=True,
                text=True,
                encoding="utf-8",
            )
            self.assertEqual(res.returncode, 1)
            report = json.loads(res.stdout)
            self.assertIn("visible_element_outside_viewbox", {e["code"] for e in report["errors"]})

    def test_pdf_and_600dpi_png_export_when_local_engine_is_available(self) -> None:
        has_pdf = bool(
            shutil.which("rsvg-convert")
            or shutil.which("inkscape")
            or Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe").exists()
            or Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe").exists()
        )
        if not has_pdf:
            self.skipTest("No PDF/PNG converter engine installed")

        fixture = SKILL_ROOT / "fixtures" / "semantic-architecture.json"
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary) / "pub-fig"
            formats = "svg,pdf,png" if shutil.which("pdftoppm") or shutil.which("rsvg-convert") or shutil.which("inkscape") else "svg,pdf"
            res = self.run_renderer(
                [
                    "--type",
                    "architecture",
                    "--profile",
                    "journal-single",
                    "--panel-label",
                    "b",
                    "--dpi",
                    "600",
                    "--input",
                    str(fixture),
                    "--output",
                    str(base),
                    "--formats",
                    formats,
                    "--validate",
                ]
            )
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
            self.assertTrue(base.with_suffix(".pdf").exists())
            self.assertEqual(base.with_suffix(".pdf").read_bytes()[:5], b"%PDF-")
            report = json.loads(res.stdout)
            if "pdf_font_qa" in report and report["pdf_font_qa"]["status"] == "PASS":
                self.assertEqual(report["pdf_font_qa"]["type3_fonts"], 0)
            if "png" in formats:
                raw_png = base.with_suffix(".png").read_bytes()
                self.assertIn(b"pHYs", raw_png)

    def test_new_diagram_types_pass_web_slide_and_journal_profiles(self) -> None:
        new_types = (
            "deployment-topology",
            "swimlane",
            "quadrant",
            "pyramid",
            "radar",
            "mind-map",
            "sankey",
            "gantt",
            "burndown",
        )
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            for dtype in new_types:
                with self.subTest(dtype=dtype):
                    fixture = SKILL_ROOT / "fixtures" / f"semantic-{dtype}.json"
                    base = root / f"ws-{dtype}"
                    res = self.run_renderer(
                        [
                            "--type", dtype,
                            "--profile", "web-slide",
                            "--input", str(fixture),
                            "--output", str(base),
                            "--formats", "svg,json",
                            "--validate",
                        ]
                    )
                    self.assertEqual(res.returncode, 0, f"{dtype} web-slide failed: {res.stdout}\n{res.stderr}")
                    rep = json.loads(res.stdout)
                    self.assertTrue(rep["validation"]["checks"]["css_vars_only"], dtype)

            j_base = root / "js-radar"
            res_j = self.run_renderer(
                [
                    "--type", "radar",
                    "--profile", "journal-single",
                    "--panel-label", "c",
                    "--input", str(SKILL_ROOT / "fixtures" / "semantic-radar.json"),
                    "--output", str(j_base),
                    "--formats", "svg",
                    "--validate",
                ]
            )
            self.assertEqual(res_j.returncode, 0, res_j.stdout + res_j.stderr)
            j_root = ET.parse(j_base.with_suffix(".svg")).getroot()
            self.assertEqual(j_root.attrib.get("width"), "89mm")


if __name__ == "__main__":
    unittest.main()
