#!/usr/bin/env python3
"""Versioned ledger of user-confirmed thesis conditions (P1-6).

Why this exists: red teams repeatedly stopped at "the user-confirmed condition
history is missing", because the conditions lived in prose or in a sidecar file
with no confirmation dates.  This ledger stores each confirmed condition set as a
version with its confirmation date and source locator, so a review can ask "what
was effective on date X" instead of re-asking the user.

Boundaries: only user-confirmed entries are appended; a confirmation date and a
source locator are mandatory and backdating is refused.  The ledger does not
evaluate conditions and does not decide that a thesis is safe.
"""

from __future__ import annotations

import argparse
import datetime
import json
import os
import re
import sys
from pathlib import Path
from typing import Any

SCHEMA_VERSION = "pia_thesis_ledger_v1"
DECISION_SCOPE = "advisory"
OPERATORS = {"lt", "lte", "gt", "gte", "eq", "qualitative"}
THRESHOLD_FREE_OPERATORS = {"eq", "qualitative"}
RESERVED_LOCATORS = ("example.com", "example.test", ".invalid", "localhost")


class LedgerError(RuntimeError):
    pass


def iso_date(value: Any, label: str) -> str:
    text = str(value or "").strip()
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", text):
        raise LedgerError(f"{label} must be an ISO date, got {value!r}")
    try:
        datetime.date.fromisoformat(text)
    except ValueError as exc:
        raise LedgerError(f"{label} is not a real date: {text}") from exc
    return text


def load_ledger(path: Path) -> dict[str, Any]:
    if not path.is_file():
        raise LedgerError(f"ledger not found: {path} (run 'init' first)")
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (UnicodeError, ValueError) as exc:
        raise LedgerError(f"ledger is not valid JSON: {exc}") from exc
    if not isinstance(payload, dict) or payload.get("schema_version") != SCHEMA_VERSION:
        raise LedgerError(f"ledger schema_version must be {SCHEMA_VERSION}")
    if not isinstance(payload.get("symbols"), dict):
        raise LedgerError("ledger.symbols must be an object")
    return payload


