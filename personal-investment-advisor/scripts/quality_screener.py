import argparse
import json
import os
import sys
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import quote

import numpy as np
import pandas as pd
import yfinance as yf
from tabulate import tabulate

from provider_runtime import ProviderError, error_outcome, require_data, run_provider

DEFAULT_PROFILES_PATH = Path(__file__).resolve().parent.parent / "references" / "method_profiles.json"
VALID_MARKETS = {"CN", "HK", "US"}
VALID_ASSET_TYPES = {"stock", "etf", "fund", "index", "other"}


def load_profiles(path: str | None = None) -> dict[str, Any]:
    profile_path = Path(path) if path else DEFAULT_PROFILES_PATH
    return json.loads(profile_path.read_text(encoding="utf-8"))


def _series(frame: pd.DataFrame, names: list[str]) -> pd.Series:
    for name in names:
        if name in frame.index:
            values = pd.to_numeric(frame.loc[name], errors="coerce").dropna()
            if not values.empty:
                return values
    return pd.Series(dtype=float)


def _mean_ratio(numerator: pd.Series, denominator: pd.Series) -> float | None:
    common = numerator.index.intersection(denominator.index)
    if common.empty:
        return None
    ratios = (numerator[common] / denominator[common].replace(0, np.nan)).dropna()
    return float(ratios.mean()) if not ratios.empty else None


def _ratio_series(numerator: pd.Series, denominator: pd.Series) -> pd.Series:
    common = numerator.index.intersection(denominator.index)
    if common.empty:
        return pd.Series(dtype=float)
    return (numerator[common] / denominator[common].replace(0, np.nan)).dropna()


def _return_on_average_equity(net_income: pd.Series, equity: pd.Series) -> pd.Series:
    common = list(net_income.index.intersection(equity.index))
    try:
        common = sorted(common, key=lambda value: pd.Timestamp(value))
    except (TypeError, ValueError):
        return pd.Series(dtype=float)
    values: dict[Any, float] = {}
    for index in range(1, len(common)):
        current = common[index]
        previous = common[index - 1]
        average_equity = (float(equity[current]) + float(equity[previous])) / 2.0
        if average_equity != 0:
            values[current] = float(net_income[current]) / average_equity
    return pd.Series(values, dtype=float)


def _finite(value: Any) -> float | None:
    try:
        parsed = float(value)
    except (TypeError, ValueError):
        return None
    return parsed if np.isfinite(parsed) else None


def _parse_iso_date(value: Any) -> date | None:
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        return date.fromisoformat(value.strip())
    except ValueError:
        return None


def _retrieval_time(now: datetime | None = None) -> datetime:
    value = now or datetime.now(timezone.utc)
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("retrieved_at clock must be timezone-aware")
    return value.astimezone(timezone.utc)


def _base_result(
    ticker_symbol: Any,
    profile_name: Any,
    profile: dict[str, Any],
    *,
    market: Any,
    asset_type: Any,
    industry_type: Any,
    as_of_date: Any,
    retrieved_at: datetime,
    profile_version: str | None = None,
) -> dict[str, Any]:
    return {
        "symbol": ticker_symbol,
        "profile": profile_name,
        "profile_version": profile.get("profile_version") or profile_version or "unversioned",
        "market": market.strip().upper() if isinstance(market, str) else market,
        "asset_type": asset_type.strip().lower() if isinstance(asset_type, str) else asset_type,
        "industry_type": (
            industry_type.strip().lower() if isinstance(industry_type, str) else industry_type
        ),
        "as_of_date": as_of_date,
        "retrieved_at": retrieved_at.isoformat(),
        "data_period": None,
        "point_in_time_status": None,
        "historical_replay_allowed": False,
        "source": None,
        "source_locator": None,
        "metrics": {},
        "checks": [],
        "missing_metrics": [],
        "failed_metrics": [],
    }


