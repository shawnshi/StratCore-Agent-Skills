#!/usr/bin/env python3
"""High-level intent facade commands for Personal Investment Advisor.

Converges multi-step boilerplate into six deterministic, fail-closed workflows:
1. ``probe``: Cross-market identity, syntax, quote, and disclosure check.
2. ``company-pack``: One-shot public fundamentals + quote + ledger context pack.
3. ``dashboard-commit``: Strict 7.2 schema gate + math gate + archive + journal sync.
4. ``active-pipeline``: Four-stage Rank & Yank validation-to-proposal chain.
5. ``positions``: Portfolio initialization, CSV/cash sync, and guardrail check.
6. ``review``: Unified due-catalyst/trigger scan, calibration, and dual-host review pack.
"""

from __future__ import annotations

import argparse
import contextlib
import datetime
import hashlib
import io
import json
import os
import sys
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from artifact_io import atomic_text  # noqa: E402
from status_contract import (  # noqa: E402
    STATUS_COMPLETE,
    STATUS_FAILED,
    STATUS_INCOMPLETE,
    STATUS_INSUFFICIENT_EVIDENCE,
    exit_code_for,
    status_from_payload,
)


def _infer_market(symbol: str, explicit_market: str | None) -> str:
    if explicit_market:
        return explicit_market.strip().upper()
    upper = symbol.strip().upper()
    if upper.endswith((".SS", ".SZ", ".BJ")) or (upper.isdigit() and len(upper) == 6):
        return "CN"
    if upper.endswith(".HK") or (upper.isdigit() and 1 <= len(upper) <= 5):
        return "HK"
    return "US"


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _call_main_json(main_fn, argv: list[str], *, parse_json: bool = True) -> tuple[int, Any]:
    import inspect

    accepts_argv = bool(inspect.signature(main_fn).parameters)
    prev_argv = sys.argv
    buf = io.StringIO()
    sys.argv = ["pia-intent", *argv]
    try:
        with contextlib.redirect_stdout(buf):
            res = main_fn(argv) if accepts_argv else main_fn()
        code = 0 if res is None else int(res)
    except SystemExit as exc:
        code = int(exc.code or 0)
    finally:
        sys.argv = prev_argv
    raw = buf.getvalue().strip()
    if not parse_json:
        return code, raw
    if not raw:
        return code, ({"error": f"subcommand_exit_{code}", "exit_code": code} if code != 0 else {})
    return code, json.loads(raw)


def _fetch_yf_snapshot(
    symbol: str,
    *,
    period: str = "5d",
    interval: str = "1d",
    market: str | None = None,
    asset_type: str | None = None,
    cache_dir: str | None = None,
    full_history: bool = False,
) -> dict[str, Any]:
    import yf as yf_module

    argv = [symbol, "--period", period, "--interval", interval, "--json"]
    if not full_history:
        argv.append("--lean")
    if market:
        argv.extend(["--market", market])
    if asset_type:
        argv.extend(["--asset-type", asset_type])
    if cache_dir:
        argv.extend(["--cache-dir", str(cache_dir)])
    code, payload = _call_main_json(yf_module.main, argv)
    if isinstance(payload, list) and payload:
        first = payload[0]
        return first if isinstance(first, dict) else {"error": "invalid yf record", "exit_code": code}
    if isinstance(payload, dict) and payload:
        return payload
    return {"error": f"empty yf output (exit={code})", "exit_code": code}


