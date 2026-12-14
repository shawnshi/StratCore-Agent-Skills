#!/usr/bin/env python3
"""
Fidelity Compile Protocol (`CP-01..04`) & Red-Team Decision Audit (`DA-01..07`) for tool-web-slide (v4.1).

Enforces two high-stakes consulting governance contracts:
1. Compile Mode (`compile` block): ensures 100% of `critical` decision units and qualifiers from a source
   memo/report land on main-deck slides without silent re-ranking, dropping, or undocumented arithmetic edits.
2. Decision Audit (`decisionAudit` block): pressure-tests strategic recommendations in `leave-behind` decks
   against binding constraints, strongest conservative alternatives, failure thresholds, base/stress cases,
   and 2-5 quantified decision gates.
"""

from __future__ import annotations
import re
from typing import Any


def _s(val: Any) -> str:
    return str(val or "").strip()


def audit_compile_protocol(
    compile_spec: dict[str, Any],
    slide_roles: dict[str, str],
    dp_ids: set[str],
) -> tuple[list[tuple[str | None, str]], list[tuple[str | None, str]]]:
    """Validate `CP-01..04` fidelity guarantees for compiled decks."""
    errors: list[tuple[str | None, str]] = []
    warnings: list[tuple[str | None, str]] = []

    units = list(compile_spec.get("units") or [])
    if not units:
        errors.append((
            None,
            "[CP-01] compile.units is empty -> Fix: inventory all decision units (conclusions, conditions, numbers, rankings, gates) before mapping slides.",
        ))
        return errors, warnings

    def _is_valid_sid(sid: str) -> bool:
        return sid == "es" or sid in slide_roles

    def _main_sids(sids: list[str]) -> list[str]:
        return [x for x in sids if x == "es" or (x in slide_roles and slide_roles[x] != "backup")]

    unit_map: dict[str, dict[str, Any]] = {}
    for u in units:
        if not isinstance(u, dict):
            continue
        uid = _s(u.get("id")) or "unit"
        unit_map[uid] = u
        sids = [_s(x) for x in (u.get("slideIds") or []) if _s(x)]
        bad = [x for x in sids if not _is_valid_sid(x)]
        if bad:
            errors.append((
                None,
                f"[CP-01] compile.units[{uid!r}] points to unknown slideId(s) {bad} -> Fix: bind unit.slideIds to valid slides[].id.",
            ))
        if u.get("critical") is True:
            if not _main_sids(sids):
                errors.append((
                    None,
                    f"[CP-01] Critical decision unit {uid!r} ({_s(u.get('text'))[:48]!r}) is missing from main-deck visible slides -> Fix: place critical claims/qualifiers on a main-deck slide (never only in backup or data-notes).",
                ))
        elif not sids and not _s(u.get("dropReason")):
            warnings.append((
                None,
                f"[CP-01] Non-critical unit {uid!r} ({_s(u.get('text'))[:40]!r}) is mapped to no slide -> Fix: map to a slide or record unit.dropReason.",
            ))

    for ut in compile_spec.get("untraceable") or []:
        if not isinstance(ut, dict):
            continue
        dp_id = _s(ut.get("dataPointId"))
        if dp_id not in dp_ids:
            errors.append((
                None,
                f"[CP-02] compile.untraceable references unknown dataPointId={dp_id!r} -> Fix: register {dp_id!r} in dataPoints[].",
            ))
        elif ut.get("critical") is True and not _s(ut.get("ack")):
            errors.append((
                None,
                f"[CP-02] Critical untraceable figure {dp_id!r} lacks user acknowledgement -> Fix: confirm with user and record decision in untraceable[].ack.",
            ))

    for idx, corr in enumerate(compile_spec.get("corrections") or [], start=1):
        if not isinstance(corr, dict):
            continue
        missing_fields = [k for k in ("sourceLoc", "was", "now", "why", "evidence") if not _s(corr.get(k))]
        if missing_fields:
            errors.append((
                None,
                f"[CP-03] compile.corrections[{idx}] is missing {missing_fields} -> Fix: document verified evidence and arithmetic proof for every source correction.",
            ))
        affects = [_s(x) for x in (corr.get("affects") or []) if _s(x)]
        if not affects:
            errors.append((
                None,
                f"[CP-03] compile.corrections[{idx}] lists empty affects[] -> Fix: list every slideId (and 'es') carrying the corrected claim and re-verify consistency.",
            ))
        bad_aff = [x for x in affects if not _is_valid_sid(x)]
        if bad_aff:
            errors.append((
                None,
                f"[CP-03] compile.corrections[{idx}] affects unknown slideId(s) {bad_aff} -> Fix: use valid slide IDs.",
            ))
        uid_ref = _s(corr.get("unitId"))
        if uid_ref and uid_ref in unit_map and affects:
            u_sids = [_s(x) for x in (unit_map[uid_ref].get("slideIds") or []) if _s(x)]
            omitted = [x for x in u_sids if x not in affects]
            if omitted:
                errors.append((
                    omitted[0] if omitted[0] in slide_roles else None,
                    f"[CP-03] compile.corrections[{idx}] modifies unit {uid_ref!r} but omits affected slide(s) {omitted} -> Fix: update and include all slides carrying {uid_ref!r} in affects[].",
                ))

    chk = compile_spec.get("check")
    actual_crit = sum(1 for u in units if isinstance(u, dict) and u.get("critical") is True)
    if not isinstance(chk, dict):
        errors.append((
            None,
            "[CP-04] compile.check is missing -> Fix: verify all critical units against compiled slides and record {criticalUnits, preserved}.",
        ))
    else:
        dec_crit = chk.get("criticalUnits")
        pres = chk.get("preserved", 0)
        if dec_crit != actual_crit or not isinstance(pres, int) or pres < actual_crit:
            errors.append((
                None,
                f"[CP-04] compile.check fidelity mismatch (preserved={pres}, declared={dec_crit}, actual critical={actual_crit}) -> Fix: restore all missing critical units before delivery.",
            ))

    return errors, warnings