def write_ledger(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    rendered = json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")
    temporary = path.with_suffix(path.suffix + ".tmp")
    with temporary.open("wb") as stream:
        stream.write(rendered)
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(temporary, path)


def validate_conditions(raw: Any) -> list[dict[str, Any]]:
    if not isinstance(raw, list) or not raw:
        raise LedgerError("conditions must be a non-empty list")
    seen: set[str] = set()
    conditions: list[dict[str, Any]] = []
    for index, condition in enumerate(raw):
        prefix = f"conditions[{index}]"
        if not isinstance(condition, dict):
            raise LedgerError(f"{prefix} must be an object")
        condition_id = str(condition.get("id") or "").strip()
        if not condition_id:
            raise LedgerError(f"{prefix}.id is required")
        if condition_id in seen:
            raise LedgerError(f"{prefix}.id is duplicated: {condition_id}")
        seen.add(condition_id)
        metric = str(condition.get("metric") or "").strip()
        if not metric:
            raise LedgerError(f"{prefix}.metric is required")
        operator = str(condition.get("operator") or "").strip()
        if operator not in OPERATORS:
            raise LedgerError(f"{prefix}.operator must be one of {sorted(OPERATORS)}")
        if operator not in THRESHOLD_FREE_OPERATORS:
            threshold = condition.get("threshold")
            if isinstance(threshold, bool) or not isinstance(threshold, (int, float)):
                raise LedgerError(
                    f"{prefix}.threshold must be a number for operator {operator!r} "
                    "(use operator 'qualitative' for a rule that has no number)")
        due_raw = str(condition.get("due") or "").strip()
        if not due_raw:
            raise LedgerError(f"{prefix}.due is required (an ISO date or '持续')")
        due = due_raw
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", due_raw):
            due = iso_date(due_raw, f"{prefix}.due")
        channel = str(condition.get("channel") or "").strip()
        if not channel:
            raise LedgerError(f"{prefix}.channel is required (what must be watched)")
        entry = {"id": condition_id, "metric": metric, "operator": operator,
                 "period": condition.get("period"), "due": due, "channel": channel}
        if "threshold" in condition:
            entry["threshold"] = condition["threshold"]
        if condition.get("unit"):
            entry["unit"] = str(condition["unit"]).strip()
        if condition.get("note"):
            entry["note"] = str(condition["note"]).strip()
        if condition.get("next_catalyst_date") is not None:
            entry["next_catalyst_date"] = iso_date(
                condition["next_catalyst_date"], f"{prefix}.next_catalyst_date"
            )
        if condition.get("watch_entities") is not None:
            raw_entities = condition["watch_entities"]
            if not isinstance(raw_entities, list) or not raw_entities:
                raise LedgerError(f"{prefix}.watch_entities must be a non-empty list when provided")
            normalized_entities: list[dict[str, Any]] = []
            for e_idx, entity in enumerate(raw_entities):
                if isinstance(entity, str) and entity.strip():
                    normalized_entities.append({"symbol": entity.strip().upper(), "relation": "related"})
                elif isinstance(entity, dict) and str(entity.get("symbol") or "").strip():
                    item: dict[str, Any] = {
                        "symbol": str(entity["symbol"]).strip().upper(),
                        "relation": str(entity.get("relation") or "related").strip(),
                    }
                    if entity.get("transmission_mechanism"):
                        item["transmission_mechanism"] = str(entity["transmission_mechanism"]).strip()
                    normalized_entities.append(item)
                else:
                    raise LedgerError(f"{prefix}.watch_entities[{e_idx}] must specify a symbol")
            entry["watch_entities"] = normalized_entities
        conditions.append(entry)
    return conditions


def cmd_init(args: argparse.Namespace) -> tuple[int, dict[str, Any]]:
    path = Path(args.file).expanduser().resolve()
    if path.exists() and not args.force:
        raise LedgerError(f"{path} already exists; pass --force to reset it")
    write_ledger(path, {"schema_version": SCHEMA_VERSION, "decision_scope": DECISION_SCOPE,
                        "created_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
                        "symbols": {}})
    return 0, {"status": "complete", "detail_status": "ledger_initialized",
               "decision_scope": DECISION_SCOPE, "ledger": str(path)}


def cmd_append(args: argparse.Namespace) -> tuple[int, dict[str, Any]]:
    path = Path(args.file).expanduser().resolve()
    ledger = load_ledger(path)
    symbol = str(args.symbol or "").strip().upper()
    if not symbol:
        raise LedgerError("--symbol is required")
    confirmed_at = iso_date(args.confirmed_at, "--confirmed-at")
    locator = str(args.source_locator or "").strip()
    if not locator:
        raise LedgerError("--source-locator is required (where the user's confirmation lives)")
    if any(token in locator.lower() for token in RESERVED_LOCATORS):
        raise LedgerError("--source-locator must not be a reserved test locator")
    conditions_path = Path(args.conditions_file).expanduser().resolve()
    if not conditions_path.is_file():
        raise LedgerError(f"conditions file not found: {conditions_path}")
    try:
        raw_conditions = json.loads(conditions_path.read_text(encoding="utf-8"))
    except (UnicodeError, ValueError) as exc:
        raise LedgerError(f"conditions file is not valid JSON: {exc}") from exc
    if isinstance(raw_conditions, dict):
        raw_conditions = raw_conditions.get("conditions")
    conditions = validate_conditions(raw_conditions)

    entry = ledger["symbols"].setdefault(symbol, {"versions": []})
    versions = entry.setdefault("versions", [])
    if versions:
        latest = iso_date(versions[-1].get("confirmed_at"), "latest confirmed_at")
        if confirmed_at < latest:
            raise LedgerError(
                f"confirmed_at {confirmed_at} precedes the latest version ({latest}); "
                "backdating a confirmation is refused")
    version = len(versions) + 1
    record = {"version": version, "confirmed_at": confirmed_at, "source_locator": locator,
              "recorded_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
              "note": str(args.note or "").strip() or None, "conditions": conditions}
    versions.append(record)
    write_ledger(path, ledger)
    return 0, {"status": "complete", "detail_status": "version_appended",
               "decision_scope": DECISION_SCOPE, "ledger": str(path), "symbol": symbol,
               "version": version, "confirmed_at": confirmed_at,
               "condition_count": len(conditions),
               "condition_ids": [condition["id"] for condition in conditions]}


def effective_version(entry: dict[str, Any], as_of: str | None) -> dict[str, Any] | None:
    versions = entry.get("versions") or []
    if not versions:
        return None
    if as_of is None:
        return versions[-1]
    eligible = [version for version in versions
                if str(version.get("confirmed_at") or "") <= as_of]
    return eligible[-1] if eligible else None


def cmd_show(args: argparse.Namespace) -> tuple[int, dict[str, Any]]:
    path = Path(args.file).expanduser().resolve()
    ledger = load_ledger(path)
    symbol = str(args.symbol or "").strip().upper()
    entry = ledger["symbols"].get(symbol)
    if entry is None:
        return 2, {"status": "insufficient_data", "detail_status": "symbol_not_in_ledger",
                   "decision_scope": DECISION_SCOPE, "symbol": symbol}
    as_of = iso_date(args.as_of, "--as-of") if args.as_of else None
    version = effective_version(entry, as_of)
    if version is None:
        return 2, {"status": "insufficient_data", "detail_status": "no_version_effective",
                   "decision_scope": DECISION_SCOPE, "symbol": symbol, "as_of": as_of,
                   "version_count": len(entry.get("versions") or [])}
    return 0, {"status": "complete", "detail_status": "effective_version_found",
               "decision_scope": DECISION_SCOPE, "symbol": symbol, "as_of": as_of,
               "version": version["version"], "confirmed_at": version["confirmed_at"],
               "source_locator": version["source_locator"],
               "conditions": version["conditions"],
               "version_count": len(entry.get("versions") or [])}


def cmd_list(args: argparse.Namespace) -> tuple[int, dict[str, Any]]:
    path = Path(args.file).expanduser().resolve()
    ledger = load_ledger(path)
    rows = [{"symbol": symbol, "version_count": len(entry.get("versions") or []),
             "latest_confirmed_at": (entry.get("versions") or [{}])[-1].get("confirmed_at"),
             "condition_count": len((entry.get("versions") or [{}])[-1].get("conditions") or [])}
            for symbol, entry in sorted(ledger["symbols"].items())]
    return (0 if rows else 2), {
        "status": "complete" if rows else "insufficient_data",
        "detail_status": "symbols_listed" if rows else "ledger_empty",
        "decision_scope": DECISION_SCOPE, "ledger": str(path),
        "symbol_count": len(rows), "symbols": rows,
    }


def cmd_due(args: argparse.Namespace) -> tuple[int, dict[str, Any]]:
    path = Path(args.file).expanduser().resolve()
    ledger = load_ledger(path)
    as_of_str = iso_date(args.as_of, "--as-of") if args.as_of else datetime.date.today().isoformat()
    as_of_day = datetime.date.fromisoformat(as_of_str)
    lookahead = int(args.lookahead_days if args.lookahead_days is not None else 14)
    if lookahead < 0:
        raise LedgerError("--lookahead-days must be >= 0")
    horizon_day = as_of_day + datetime.timedelta(days=lookahead)
    target_symbol = str(args.symbol or "").strip().upper() or None
    due_items: list[dict[str, Any]] = []
    inspected_symbols = 0
    for symbol, entry in sorted(ledger["symbols"].items()):
        if target_symbol and symbol != target_symbol:
            continue
        version = effective_version(entry, as_of_str)
        if version is None:
            continue
        inspected_symbols += 1
        for cond in version.get("conditions") or []:
            triggers: list[tuple[str, str]] = []
            due_val = str(cond.get("due") or "")
            if re.fullmatch(r"\d{4}-\d{2}-\d{2}", due_val):
                triggers.append(("condition_due", due_val))
            cat_val = str(cond.get("next_catalyst_date") or "")
            if re.fullmatch(r"\d{4}-\d{2}-\d{2}", cat_val):
                triggers.append(("catalyst_due", cat_val))
            for kind, date_text in triggers:
                trigger_day = datetime.date.fromisoformat(date_text)
                if trigger_day <= horizon_day:
                    days_Delta = (trigger_day - as_of_day).days
                    due_items.append({
                        "symbol": symbol,
                        "version": version["version"],
                        "condition_id": cond["id"],
                        "metric": cond["metric"],
                        "channel": cond["channel"],
                        "trigger_kind": kind,
                        "target_date": date_text,
                        "days_until_due": days_Delta,
                        "due_state": "overdue" if days_Delta < 0 else "due_within_window",
                        "watch_entities": cond.get("watch_entities") or [],
                    })
    due_items.sort(key=lambda item: (item["target_date"], item["symbol"], item["condition_id"]))
    return 0, {
        "status": "complete",
        "detail_status": "due_conditions_scanned",
        "decision_scope": DECISION_SCOPE,
        "ledger": str(path),
        "as_of": as_of_str,
        "lookahead_days": lookahead,
        "horizon_date": horizon_day.isoformat(),
        "inspected_symbol_count": inspected_symbols,
        "due_count": len(due_items),
        "items": due_items,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="User-confirmed thesis condition ledger.")
    subparsers = parser.add_subparsers(dest="command", required=True)
    init = subparsers.add_parser("init", help="Create an empty ledger.")
    init.add_argument("--file", required=True)
    init.add_argument("--force", action="store_true")
    append = subparsers.add_parser("append", help="Append a confirmed condition version.")
    append.add_argument("--file", required=True)
    append.add_argument("--symbol", required=True)
    append.add_argument("--confirmed-at", required=True)
    append.add_argument("--source-locator", required=True)
    append.add_argument("--conditions-file", required=True)
    append.add_argument("--note")
    show = subparsers.add_parser("show", help="Show the version effective at a date.")
    show.add_argument("--file", required=True)
    show.add_argument("--symbol", required=True)
    show.add_argument("--as-of")
    listing = subparsers.add_parser("list", help="List symbols and version counts.")
    listing.add_argument("--file", required=True)
    due = subparsers.add_parser("due", help="Scan conditions or catalysts due within lookahead days.")
    due.add_argument("--file", required=True)
    due.add_argument("--as-of")
    due.add_argument("--lookahead-days", type=int, default=14)
    due.add_argument("--symbol")

    args = parser.parse_args(argv)
    handler = {"init": cmd_init, "append": cmd_append, "show": cmd_show, "list": cmd_list, "due": cmd_due}[args.command]
    try:
        code, payload = handler(args)
    except LedgerError as exc:
        print(json.dumps({"status": "failed", "detail_status": "ledger_input_invalid",
                          "decision_scope": DECISION_SCOPE, "errors": [str(exc)]},
                         ensure_ascii=False, indent=2))
        return 3
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