def cmd_probe(args: argparse.Namespace) -> tuple[int, dict[str, Any]]:
    from instrument_gate import validate_instrument

    market = _infer_market(args.symbol, args.market)
    asset_type = (args.asset_type or "stock").strip().lower()
    gate = validate_instrument(args.symbol, market, asset_type, args.currency)
    if not gate["valid"]:
        return exit_code_for(STATUS_FAILED), {
            "status": STATUS_FAILED,
            "detail_status": "instrument_syntax_invalid",
            "decision_scope": "research_only",
            "probe_scope": "partial_identity_and_quote_probe",
            "instrument": gate,
            "errors": gate["errors"],
        }

    normalized = gate["normalized_symbol"]
    if market == "US" and asset_type == "stock":
        import live_evidence_probe

        child_argv = ["--symbol", normalized, "--timeout", str(args.timeout)]
        if args.sec_user_agent:
            child_argv.extend(["--sec-user-agent", args.sec_user_agent])
        if args.cik:
            child_argv.extend(["--cik", args.cik])
        if args.allow_foreign_issuer:
            child_argv.append("--allow-foreign-issuer")
        code, payload = _call_main_json(live_evidence_probe.main, child_argv)
        native = str(payload.get("status") or "")
        if native == "complete" and code == 0:
            mapped = STATUS_COMPLETE
        elif native in {"insufficient_data", "formal_use_blocked", "configuration_error"}:
            mapped = STATUS_INSUFFICIENT_EVIDENCE
        else:
            mapped = STATUS_FAILED
        return exit_code_for(mapped), {
            "status": mapped,
            "detail_status": native or "us_live_probe",
            "decision_scope": "research_only",
            "probe_scope": "partial_identity_and_disclosure_probe_not_full_research",
            "instrument": gate,
            "probe": payload,
            "errors": payload.get("errors") or [],
        }

    quote_payload = _fetch_yf_snapshot(
        normalized,
        period="5d",
        interval="1d",
        market=market,
        asset_type=asset_type,
        cache_dir=args.cache_dir,
    )
    has_error = bool(quote_payload.get("error") or quote_payload.get("errors"))
    info_block = quote_payload.get("info") if isinstance(quote_payload.get("info"), dict) else {}
    summary_block = quote_payload.get("summary") if isinstance(quote_payload.get("summary"), dict) else {}
    quote_block = quote_payload.get("quote") if isinstance(quote_payload.get("quote"), dict) else {}
    price = next(
        (
            val for val in (
                info_block.get("regularMarketPrice"),
                info_block.get("currentPrice"),
                summary_block.get("last_close"),
                quote_block.get("current_price"),
                quote_payload.get("current_price"),
            )
            if isinstance(val, (int, float)) and not isinstance(val, bool)
        ),
        None,
    )
    status = STATUS_INSUFFICIENT_EVIDENCE if (has_error or price is None) else STATUS_COMPLETE
    err_list = list(quote_payload.get("errors") or ([] if not quote_payload.get("error") else [str(quote_payload["error"])]))
    return exit_code_for(status), {
        "status": status,
        "detail_status": "market_quote_probe_complete" if status == STATUS_COMPLETE else "market_quote_unavailable",
        "decision_scope": "research_only",
        "probe_scope": "partial_quote_and_syntax_probe_not_full_research",
        "instrument": gate,
        "quote_snapshot": quote_payload,
        "errors": err_list,
    }


