"""Validate an offline primary-source Thesis red-team evidence package."""

import re
from datetime import date, datetime, timezone
from typing import Any, Dict, List
from urllib.parse import urlparse

from portfolio_loader import normalize_symbol
from thesis_source_binding import evaluate_bound_conditions


SCHEMA_VERSION = "pia_thesis_red_team_v1"
# ``condition_not_due`` expresses "the condition exists, is bound to a future date and
# has not come due yet" — it is a complete judgement, not a claim that nothing was
# breached.  It must carry the due date so the claim stays machine-checkable.
COMPLETE_CONCLUSIONS = {"fatal_breach", "no_fatal_breach_verified", "condition_not_due"}
ALLOWED_CONCLUSIONS = COMPLETE_CONCLUSIONS | {"insufficient_evidence"}
NOT_DUE_CONCLUSION = "condition_not_due"
NOT_DUE_STATUS = "no_condition_due_yet"
ALLOWED_SOURCE_TIERS = {
    "issuer",
    "company_primary",
    "exchange",
    "regulator",
    "audited_filing",
    "annual_audited_filing",
    "quarterly_filing",
    "current_report",
    "official_product_data",
}
REQUIRED_SCOPES = ("macro", "sector", "regulatory")
SHA256_RE = re.compile(r"^[0-9a-fA-F]{64}$")
MAX_FUTURE_SKEW_SECONDS = 300
MAX_WINDOW_END_AGE_SECONDS = 3600


def _timestamp(value: Any, field: str, errors: List[str]) -> float | None:
    if not isinstance(value, str) or not value.strip():
        errors.append(f"{field}_must_be_a_timezone_aware_timestamp")
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        errors.append(f"{field}_must_be_a_timezone_aware_timestamp")
        return None
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        errors.append(f"{field}_must_be_a_timezone_aware_timestamp")
        return None
    return parsed.timestamp()


def _valid_public_url(value: Any) -> bool:
    if not isinstance(value, str):
        return False
    try:
        parsed = urlparse(value)
    except ValueError:
        return False
    return parsed.scheme in {"http", "https"} and bool(parsed.netloc)


