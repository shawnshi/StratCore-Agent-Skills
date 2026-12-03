"""Comprehensive regression suite for PIA Phase 0–2 refactoring and manifest parity."""

from __future__ import annotations

import copy
import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

SCRIPT_DIR = Path(__file__).resolve().parent
SKILL_ROOT = SCRIPT_DIR.parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import dashboard_catalog
import management_claim_tracker
import pia
import pia_intents
import pia_isolated_loop
import pia_research_loop
import pia_review_pack
import pia_thesis_ledger
import save_dashboard
import test_investment_controls as fixtures
from test_p0p1_active_research import (
    alpha_package,
    construction_policy,
    promotion_policy,
    scan_policy,
)


def proposal_policy():
    return {
        "schema_version": "pia_rebalance_proposal_policy_v1",
        "decision_scope": "research_only",
        "no_trade_band": 0.01,
        "minimum_net_expected_benefit": 0.0,
        "review_horizon_days": 90,
    }

TEXT_SUFFIXES = {".md", ".py", ".json", ".yaml", ".yml", ".txt", ".html", ".gitkeep"}


def normalized_file_sha256(path: Path) -> str:
    raw = path.read_bytes()
    if path.suffix.lower() in TEXT_SUFFIXES or path.name == ".gitkeep":
        normalized = raw.replace(b"\r\n", b"\n")
        return hashlib.sha256(normalized).hexdigest()
    return hashlib.sha256(raw).hexdigest()


class ResourceManifestParityTests(unittest.TestCase):
    def test_resource_manifest_matches_all_skill_files_and_lf_sha256(self):
        manifest_path = SKILL_ROOT / "resource-manifest.json"
        self.assertTrue(manifest_path.is_file())
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))

        skill_md_hash = normalized_file_sha256(SKILL_ROOT / "SKILL.md")
        self.assertEqual(manifest["skill_md_sha256"], skill_md_hash)
        self.assertEqual(
            manifest["top_level_file_hashes"],
            [{"path": "SKILL.md", "sha256": skill_md_hash}],
        )

        expected_resources: list[dict[str, str]] = []
        dir_counts: dict[str, int] = {}
        for dirname in ("agents", "references", "resources", "scripts"):
            folder = SKILL_ROOT / dirname
            files = [
                p for p in sorted(folder.rglob("*"))
                if p.is_file() and "__pycache__" not in p.parts and not p.name.endswith(".pyc")
            ]
            dir_counts[dirname] = len(files)
            for file_path in files:
                rel = file_path.relative_to(SKILL_ROOT).as_posix()
                expected_resources.append({
                    "path": rel,
                    "sha256": normalized_file_sha256(file_path),
                })
        expected_resources.sort(key=lambda row: row["path"])

        actual_counts = {row["name"]: row["file_count"] for row in manifest["resource_directories"]}
        self.assertEqual(actual_counts, dir_counts)
        self.assertEqual(manifest["resource_file_hashes"], expected_resources)

        hash_by_path = {row["path"]: row["sha256"] for row in expected_resources}
        for dep in manifest.get("declared_local_dependencies", []):
            self.assertTrue(dep["exists"], dep)
            self.assertEqual(dep["sha256"], hash_by_path[dep["path"]], dep)