def _applicability_errors(
    profile: dict[str, Any],
    *,
    market: Any,
    asset_type: Any,
    industry_type: Any,
    as_of_date: Any,
    retrieved_at: datetime,
) -> list[str]:
    strict_profile = any(
        field in profile
        for field in (
            "applicable_markets",
            "applicable_asset_types",
            "applicable_industry_types",
        )
    )
    if not strict_profile:
        return []

    errors: list[str] = []
    normalized_market = market.strip().upper() if isinstance(market, str) else None
    normalized_asset = asset_type.strip().lower() if isinstance(asset_type, str) else None
    normalized_industry = (
        industry_type.strip().lower() if isinstance(industry_type, str) else None
    )
    cutoff = _parse_iso_date(as_of_date)

    if normalized_market not in VALID_MARKETS:
        errors.append("market must be one of CN, HK, or US")
    elif normalized_market not in profile.get("applicable_markets", []):
        errors.append(f"profile does not apply to market {normalized_market}")

    if normalized_asset not in VALID_ASSET_TYPES:
        errors.append("asset_type is missing or invalid")
    elif normalized_asset not in profile.get("applicable_asset_types", []):
        errors.append(f"profile does not apply to asset_type {normalized_asset}")

    applicable_industries = profile.get("applicable_industry_types")
    if applicable_industries is not None and normalized_industry not in applicable_industries:
        errors.append(
            "profile requires industry_type in " + ", ".join(applicable_industries)
        )

    if cutoff is None:
        errors.append("as_of_date must be an ISO date")
    elif cutoff > retrieved_at.date():
        errors.append("as_of_date cannot be after retrieved_at")
    return errors


def _column_date(value: Any) -> date | None:
    try:
        parsed = pd.Timestamp(value)
    except (TypeError, ValueError):
        return None
    if pd.isna(parsed):
        return None
    return parsed.date()


def _filter_statement_as_of(frame: pd.DataFrame, cutoff: date) -> pd.DataFrame:
    dated_columns = [(column, _column_date(column)) for column in frame.columns]
    parseable = [(column, column_date) for column, column_date in dated_columns if column_date]
    if not parseable:
        return frame
    allowed = [column for column, column_date in parseable if column_date <= cutoff]
    return frame.loc[:, allowed]


def _statement_period(*frames: pd.DataFrame) -> dict[str, Any] | None:
    dates = [
        column_date
        for frame in frames
        for column_date in (_column_date(column) for column in frame.columns)
        if column_date is not None
    ]
    if not dates:
        return None
    return {
        "start": min(dates).isoformat(),
        "end": max(dates).isoformat(),
        "period_count": len(set(dates)),
        "basis": "provider_financial_statement_columns",
    }


def evaluate_metrics(
    metrics: dict[str, Any],
    profile: dict[str, Any],
    metric_observations: dict[str, int] | None = None,
) -> dict[str, Any]:
    checks = []
    missing = []
    failed = []
    insufficient_periods = []
    minimum_periods = profile.get("data_requirements", {}).get("minimum_periods")
    for metric, rule in profile.get("thresholds", {}).items():
        value = _finite(metrics.get(metric))
        observation_count = (metric_observations or {}).get(metric)
        if (
            isinstance(minimum_periods, int)
            and not isinstance(minimum_periods, bool)
            and (not isinstance(observation_count, int) or observation_count < minimum_periods)
        ):
            insufficient_periods.append(metric)
            checks.append(
                {
                    "metric": metric,
                    "status": "insufficient_periods",
                    "value": value,
                    "observation_count": observation_count,
                    "minimum_periods": minimum_periods,
                    "rule": rule,
                }
            )
            continue
        if value is None:
            missing.append(metric)
            checks.append({"metric": metric, "status": "missing", "value": None, "rule": rule})
            continue
        passed = True
        if "min" in rule:
            passed = passed and value >= float(rule["min"])
        if "min_exclusive" in rule:
            passed = passed and value > float(rule["min_exclusive"])
        if "max" in rule:
            passed = passed and value <= float(rule["max"])
        if "max_exclusive" in rule:
            passed = passed and value < float(rule["max_exclusive"])
        status = "pass" if passed else "fail"
        checks.append({"metric": metric, "status": status, "value": value, "rule": rule})
        if not passed:
            failed.append(metric)

    if missing or insufficient_periods:
        status = "insufficient_data"
    elif failed:
        status = "fail"
    else:
        status = "pass"
    return {
        "status": status,
        "missing_metrics": missing,
        "insufficient_period_metrics": insufficient_periods,
        "failed_metrics": failed,
        "checks": checks,
    }