def cmd_company_pack(args: argparse.Namespace) -> tuple[int, dict[str, Any]]:
    from instrument_gate import validate_instrument

    market = _infer_market(args.symbol, args.market)
    asset_type = (args.asset_type or "stock").strip().lower()
    gate = validate_instrument(args.symbol, market, asset_type, args.currency)
    if not gate["valid"]:
        return exit_code_for(STATUS_FAILED), {
            "status": STATUS_FAILED,
            "detail_status": "instrument_syntax_invalid",
            "decision_scope": "research_only",
            "errors": gate["errors"],
        }

    normalized = gate["normalized_symbol"]
    task_dir = Path(args.task_dir).expanduser().resolve()
    pack_dir = task_dir / "company_pack" / normalized.replace(".", "_")
    raw_dir = pack_dir / "raw"
    raw_dir.mkdir(parents=True, exist_ok=True)
    cache_dir = str(Path(args.cache_dir).expanduser().resolve()) if args.cache_dir else str(task_dir / "cache")

    stages: list[dict[str, Any]] = []
    artifacts: dict[str, dict[str, Any]] = {}

    quote_data = _fetch_yf_snapshot(
        normalized,
        period="1y",
        interval="1d",
        market=market,
        asset_type=asset_type,
        cache_dir=cache_dir,
        full_history=True,
    )
    quote_path = raw_dir / "quote_snapshot.json"
    quote_text = json.dumps(quote_data, ensure_ascii=False, indent=2) + "\n"
    atomic_text(quote_path, quote_text)
    quote_ok = bool(
        not (quote_data.get("error") or quote_data.get("errors"))
        and quote_data.get("symbol")
        and (quote_data.get("info") or quote_data.get("summary") or quote_data.get("history"))
    )
    artifacts["quote_snapshot"] = {
        "path": str(quote_path),
        "sha256": _sha256_bytes(quote_text.encode("utf-8")),
    }
    stages.append({
        "stage": "quote_snapshot",
        "status": STATUS_COMPLETE if quote_ok else STATUS_INSUFFICIENT_EVIDENCE,
        "exit_code": 0 if quote_ok else 2,
        "detail_status": "quote_captured" if quote_ok else "quote_unavailable",
        "errors": [str(quote_data["error"])] if quote_data.get("error") else [],
    })

    if market == "US" and asset_type == "stock":
        user_agent = args.sec_user_agent or os.environ.get("PIA_SEC_USER_AGENT")
        if user_agent:
            import sec_edgar_fundamentals

            edgar_argv = [normalized, "--as-of", args.as_of, "--user-agent", user_agent, "--artifact-dir", str(raw_dir)]
            edgar_code, edgar_payload = _call_main_json(sec_edgar_fundamentals.main, edgar_argv)
            edgar_path = raw_dir / "edgar_fundamentals.json"
            edgar_text = json.dumps(edgar_payload, ensure_ascii=False, indent=2) + "\n"
            atomic_text(edgar_path, edgar_text)
            edgar_status = status_from_payload(edgar_payload, edgar_code)
            artifacts["edgar_fundamentals"] = {
                "path": str(edgar_path),
                "sha256": _sha256_bytes(edgar_text.encode("utf-8")),
            }
            stages.append({
                "stage": "edgar_fundamentals",
                "status": edgar_status,
                "exit_code": exit_code_for(edgar_status),
                "detail_status": edgar_payload.get("detail_status") or edgar_status,
                "errors": edgar_payload.get("errors") or [],
            })
        else:
            stages.append({
                "stage": "edgar_fundamentals",
                "status": STATUS_INSUFFICIENT_EVIDENCE,
                "exit_code": 2,
                "detail_status": "sec_user_agent_missing",
                "errors": ["Set PIA_SEC_USER_AGENT or pass --sec-user-agent to fetch SEC EDGAR XBRL facts"],
            })

    thesis_context = None
    if args.thesis_ledger:
        import pia_thesis_ledger

        t_path = Path(args.thesis_ledger).expanduser().resolve()
        if t_path.is_file():
            t_code, t_payload = _call_main_json(
                pia_thesis_ledger.main,
                ["show", "--file", str(t_path), "--symbol", normalized, "--as-of", args.as_of],
            )
            thesis_context = t_payload
            stages.append({
                "stage": "thesis_ledger_context",
                "status": STATUS_COMPLETE if t_code == 0 else STATUS_INSUFFICIENT_EVIDENCE,
                "exit_code": 0 if t_code == 0 else 2,
                "detail_status": t_payload.get("detail_status"),
                "errors": [],
            })

    guidance_context = None
    if args.guidance_ledger:
        import management_claim_tracker

        g_path = Path(args.guidance_ledger).expanduser().resolve()
        if g_path.is_file():
            guidance_context = management_claim_tracker.summarize_claims_ledger(g_path, stock_code=normalized)
            stages.append({
                "stage": "guidance_ledger_context",
                "status": STATUS_COMPLETE if guidance_context["status"] == "complete" else STATUS_INSUFFICIENT_EVIDENCE,
                "exit_code": 0 if guidance_context["status"] == "complete" else 2,
                "detail_status": guidance_context["detail_status"],
                "errors": [],
            })

    overall = status_from_payload({"status": STATUS_COMPLETE, "stages": stages}, 0)
    manifest = {
        "schema_version": "pia_company_pack_v1",
        "status": overall,
        "detail_status": "company_pack_assembled" if overall == STATUS_COMPLETE else "company_pack_partial",
        "decision_scope": "research_only",
        "symbol": normalized,
        "market": market,
        "asset_type": asset_type,
        "as_of": args.as_of,
        "pack_dir": str(pack_dir),
        "artifacts": artifacts,
        "thesis_context": thesis_context,
        "guidance_context": guidance_context,
        "stages": stages,
        "errors": [],
    }
    pack_json = pack_dir / "company_pack.json"
    atomic_text(pack_json, json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")
    manifest["pack_file"] = str(pack_json)
    return exit_code_for(overall), manifest


def cmd_dashboard_commit(args: argparse.Namespace) -> tuple[int, dict[str, Any]]:
    from advice_journal import append_entry
    from dashboard_gate import validate_dashboard
    from dashboard_math_gate import validate_math_consistency
    from save_dashboard import DashboardArchiveError, archive_dashboard

    json_path = Path(args.dashboard_json).expanduser().resolve()
    if not json_path.is_file():
        return exit_code_for(STATUS_FAILED), {
            "status": STATUS_FAILED,
            "detail_status": "dashboard_input_missing",
            "errors": [f"dashboard JSON not found: {json_path}"],
        }
    try:
        payload = json.loads(json_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, ValueError) as exc:
        return exit_code_for(STATUS_FAILED), {
            "status": STATUS_FAILED,
            "detail_status": "dashboard_json_invalid",
            "errors": [str(exc)],
        }
    if not isinstance(payload, dict):
        return exit_code_for(STATUS_FAILED), {
            "status": STATUS_FAILED,
            "detail_status": "dashboard_root_not_object",
            "errors": ["dashboard root must be a JSON object"],
        }

    schema_errors = validate_dashboard(
        payload,
        require_scenarios=not args.allow_legacy_contract,
    )
    if schema_errors:
        return exit_code_for(STATUS_FAILED), {
            "status": STATUS_FAILED,
            "detail_status": "dashboard_schema_gate_failed",
            "errors": schema_errors,
        }

    math_errors = validate_math_consistency(payload)
    if math_errors:
        return exit_code_for(STATUS_FAILED), {
            "status": STATUS_FAILED,
            "detail_status": "dashboard_math_gate_failed",
            "errors": math_errors,
        }

    markdown_override = None
    if args.markdown_file:
        md_path = Path(args.markdown_file).expanduser().resolve()
        markdown_override = md_path.read_text(encoding="utf-8")

    stock_alias = args.stock or str(payload.get("stock_code") or "").strip()
    try:
        archive = archive_dashboard(
            payload,
            output_dir=args.dashboard_root,
            stock_alias=stock_alias,
            markdown_override=markdown_override,
            compact_markdown=bool(args.compact_markdown),
        )
    except DashboardArchiveError as exc:
        return exit_code_for(STATUS_FAILED), {
            "status": STATUS_FAILED,
            "detail_status": "dashboard_archive_failed",
            "errors": [str(exc)],
        }

    journal_receipt = None
    if args.append_journal or args.journal_path:
        entry = append_entry(
            payload,
            archive_path=archive["markdown_path"],
            journal_path=args.journal_path,
        )
        journal_receipt = {"appended": True, "entry_id": entry.get("entry_id") if isinstance(entry, dict) else None}

    thesis_receipt = None
    if args.thesis_ledger and args.conditions_file and args.confirmed_at and args.source_locator:
        import pia_thesis_ledger

        t_code, t_payload = _call_main_json(
            pia_thesis_ledger.main,
            [
                "append",
                "--file", str(Path(args.thesis_ledger).expanduser().resolve()),
                "--symbol", archive["stock_code"],
                "--confirmed-at", args.confirmed_at,
                "--source-locator", args.source_locator,
                "--conditions-file", str(Path(args.conditions_file).expanduser().resolve()),
            ],
        )
        if t_code != 0:
            return exit_code_for(STATUS_FAILED), {
                "status": STATUS_FAILED,
                "detail_status": "thesis_ledger_sync_failed",
                "archive": archive,
                "errors": t_payload.get("errors") or ["thesis ledger append failed"],
            }
        thesis_receipt = t_payload

    return 0, {
        "status": STATUS_COMPLETE,
        "detail_status": "dashboard_committed",
        "decision_scope": "research_only",
        "archive": archive,
        "journal_receipt": journal_receipt,
        "thesis_receipt": thesis_receipt,
        "errors": [],
    }


def cmd_active_pipeline(args: argparse.Namespace) -> tuple[int, dict[str, Any]]:
    import active_alpha_scan
    import active_portfolio_constructor
    import alpha_validation
    import rebalance_proposal

    task_dir = Path(args.task_dir).expanduser().resolve()
    out_dir = task_dir / "active_pipeline"
    out_dir.mkdir(parents=True, exist_ok=True)

    validation_file = out_dir / "01_validation.json"
    scan_file = out_dir / "02_scan.json"
    construction_file = out_dir / "03_construction.json"
    proposal_file = out_dir / "04_rebalance_proposal.json"

    for target in (validation_file, scan_file, construction_file, proposal_file):
        if target.exists() and not args.force:
            return exit_code_for(STATUS_FAILED), {
                "status": STATUS_FAILED,
                "detail_status": "pipeline_output_exists_without_force",
                "errors": [f"{target} already exists; pass --force to overwrite"],
            }

    stages: list[dict[str, Any]] = []
    steps = [
        ("alpha-validate", alpha_validation.main, [args.package, "--policy-file", args.promotion_policy], validation_file),
        ("alpha-scan", active_alpha_scan.main, [args.package, "--validation-report", str(validation_file), "--policy-file", args.scan_policy], scan_file),
        ("portfolio-construct", active_portfolio_constructor.main, [str(scan_file), "--policy-file", args.construction_policy], construction_file),
        ("rebalance-proposal", rebalance_proposal.main, [str(construction_file), "--policy-file", args.proposal_policy], proposal_file),
    ]

    for stage_name, fn, step_argv, step_out in steps:
        code, payload = _call_main_json(fn, step_argv)
        st = status_from_payload(payload, code)
        stages.append({
            "stage": stage_name,
            "status": st,
            "exit_code": exit_code_for(st),
            "detail_status": payload.get("detail_status") or payload.get("status"),
            "output_file": str(step_out) if st == STATUS_COMPLETE else None,
            "errors": payload.get("errors") or [],
        })
        if st != STATUS_COMPLETE or code != 0:
            summary = {
                "schema_version": "pia_active_pipeline_v1",
                "status": st,
                "detail_status": f"stopped_at_{stage_name}",
                "decision_scope": "advisory",
                "stages": stages,
                "errors": payload.get("errors") or [f"{stage_name} did not complete"],
            }
            atomic_text(out_dir / "active_pipeline_summary.json", json.dumps(summary, ensure_ascii=False, indent=2) + "\n")
            return exit_code_for(st), summary
        atomic_text(step_out, json.dumps(payload, ensure_ascii=False, indent=2) + "\n")

    summary = {
        "schema_version": "pia_active_pipeline_v1",
        "status": STATUS_COMPLETE,
        "detail_status": "active_pipeline_complete",
        "decision_scope": "advisory",
        "task_dir": str(task_dir),
        "outputs": {
            "validation": str(validation_file),
            "scan": str(scan_file),
            "construction": str(construction_file),
            "proposal": str(proposal_file),
        },
        "stages": stages,
        "errors": [],
    }
    atomic_text(out_dir / "active_pipeline_summary.json", json.dumps(summary, ensure_ascii=False, indent=2) + "\n")
    return 0, summary


def cmd_positions(args: argparse.Namespace) -> tuple[int, dict[str, Any]]:
    import broker_sync
    from portfolio_loader import evaluate_allocation_guardrails, load_positions

    positions_path = Path(args.positions_file).expanduser().resolve()
    mutating = any([
        args.init,
        args.csv is not None,
        args.cash_cny is not None,
        args.cash_usd is not None,
        args.cash_hkd is not None,
        bool(args.remove),
        bool(args.fx_rate),
    ])
    sync_receipt = None
    if mutating:
        buf = io.StringIO()
        try:
            fx_map: dict[str, float] = {}
            for item in args.fx_rate or []:
                ccy, sep, raw_rate = str(item).partition("=")
                if not sep or not ccy.strip() or not raw_rate.strip():
                    raise ValueError(f"--fx-rate expects CURRENCY=RATE, got {item!r}")
                fx_map[ccy.strip().upper()] = float(raw_rate)
            with contextlib.redirect_stdout(buf):
                broker_sync.sync_broker_data(
                    str(Path(args.csv).expanduser().resolve()) if args.csv else None,
                    str(positions_path),
                    args.cash_cny,
                    args.cash_usd,
                    args.cash_hkd,
                    init_base_currency=(args.base_currency or "CNY") if args.init else None,
                    remove_symbols=list(args.remove or []),
                    exchange_rates=fx_map or None,
                )
            sync_receipt = {"synced": True, "log": buf.getvalue().strip()}
        except (OSError, ValueError) as exc:
            return exit_code_for(STATUS_FAILED), {
                "status": STATUS_FAILED,
                "detail_status": "positions_sync_failed",
                "errors": [str(exc)],
            }

    if not positions_path.is_file():
        return exit_code_for(STATUS_INSUFFICIENT_EVIDENCE), {
            "status": STATUS_INSUFFICIENT_EVIDENCE,
            "detail_status": "positions_file_missing",
            "errors": [f"positions file not found: {positions_path}"],
        }

    loaded = load_positions(str(positions_path))
    if loaded.get("_status") != "ok":
        return exit_code_for(STATUS_FAILED), {
            "status": STATUS_FAILED,
            "detail_status": str(loaded.get("_status") or "positions_invalid"),
            "errors": loaded.get("_errors") or ["invalid positions file"],
        }

    if getattr(args, "weights_file", None):
        weights_payload = json.loads(Path(args.weights_file).expanduser().resolve().read_text(encoding="utf-8"))
        valuation_basis = "verified_quote_weights"
    else:
        fx_rates = loaded.get("exchange_rates") or {}
        base_ccy = str(loaded.get("base_currency") or "CNY").upper()
        synth_rows: list[dict[str, Any]] = []
        for p in loaded.get("positions") or []:
            qty = float(p.get("quantity") or 0.0)
            if qty <= 0:
                continue
            ccy = str(p.get("currency") or base_ccy).upper()
            fx = 1.0 if ccy == base_ccy else float(fx_rates.get(ccy) or 1.0)
            mv_base = qty * float(p.get("avg_cost") or 0.0) * fx
            synth_rows.append({"symbol": p.get("symbol"), "market_value_base": mv_base})
        total_mv = sum(item["market_value_base"] for item in synth_rows)
        for item in synth_rows:
            item["current_weight"] = round(item["market_value_base"] / total_mv, 8) if total_mv > 0 else 0.0
        weights_payload = {"current_weights": synth_rows}
        valuation_basis = "cost_basis_reference_until_quotes_refreshed"

    guardrails = evaluate_allocation_guardrails(
        loaded,
        weights_payload,
        monthly_expense_base=args.monthly_expense,
        employer_sector_tag=args.employer_sector,
    )
    guardrails["valuation_basis"] = valuation_basis
    return 0, {
        "status": STATUS_COMPLETE,
        "detail_status": "positions_synced_and_audited" if mutating else "positions_audited",
        "decision_scope": "advisory",
        "positions_file": str(positions_path),
        "position_count": len(loaded.get("positions") or []),
        "sync_receipt": sync_receipt,
        "allocation_guardrails": guardrails,
        "errors": [],
    }


def cmd_review(args: argparse.Namespace) -> tuple[int, dict[str, Any]]:
    if args.kind == "pack":
        import pia_review_pack

        if not args.lane or not args.run_dir:
            return exit_code_for(STATUS_FAILED), {
                "status": STATUS_FAILED,
                "detail_status": "review_pack_missing_arguments",
                "errors": ["--lane and --run-dir are required for review pack"],
            }
        child = ["--lane", args.lane, "--run-dir", args.run_dir]
        if args.out:
            child.extend(["--out", args.out])
        if args.lanes_file:
            child.extend(["--lanes-file", args.lanes_file])
        if args.host:
            child.extend(["--host", args.host])
        code, payload = _call_main_json(pia_review_pack.main, child)
        st = status_from_payload(payload, code)
        return exit_code_for(st), payload

    if args.kind == "calibrate":
        import decision_outcome_report

        if not args.output_path:
            return exit_code_for(STATUS_FAILED), {
                "status": STATUS_FAILED,
                "detail_status": "calibrate_output_path_required",
                "errors": ["--output-path is required for review calibrate"],
            }
        out_path = Path(args.output_path).expanduser().resolve()
        j_raw = args.journal_path or os.environ.get("PIA_ADVICE_JOURNAL")
        if not j_raw:
            return exit_code_for(STATUS_FAILED), {
                "status": STATUS_FAILED,
                "detail_status": "journal_path_required",
                "errors": ["--journal-path or PIA_ADVICE_JOURNAL is required for review calibrate"],
            }
        j_path = Path(j_raw).expanduser().resolve()
        if out_path == j_path or (out_path.exists() and j_path.exists() and out_path.samefile(j_path)):
            return exit_code_for(STATUS_FAILED), {
                "status": STATUS_FAILED,
                "detail_status": "output_path_conflicts_with_input",
                "errors": ["--output-path must not resolve to the advice journal input"],
            }
        try:
            report_md = decision_outcome_report.build_report(str(j_path))
            atomic_text(out_path, report_md)
            ok = out_path.is_file()
        except (OSError, ValueError) as exc:
            return exit_code_for(STATUS_FAILED), {
                "status": STATUS_FAILED,
                "detail_status": "calibration_report_failed",
                "errors": [str(exc)],
            }
        return (0 if ok else 3), {
            "status": STATUS_COMPLETE if ok else STATUS_FAILED,
            "detail_status": "calibration_report_written" if ok else "calibration_report_failed",
            "decision_scope": "advisory",
            "output_path": str(out_path) if ok else None,
            "errors": [] if ok else ["decision_outcome_report failed to write output"],
        }

    # kind == "due"
    as_of = args.as_of or datetime.date.today().isoformat()
    lookahead = args.lookahead_days if args.lookahead_days is not None else 14
    trigger_due = None
    thesis_due = None
    guidance_summary = None
    checked_any = False

    if args.trigger_ledger:
        import pia_trigger_ledger

        t_path = Path(args.trigger_ledger).expanduser().resolve()
        if t_path.is_file():
            checked_any = True
            _, trigger_due = _call_main_json(
                pia_trigger_ledger.main,
                ["due", "--ledger", str(t_path), "--as-of", as_of],
            )

    if args.thesis_ledger:
        import pia_thesis_ledger

        th_path = Path(args.thesis_ledger).expanduser().resolve()
        if th_path.is_file():
            checked_any = True
            _, thesis_due = _call_main_json(
                pia_thesis_ledger.main,
                ["due", "--file", str(th_path), "--as-of", as_of, "--lookahead-days", str(lookahead)],
            )

    if args.guidance_ledger:
        import management_claim_tracker

        g_path = Path(args.guidance_ledger).expanduser().resolve()
        if g_path.is_file():
            checked_any = True
            guidance_summary = management_claim_tracker.summarize_claims_ledger(g_path, stock_code=args.symbol)

    if not checked_any:
        return exit_code_for(STATUS_INSUFFICIENT_EVIDENCE), {
            "status": STATUS_INSUFFICIENT_EVIDENCE,
            "detail_status": "no_existing_ledger_supplied",
            "decision_scope": "advisory",
            "as_of": as_of,
            "errors": ["Pass at least one existing --trigger-ledger, --thesis-ledger, or --guidance-ledger"],
        }

    return 0, {
        "status": STATUS_COMPLETE,
        "detail_status": "due_review_scanned",
        "decision_scope": "advisory",
        "as_of": as_of,
        "lookahead_days": lookahead,
        "trigger_due": trigger_due,
        "thesis_due": thesis_due,
        "guidance_summary": guidance_summary,
        "errors": [],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="PIA high-level intent facade.")
    sub = parser.add_subparsers(dest="intent", required=True)

    probe = sub.add_parser("probe")
    probe.add_argument("--symbol", required=True)
    probe.add_argument("--market", choices=("US", "CN", "HK"))
    probe.add_argument("--asset-type", default="stock")
    probe.add_argument("--currency")
    probe.add_argument("--cik")
    probe.add_argument("--allow-foreign-issuer", action="store_true")
    probe.add_argument("--sec-user-agent")
    probe.add_argument("--cache-dir")
    probe.add_argument("--timeout", type=int, default=20)

    pack = sub.add_parser("company-pack")
    pack.add_argument("--symbol", required=True)
    pack.add_argument("--as-of", required=True)
    pack.add_argument("--task-dir", required=True)
    pack.add_argument("--market", choices=("US", "CN", "HK"))
    pack.add_argument("--asset-type", default="stock")
    pack.add_argument("--currency")
    pack.add_argument("--cache-dir")
    pack.add_argument("--sec-user-agent")
    pack.add_argument("--thesis-ledger")
    pack.add_argument("--guidance-ledger")

    commit = sub.add_parser("dashboard-commit")
    commit.add_argument("dashboard_json")
    commit.add_argument("--dashboard-root", required=True)
    commit.add_argument("--stock")
    commit.add_argument("--markdown-file")
    commit.add_argument("--compact-markdown", action="store_true")
    commit.add_argument("--allow-legacy-contract", action="store_true")
    commit.add_argument("--append-journal", action="store_true")
    commit.add_argument("--journal-path")
    commit.add_argument("--thesis-ledger")
    commit.add_argument("--conditions-file")
    commit.add_argument("--confirmed-at")
    commit.add_argument("--source-locator")

    active = sub.add_parser("active-pipeline")
    active.add_argument("--package", required=True)
    active.add_argument("--promotion-policy", required=True)
    active.add_argument("--scan-policy", required=True)
    active.add_argument("--construction-policy", required=True)
    active.add_argument("--proposal-policy", required=True)
    active.add_argument("--task-dir", required=True)
    active.add_argument("--force", action="store_true")

    pos = sub.add_parser("positions")
    pos.add_argument("--positions-file", required=True)
    pos.add_argument("--init", action="store_true")
    pos.add_argument("--base-currency", choices=("CNY", "USD", "HKD"))
    pos.add_argument("--csv")
    pos.add_argument("--broker-format")
    pos.add_argument("--cash-cny", type=float)
    pos.add_argument("--cash-usd", type=float)
    pos.add_argument("--cash-hkd", type=float)
    pos.add_argument("--fx-rate", action="append", default=[])
    pos.add_argument("--remove", nargs="*")
    pos.add_argument("--employer-sector")
    pos.add_argument("--monthly-expense", type=float)
    pos.add_argument("--weights-file")

    rev = sub.add_parser("review")
    rev.add_argument("kind", choices=("due", "calibrate", "pack"))
    rev.add_argument("--trigger-ledger")
    rev.add_argument("--thesis-ledger")
    rev.add_argument("--guidance-ledger")
    rev.add_argument("--symbol")
    rev.add_argument("--as-of")
    rev.add_argument("--lookahead-days", type=int, default=14)
    rev.add_argument("--journal-path")
    rev.add_argument("--output-path")
    rev.add_argument("--lane")
    rev.add_argument("--run-dir")
    rev.add_argument("--out")
    rev.add_argument("--lanes-file")
    rev.add_argument("--host", choices=("pi", "antigravity"))

    args = parser.parse_args(argv)
    handlers = {
        "probe": cmd_probe,
        "company-pack": cmd_company_pack,
        "dashboard-commit": cmd_dashboard_commit,
        "active-pipeline": cmd_active_pipeline,
        "positions": cmd_positions,
        "review": cmd_review,
    }
    code, payload = handlers[args.intent](args)
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
