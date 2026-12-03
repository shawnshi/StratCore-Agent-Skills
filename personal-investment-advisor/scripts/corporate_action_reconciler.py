#!/usr/bin/env python3
"""Reconcile stock and ETF corporate actions against official/provider feeds."""

from __future__ import annotations

import argparse
import datetime
import json
import math
import sys
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from history_integrity_gate import evaluate_history_integrity  # noqa: E402

SCHEMA_VERSION = "pia_corporate_action_reconciliation_v1"
DECISION_SCOPE = "advisory"


def _finite_pos(val: Any) -> float | None:
    try:
        f = float(val)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(f) or f <= 0:
        return None
    return f


def _reconcile_cn_stock(symbol: str, start_date: str, end_date: str) -> dict[str, Any]:
    import akshare as ak
    import yfinance as yf

    code = symbol.split(".")[0]
    official_events: list[dict[str, Any]] = []
    try:
        df = ak.stock_dividend_cninfo(symbol=code)
        if df is not None and not getattr(df, "empty", True):
            for _, row in df.iterrows():
                ex_date = str(row.get("除权日") or "")[:10]
                if not ex_date or ex_date == "None" or not (start_date <= ex_date <= end_date):
                    continue
                cash_10 = _finite_pos(row.get("派息比例"))
                bonus_10 = _finite_pos(row.get("送股比例")) or 0.0
                trans_10 = _finite_pos(row.get("转增比例")) or 0.0
                if cash_10:
                    official_events.append({
                        "event_type": "dividend",
                        "effective_date": ex_date,
                        "amount": round(cash_10 / 10.0, 6),
                    })
                if bonus_10 + trans_10 > 0:
                    official_events.append({
                        "event_type": "split",
                        "effective_date": ex_date,
                        "amount": round(1.0 + (bonus_10 + trans_10) / 10.0, 6),
                    })
    except Exception as exc:  # noqa: BLE001
        return {"symbol": symbol, "source": "CNINFO/akshare", "status": "channel_error", "matched": False, "error": f"{type(exc).__name__}: {exc}"}

    yf_events: list[dict[str, Any]] = []
    try:
        actions = yf.Ticker(symbol).actions
        if actions is not None and not getattr(actions, "empty", True):
            for idx, row in actions.iterrows():
                day = str(idx)[:10]
                if not (start_date <= day <= end_date):
                    continue
                div = _finite_pos(row.get("Dividends"))
                spl = _finite_pos(row.get("Stock Splits"))
                if div:
                    yf_events.append({"event_type": "dividend", "effective_date": day, "amount": round(div, 6)})
                if spl and abs(spl - 1.0) > 1e-6:
                    yf_events.append({"event_type": "split", "effective_date": day, "amount": round(spl, 6)})
    except Exception as exc:  # noqa: BLE001
        return {"symbol": symbol, "source": "yfinance", "status": "provider_error", "matched": False, "error": f"{type(exc).__name__}: {exc}"}

    official_events.sort(key=lambda e: (e["effective_date"], e["event_type"]))
    yf_events.sort(key=lambda e: (e["effective_date"], e["event_type"]))

    matched = len(official_events) == len(yf_events) and all(
        o["event_type"] == y["event_type"]
        and o["effective_date"] == y["effective_date"]
        and abs(o["amount"] - y["amount"]) <= 1e-4
        for o, y in zip(official_events, yf_events)
    )
    return {
        "symbol": symbol,
        "source": "CNINFO/akshare vs yfinance",
        "status": "matched" if matched else "mismatch",
        "matched": matched,
        "official_events": official_events,
        "provider_events": yf_events,
    }


def _reconcile_provider_only(symbol: str, start_date: str, end_date: str) -> dict[str, Any]:
    import yfinance as yf

    yf_events: list[dict[str, Any]] = []
    try:
        actions = yf.Ticker(symbol).actions
        if actions is not None and not getattr(actions, "empty", True):
            for idx, row in actions.iterrows():
                day = str(idx)[:10]
                if not (start_date <= day <= end_date):
                    continue
                div = _finite_pos(row.get("Dividends"))
                spl = _finite_pos(row.get("Stock Splits"))
                if div:
                    yf_events.append({"event_type": "dividend", "effective_date": day, "amount": round(div, 6)})
                if spl and abs(spl - 1.0) > 1e-6:
                    yf_events.append({"event_type": "split", "effective_date": day, "amount": round(spl, 6)})
    except Exception as exc:  # noqa: BLE001
        return {"symbol": symbol, "source": "yfinance", "status": "provider_error", "matched": False, "error": f"{type(exc).__name__}: {exc}"}
    return {
        "symbol": symbol,
        "source": "yfinance_only",
        "status": "provider_only_requires_official_cross_check",
        "matched": None,
        "provider_events": yf_events,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Reconcile stock and ETF corporate actions.")
    parser.add_argument("--symbol", action="append", default=[], required=True, help="Ticker symbol, repeatable")
    parser.add_argument("--start-date", required=True, help="Window start date (YYYY-MM-DD)")
    parser.add_argument("--end-date", required=True, help="Window end date (YYYY-MM-DD)")
    parser.add_argument("--etf-packet", action="append", default=[], help="SYMBOL=path to verified ETF packet, repeatable")
    parser.add_argument("--out", help="Optional output JSON path")
    args = parser.parse_args(argv)

    etf_packets: dict[str, Path] = {}
    for item in args.etf_packet:
        if "=" not in item:
            print(json.dumps({"status": "failed", "errors": [f"invalid --etf-packet {item!r}"]}))
            return 3
        sym, p = item.split("=", 1)
        etf_packets[sym.strip().upper()] = Path(p).expanduser().resolve()

    results: dict[str, Any] = {}
    has_mismatch = False
    for raw_sym in args.symbol:
        sym = raw_sym.strip().upper()
        if sym in etf_packets:
            pkt_path = etf_packets[sym]
            if not pkt_path.is_file():
                results[sym] = {"symbol": sym, "source": "history_integrity_gate", "status": "packet_missing", "matched": False}
                has_mismatch = True
                continue
            gate = evaluate_history_integrity(json.loads(pkt_path.read_text(encoding="utf-8-sig")))
            verified = bool(gate.get("packet_verified"))
            if not verified:
                has_mismatch = True
            results[sym] = {
                "symbol": sym,
                "source": "history_integrity_gate",
                "status": "matched" if verified else gate.get("detail_status"),
                "matched": verified,
                "packet_file": str(pkt_path),
            }
        elif sym.endswith((".SS", ".SZ")):
            rec = _reconcile_cn_stock(sym, args.start_date, args.end_date)
            if rec.get("matched") is False:
                has_mismatch = True
            results[sym] = rec
        else:
            results[sym] = _reconcile_provider_only(sym, args.start_date, args.end_date)

    all_matched = all(r.get("matched") is True for r in results.values())
    payload = {
        "schema_version": SCHEMA_VERSION,
        "status": "complete" if not has_mismatch else "mismatch_detected",
        "detail_status": "all_reconciled" if all_matched else ("mismatch_detected" if has_mismatch else "partial_official_reconciliation"),
        "decision_scope": DECISION_SCOPE,
        "generated_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "window": [args.start_date, args.end_date],
        "all_matched": all_matched,
        "results": results,
    }
    rendered = json.dumps(payload, ensure_ascii=False, indent=2)
    if args.out:
        out_path = Path(args.out).expanduser().resolve()
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(rendered, encoding="utf-8")
    print(rendered)
    return 2 if has_mismatch else 0


if __name__ == "__main__":
    raise SystemExit(main())