def _yf_financial_provider(ticker_symbol: str, cache_dir=None):
    if cache_dir:
        yf.set_tz_cache_location(cache_dir)
    ticker = yf.Ticker(ticker_symbol)
    frames = (ticker.financials, ticker.cashflow, ticker.balance_sheet)
    if not all(isinstance(frame, pd.DataFrame) for frame in frames):
        raise TypeError("financial provider returned non-DataFrame")
    return frames


def fetch_yf_data(ticker_symbol: str):
    """Return three statements, not a live provider object, with one retry owner."""
    return require_data(run_provider(_yf_financial_provider, ticker_symbol, os.environ.get("PIA_YFINANCE_CACHE_DIR")))


def _a_share_start_year(as_of_date: str | None) -> int:
    """Return the provider window start year for the A-share indicator endpoint.

    akshare's default ``start_year='1900'`` currently yields an empty frame for
    these symbols, which the screen then reports as "A-share financial
    indicators unavailable" even though the endpoint answers for a sane window.
    A six-year window keeps at least three annual periods available while the
    as-of cutoff keeps point-in-time filtering in charge.
    """

    reference = date.today()
    if as_of_date:
        parsed = _parse_iso_date(as_of_date)
        if parsed is not None:
            reference = parsed
    return max(1991, reference.year - 5)


def _a_share_financial_provider(code, start_year):
    import akshare as ak

    try:
        frame = ak.stock_financial_analysis_indicator(symbol=code, start_year=str(start_year))
    except TypeError as exc:  # signature drift is a channel error, not missing data
        raise TypeError(
            "A-share indicator provider signature mismatch "
            f"({exc}); expected stock_financial_analysis_indicator(symbol, start_year)"
        ) from exc
    if not isinstance(frame, pd.DataFrame):
        raise TypeError("financial provider returned non-DataFrame")
    return frame


class FinancialDataUnavailable(ValueError):
    """A successful response lacks required financial evidence."""


def extract_yf_metrics(
    income: pd.DataFrame,
    cashflow: pd.DataFrame,
    balance: pd.DataFrame,
    *,
    include_observations: bool = False,
) -> dict[str, Any] | tuple[dict[str, Any], dict[str, int]]:
    net_income = _series(income, ["Net Income", "Net Income Common Stockholders"])
    equity = _series(balance, ["Stockholders Equity", "Total Stockholder Equity"])
    operating_cashflow = _series(cashflow, ["Operating Cash Flow", "Total Cash From Operating Activities"])
    free_cashflow = _series(cashflow, ["Free Cash Flow"])
    if free_cashflow.empty:
        capex = _series(cashflow, ["Capital Expenditure"])
        common = operating_cashflow.index.intersection(capex.index)
        if not common.empty:
            free_cashflow = operating_cashflow[common] + capex[common]
    ebit = _series(income, ["EBIT", "Operating Income"])
    interest = _series(income, ["Interest Expense", "Interest Expense Non Operating"])
    revenue = _series(income, ["Total Revenue", "Operating Revenue"])
    gross_profit = _series(income, ["Gross Profit"])
    shares = _series(income, ["Basic Average Shares", "Diluted Average Shares"])

    interest_coverage_series = _ratio_series(ebit, interest.abs())
    roe_series = _return_on_average_equity(net_income, equity)
    gross_margin_series = _ratio_series(gross_profit, revenue)
    ocf_to_net_income_series = _ratio_series(operating_cashflow, net_income)
    net_margin_series = _ratio_series(net_income, revenue)
    dilution = None
    if len(shares) > 1:
        try:
            ordered_idx = sorted(shares.index, key=lambda val: pd.Timestamp(val))
            shares_asc = shares.loc[ordered_idx]
        except (TypeError, ValueError):
            shares_asc = shares.iloc[::-1]
        if float(shares_asc.iloc[0]) > 0:
            dilution = float((shares_asc.iloc[-1] - shares_asc.iloc[0]) / shares_asc.iloc[0])
    common_ocf_ni = operating_cashflow.index.intersection(net_income.index)
    ocf_to_ni_cumulative = None
    if not common_ocf_ni.empty:
        ni_sum = float(net_income[common_ocf_ni].sum())
        if ni_sum > 0:
            ocf_to_ni_cumulative = float(operating_cashflow[common_ocf_ni].sum()) / ni_sum
    metrics = {
        "roe_avg": float(roe_series.mean()) if not roe_series.empty else None,
        "fcf_sum": float(free_cashflow.sum()) if not free_cashflow.empty else None,
        "fcf_positive_ratio": (
            float((free_cashflow > 0).sum() / len(free_cashflow))
            if not free_cashflow.empty
            else None
        ),
        "interest_coverage_min": (
            float(interest_coverage_series.min())
            if not interest_coverage_series.empty
            else None
        ),
        "gross_margin_avg": float(gross_margin_series.mean()) if not gross_margin_series.empty else None,
        "ocf_to_net_income_avg": (
            float(ocf_to_net_income_series.mean())
            if not ocf_to_net_income_series.empty
            else None
        ),
        "ocf_to_net_income_cumulative": ocf_to_ni_cumulative,
        "net_margin_avg": float(net_margin_series.mean()) if not net_margin_series.empty else None,
        "dilution": dilution,
    }
    observations = {
        "roe_avg": len(roe_series),
        "fcf_sum": len(free_cashflow),
        "fcf_positive_ratio": len(free_cashflow),
        "interest_coverage_min": len(interest_coverage_series),
        "gross_margin_avg": len(gross_margin_series),
        "ocf_to_net_income_avg": len(ocf_to_net_income_series),
        "net_margin_avg": len(net_margin_series),
        "dilution": len(shares),
    }
    return (metrics, observations) if include_observations else metrics


