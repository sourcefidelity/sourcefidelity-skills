"""R193 cross-paragraph prior-claim ledger.

Document-order claims are normalized through R182. A later U is classified as
covered by a prior supported citation or as a repeat of a prior primary U;
prior negative judgments do not create coverage, and different values or
low-confidence matches stay separate. Repeats keep their locators and are never
silently deleted.
"""
from __future__ import annotations

from collections import OrderedDict

from .claim_index import claim_key, normalize_claim
from .claim_index import normal_text, normalize_date, normalize_value

VERSION = "prior-claim-ledger-v1"
COVERED_STATUSES = {"supports", "qualified", "qualified or mixed", "qualified_mixed",
                    "supported", "supported with qualification"}
NEGATIVE_STATUSES = {"not supported", "contradicts", "contradicted", "contradicted by source",
                     "not_supported", "not judged", "not_judged"}
_GENERIC_SOURCES = {"", "none", "analysis", "student", "not applicable", "n/a"}


def _norm_claim(claim, index):
    claim = dict(claim or {})
    norm = normalize_claim(claim)
    kind = str(claim.get("kind") or "").strip().casefold()
    status = normal_text(claim.get("status") or claim.get("judgment") or "")
    if kind not in ("cited", "uncited"):
        kind = "cited" if status else "uncited"
    source_keys = list(norm.get("source_keys") or [])
    expected = normal_text(claim.get("expected_source") or "")
    if not source_keys and expected and expected not in _GENERIC_SOURCES:
        source_keys = [expected]
    return {
        "claim_id": str(claim.get("claim_id") or claim.get("id") or f"claim-{index + 1}"),
        "kind": kind,
        "status": status,
        "text": norm.get("text", ""),
        "entity": norm.get("entity", ""),
        "predicate": norm.get("predicate", ""),
        "value": norm.get("value", ""),
        "date": norm.get("date", ""),
        "polarity": norm.get("polarity", "positive"),
        "source_keys": sorted(set(source_keys)),
        "locator": str(claim.get("locator") or claim.get("paragraph_id") or ""),
        "paragraph_id": str(claim.get("paragraph_id") or ""),
        "order": claim.get("order"),
        "confidence": float(norm.get("confidence", 1.0)),
        "citation_id": str(claim.get("citation_id") or ""),
    }


def _key(claim):
    return claim_key({
        "entity": claim["entity"], "predicate": claim["predicate"],
        "value": claim["value"], "date": claim["date"],
        "polarity": claim["polarity"], "source_keys": claim["source_keys"],
        "text": claim["text"],
    }, include_source=True)


def _add_locator(entry, claim):
    locator = claim.get("locator") or claim.get("paragraph_id")
    if locator and locator not in entry["locators"]:
        entry["locators"].append(locator)


def build_ledger(claims):
    """Classify document-order claims and attach repeat locators to primaries."""
    indexed = [_norm_claim(claim, i) for i, claim in enumerate(claims or [])]
    indexed.sort(key=lambda row: (row["order"] if isinstance(row["order"], int) else 10**9,
                                  row["paragraph_id"], row["claim_id"]))
    entries = []
    by_key = OrderedDict()
    for claim in indexed:
        key = _key(claim)
        prior = by_key.get(key, [])
        disposition = "separate"
        primary = None
        reason = ""
        if claim["confidence"] < 0.5:
            disposition = "low_confidence_separate"
            reason = "low_confidence_non_match"
        elif claim["kind"] == "cited":
            disposition = "cited_occurrence"
            reason = "prior_citation"
        else:
            coverage = next((e for e in prior
                             if e["kind"] == "cited" and e["status"] in COVERED_STATUSES), None)
            if coverage is not None:
                disposition = "covered_by_prior_citation"
                reason = "redundant_repetition"
                primary = coverage
            else:
                duplicate = next((e for e in prior
                                  if e["kind"] == "uncited"
                                  and e["disposition"] in
                                  ("primary_u", "duplicate_of_prior_u")
                                  and e["coverage_primary_id"]), None)
                if duplicate is not None:
                    disposition = "duplicate_of_prior_u"
                    reason = "repeat_u"
                    primary = duplicate
                else:
                    negative = next((e for e in prior
                                     if e["kind"] == "cited" and e["status"] in NEGATIVE_STATUSES), None)
                    if negative is not None:
                        disposition = "primary_u"
                        reason = "prior_negative_no_coverage"
                    else:
                        disposition = "primary_u"
                        reason = "first_uncited_claim"
        entry = {
            **claim,
            "key": key,
            "disposition": disposition,
            "reason": reason,
            "primary_id": primary["claim_id"] if primary else (claim["claim_id"] if disposition == "primary_u" else ""),
            "locators": [],
            "prior_refs": [e["claim_id"] for e in prior],
            "coverage_primary_id": "",
        }
        if disposition == "primary_u":
            entry["coverage_primary_id"] = claim["claim_id"]
        elif primary is not None:
            entry["coverage_primary_id"] = (primary.get("coverage_primary_id")
                                            or primary["claim_id"])
        _add_locator(entry, claim)
        if primary is not None:
            _add_locator(primary, claim)
            # Later repeats remain visible on the primary and keep their own row.
            if claim["claim_id"] not in primary.get("repeat_ids", []):
                primary.setdefault("repeat_ids", []).append(claim["claim_id"])
        entries.append(entry)
        by_key.setdefault(key, []).append(entry)
    primary_u = [e for e in entries if e["disposition"] == "primary_u"]
    covered = [e for e in entries if e["disposition"] == "covered_by_prior_citation"]
    duplicates = [e for e in entries if e["disposition"] == "duplicate_of_prior_u"]
    return {
        "schema": VERSION,
        "entries": entries,
        "primary_u": [e["claim_id"] for e in primary_u],
        "covered": [e["claim_id"] for e in covered],
        "duplicates": [e["claim_id"] for e in duplicates],
        "counts": {
            "claimed": len(entries),
            "primary_u": len(primary_u),
            "covered_by_prior_citation": len(covered),
            "duplicate_of_prior_u": len(duplicates),
            "separate": sum(1 for e in entries if e["disposition"] in
                            ("separate", "low_confidence_separate")),
        },
        "locators_by_primary": {e["claim_id"]: e.get("locators", [])
                                for e in entries if e.get("locators")},
    }


