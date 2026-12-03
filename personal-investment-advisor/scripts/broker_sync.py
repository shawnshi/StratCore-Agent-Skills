"""Atomically import broker rows with explicit market and asset identity.

Every CSV row must provide symbol, quantity, avg_cost, currency, market, and
asset_type. Legacy market_type values are ignored and cannot satisfy identity.
"""

import argparse
import copy
import csv
import json
import math
import os
import tempfile
from pathlib import Path

from portfolio_loader import validate_portfolio_payload


def resolve_positions_file(path: str | None) -> Path:
    configured = path or os.environ.get("PIA_POSITIONS_FILE")
    if not configured:
        raise ValueError("positions file is required; pass --positions-file or set PIA_POSITIONS_FILE")
    return Path(configured).expanduser()

def load_json(path):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def save_json(path, data):
    destination = Path(path)
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{destination.name}.",
        suffix=".tmp",
        dir=str(destination.parent),
        text=True,
    )
    temporary = Path(temporary_name)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(json.dumps(data, ensure_ascii=False, indent=2) + "\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, destination)
    finally:
        try:
            temporary.unlink(missing_ok=True)
        except OSError:
            pass


def normalize_symbol(symbol: str) -> str:
    return (symbol or "").strip().upper()


def _required_text(row: dict, field: str, row_number: int) -> str:
    value = str(row.get(field) or "").strip()
    if not value:
        raise ValueError(f"broker row {row_number}: missing required field {field}")
    return value


def _required_number(
    row: dict, field: str, row_number: int, *, minimum: float = 0.0
) -> float:
    raw = row.get(field)
    if raw in (None, ""):
        raise ValueError(f"broker row {row_number}: missing required field {field}")
    try:
        value = float(raw)
    except (TypeError, ValueError) as exc:
        raise ValueError(
            f"broker row {row_number}: {field} must be numeric"
        ) from exc
    if not math.isfinite(value) or value < minimum:
        raise ValueError(
            f"broker row {row_number}: {field} must be finite and >= {minimum}"
        )
    return value


def _apply_quantity_semantics(position: dict, quantity: float) -> None:
    if quantity == 0:
        position["current_weight"] = 0.0
        position.pop("target_weight", None)
        position.pop("max_weight", None)
    else:
        position.pop("current_weight", None)


CSV_HEADER_ALIASES = {
    "证券代码": "symbol", "股票代码": "symbol", "代码": "symbol", "ticker": "symbol",
    "持仓数量": "quantity", "证券数量": "quantity", "股票余额": "quantity", "当前持仓": "quantity", "shares": "quantity",
    "成本价": "avg_cost", "买入均价": "avg_cost", "参考成本价": "avg_cost", "cost": "avg_cost",
    "币种": "currency", "交易币种": "currency",
    "市场": "market", "交易市场": "market",
    "资产类型": "asset_type", "证券类别": "asset_type",
    "证券名称": "name", "股票名称": "name",
}

MARKET_ALIASES = {
    "沪A": "CN", "深A": "CN", "京A": "CN", "A股": "CN", "沪市": "CN", "深市": "CN", "北交所": "CN",
    "港股": "HK", "港股通": "HK", "深港通": "HK", "沪港通": "HK",
    "美股": "US",
}

CURRENCY_ALIASES = {"人民币": "CNY", "港币": "HKD", "港元": "HKD", "美元": "USD"}


def _canonicalize_broker_row(raw_row: dict) -> dict:
    from instrument_gate import _normalize_cn, _normalize_hk
    mapped = {}
    for k, v in raw_row.items():
        if k is None:
            continue
        clean_k = k.strip()
        target_k = CSV_HEADER_ALIASES.get(clean_k, CSV_HEADER_ALIASES.get(clean_k.lower(), clean_k))
        if target_k not in mapped or not str(mapped[target_k] or "").strip():
            mapped[target_k] = v
    raw_mkt = str(mapped.get("market") or "").strip()
    if raw_mkt in MARKET_ALIASES:
        mapped["market"] = MARKET_ALIASES[raw_mkt]
    raw_ccy = str(mapped.get("currency") or "").strip()
    if raw_ccy in CURRENCY_ALIASES:
        mapped["currency"] = CURRENCY_ALIASES[raw_ccy]
    sym = str(mapped.get("symbol") or "").strip().upper()
    mkt = str(mapped.get("market") or "").strip().upper()
    if sym and mkt == "CN" and "." not in sym:
        norm = _normalize_cn(sym)
        if norm:
            mapped["symbol"] = norm
    elif sym and mkt == "HK" and not sym.endswith(".HK"):
        norm = _normalize_hk(sym)
        if norm:
            mapped["symbol"] = norm
    return mapped


def _stage_broker_rows(csv_path: str, positions: list[dict]) -> None:
    pos_map = {}
    for position in positions:
        symbol = normalize_symbol(position.get("symbol"))
        if not symbol:
            raise ValueError("positions file contains a position without symbol")
        if symbol in pos_map:
            raise ValueError(f"positions file contains duplicate symbol {symbol}")
        pos_map[symbol] = position

    seen = set()
    with open(csv_path, "r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        if not reader.fieldnames:
            raise ValueError("broker CSV must contain a header row")
        for row_number, raw_row in enumerate(reader, start=2):
            row = _canonicalize_broker_row(raw_row)
            symbol = normalize_symbol(_required_text(row, "symbol", row_number))
            if symbol in seen:
                raise ValueError(f"broker row {row_number}: duplicate symbol {symbol}")
            seen.add(symbol)

            staged = {
                "symbol": symbol,
                "quantity": _required_number(row, "quantity", row_number),
                "avg_cost": _required_number(row, "avg_cost", row_number),
                "currency": _required_text(row, "currency", row_number).upper(),
                "market": _required_text(row, "market", row_number).upper(),
                "asset_type": _required_text(
                    row, "asset_type", row_number
                ).lower(),
            }
            for optional_field in ("name", "opened_at", "thesis"):
                value = str(row.get(optional_field) or "").strip()
                if value:
                    staged[optional_field] = value

            if symbol in pos_map:
                pos_map[symbol].update(staged)
                _apply_quantity_semantics(pos_map[symbol], staged["quantity"])
            else:
                _apply_quantity_semantics(staged, staged["quantity"])
                positions.append(staged)
                pos_map[symbol] = staged


def sync_broker_data(
    csv_path: str = None,
    positions_file: str = None,
    cash_cny: float = None,
    cash_usd: float = None,
    cash_hkd: float = None,
    *,
    init_base_currency: str | None = None,
    remove_symbols: list[str] | None = None,
    exchange_rates: dict[str, float] | None = None,
):
    pos_file = resolve_positions_file(positions_file)
    if init_base_currency and not pos_file.exists():
        pos_file.parent.mkdir(parents=True, exist_ok=True)
        data = {"base_currency": init_base_currency.strip().upper(), "positions": []}
    else:
        data = copy.deepcopy(load_json(pos_file))
    positions = data.get("positions")
    if not isinstance(positions, list):
        raise ValueError("positions file must contain a positions list")
    has_action = bool(
        csv_path
        or cash_cny is not None
        or cash_usd is not None
        or cash_hkd is not None
        or init_base_currency
        or remove_symbols
        or exchange_rates
    )
    if not has_action:
        raise ValueError("no broker CSV, init, removal, fx-rate, or cash update was supplied")

    if exchange_rates:
        rates_map = data.setdefault("exchange_rates", {})
        if not isinstance(rates_map, dict):
            raise ValueError("exchange_rates in positions file must be an object")
        for ccy, rate in exchange_rates.items():
            rates_map[str(ccy).strip().upper()] = float(rate)

    if csv_path:
        _stage_broker_rows(csv_path, positions)

    if remove_symbols:
        to_remove = {normalize_symbol(s) for s in remove_symbols if str(s or "").strip()}
        positions = [p for p in positions if normalize_symbol(p.get("symbol")) not in to_remove]

    pos_map = {normalize_symbol(position.get("symbol")): position for position in positions}
    if cash_cny is not None:
        _update_cash(positions, pos_map, "CASH_CNY", "人民币现金", cash_cny, "CNY")
    if cash_usd is not None:
        _update_cash(positions, pos_map, "CASH_USD", "美元现金", cash_usd, "USD")
    if cash_hkd is not None:
        _update_cash(positions, pos_map, "CASH_HKD", "港币现金", cash_hkd, "HKD")

    data["positions"] = positions
    validation_errors = validate_portfolio_payload(data)
    if validation_errors:
        raise ValueError(
            "broker update violates portfolio contract: "
            + "; ".join(validation_errors)
        )
    save_json(pos_file, data)
    print(f"Sync complete. Updated {pos_file}")
    return data


def _update_cash(positions, pos_map, symbol, name, amount, currency):
    try:
        amount = float(amount)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{symbol} amount must be numeric") from exc
    if not math.isfinite(amount) or amount < 0:
        raise ValueError(f"{symbol} amount must be finite and non-negative")
    if symbol in pos_map:
        pos_map[symbol]["quantity"] = amount
        pos_map[symbol]["market"] = "CASH"
        pos_map[symbol]["asset_type"] = "cash"
        _apply_quantity_semantics(pos_map[symbol], amount)
    else:
        staged = {
            "symbol": symbol,
            "name": name,
            "quantity": amount,
            "avg_cost": 1.0,
            "currency": currency,
            "market": "CASH",
            "asset_type": "cash",
        }
        _apply_quantity_semantics(staged, amount)
        positions.append(staged)

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Sync portfolio with broker CSV or cash balances")
    parser.add_argument("--csv", help="Path to broker statement CSV")
    parser.add_argument("--cash-cny", type=float, help="Update CNY cash balance")
    parser.add_argument("--cash-usd", type=float, help="Update USD cash balance")
    parser.add_argument("--cash-hkd", type=float, help="Update HKD cash balance")
    parser.add_argument("--init", dest="init_base_currency", help="Initialize new positions file with base currency (e.g. CNY)")
    parser.add_argument("--remove", action="append", default=[], help="Remove closed symbol(s) completely")
    parser.add_argument("--fx-rate", action="append", default=[], help="CURRENCY=RATE in base currency (repeatable, e.g. HKD=0.92)")
    parser.add_argument("--positions-file", help="Positions JSON path; alternatively set PIA_POSITIONS_FILE")
    args = parser.parse_args()
    fx_map = {}
    for item in args.fx_rate:
        ccy, sep, raw_rate = item.partition("=")
        if not sep or not ccy.strip() or not raw_rate.strip():
            parser.error(f"--fx-rate expects CURRENCY=RATE, got {item!r}")
        fx_map[ccy.strip().upper()] = float(raw_rate)
    
    try:
        sync_broker_data(
            args.csv,
            args.positions_file,
            args.cash_cny,
            args.cash_usd,
            args.cash_hkd,
            init_base_currency=args.init_base_currency,
            remove_symbols=args.remove,
            exchange_rates=fx_map or None,
        )
    except ValueError as exc:
        parser.error(str(exc))