def evaluate_thesis_evidence(
    payload: Any,
    *,
    expected_symbols: List[str],
    portfolio_snapshot_binding: Dict[str, Any],
    evaluation_epoch: float,
    conditions_file=None,
    evidence_root=None,
) -> Dict[str, Any]:
    errors: List[str] = []
    warnings: List[str] = []
    result: Dict[str, Any] = {
        "status": "incomplete",
        "evidence_status": "insufficient_evidence",
        "fatal_event_status": "not_assessed",
        "window_start": None,
        "window_end": None,
        "assessment_count": 0,
        "evidence_count": 0,
        "assessments": [],
        "errors": errors,
        "warnings": warnings,
    }
    if not isinstance(payload, dict):
        errors.append("thesis_evidence_root_must_be_an_object")
        return result
    allowed_root_keys = {
        "schema_version",
        "generated_at",
        "window_start",
        "window_end",
        "portfolio_snapshot_binding",
        "scope_coverage",
        "assessments",
        "evidence_items",
        "conditions_sha256",
    }
    unexpected_root_keys = sorted(set(payload) - allowed_root_keys)
    if unexpected_root_keys:
        errors.append(
            f"unexpected_root_keys:{','.join(unexpected_root_keys)}"
        )
    if (not isinstance(payload.get("schema_version"), str)
            or payload["schema_version"] not in {SCHEMA_VERSION, "pia_thesis_red_team_v2"}):
        errors.append("schema_version_must_be_pia_thesis_red_team_v1_or_v2")
    if payload.get("portfolio_snapshot_binding") != portfolio_snapshot_binding:
        errors.append("portfolio_snapshot_binding_mismatch")

    window_start = _timestamp(payload.get("window_start"), "window_start", errors)
    window_end = _timestamp(payload.get("window_end"), "window_end", errors)
    generated_at = _timestamp(payload.get("generated_at"), "generated_at", errors)
    # A "not due" claim is only meaningful relative to the evaluation date, so the
    # date is derived once here and reused by the assessment checks below.
    evaluation_date = datetime.fromtimestamp(evaluation_epoch, timezone.utc).date()
    result["window_start"] = payload.get("window_start")
    result["window_end"] = payload.get("window_end")
    if window_start is not None and window_end is not None and window_start >= window_end:
        errors.append("window_start_must_precede_window_end")
    if window_end is not None:
        if window_end > evaluation_epoch + MAX_FUTURE_SKEW_SECONDS:
            errors.append("window_end_is_in_the_future")
        if evaluation_epoch - window_end > MAX_WINDOW_END_AGE_SECONDS:
            errors.append("window_end_is_not_current")
    if generated_at is not None:
        if generated_at > evaluation_epoch + MAX_FUTURE_SKEW_SECONDS:
            errors.append("generated_at_is_in_the_future")
        if window_end is not None and generated_at < window_end:
            errors.append("generated_at_must_not_precede_window_end")

    binding_context_valid = not errors
    evidence_items = payload.get("evidence_items")
    if not isinstance(evidence_items, list) or not evidence_items:
        errors.append("evidence_items_must_be_a_non_empty_list")
        evidence_items = []
    evidence_by_id: Dict[str, Dict[str, Any]] = {}
    valid_evidence: Dict[str, Dict[str, Any]] = {}
    duplicate_evidence = set()
    for index, item in enumerate(evidence_items):
        item_error_count = len(errors)
        prefix = f"evidence_items[{index}]"
        if not isinstance(item, dict):
            errors.append(f"{prefix}_must_be_an_object")
            continue
        evidence_id = item.get("evidence_id")
        if not isinstance(evidence_id, str) or not evidence_id.strip():
            errors.append(f"{prefix}.evidence_id_required")
            continue
        if evidence_id in evidence_by_id:
            errors.append(f"duplicate_evidence_id:{evidence_id}")
            duplicate_evidence.add(evidence_id)
            valid_evidence.pop(evidence_id, None)
            continue
        evidence_by_id[evidence_id] = item
        if (not isinstance(item.get("source_tier"), str)
                or item["source_tier"] not in ALLOWED_SOURCE_TIERS):
            errors.append(f"{prefix}.source_tier_not_primary")
        if not _valid_public_url(item.get("source_locator")):
            errors.append(f"{prefix}.source_locator_must_be_public_http_url")
        if not SHA256_RE.fullmatch(str(item.get("content_sha256") or "")):
            errors.append(f"{prefix}.content_sha256_invalid")
        if not isinstance(item.get("claim"), str) or not item["claim"].strip():
            errors.append(f"{prefix}.claim_required")
        published_at = _timestamp(item.get("published_at"), f"{prefix}.published_at", errors)
        retrieved_at = _timestamp(item.get("retrieved_at"), f"{prefix}.retrieved_at", errors)
        if published_at is not None and retrieved_at is not None and published_at > retrieved_at:
            errors.append(f"{prefix}.published_at_after_retrieved_at")
        if retrieved_at is not None and retrieved_at > evaluation_epoch + MAX_FUTURE_SKEW_SECONDS:
            errors.append(f"{prefix}.retrieved_at_is_in_the_future")
        if retrieved_at is not None and window_end is not None and retrieved_at < window_end:
            errors.append(f"{prefix}.retrieved_at_precedes_window_end")
        if len(errors) == item_error_count and evidence_id not in duplicate_evidence:
            valid_evidence[evidence_id] = item
    result["evidence_count"] = len(evidence_by_id)

    def validate_evidence_ids(value: Any, field: str) -> List[str]:
        if not isinstance(value, list) or not value:
            errors.append(f"{field}_must_be_a_non_empty_list")
            return []
        ids = [item for item in value if isinstance(item, str) and item]
        if len(ids) != len(value) or len(ids) != len(set(ids)):
            errors.append(f"{field}_must_contain_unique_non_empty_strings")
        for evidence_id in ids:
            if evidence_id not in evidence_by_id:
                errors.append(f"{field}_unknown_evidence_id:{evidence_id}")
        return ids

    scope_coverage = payload.get("scope_coverage")
    scopes_complete = True
    scopes_attested = True
    if not isinstance(scope_coverage, dict):
        errors.append("scope_coverage_must_be_an_object")
        scopes_complete = False
        scopes_attested = False
        scope_coverage = {}
    for scope in REQUIRED_SCOPES:
        entry = scope_coverage.get(scope)
        if not isinstance(entry, dict):
            errors.append(f"scope_coverage.{scope}_must_be_an_object")
            scopes_complete = False
            scopes_attested = False
            continue
        if entry.get("status") != "complete":
            scopes_complete = False
        if entry.get("semantic_review_attested") is not True:
            scopes_attested = False
        validate_evidence_ids(entry.get("evidence_ids"), f"scope_coverage.{scope}.evidence_ids")

    assessments = payload.get("assessments")
    if not isinstance(assessments, list):
        errors.append("assessments_must_be_a_list")
        assessments = []
    normalized_expected = [normalize_symbol(symbol) for symbol in expected_symbols]
    assessment_by_symbol: Dict[str, Dict[str, Any]] = {}
    assessments_complete = True
    for index, assessment in enumerate(assessments):
        prefix = f"assessments[{index}]"
        if not isinstance(assessment, dict):
            errors.append(f"{prefix}_must_be_an_object")
            assessments_complete = False
            continue
        symbol = normalize_symbol(assessment.get("symbol") or "")
        if not symbol:
            errors.append(f"{prefix}.symbol_required")
            assessments_complete = False
            continue
        if symbol in assessment_by_symbol:
            errors.append(f"duplicate_assessment_symbol:{symbol}")
            assessments_complete = False
            continue
        assessment_by_symbol[symbol] = assessment
        conclusion = assessment.get("conclusion")
        if not isinstance(conclusion, str) or conclusion not in ALLOWED_CONCLUSIONS:
            errors.append(f"{prefix}.conclusion_invalid")
            assessments_complete = False
        elif conclusion not in COMPLETE_CONCLUSIONS:
            assessments_complete = False
        if not isinstance(assessment.get("rationale"), str) or not assessment["rationale"].strip():
            errors.append(f"{prefix}.rationale_required")
        if conclusion == NOT_DUE_CONCLUSION:
            condition_ids = assessment.get("condition_ids")
            if (not isinstance(condition_ids, list) or not condition_ids
                    or not all(isinstance(item, str) and item.strip() for item in condition_ids)):
                errors.append(
                    f"{prefix}.condition_ids_required: condition_not_due must name the conditions")
                assessments_complete = False
            due_date = assessment.get("due_date")
            parsed_due = None
            if not isinstance(due_date, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}",
                                                                 due_date.strip()):
                errors.append(
                    f"{prefix}.due_date_required: condition_not_due must state an ISO due date")
                assessments_complete = False
            else:
                try:
                    parsed_due = date.fromisoformat(due_date.strip())
                except ValueError:
                    errors.append(f"{prefix}.due_date_invalid")
                    assessments_complete = False
            if parsed_due is not None and evaluation_date is not None and parsed_due <= evaluation_date:
                errors.append(
                    f"{prefix}.due_date_not_in_the_future: a condition whose date has arrived "
                    "cannot be reported as not due")
                assessments_complete = False
        validate_evidence_ids(assessment.get("evidence_ids"), f"{prefix}.evidence_ids")

    returned = set(assessment_by_symbol)
    expected = set(normalized_expected)
    missing = sorted(expected - returned)
    extra = sorted(returned - expected)
    if missing:
        errors.append(f"missing_assessment_symbols:{','.join(missing)}")
        assessments_complete = False
    if extra:
        errors.append(f"unexpected_assessment_symbols:{','.join(extra)}")
        assessments_complete = False
    result["assessment_count"] = len(assessment_by_symbol)
    result["assessments"] = [assessment_by_symbol[symbol] for symbol in normalized_expected if symbol in assessment_by_symbol]

    # Submitted conclusions remain historical declarations, never verified facts.
    result["submitted_claims"] = result["assessments"]
    result["verification_status"] = "declaration_only"
    result.update(fatal_symbols=[], not_due_symbols=[], earliest_due_date=None,
                  condition_results=[], verified_hits=[])
    if not binding_context_valid:
        warnings.append("invalid_binding_context_prevents_source_verification")
        return result
    bound = evaluate_bound_conditions(
        payload, assessment_by_symbol, normalized_expected,
        conditions_file=conditions_file, evidence_root=evidence_root,
        evaluation_epoch=evaluation_epoch, valid_evidence=valid_evidence,
    )
    result.update(bound)
    if bound["condition_results"]:
        result["verification_status"] = "source_binding_evaluated"
    if bound["fatal_symbols"]:
        result["fatal_event_status"] = "fatal_breach_detected"
    elif (normalized_expected and len(bound["not_due_symbols"]) == len(set(normalized_expected))
          and not errors):
        result["fatal_event_status"] = NOT_DUE_STATUS
    all_conditions_non_hit = (
        bool(bound["condition_results"])
        and not bound["fatal_symbols"]
        and not bound["not_due_symbols"]
        and all(row.get("status") == "verified_non_hit" for row in bound["condition_results"])
        and all(
            assessment_by_symbol.get(sym, {}).get("conclusion") == "no_fatal_breach_verified"
            for sym in set(normalized_expected)
        )
    )
    if (
        payload.get("schema_version") == "pia_thesis_red_team_v2"
        and not errors
        and scopes_complete
        and scopes_attested
        and assessments_complete
        and all_conditions_non_hit
    ):
        result["status"] = "complete"
        result["evidence_status"] = "ok"
        result["fatal_event_status"] = "scoped_conditions_verified_no_breach"
        result["residual_unknowns"] = [
            "Publisher authenticity and unmodelled qualitative tail risks remain subject to human review."
        ]
    else:
        # This quantitative slice cannot prove semantic macro/sector/regulatory
        # coverage unless explicitly attested alongside bound quantitative non-hits.
        warnings.append("semantic_scope_coverage_not_verified")
    if not scopes_complete or not assessments_complete:
        warnings.append("coverage_or_assessment_incomplete")
    return result