def disposition_map(ledger):
    """Map claim ids to dispositions for callers/inventory writers."""
    return {entry["claim_id"]: entry["disposition"]
            for entry in (ledger or {}).get("entries", [])}


def _source_keys(item):
    keys = list(item.get("source_keys") or [])
    for source in item.get("sources") or []:
        if isinstance(source, dict):
            key = source.get("source_key") or source.get("r_id")
            if key and key not in keys:
                keys.append(str(key))
    expected = str(item.get("expected_source") or "").strip()
    if expected and expected.casefold() not in _GENERIC_SOURCES and expected not in keys:
        keys.append(expected)
    if item.get("apparent_source_r_id") and item["apparent_source_r_id"] not in keys:
        keys.append(str(item["apparent_source_r_id"]))
    return keys


def claims_from_findings(findings):
    """Convert final findings records into R193 claims (structured fields win)."""
    claims = []
    for occurrence in (findings or {}).get("occurrences", []) or []:
        if not isinstance(occurrence, dict) or not occurrence.get("id"):
            continue
        claims.append({
            "claim_id": occurrence["id"],
            "kind": "cited",
            "status": occurrence.get("judgment") or occurrence.get("status") or "",
            "text": occurrence.get("statement") or occurrence.get("text") or "",
            "entity": occurrence.get("entity", ""),
            "predicate": occurrence.get("predicate", ""),
            "value": occurrence.get("value", ""),
            "date": occurrence.get("date", ""),
            "polarity": occurrence.get("polarity", "positive"),
            "source_keys": _source_keys(occurrence),
            "locator": occurrence.get("locator") or occurrence.get("paragraph_id") or "",
            "paragraph_id": occurrence.get("paragraph_id") or "",
            "order": occurrence.get("order") if isinstance(occurrence.get("order"), int) else None,
        })
    for item in (findings or {}).get("uncited", []) or []:
        if not isinstance(item, dict) or not item.get("id"):
            continue
        claims.append({
            "claim_id": item["id"],
            "kind": "uncited",
            "text": item.get("statement") or item.get("text") or "",
            "entity": item.get("entity", ""),
            "predicate": item.get("predicate", ""),
            "value": item.get("value", ""),
            "date": item.get("date", ""),
            "polarity": item.get("polarity", "positive"),
            "source_keys": _source_keys(item),
            "locator": item.get("locator") or item.get("paragraph_id") or "",
            "paragraph_id": item.get("paragraph_id") or "",
            "order": item.get("order") if isinstance(item.get("order"), int) else None,
            "confidence": item.get("confidence", 1.0),
        })
    return claims


def annotate_findings(findings):
    """Return (annotated copy, ledger, counts) with U repeat dispositions.

    Repeats remain in the U list; `deduplicated` marks entries that must not
    add a second independent B count. Primary U items remain primary findings.
    """
    ledger = build_ledger(claims_from_findings(findings))
    by_id = {entry["claim_id"]: entry for entry in ledger["entries"]}
    annotated = {**(findings or {})}
    uncited = []
    for item in (findings or {}).get("uncited", []) or []:
        if not isinstance(item, dict):
            uncited.append(item)
            continue
        entry = by_id.get(item.get("id"), {})
        row = dict(item)
        disposition = entry.get("disposition", "primary_u" if entry else "")
        row["prior_claim_disposition"] = disposition
        row["prior_claim_primary"] = entry.get("primary_id", "")
        row["prior_claim_reason"] = entry.get("reason", "")
        row["prior_claim_deduplicated"] = disposition in (
            "covered_by_prior_citation", "duplicate_of_prior_u")
        if row["prior_claim_deduplicated"] and entry.get("primary_id"):
            row["prior_claim_locator"] = next(
                (loc for loc in (entry.get("locators") or []) if loc), "")
        uncited.append(row)
    annotated["uncited"] = uncited
    primary_u = [row for row in uncited if isinstance(row, dict)
                 and not row.get("prior_claim_deduplicated")]
    return annotated, ledger, {
        "uncited_entries": len(uncited),
        "primary_uncited": len(primary_u),
        "covered": len(ledger.get("covered", [])),
        "duplicates": len(ledger.get("duplicates", [])),
    }


def uncited_annotations(findings):
    """Map U id -> ledger metadata without copying the whole findings."""
    _, ledger, _counts = annotate_findings(findings)
    return {entry["claim_id"]: entry for entry in ledger.get("entries", [])
            if entry.get("kind") == "uncited"}