def audit_decision_audit(
    gov: dict[str, Any],
    slide_roles: dict[str, str],
    delivery_mode: str,
) -> tuple[list[tuple[str | None, str]], list[tuple[str | None, str]]]:
    """Validate `DA-01..07` red-team decision audit rules according to delivery mode (`D1` contract)."""
    errors: list[tuple[str | None, str]] = []
    warnings: list[tuple[str | None, str]] = []

    if delivery_mode in ("stage", "editorial") or gov.get("compile"):
        return errors, warnings

    au = gov.get("decisionAudit")
    if not au:
        if delivery_mode == "leave-behind" and gov.get("fromDeckIr") and str(gov.get("irSchemaVersion") or "").startswith("4.1"):
            errors.append((
                None,
                "[DA-01] Leave-behind DeckIR v4.1 lacks decisionAudit -> Fix: populate top-level decisionAudit (constraints, alternatives, failureThreshold, cases, gates) or set decisionAudit.exemptReason for non-recommendation decks.",
            ))
        return errors, warnings

    if not isinstance(au, dict) or _s(au.get("exemptReason")):
        return errors, warnings

    def _is_valid_sid(sid: str) -> bool:
        return sid == "es" or sid in slide_roles

    def _main_sids(sids: list[str]) -> list[str]:
        return [x for x in sids if x == "es" or (x in slide_roles and slide_roles[x] != "backup")]

    def _check_triage_sids(item: dict[str, Any], rule: str, label: str) -> None:
        tri = _s(item.get("triage"))
        sids = [_s(x) for x in (item.get("slideIds") or []) if _s(x)]
        if tri in ("body", "backup") and not sids:
            errors.append((None, f"[{rule}] {label} is triaged {tri!r} but lists no slideIds -> Fix: bind slideIds carrying this audit finding."))
        for x in sids:
            if not _is_valid_sid(x):
                errors.append((None, f"[{rule}] {label} references unknown slideId={x!r} -> Fix: use an existing slides[].id."))
            elif tri == "backup" and x in slide_roles and slide_roles[x] != "backup":
                warnings.append((x, f"[{rule}] {label} is triaged 'backup' but slide {x!r} has role={slide_roles[x]!r}."))

    # DA-01: Binding constraints & known costs
    constraints = list(au.get("constraints") or [])
    if not constraints:
        errors.append((None, "[DA-01] decisionAudit.constraints is empty -> Fix: list binding budget, regulatory/DRG/信创, timeline, and known cost constraints."))
    for cn in constraints:
        if not isinstance(cn, dict):
            continue
        if cn.get("reflected") is False and not _s(cn.get("effect")):
            errors.append((
                None,
                f"[DA-01] Constraint {_s(cn.get('item'))[:40]!r} is excluded from headline numbers without stating effect -> Fix: specify constraint.effect and slideIds.",
            ))
        for x in cn.get("slideIds") or []:
            if not _is_valid_sid(_s(x)):
                errors.append((None, f"[DA-01] Constraint {_s(cn.get('item'))[:36]!r} references unknown slideId={x!r}."))

    # DA-02: Strongest alternative
    alts = list(au.get("alternatives") or [])
    if not alts:
        errors.append((None, "[DA-02] decisionAudit.alternatives is empty -> Fix: test the strongest conservative/staged alternative a sceptic would propose."))
    for al in alts:
        if not isinstance(al, dict):
            continue
        if not _s(al.get("why")):
            errors.append((None, f"[DA-02] Alternative {_s(al.get('option'))[:40]!r} lacks quantitative comparison in 'why'."))
        _check_triage_sids(al, "DA-02", f"Alternative {_s(al.get('option'))[:32]!r}")

    # DA-03: Failure threshold
    ft = au.get("failureThreshold") or {}
    if not isinstance(ft, dict) or not (_s(ft.get("driver")) and _s(ft.get("threshold"))):
        errors.append((None, "[DA-03] decisionAudit.failureThreshold lacks driver or threshold -> Fix: state which input flips the recommendation and at what value."))
    else:
        _check_triage_sids(ft, "DA-03", "failureThreshold")

    # DA-04: Consistency & main-deck visibility
    cs = au.get("consistency") or {}
    if isinstance(cs, dict) and cs.get("holds") is False and not _s(cs.get("fix")):
        errors.append((None, "[DA-04] Governing thought does not hold under full constraints (consistency.holds=false) without consistency.fix."))
    has_body_finding = any(isinstance(a, dict) and a.get("triage") == "body" for a in alts) or (isinstance(ft, dict) and ft.get("triage") == "body")
    if alts and not has_body_finding:
        warnings.append((None, "[DA-04] Zero decisionAudit findings are triaged to 'body' -> Fix: surface at least the strongest alternative or failure threshold in the main deck."))

    # DA-05: Base and stress cases on main deck
    cases = au.get("cases") or {}
    if not isinstance(cases, dict) or not (_s(cases.get("base")) and _s(cases.get("stress"))):
        errors.append((None, "[DA-05] decisionAudit.cases requires both 'base' and 'stress' headline outcomes."))
    elif not _main_sids([_s(x) for x in (cases.get("slideIds") or []) if _s(x)]):
        errors.append((None, "[DA-05] Base and stress cases are not shown on any main-deck slide -> Fix: reference main-deck slideIds in decisionAudit.cases.slideIds."))

    # DA-06: 2-5 Quantified decision gates on main deck
    gates = list(au.get("gates") or [])
    if not (2 <= len(gates) <= 5):
        errors.append((None, f"[DA-06] decisionAudit.gates has {len(gates)} gate(s) (expected 2..5) -> Fix: define 2-5 actionable gates (metric, numeric threshold, when, response)."))
    for gt in gates:
        if not isinstance(gt, dict):
            continue
        miss_g = [k for k in ("metric", "threshold", "when", "response") if not _s(gt.get(k))]
        if miss_g:
            errors.append((None, f"[DA-06] Decision gate {_s(gt.get('metric'))[:32]!r} lacks {miss_g}."))
        g_sids = [_s(x) for x in (gt.get("slideIds") or []) if _s(x)]
        if not _main_sids(g_sids):
            errors.append((None, f"[DA-06] Decision gate {_s(gt.get('metric'))[:32]!r} is not placed on any main-deck roadmap/closing slide."))
        elif not re.search(r"\d", _s(gt.get("threshold"))):
            warnings.append((g_sids[0] if g_sids[0] in slide_roles else None, f"[DA-06] Decision gate {_s(gt.get('metric'))[:32]!r} threshold lacks a concrete number."))

    # DA-07: Gap closers
    gap = au.get("gap")
    if isinstance(gap, dict):
        closers = list(gap.get("closers") or [])
        if not closers:
            errors.append((None, "[DA-07] decisionAudit.gap is declared without sized closers[] -> Fix: size options that close the gap or revise target."))
        else:
            if not any(isinstance(c, dict) and c.get("recommended") is True for c in closers):
                warnings.append((None, "[DA-07] decisionAudit.gap.closers has no option marked recommended=true."))
            for cl in closers:
                if isinstance(cl, dict) and not _main_sids([_s(x) for x in (cl.get("slideIds") or []) if _s(x)]):
                    errors.append((None, f"[DA-07] Gap closer {_s(cl.get('option'))[:36]!r} is missing from main-deck slides."))

    return errors, warnings


def audit_compile_and_decision(
    gov: dict[str, Any],
    slide_roles: dict[str, str],
    delivery_mode: str,
) -> tuple[list[tuple[str | None, str]], list[tuple[str | None, str]]]:
    """Combined entry point for `CP-01..04` and `DA-01..07` checks."""
    errs: list[tuple[str | None, str]] = []
    warns: list[tuple[str | None, str]] = []
    dp_ids = {str(d["id"]) for d in (gov.get("dataPoints") or []) if isinstance(d, dict) and d.get("id")}
    if isinstance(gov.get("compile"), dict):
        ce, cw = audit_compile_protocol(gov["compile"], slide_roles, dp_ids)
        errs.extend(ce)
        warns.extend(cw)
    de, dw = audit_decision_audit(gov, slide_roles, delivery_mode)
    errs.extend(de)
    warns.extend(dw)
    return errs, warns