def _a_share_abstract_provider(code):
    """Second verified free channel: the dated 财务摘要 table.

    The indicator endpoint leaves some columns present but empty (for example
    销售毛利率 for 601899 in akshare 1.18.64), while the abstract table carries
    the same metric under its own row label.  This channel is used only as a
    fallback and every value records which channel produced it.
    """

    import akshare as ak

    frame = ak.stock_financial_abstract(symbol=code)
    if not isinstance(frame, pd.DataFrame):
        raise TypeError("financial abstract provider returned non-DataFrame")
    return frame


def _abstract_annual_series(
    frame: pd.DataFrame,
    metric_label: str,
    as_of_date: str | None,
    limit: int = 5,
) -> pd.Series:
    """Return annual (Dec-31) values of one abstract-table row, newest first."""

    if frame is None or "指标" not in frame.columns:
        return pd.Series(dtype=float)
    labels = frame["指标"].astype(str).str.strip()
    rows = frame[labels == metric_label]
    if rows.empty:
        return pd.Series(dtype=float)
    cutoff = _parse_iso_date(as_of_date)
    observations: list[tuple[date, float]] = []
    for column in frame.columns:
        token = str(column).strip()
        if not token.isdigit() or len(token) != 8:
            continue
        try:
            day = date(int(token[:4]), int(token[4:6]), int(token[6:]))
        except ValueError:
            continue
        if day.month != 12 or day.day != 31:
            continue
        if cutoff is not None and day > cutoff:
            continue
        value = pd.to_numeric(pd.Series([rows.iloc[0][column]]), errors="coerce").iloc[0]
        if pd.notna(value):
            observations.append((day, float(value)))
    observations.sort(key=lambda item: item[0], reverse=True)
    return pd.Series([value for _, value in observations[:limit]], dtype=float)