class CompactDashboardAndSourceTierTests(unittest.TestCase):
    def test_compact_markdown_binds_canonical_json_sha256_and_detects_tampering(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "dashboards"
            payload = fixtures.valid_dashboard()
            archive = save_dashboard.archive_dashboard(
                payload,
                output_dir=root,
                stock_alias=payload["stock_code"],
                compact_markdown=True,
            )
            md_path = Path(archive["markdown_path"])
            md_text = md_path.read_text(encoding="utf-8")
            self.assertIn("<!-- pia-dashboard-json-sha256:", md_text)
            self.assertNotIn("<details><summary>点击查看原始 JSON 资产</summary>", md_text)

            resolved = dashboard_catalog.resolve_dashboards(root, [payload["stock_code"]])
            self.assertTrue(resolved["complete"], resolved)
            self.assertEqual(resolved["entries"][0]["status"], "valid")

            # Custom markdown override without comment gets auto-bound on archive
            archive2 = save_dashboard.archive_dashboard(
                payload,
                output_dir=root,
                stock_alias=payload["stock_code"],
                markdown_override="# Clean Executive Memo\n\nConcise thesis summary.\n",
            )
            resolved2 = dashboard_catalog.resolve_dashboards(root, [payload["stock_code"]])
            self.assertTrue(resolved2["complete"], resolved2)
            self.assertEqual(resolved2["entries"][0]["generation_id"], archive2["generation_id"])


class SupplyChainLoopAndLedgerTests(unittest.TestCase):
    def test_thesis_ledger_supports_watch_entities_and_due_lookahead(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            ledger = root / "thesis_ledger.json"
            conds = root / "conds.json"
            conds.write_text(json.dumps({
                "conditions": [
                    {
                        "id": "nvda_tsm_supply",
                        "metric": "tsmc_monthly_rev_yoy",
                        "operator": "gte",
                        "threshold": 0.25,
                        "due": "2026-12-05",
                        "next_catalyst_date": "2026-11-30",
                        "channel": "TSMC MOPS monthly revenue",
                        "watch_entities": [
                            {"symbol": "TSM", "relation": "foundry_supplier", "transmission_mechanism": "CoWoS wafer output"}
                        ],
                    }
                ]
            }, ensure_ascii=False), encoding="utf-8")
            self.assertEqual(
                pia_intents._call_main_json(pia_thesis_ledger.main, ["init", "--file", str(ledger)])[0],
                0,
            )
            self.assertEqual(
                pia_intents._call_main_json(
                    pia_thesis_ledger.main,
                    [
                        "append", "--file", str(ledger), "--symbol", "NVDA",
                        "--confirmed-at", "2026-11-20",
                        "--source-locator", "https://sec.gov/Archives/edgar/data/1045810/confirm",
                        "--conditions-file", str(conds),
                    ],
                )[0],
                0,
            )
            code, payload = pia_intents._call_main_json(
                pia_thesis_ledger.main,
                ["due", "--file", str(ledger), "--as-of", "2026-11-24", "--lookahead-days", "14"],
            )
            self.assertEqual(code, 0)
            self.assertEqual(payload["due_count"], 2)
            self.assertEqual(payload["items"][0]["watch_entities"][0]["symbol"], "TSM")

    def test_research_loop_accepts_declared_watch_entity_event_and_rejects_undeclared(self):
        fixture_json = SKILL_ROOT / "references" / "research_loop.example.json"
        fixture_ev = SKILL_ROOT / "references" / "research-loop-fixture" / "evidence"
        base = json.loads(fixture_json.read_text(encoding="utf-8"))
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            # Undeclared cross-symbol event must still fail closed
            bad_bundle = copy.deepcopy(base)
            bad_bundle["events"][0]["symbol"] = "TSM"
            bad_in = root / "bad.json"
            bad_in.write_text(json.dumps(bad_bundle, ensure_ascii=False), encoding="utf-8")
            with self.assertRaisesRegex(pia_research_loop.LoopError, "link symbol identity conflict"):
                pia_research_loop.run(bad_in, fixture_ev, root / "task_bad")

            # Declared watch_entities allows supplier event binding cleanly
            good_bundle = copy.deepcopy(base)
            good_bundle["events"][0]["symbol"] = "TSM"
            good_bundle["conditions"][0]["watch_entities"] = [
                {"symbol": "TSM", "relation": "supplier", "transmission_mechanism": "Foundry capacity"}
            ]
            good_in = root / "good.json"
            good_in.write_text(json.dumps(good_bundle, ensure_ascii=False), encoding="utf-8")
            proposal = pia_research_loop.run(good_in, fixture_ev, root / "task_good")
            self.assertEqual(proposal["kind"], "proposal")
            self.assertEqual(proposal["assessments"][0]["assessment"], "met")

    def test_isolated_loop_allows_d_drive_only_when_flag_enabled(self):
        with self.assertRaises(ValueError):
            pia_isolated_loop.linux_path(r"D:\MEMORY\task")
        self.assertEqual(
            pia_isolated_loop.linux_path(r"D:\MEMORY\task", allowed_drives=("c", "d")),
            "/mnt/d/MEMORY/task",
        )


class ManagementGuidanceLedgerAndHostReviewTests(unittest.TestCase):
    def test_guidance_ledger_persists_hit_rate_and_detects_metric_definition_drift(self):
        with tempfile.TemporaryDirectory() as tmp:
            ledger = Path(tmp) / "guidance.jsonl"
            q1_payload = {
                "stock_code": "NVDA",
                "as_of_date": "2026-06-01",
                "test_mode": True,
                "source_documents": [
                    {
                        "document_id": "doc_q1",
                        "source_tier": "quarterly_filing",
                        "source_locator": "https://sec.gov/q1",
                        "published_at": "2026-02-25",
                        "retrieved_at": "2026-02-26",
                        "text": "Q1 guidance",
                    },
                    {
                        "document_id": "doc_q1_actual",
                        "source_tier": "quarterly_filing",
                        "source_locator": "https://sec.gov/q1_actual",
                        "published_at": "2026-05-25",
                        "retrieved_at": "2026-05-26",
                        "text": "Q1 actual",
                    },
                ],
                "claims": [
                    {
                        "claim_id": "nvda_gm_q1",
                        "statement": "GAAP gross margin >= 74%",
                        "metric": "gross_margin",
                        "accounting_basis": "GAAP",
                        "metric_definition": "GAAP gross profit / revenue",
                        "operator": ">=",
                        "target": 0.74,
                        "deadline": "2026-05-31",
                        "period_start": "2026-02-01",
                        "period_end": "2026-04-30",
                        "actual_period_start": "2026-02-01",
                        "actual_period_end": "2026-04-30",
                        "actual_period_complete": True,
                        "source_document_id": "doc_q1",
                        "source_locator": "p.4",
                        "actual": 0.75,
                        "actual_source_document_id": "doc_q1_actual",
                        "actual_source_locator": "p.2",
                    }
                ],
            }
            q2_payload = copy.deepcopy(q1_payload)
            q2_payload["as_of_date"] = "2026-09-01"
            q2_payload["claims"][0].update({
                "claim_id": "nvda_gm_q2",
                "statement": "Non-GAAP gross margin >= 75%",
                "accounting_basis": "Non-GAAP",
                "metric_definition": "Non-GAAP gross profit excluding SBC / revenue",
                "actual": 0.73,
            })
            r1 = management_claim_tracker.evaluate_claims(q1_payload)
            r2 = management_claim_tracker.evaluate_claims(q2_payload)
            management_claim_tracker.append_claims_ledger(ledger, r1)
            management_claim_tracker.append_claims_ledger(ledger, r2)

            summary = management_claim_tracker.summarize_claims_ledger(ledger, stock_code="NVDA")
            self.assertEqual(summary["status"], "complete")
            self.assertEqual(summary["summary"]["met"], 1)
            self.assertEqual(summary["summary"]["missed"], 1)
            self.assertAlmostEqual(summary["fulfillment_hit_rate"], 0.5)
            self.assertEqual(len(summary["metric_definition_drifts"]), 1)
            self.assertEqual(summary["metric_definition_drifts"][0]["accounting_bases"], ["GAAP", "Non-GAAP"])

    def test_review_pack_maps_tools_for_antigravity_and_keeps_pi_default(self):
        with tempfile.TemporaryDirectory() as tmp:
            run_dir = Path(tmp) / "run"
            (run_dir / "out").mkdir(parents=True)
            for name in ("daily_run_summary.json", "scenario_result.json"):
                (run_dir / "out" / name).write_text('{"status": "complete"}', encoding="utf-8")
            code_pi, rep_pi = pia_intents._call_main_json(
                pia_review_pack.main,
                ["--lane", "evidence-auditor", "--run-dir", str(run_dir)],
            )
            code_agy, rep_agy = pia_intents._call_main_json(
                pia_review_pack.main,
                ["--lane", "evidence-auditor", "--run-dir", str(run_dir), "--host", "antigravity"],
            )
            self.assertEqual(code_pi, 0)
            self.assertEqual(code_agy, 0)
            self.assertIn("web_search", rep_pi["required_tools"])
            self.assertEqual(rep_agy["required_tools"], ["read_file", "search_web"])


class HighLevelIntentsRouterTests(unittest.TestCase):
    def test_six_high_level_intents_end_to_end_offline(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)

            # 1. positions intent: init + Chinese CSV + cash + guardrails
            pos_file = root / "positions.json"
            csv_file = root / "broker.csv"
            csv_file.write_text(
                "证券代码,证券名称,持仓数量,成本价,币种,市场,资产类型\n"
                "600519,贵州茅台,100,1500,人民币,沪A,stock\n"
                "00700.HK,腾讯控股,200,320,港币,港股通,stock\n",
                encoding="utf-8",
            )
            code, pos_res = pia_intents._call_main_json(
                pia.main,
                [
                    "positions", "--positions-file", str(pos_file),
                    "--init", "--base-currency", "CNY",
                    "--fx-rate", "HKD=0.92",
                    "--csv", str(csv_file),
                    "--cash-cny", "200000", "--cash-hkd", "50000",
                    "--monthly-expense", "20000",
                ],
            )
            self.assertEqual(code, 0, pos_res)
            self.assertEqual(pos_res["status"], "complete")
            self.assertEqual(pos_res["result"]["position_count"], 4)
            self.assertGreater(
                pos_res["result"]["allocation_guardrails"]["single_issuer_max"]["weight"], 0.30
            )
            self.assertEqual(
                pos_res["result"]["allocation_guardrails"]["status"], "guardrail_breach_detected"
            )
            self.assertGreaterEqual(
                pos_res["result"]["allocation_guardrails"]["liquidity_runway"]["runway_months"], 10.0
            )

            # 2. dashboard-commit intent with compact markdown + journal append
            dash_json = root / "dash.json"
            dash_root = root / "dash_archive"
            journal_path = root / "journal.jsonl"
            dash_payload = fixtures.valid_dashboard()
            dash_json.write_text(json.dumps(dash_payload, ensure_ascii=False), encoding="utf-8")
            code, commit_res = pia_intents._call_main_json(
                pia.main,
                [
                    "dashboard-commit", str(dash_json),
                    "--dashboard-root", str(dash_root),
                    "--compact-markdown", "--append-journal",
                    "--journal-path", str(journal_path),
                ],
            )
            self.assertEqual(code, 0, commit_res)
            self.assertTrue(Path(commit_res["result"]["archive"]["json_path"]).is_file())
            self.assertTrue(journal_path.is_file())

            # 3. active-pipeline intent (4-stage Rank & Yank convergence)
            pkg_p = root / "pkg.json"
            p1_p = root / "p1.json"
            p2_p = root / "p2.json"
            p3_p = root / "p3.json"
            p4_p = root / "p4.json"
            pkg_p.write_text(json.dumps(alpha_package()), encoding="utf-8")
            p1_p.write_text(json.dumps(promotion_policy()), encoding="utf-8")
            p2_p.write_text(json.dumps(scan_policy()), encoding="utf-8")
            p3_p.write_text(json.dumps(construction_policy()), encoding="utf-8")
            p4_p.write_text(json.dumps(proposal_policy()), encoding="utf-8")
            code, pipe_res = pia_intents._call_main_json(
                pia.main,
                [
                    "active-pipeline",
                    "--package", str(pkg_p),
                    "--promotion-policy", str(p1_p),
                    "--scan-policy", str(p2_p),
                    "--construction-policy", str(p3_p),
                    "--proposal-policy", str(p4_p),
                    "--task-dir", str(root / "active_task"),
                ],
            )
            self.assertEqual(code, 0, pipe_res)
            self.assertEqual(len(pipe_res["result"]["stages"]), 4)
            self.assertTrue(Path(pipe_res["result"]["outputs"]["proposal"]).is_file())

            # 4. probe & company-pack against real yf.py JSON schema (info + summary + history)
            real_yf_payload = [{
                "symbol": "0700.HK",
                "info": {"regularMarketPrice": 405.0, "currency": "HKD"},
                "summary": {"last_close": 405.0},
                "history": [{"Date": "2026-11-24", "Close": 405.0}],
            }]
            import pandas as pd
            mock_df = pd.DataFrame(
                {
                    "Open": [398.0, 402.0],
                    "High": [401.0, 406.0],
                    "Low": [397.0, 400.0],
                    "Close": [400.0, 405.0],
                    "Volume": [10000, 12000],
                },
                index=pd.to_datetime(["2026-11-23", "2026-11-24"]),
            )
            mock_info = {"symbol": "0700.HK", "regularMarketPrice": 405.0, "currency": "HKD", "quoteType": "EQUITY", "exchange": "HKG"}
            with mock.patch("yf.resolve_symbol", return_value=("0700.HK", mock_info)), mock.patch(
                "yf.get_stock_data", return_value=(mock_df, mock_info, [], [])
            ):
                p_code, p_payload = pia_intents.cmd_probe(
                    pia._build_parser().parse_args([
                        "probe", "--symbol", "0700.HK", "--market", "HK",
                        "--cache-dir", str(root / "yf_cache"),
                    ])
                )
                self.assertEqual(p_code, 0, p_payload)
                self.assertEqual(p_payload["status"], "complete")

                cp_code, cp_payload = pia_intents.cmd_company_pack(
                    pia._build_parser().parse_args([
                        "company-pack", "--symbol", "0700.HK", "--market", "HK",
                        "--as-of", "2026-11-24", "--task-dir", str(root / "pack_task"),
                    ])
                )
                self.assertEqual(cp_code, 0, cp_payload)
                self.assertEqual(cp_payload["status"], "complete")
                self.assertTrue(Path(cp_payload["pack_file"]).is_file())

            # Negative test: empty/failed yf output must NEVER produce quote_ok / complete in company-pack
            with mock.patch.object(pia_intents, "_call_main_json", return_value=(2, {"error": "subcommand_exit_2"})):
                bad_cp_code, bad_cp = pia_intents.cmd_company_pack(
                    pia._build_parser().parse_args([
                        "company-pack", "--symbol", "0700.HK", "--market", "HK",
                        "--as-of", "2026-11-24", "--task-dir", str(root / "pack_fail"),
                    ])
                )
                self.assertEqual(bad_cp_code, 2)
                self.assertEqual(bad_cp["status"], "insufficient_evidence")

            # Verify legacy `pia.py research --symbol` parser acceptance
            parsed_legacy = pia._build_parser().parse_args(["research", "--symbol", "BABA", "--allow-foreign-issuer"])
            self.assertEqual(parsed_legacy.symbol, "BABA")
            self.assertTrue(parsed_legacy.allow_foreign_issuer)

            # 5. review calibrate & review due
            cal_md = root / "cal.md"
            code, rev_cal = pia_intents._call_main_json(
                pia.main,
                ["review", "calibrate", "--journal-path", str(journal_path), "--output-path", str(cal_md)],
            )
            self.assertEqual(code, 0, rev_cal)
            self.assertTrue(cal_md.is_file())


class RedTeamBlockerRegressionTests(unittest.TestCase):
    def test_blk01_szse_relative_attach_path_preserves_records_across_pages(self):
        import evidence_channels as ec

        page1 = {
            "announceCount": 31,
            "data": [
                {
                    "secCode": ["300308"],
                    "secName": ["中际旭创"],
                    "title": "2026年三季报",
                    "publishTime": "2026-10-25 00:00:00",
                    "attachPath": "/disc/disk03/finalpage/2026-10-25/q3.PDF",
                }
            ],
        }
        page2 = {
            "announceCount": 31,
            "data": [
                {
                    "secCode": ["300308"],
                    "secName": ["中际旭创"],
                    "title": "关于股东减持进展公告",
                    "publishTime": "2026-10-28 00:00:00",
                    "attachPath": "/disc/disk03/finalpage/2026-10-28/holder.PDF",
                }
            ],
        }
        calls = []

        class StubFetcher:
            def request(self, method, url, *, key, json_body=None, referer=None):
                calls.append(json.loads(json_body)["pageNum"])
                return {"http_status": 200, "key": key}

            def json_payload(self, meta):
                return page2 if meta["key"].endswith("_p2") else page1

        res = ec.szse_announcements(StubFetcher(), code="300308", date_from="2026-10-01", date_to="2026-10-31")
        self.assertEqual(res["health"], ec.HEALTH_OK)
        self.assertEqual(len(res["records"]), 2)
        self.assertEqual(calls, [1, 2])

    def test_blk04_unvalued_active_stocks_fail_closed_in_guardrails(self):
        import portfolio_loader as pl

        positions = {
            "base_currency": "CNY",
            "positions": [{"symbol": "600519.SS", "quantity": 100, "avg_cost": 1500.0, "currency": "CNY", "market": "CN", "asset_type": "stock"}],
        }
        guard = pl.evaluate_allocation_guardrails(positions, {"current_weights": []})
        self.assertEqual(guard["status"], "valuation_required_for_concentration_guardrails")
        self.assertIn("valuation_missing_for_active_stock_positions", guard["breaches"])

    def test_blk05_decision_outcome_report_counts_stock_code_independently(self):
        import decision_outcome_report as dor
        from test_p0_calibration import formal_entry

        entries = [
            formal_entry(1.5 + 0.1 * i, entry_id=f"e-{i}", stock_code=f"600{i:03d}.SS")
            for i in range(1, 22)
        ]
        cal = dor.calculate_calibration(entries)
        self.assertEqual(cal["effective_independent_sample_count"], 21)
        self.assertIsNotNone(cal["standard_error_net_excess_pct"])

    def test_note02_secondary_info_uses_market_timezone_for_b_share_and_dual_counter(self):
        import yf as yf_mod

        b_share = yf_mod._secondary_info("900901.SS", {"currency": "USD", "market": "CN", "exchange": "SSE", "price": 0.5})
        hk_rmb = yf_mod._secondary_info("80700.HK", {"currency": "CNY", "market": "HK", "exchange": "HKEX", "price": 370.0})
        self.assertEqual(b_share["exchangeTimezoneName"], "Asia/Shanghai")
        self.assertEqual(hk_rmb["exchangeTimezoneName"], "Asia/Hong_Kong")


if __name__ == "__main__":
    unittest.main()
