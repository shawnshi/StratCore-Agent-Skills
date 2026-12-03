"""Build free point-in-time annual fundamental snapshots from SEC EDGAR."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
from datetime import date, datetime, timedelta, timezone
from typing import Any

import requests

SCHEMA_VERSION = "pia_sec_edgar_fundamentals_v1"
TICKER_MAP_URL = "https://www.sec.gov/files/company_tickers.json"
COMPANYFACTS_URL = "https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json"
RESERVED_EMAIL_DOMAINS = {
    "example.com",
    "example.net",
    "example.org",
    "example.test",
    "localhost",
}
EMAIL_PATTERN = re.compile(r"[A-Z0-9._%+-]+@([A-Z0-9.-]+)", re.IGNORECASE)
ANNUAL_FORMS = {"10-K", "10-K/A", "20-F", "20-F/A", "40-F", "40-F/A"}
INSTANT_FORMS = ANNUAL_FORMS | {"10-Q", "10-Q/A", "6-K", "6-K/A"}
TAXONOMIES = ("us-gaap", "ifrs-full")

TAG_CANDIDATES = {
    "diluted_eps": (
        "EarningsPerShareDiluted",
        "EarningsPerShareBasicAndDiluted",
        "IncomeLossFromContinuingOperationsPerDilutedShare",
        "DilutedEarningsLossPerShare",
    ),
    "net_income": (
        "NetIncomeLoss",
        "NetIncomeLossAttributableToParent",
        "ProfitLoss",
        "NetIncomeLossAvailableToCommonStockholdersBasic",
        "ProfitLossAttributableToOwnersOfParent",
    ),
    "stockholders_equity": (
        "StockholdersEquity",
        "StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest",
        "StockholdersEquityAttributableToParent",
        "EquityAttributableToOwnersOfParent",
        "Equity",
    ),
    "operating_cash_flow": (
        "NetCashProvidedByUsedInOperatingActivities",
        "NetCashProvidedByUsedInOperatingActivitiesContinuingOperations",
        "CashFlowsFromUsedInOperatingActivities",
    ),
    "diluted_shares": (
        "WeightedAverageNumberOfDilutedSharesOutstanding",
        "WeightedAverageNumberOfSharesOutstandingDiluted",
        "AdjustedWeightedAverageShares",
        "WeightedAverageNumberOfSharesOutstandingBasic",
    ),
}
SUPPLEMENTAL_TAG_CANDIDATES = {
    "revenue": (
        "RevenueFromContractWithCustomerExcludingAssessedTax",
        "Revenues",
        "SalesRevenueNet",
        "SalesRevenueGoodsNet",
        "Revenue",
    ),
    "capital_expenditure": (
        "PaymentsToAcquirePropertyPlantAndEquipment",
        "PaymentsToAcquireProductiveAssets",
        "PurchaseOfPropertyPlantAndEquipmentClassifiedAsInvestingActivities",
    ),
    "share_based_compensation": (
        "ShareBasedCompensation",
        "AllocatedShareBasedCompensationExpense",
        "ExpenseFromSharebasedPaymentTransactionsInWhichGoodsOrServicesReceivedDidNotQualifyForRecognitionAsAssets",
    ),
    "basic_shares": (
        "WeightedAverageNumberOfSharesOutstandingBasic",
        "WeightedAverageShares",
    ),
}
PREFERRED_UNITS = {
    "diluted_eps": ("USD/shares", "USD / shares"),
    "net_income": ("USD",),
    "stockholders_equity": ("USD",),
    "operating_cash_flow": ("USD",),
    "diluted_shares": ("shares",),
    "revenue": ("USD",),
    "capital_expenditure": ("USD",),
    "share_based_compensation": ("USD",),
    "basic_shares": ("shares",),
}


def parse_as_of(value: str) -> date | datetime:
    """Preserve date-only cutoffs; datetimes require conservative filed-date filtering."""
    rendered = value.strip()
    try:
        if "T" in rendered:
            parsed = datetime.fromisoformat(rendered.replace("Z", "+00:00"))
            if parsed.tzinfo is None or parsed.utcoffset() is None:
                raise ValueError("datetime must include a timezone")
            return parsed.astimezone(timezone.utc)
        parsed_date = date.fromisoformat(rendered)
    except ValueError as exc:
        raise ValueError("--as-of must be an ISO date or timezone-aware datetime") from exc
    return parsed_date


def _filed_cutoff(as_of: date | datetime) -> date:
    if isinstance(as_of, datetime):
        if as_of.tzinfo is None or as_of.utcoffset() is None:
            raise ValueError("as_of datetime must include a timezone")
        # companyfacts has no accepted timestamp: never assume same-day availability.
        return as_of.astimezone(timezone.utc).date() - timedelta(days=1)
    return as_of


def _validate_as_of(as_of: date | datetime, now: datetime) -> None:
    if isinstance(as_of, datetime):
        if as_of.tzinfo is None or as_of.utcoffset() is None:
            raise ValueError("as_of datetime must include a timezone")
        future = as_of > now
    else:
        future = as_of > now.date()
    if future:
        raise ValueError("--as-of cannot be in the future")


def validate_user_agent(value: str | None) -> str:
    rendered = str(value or "").strip()
    match = EMAIL_PATTERN.search(rendered)
    if not rendered or match is None:
        raise ValueError("PIA_SEC_USER_AGENT must contain a real contact email")
    domain = match.group(1).lower().rstrip(".")
    if domain in RESERVED_EMAIL_DOMAINS or domain.endswith((".test", ".invalid")):
        raise ValueError("PIA_SEC_USER_AGENT must not use a test email domain")
    return rendered


def _parse_date(value: Any) -> date | None:
    if not isinstance(value, str):
        return None
    try:
        return date.fromisoformat(value[:10])
    except ValueError:
        return None


def _unit_lists(concept: dict[str, Any], preferred: tuple[str, ...]) -> list[tuple[str, list[Any]]]:
    units = concept.get("units")
    if not isinstance(units, dict):
        return []
    ordered = [unit for unit in preferred if isinstance(units.get(unit), list)]
    ordered.extend(unit for unit, facts in units.items() if unit not in ordered and isinstance(facts, list))
    return [(unit, units[unit]) for unit in ordered]


def _fact_payload(tag: str, unit: str, fact: dict[str, Any]) -> dict[str, Any]:
    return {
        "concept": tag,
        "unit": unit,
        "value": fact.get("val"),
        "period_start": fact.get("start"),
        "period_end": fact.get("end"),
        "filed": fact.get("filed"),
        "form": fact.get("form"),
        "accession": fact.get("accn"),
    }


def _merged_concepts(facts_root: Any, us_gaap_override: dict[str, Any] | None = None) -> dict[str, dict[str, Any]]:
    if us_gaap_override is not None:
        return us_gaap_override
    if not isinstance(facts_root, dict):
        return {}
    merged: dict[str, dict[str, Any]] = {}
    for taxonomy in reversed(TAXONOMIES):
        ns = facts_root.get(taxonomy)
        if isinstance(ns, dict):
            for tag, concept in ns.items():
                if isinstance(concept, dict):
                    merged[tag] = concept
    return merged


def _latest_annual_fact(
    us_gaap: dict[str, Any],
    candidates: tuple[str, ...],
    preferred_units: tuple[str, ...],
    as_of: date | datetime,
    *,
    target_period_end: str | None = None,
) -> dict[str, Any] | None:
    cutoff = _filed_cutoff(as_of)
    pooled: list[tuple[date, date, int, int, str, str, dict[str, Any]]] = []
    for tag_rank, tag in enumerate(candidates):
        concept = us_gaap.get(tag)
        if not isinstance(concept, dict):
            continue
        for unit_rank, (unit, facts) in enumerate(_unit_lists(concept, preferred_units)):
            for raw in facts:
                if not isinstance(raw, dict) or raw.get("val") is None:
                    continue
                if any(k in raw for k in ("segment", "dimensions")):
                    continue
                start = _parse_date(raw.get("start"))
                end = _parse_date(raw.get("end"))
                filed = _parse_date(raw.get("filed"))
                if start is None or end is None or filed is None or filed > cutoff:
                    continue
                if raw.get("form") not in ANNUAL_FORMS:
                    continue
                if not 250 <= (end - start).days <= 430:
                    continue
                if target_period_end is not None and raw.get("end") != target_period_end:
                    continue
                pooled.append((end, filed, -tag_rank, -unit_rank, tag, unit, raw))
    if not pooled:
        return None
    _, _, _, _, tag, unit, fact = max(pooled, key=lambda item: (item[0], item[1], item[2], item[3]))
    return _fact_payload(tag, unit, fact)


def _latest_instant_fact(
    us_gaap: dict[str, Any],
    candidates: tuple[str, ...],
    preferred_units: tuple[str, ...],
    as_of: date | datetime,
    *,
    forms: set[str] | None = None,
    target_period_end: str | None = None,
) -> dict[str, Any] | None:
    cutoff = _filed_cutoff(as_of)
    allowed_forms = forms if forms is not None else INSTANT_FORMS
    pooled: list[tuple[date, date, int, int, str, str, dict[str, Any]]] = []
    for tag_rank, tag in enumerate(candidates):
        concept = us_gaap.get(tag)
        if not isinstance(concept, dict):
            continue
        for unit_rank, (unit, facts) in enumerate(_unit_lists(concept, preferred_units)):
            for raw in facts:
                if not isinstance(raw, dict) or raw.get("val") is None or raw.get("start"):
                    continue
                if any(k in raw for k in ("segment", "dimensions")):
                    continue
                end = _parse_date(raw.get("end"))
                filed = _parse_date(raw.get("filed"))
                if end is None or filed is None or filed > cutoff:
                    continue
                if raw.get("form") not in allowed_forms:
                    continue
                if target_period_end is not None and raw.get("end") != target_period_end:
                    continue
                pooled.append((end, filed, -tag_rank, -unit_rank, tag, unit, raw))
    if not pooled:
        return None
    _, _, _, _, tag, unit, fact = max(pooled, key=lambda item: (item[0], item[1], item[2], item[3]))
    return _fact_payload(tag, unit, fact)


def extract_company_snapshot(
    companyfacts: dict[str, Any],
    *,
    symbol: str,
    as_of: date | datetime,
    source_locator: str,
    content_sha256: str,
    retrieved_at: datetime,
) -> dict[str, Any]:
    _validate_as_of(as_of, datetime.now(timezone.utc))
    facts_root = companyfacts.get("facts")
    concepts = _merged_concepts(facts_root)
    selected: dict[str, Any] = {}
    for name in ("diluted_eps", "net_income", "operating_cash_flow", "diluted_shares"):
        selected[name] = _latest_annual_fact(
            concepts,
            TAG_CANDIDATES[name],
            PREFERRED_UNITS[name],
            as_of,
        )
    annual_end = (
        selected["net_income"].get("period_end")
        if isinstance(selected.get("net_income"), dict)
        else None
    )
    aligned_equity = (
        _latest_instant_fact(
            concepts,
            TAG_CANDIDATES["stockholders_equity"],
            PREFERRED_UNITS["stockholders_equity"],
            as_of,
            forms=ANNUAL_FORMS,
            target_period_end=annual_end,
        )
        if annual_end
        else None
    )
    latest_any_equity = _latest_instant_fact(
        concepts,
        TAG_CANDIDATES["stockholders_equity"],
        PREFERRED_UNITS["stockholders_equity"],
        as_of,
    )
    selected["stockholders_equity"] = aligned_equity if aligned_equity is not None else latest_any_equity

    supplemental: dict[str, Any] = {}
    for name, tags in SUPPLEMENTAL_TAG_CANDIDATES.items():
        fact = _latest_annual_fact(
            concepts,
            tags,
            PREFERRED_UNITS[name],
            as_of,
            target_period_end=annual_end,
        ) or _latest_annual_fact(concepts, tags, PREFERRED_UNITS[name], as_of)
        if fact is not None:
            supplemental[name] = fact
    if latest_any_equity is not None:
        supplemental["latest_instant_equity"] = latest_any_equity
    missing = sorted(
        name
        for name, fact in selected.items()
        if not isinstance(fact, dict)
        or isinstance(fact.get("value"), bool)
        or not isinstance(fact.get("value"), (int, float))
        or not math.isfinite(float(fact["value"]))
    )
    derived: dict[str, float] = {}
    derived_units: dict[str, str] = {}
    unavailable: dict[str, str] = {}
    for metric, numerator_name, denominator_name in (
        ("net_income_to_period_end_equity", "net_income", "stockholders_equity"),
        ("operating_cash_flow_per_diluted_share", "operating_cash_flow", "diluted_shares"),
    ):
        if numerator_name in missing or denominator_name in missing:
            unavailable[metric] = "required_facts_missing_or_nonfinite"
            continue
        numerator = selected[numerator_name]
        denominator = selected[denominator_name]
        currency = numerator["unit"]
        equity_ratio = denominator_name == "stockholders_equity"
        if not re.fullmatch(r"[A-Z]{3}", currency) or denominator["unit"] != (currency if equity_ratio else "shares"):
            unavailable[metric] = "incompatible_units_or_currency"
            continue
        aligned = numerator["period_end"] == denominator["period_end"]
        if equity_ratio:
            aligned = aligned and denominator["form"] in ANNUAL_FORMS
        else:
            aligned = aligned and numerator["period_start"] == denominator["period_start"]
        if not aligned:
            unavailable[metric] = "incompatible_accounting_periods"
            continue
        if denominator["value"] <= 0:
            unavailable[metric] = "denominator_must_be_positive"
            continue
        value = float(numerator["value"]) / float(denominator["value"])
        if not math.isfinite(value):
            unavailable[metric] = "derived_value_nonfinite"
            continue
        derived[metric] = value
        derived_units[metric] = "ratio" if equity_ratio else f"{currency}/shares"

    supplemental_derived: dict[str, float] = {}
    ocf_fact = selected.get("operating_cash_flow")
    capex_fact = supplemental.get("capital_expenditure")
    sbc_fact = supplemental.get("share_based_compensation")
    if (
        isinstance(ocf_fact, dict)
        and isinstance(capex_fact, dict)
        and ocf_fact.get("period_end") == capex_fact.get("period_end")
        and ocf_fact.get("unit") == capex_fact.get("unit")
        and isinstance(ocf_fact.get("value"), (int, float))
        and isinstance(capex_fact.get("value"), (int, float))
    ):
        fcf = float(ocf_fact["value"]) - abs(float(capex_fact["value"]))
        if math.isfinite(fcf):
            supplemental_derived["free_cash_flow"] = fcf
            if (
                isinstance(sbc_fact, dict)
                and sbc_fact.get("period_end") == ocf_fact.get("period_end")
                and sbc_fact.get("unit") == ocf_fact.get("unit")
                and isinstance(sbc_fact.get("value"), (int, float))
            ):
                sbc_fcf = fcf - float(sbc_fact["value"])
                if math.isfinite(sbc_fcf):
                    supplemental_derived["sbc_adjusted_fcf"] = sbc_fcf

    shares_fact = selected.get("diluted_shares")
    diluted_basis = (
        "basic_fallback"
        if isinstance(shares_fact, dict) and shares_fact.get("concept") == "WeightedAverageNumberOfSharesOutstandingBasic"
        else "diluted"
    )
    complete = not missing and not unavailable
    return {
        "symbol": symbol,
        "cik": str(companyfacts.get("cik") or "").zfill(10),
        "entity_name": companyfacts.get("entityName"),
        "status": "complete" if complete else "insufficient_evidence",
        "detail_status": (
            "point_in_time_annual_snapshot_complete" if complete
            else "required_annual_facts_missing" if missing
            else "derived_metrics_unavailable"
        ),
        "as_of": as_of.isoformat(),
        "availability_granularity": (
            "filed_date_before_cutoff_day" if isinstance(as_of, datetime) else "filed_date"
        ),
        "cutoff_day_complete": False,
        "diluted_shares_basis": diluted_basis,
        "facts": selected,
        "supplemental_facts": supplemental,
        "derived": derived,
        "supplemental_derived": supplemental_derived,
        "derived_units": derived_units,
        "unavailable_derivations": unavailable,
        "missing_facts": missing,
        "evidence": {
            "source_provider": "SEC EDGAR companyfacts",
            "source_locator": source_locator,
            "retrieved_at": retrieved_at.isoformat(),
            "content_sha256": content_sha256,
        },
        "limitations": [
            "Date-only cutoffs include available filings through that filed date; today's retrieval is not an end-of-day completeness claim.",
            "Datetime cutoffs exclude all filings on the cutoff UTC date because companyfacts provides no accepted timestamps.",
            "The equity ratio uses aligned annual period-end equity, not average-equity ROE; raw facts remain available when derivations cannot be aligned.",
            "SEC companyfacts does not establish historical index membership or delisting returns.",
            "No price is fetched; P/E and cash-flow yield require a separately time-bound price source.",
        ],
    }


def fetch_json(session: requests.Session, url: str, *, user_agent: str, timeout: float) -> tuple[dict[str, Any], str]:
    response = session.get(url, headers={"User-Agent": user_agent}, timeout=timeout)
    response.raise_for_status()
    payload = response.json()
    if not isinstance(payload, dict):
        raise ValueError(f"SEC response is not a JSON object: {url}")
    return payload, hashlib.sha256(response.content).hexdigest()


def _build_report(
    symbols: list[str],
    *,
    as_of: date | datetime,
    user_agent: str,
    timeout: float = 30.0,
    session=None,
    decision_scope: str = "advisory",
) -> dict[str, Any]:
    if decision_scope not in ("research_only", "advisory", "actionable"):
        decision_scope = "research_only"
    _validate_as_of(as_of, datetime.now(timezone.utc))
    normalized = [symbol.strip().upper().replace(".", "-") for symbol in symbols]
    if not normalized or any(not symbol for symbol in normalized) or len(normalized) != len(set(normalized)):
        raise ValueError("symbols must be non-empty and unique")
    active_session = session or requests.Session()
    retrieved_at = datetime.now(timezone.utc)
    ticker_map, ticker_map_sha = fetch_json(
        active_session,
        TICKER_MAP_URL,
        user_agent=user_agent,
        timeout=timeout,
    )
    by_symbol = {
        str(item.get("ticker") or "").upper(): str(item.get("cik_str") or "")
        for item in ticker_map.values()
        if isinstance(item, dict)
    }
    results = []
    for symbol in normalized:
        cik = by_symbol.get(symbol)
        if not cik:
            results.append({
                "symbol": symbol,
                "status": "insufficient_evidence",
                "detail_status": "sec_cik_not_found",
                "missing_facts": list(TAG_CANDIDATES),
            })
            continue
        locator = COMPANYFACTS_URL.format(cik=cik.zfill(10))
        payload, content_sha = fetch_json(
            active_session,
            locator,
            user_agent=user_agent,
            timeout=timeout,
        )
        results.append(
            extract_company_snapshot(
                payload,
                symbol=symbol,
                as_of=as_of,
                source_locator=locator,
                content_sha256=content_sha,
                retrieved_at=retrieved_at,
            )
        )
    complete = all(result.get("status") == "complete" for result in results)
    return {
        "schema_version": SCHEMA_VERSION,
        "status": "complete" if complete else "insufficient_evidence",
        "detail_status": "all_snapshots_complete" if complete else "one_or_more_snapshots_incomplete",
        "decision_scope": decision_scope,
        "data_access_mode": "free_public",
        "as_of": as_of.isoformat(),
        "retrieved_at": retrieved_at.isoformat(),
        "ticker_map_evidence": {
            "source_locator": TICKER_MAP_URL,
            "content_sha256": ticker_map_sha,
        },
        "results": results,
        "errors": [],
    }


def build_report(
    symbols: list[str], *, as_of: date | datetime, user_agent: str,
    timeout: float = 30.0, session: requests.Session | None = None,
    decision_scope: str = "advisory", artifact_dir=None,
) -> dict[str, Any]:
    """Optional raw-byte capture; legacy no-directory report contract is unchanged."""
    from pia_fact_prepare import native_spec, no_links, render, store
    from source_timing_contract import verify_source_capture

    active = session if session is not None else requests.Session()
    captures = {}
    root = no_links(artifact_dir).resolve() if artifact_dir is not None else None

    class CaptureSession:
        def get(self, url, **kwargs):
            response = active.get(url, **kwargs)
            response.raise_for_status()
            raw = response.content
            if root is None:
                raise ValueError('capture directory required')
            digest = hashlib.sha256(raw).hexdigest()
            path = store(root / 'raw' / (digest + '.json'), raw)
            now = datetime.now(timezone.utc).isoformat()
            receipt = verify_source_capture(path, source_locator=url,
                                            availability_observed_at=now, retrieved_at=now)
            receipt['raw_artifact'] = path.relative_to(root).as_posix()
            receipt['source_provider'] = 'SEC EDGAR'
            captures[url] = receipt
            return response

    try:
        report = _build_report(symbols, as_of=as_of, user_agent=user_agent, timeout=timeout,
                               session=CaptureSession() if root is not None else active,
                               decision_scope=decision_scope)
        if root is not None:
            specs = []
            for snapshot in report['results']:
                if 'evidence' not in snapshot:
                    continue
                receipt = captures[snapshot['evidence']['source_locator']]
                snapshot['evidence']['source_capture_receipt'] = receipt
                snapshot['evidence']['retrieved_at'] = receipt['retrieved_at']
                raw = (root / receipt['raw_artifact']).read_bytes()
                specs.append(native_spec(snapshot, captures[TICKER_MAP_URL], receipt, raw))
            data = {'projections': specs, 'pdfs': []}
            raw = render(data)
            path = store(root / ('fact-input-' + hashlib.sha256(raw).hexdigest() + '.json'), raw)
            report['retrieved_at'] = max(r['retrieved_at'] for r in captures.values())
            report['fact_prepare_input'] = str(path)
            report['evidence_root'] = str(root)
            report['ticker_map_evidence']['source_capture_receipt'] = captures[TICKER_MAP_URL]
        return report
    finally:
        if session is None:
            active.close()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("symbols", nargs="+")
    parser.add_argument("--as-of", required=True)
    parser.add_argument("--user-agent", help="Defaults to PIA_SEC_USER_AGENT.")
    parser.add_argument("--timeout", type=float, default=30.0)
    parser.add_argument("--artifact-dir", help="Explicit directory for immutable original SEC response bytes.")
    parser.add_argument(
        "--decision-scope",
        choices=("research_only", "advisory", "actionable"),
        default="advisory",
    )
    args = parser.parse_args()
    try:
        user_agent = validate_user_agent(args.user_agent or os.environ.get("PIA_SEC_USER_AGENT"))
        as_of = parse_as_of(args.as_of)
        _validate_as_of(as_of, datetime.now(timezone.utc))
        if not 1 <= args.timeout <= 120:
            raise ValueError("--timeout must be between 1 and 120 seconds")
        report = build_report(
            args.symbols,
            as_of=as_of,
            user_agent=user_agent,
            timeout=args.timeout,
            decision_scope=args.decision_scope,
            artifact_dir=args.artifact_dir,
        )
    except (OSError, ValueError, requests.RequestException, json.JSONDecodeError) as exc:
        report = {
            "schema_version": SCHEMA_VERSION,
            "status": "invalid_input",
            "detail_status": "sec_edgar_snapshot_failed",
            "decision_scope": args.decision_scope,
            "errors": [str(exc)],
        }
    print(json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True))
    return 0 if report["status"] == "complete" else 2


if __name__ == "__main__":
    raise SystemExit(main())