def extract_a_share_metrics(
    ticker_symbol: str,
    as_of_date: str | None = None,
    *,
    include_period: bool = False,
    abstract_frame: pd.DataFrame | None = None,
) -> (
    dict[str, Any]
    | tuple[dict[str, Any], dict[str, Any] | None, dict[str, int], dict[str, Any]]
):
    code = ticker_symbol.split(".")[0]
    start_year = _a_share_start_year(as_of_date)
    frame = require_data(run_provider(_a_share_financial_provider, code, start_year))
    if frame.empty:
        raise FinancialDataUnavailable(
            "A-share financial indicators unavailable "
            f"(provider window start_year={start_year}, empty response)"
        )
    if "日期" in frame.columns:
        frame["日期"] = pd.to_datetime(frame["日期"], errors="coerce")
        cutoff = _parse_iso_date(as_of_date)
        if cutoff is not None:
            frame = frame[frame["日期"].dt.date <= cutoff]
        frame = frame[
            (frame["日期"].dt.month == 12) & (frame["日期"].dt.day == 31)
        ].sort_values("日期", ascending=False)
    if frame.empty:
        raise FinancialDataUnavailable(
            "A-share financial indicators unavailable at or before as_of_date "
            f"(provider window start_year={start_year})"
        )

    def column(names: list[str]) -> pd.Series:
        for name in names:
            if name in frame.columns:
                return pd.to_numeric(frame[name], errors="coerce").dropna()
        return pd.Series(dtype=float)

    roe = column(["净资产收益率(%)", "加权净资产收益率(%)"])
    gross_margin = column(["销售毛利率(%)", "毛利率(%)"])
    net_margin = column(["销售净利率(%)", "净利率(%)"])
    shares = column(["总股本(万股)", "总股本(股)"])
    dilution = None
    if len(shares) > 1 and shares.iloc[-1] > 0:
        dilution = float((shares.iloc[0] - shares.iloc[-1]) / shares.iloc[-1])

    metric_channels = {"roe_avg": "akshare_financial_analysis_indicator",
                       "net_margin_avg": "akshare_financial_analysis_indicator"}
    unavailable_metrics: dict[str, str] = {}
    if gross_margin.empty:
        fallback = pd.Series(dtype=float)
        try:
            abstract = abstract_frame
            if abstract is None:
                abstract = require_data(run_provider(_a_share_abstract_provider, code))
            fallback = _abstract_annual_series(abstract, "毛利率", as_of_date)
            if fallback.empty:
                fallback = _abstract_annual_series(abstract, "销售毛利率", as_of_date)
        except Exception as exc:  # noqa: BLE001 - recorded as an explicit channel gap
            unavailable_metrics["gross_margin_avg"] = (
                "indicator channel returned an empty column and the abstract channel failed: "
                f"{type(exc).__name__}: {exc}"[:200])
        if not fallback.empty:
            gross_margin = fallback
            metric_channels["gross_margin_avg"] = "akshare_financial_abstract:毛利率"
        else:
            unavailable_metrics.setdefault(
                "gross_margin_avg",
                "indicator channel returned an empty 销售毛利率 column and the abstract channel "
                "had no 毛利率 row")
    else:
        metric_channels["gross_margin_avg"] = "akshare_financial_analysis_indicator"
    if dilution is not None:
        metric_channels["dilution"] = "akshare_financial_analysis_indicator:总股本"
    else:
        unavailable_metrics["dilution"] = (
            "no share-count column in either verified free channel; the eastmoney push2 endpoint "
            "used by stock_individual_info_em is unreachable from this environment (ProxyError)")
    metrics = {
        "roe_avg": float(roe.head(5).mean() / 100) if not roe.empty else None,
        "gross_margin_avg": float(gross_margin.head(5).mean() / 100) if not gross_margin.empty else None,
        "net_margin_avg": float(net_margin.head(5).mean() / 100) if not net_margin.empty else None,
        "dilution": dilution,
    }
    data_period = None
    if "日期" in frame.columns:
        dates = frame["日期"].dropna().dt.date
        if not dates.empty:
            data_period = {
                "start": min(dates).isoformat(),
                "end": max(dates).isoformat(),
                "period_count": len(set(dates)),
                "frequency": "annual",
                "basis": "akshare_annual_financial_indicator_dates",
            }
    observations = {
        "roe_avg": min(len(roe.head(5)), 5),
        "gross_margin_avg": min(len(gross_margin.head(5)), 5),
        "net_margin_avg": min(len(net_margin.head(5)), 5),
        "dilution": len(shares),
    }
    channel_evidence = {
        "metric_channels": metric_channels,
        "unavailable_metrics": unavailable_metrics,
        "start_year": start_year,
    }
    if include_period:
        return metrics, data_period, observations, channel_evidence
    return metrics, channel_evidence


def evaluate_ticker(
    ticker_symbol: str,
    profile_name: str,
    profile: dict[str, Any],
    *,
    market: str | None = None,
    asset_type: str | None = None,
    as_of_date: str | None = None,
    industry_type: str | None = None,
    profile_version: str | None = None,
    now: datetime | None = None,
) -> dict[str, Any]:
    retrieved_at = _retrieval_time(now)
    base = _base_result(
        ticker_symbol,
        profile_name,
        profile,
        market=market,
        asset_type=asset_type,
        industry_type=industry_type,
        as_of_date=as_of_date,
        retrieved_at=retrieved_at,
        profile_version=profile_version,
    )
    applicability_errors = _applicability_errors(
        profile,
        market=market,
        asset_type=asset_type,
        industry_type=industry_type,
        as_of_date=as_of_date,
        retrieved_at=retrieved_at,
    )
    if applicability_errors:
        return {
            **base,
            "status": "insufficient_evidence",
            "applicability_errors": applicability_errors,
            "reason": "; ".join(applicability_errors),
        }

    if profile.get("screening_mode") == "evidence_only":
        return {
            **base,
            "status": "not_applicable",
            "detail_status": "industry_or_asset_specific_evidence_required",
            "alpha_validation_status": profile.get("alpha_validation_status", "not_validated"),
            "required_evidence_checks": profile.get("required_evidence_checks", []),
            "reason": "generic financial ratio screening is not applicable to this profile",
        }

    cutoff = _parse_iso_date(as_of_date)
    if cutoff is not None and cutoff < retrieved_at.date():
        return {
            **base,
            "status": "insufficient_evidence",
            "detail_status": "point_in_time_snapshot_unavailable",
            "point_in_time_status": "unverified_current_provider_snapshot",
            "reason": (
                "historical screening requires facts with filed_at or announced_at, "
                "revision identity, and a source payload hash; current provider snapshots "
                "cannot be replayed as point-in-time evidence"
            ),
        }
    try:
        normalized_market = market.strip().upper() if isinstance(market, str) else None
        cutoff = cutoff or retrieved_at.date()
        if normalized_market == "CN" or ticker_symbol.endswith((".SS", ".SZ", ".BJ")):
            metrics, data_period, metric_observations, channel_evidence = extract_a_share_metrics(
                ticker_symbol,
                as_of_date,
                include_period=True,
            )
            source = "akshare"
            source_locator = (
                "akshare:stock_financial_analysis_indicator:"
                f"{ticker_symbol.split('.')[0]}"
            )
        else:
            income, cashflow, balance = fetch_yf_data(ticker_symbol)
            income = _filter_statement_as_of(income, cutoff)
            cashflow = _filter_statement_as_of(cashflow, cutoff)
            balance = _filter_statement_as_of(balance, cutoff)
            if income.empty or cashflow.empty or balance.empty:
                return {
                    **base,
                    "status": "insufficient_data",
                    "reason": "financial statements unavailable at or before as_of_date",
                }
            metrics, metric_observations = extract_yf_metrics(
                income, cashflow, balance, include_observations=True
            )
            channel_evidence = None
            data_period = _statement_period(income, cashflow, balance)
            source = "yfinance"
            source_locator = (
                f"https://finance.yahoo.com/quote/{quote(ticker_symbol, safe='')}/financials"
            )
    except FinancialDataUnavailable as exc:
        return {**base, "status": "insufficient_data", "reason": str(exc)}
    except Exception as exc:
        outcome = exc.outcome if isinstance(exc, ProviderError) else error_outcome(exc)
        return {**base, "status": "data_error", "reason": outcome["error"], "provider_outcome": outcome}
    result = evaluate_metrics(metrics, profile, metric_observations)
    output = {
        **base,
        "source": source,
        "source_locator": source_locator,
        "point_in_time_status": "current_snapshot_only",
        "historical_replay_allowed": False,
        "data_period": data_period,
        "metrics": metrics,
        "metric_observations": metric_observations,
        "screening_mode": profile.get("screening_mode", "descriptive_filter"),
        "alpha_validation_status": profile.get("alpha_validation_status", "not_validated"),
        **result,
    }
    if channel_evidence:
        # Which free channel produced each metric, and why a metric is absent.  A
        # missing metric is a channel capability statement, not a failed threshold.
        output["a_share_channel_evidence"] = channel_evidence
    return output


def main() -> int:
    parser = argparse.ArgumentParser(description="Profile-driven financial quality pre-screen.")
    parser.add_argument("--tickers", nargs="+")
    parser.add_argument("--profile")
    parser.add_argument("--market")
    parser.add_argument("--asset-type")
    parser.add_argument("--as-of-date")
    parser.add_argument("--industry-type")
    parser.add_argument("--profiles-file")
    parser.add_argument("--format", choices=["markdown", "json"], default="markdown")
    args = parser.parse_args()
    if not args.tickers or not args.profile:
        result = [{
            "symbol": None,
            "profile": args.profile,
            "profile_version": None,
            "status": "insufficient_evidence",
            "reason": "--tickers and --profile are required",
            "market": args.market,
            "asset_type": args.asset_type,
            "industry_type": args.industry_type,
            "as_of_date": args.as_of_date,
            "retrieved_at": datetime.now(timezone.utc).isoformat(),
            "data_period": None,
            "source": None,
            "source_locator": None,
            "metrics": {},
            "checks": [],
            "missing_metrics": [],
            "failed_metrics": [],
        }]
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 1
    try:
        profiles_payload = load_profiles(args.profiles_file)
    except (OSError, json.JSONDecodeError) as exc:
        result = [{
            "symbol": ticker,
            "profile": args.profile,
            "profile_version": None,
            "status": "data_error",
            "reason": str(exc),
            "market": args.market,
            "asset_type": args.asset_type,
            "industry_type": args.industry_type,
            "as_of_date": args.as_of_date,
            "retrieved_at": datetime.now(timezone.utc).isoformat(),
            "data_period": None,
            "source": None,
            "source_locator": None,
            "metrics": {},
            "checks": [],
            "missing_metrics": [],
            "failed_metrics": [],
        } for ticker in args.tickers]
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 2
    profiles = profiles_payload.get("profiles", {})
    if args.profile not in profiles:
        results = [{
            "symbol": ticker,
            "profile": args.profile,
            "profile_version": profiles_payload.get("version"),
            "status": "insufficient_evidence",
            "reason": f"unknown profile {args.profile!r}; choose from {sorted(profiles)}",
            "market": args.market,
            "asset_type": args.asset_type,
            "industry_type": args.industry_type,
            "as_of_date": args.as_of_date,
            "retrieved_at": datetime.now(timezone.utc).isoformat(),
            "data_period": None,
            "source": None,
            "source_locator": None,
            "metrics": {},
            "checks": [],
            "missing_metrics": [],
            "failed_metrics": [],
        } for ticker in args.tickers]
        print(json.dumps(results, ensure_ascii=False, indent=2))
        return 1
    results = [
        evaluate_ticker(
            ticker,
            args.profile,
            profiles[args.profile],
            market=args.market,
            asset_type=args.asset_type,
            as_of_date=args.as_of_date,
            industry_type=args.industry_type,
            profile_version=profiles_payload.get("version"),
        )
        for ticker in args.tickers
    ]
    if args.format == "json":
        print(json.dumps(results, ensure_ascii=False, indent=2))
    else:
        rows = [
            {
                "symbol": item["symbol"],
                "profile": item["profile"],
                "status": item["status"],
                "missing": ", ".join(item.get("missing_metrics", [])),
                "failed": ", ".join(item.get("failed_metrics", [])),
            }
            for item in results
        ]
        print(tabulate(rows, headers="keys", tablefmt="pipe", showindex=False))
    return 1 if any(
        item["status"] in {"data_error", "insufficient_data", "insufficient_evidence"}
        for item in results
    ) else 0


if __name__ == "__main__":
    sys.exit(main())
