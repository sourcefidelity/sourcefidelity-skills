"""Uncited claim verification: independent factual-accuracy checks.

This layer is deliberately separate from attribution (Category B) and from
source-use judgments (Supports/Qualified/Contradicts).  It verifies eligible
atomic claims in uncited substantive passages against external evidence and
records one evidence-bearing verdict per claim.  Only a direct, sufficiently
evidenced contradiction becomes a factual-accuracy finding (`V#`).
"""
from __future__ import annotations

import hashlib
import re
import urllib.parse
from datetime import datetime, timezone

from . import uncited_claims as uc

VERSION = "uncited-claim-verification-v1"
REQUEST_VERSION = "uncited-claim-verification-request-v1"
RESPONSE_VERSION = "uncited-claim-verification-response-v1"
STATUSES = ("supported", "qualified", "contradicted", "not_established", "not_assessed")
RESPONSE_STATUSES = STATUSES + ("excluded",)
SOURCE_TYPES = ("primary_official", "peer_reviewed", "reference_work",
                "major_reporting", "other")
AUTHORITATIVE = {"primary_official"}
RELIABLE_SECONDARY = {"peer_reviewed", "reference_work", "major_reporting"}
ELIGIBLE_STATUSES = ("uncited_factual_claim", "source_required")
DEFAULT_BUDGET = 15
RETRY_REASONS = ("not_completed", "worker_invalid", "route_error", "timeout",
                 "budget_exhausted", "pending_verification")
# U-level fields that show the apparent source has already been identified.
_APPARENT_FIELDS = ("apparent_source_r_id", "apparent_uncited_r_id",
                    "cited_match_label", "cited_source_match",
                    "uncited_reference_match")
_NO_APPARENT_VALUES = {"", "none", "n/a", "not identified", "unknown",
                       "not_applicable", "not applicable"}


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def normalize_text(value):
    return " ".join(str(value or "").split())


def text_hash(value):
    return hashlib.sha256(normalize_text(value).encode("utf-8")).hexdigest()


def _has_apparent_source(u):
    if any(u.get(field) for field in _APPARENT_FIELDS):
        return True
    value = str(u.get("apparent_source") or "").strip().casefold()
    return bool(value and value not in _NO_APPARENT_VALUES)


def _findings_with_coverage(findings):
    uncited = (findings or {}).get("uncited") or []
    if any(isinstance(u, dict) and not u.get("claim_coverage") for u in uncited):
        return uc.annotate_findings(findings)
    return findings or {}


def _specificity(text, claim):
    fields = {key: claim.get(key) or "" for key in
              ("entity", "predicate", "value", "date")}
    if not any(fields.values()):
        fields = uc._fields(text)
    signals = {str(value).casefold() for value in claim.get("signals") or []}
    score = 0
    if fields.get("value"):
        score += 3
    elif re.search(r"\d", text):
        score += 2
    if fields.get("date"):
        score += 2
    if fields.get("entity"):
        score += 1
    if fields.get("predicate"):
        score += 1
    if "name" in signals:
        score += 1
    if len(text.split()) >= 8:
        score += 1
    if claim.get("expected_source"):
        score += 1
    return score


def eligible_claims(findings):
    """Eligible atomic claims in paper order, with deterministic specificity."""
    findings = _findings_with_coverage(findings)
    rows = []
    for u_index, u in enumerate(findings.get("uncited", []) or []):
        if not isinstance(u, dict) or _has_apparent_source(u):
            continue
        signals = sorted({str(value).casefold() for value in u.get("signals") or []})
        for c_index, claim in enumerate(u.get("claim_coverage") or []):
            if not isinstance(claim, dict):
                continue
            if claim.get("status") not in ELIGIBLE_STATUSES:
                continue
            text = normalize_text(claim.get("text") or u.get("statement") or "")
            if not text:
                continue
            row = {
                "claim_id": claim.get("claim_id", f"{u.get('id', 'U')}.{c_index + 1}"),
                "u_id": u.get("id", ""),
                "text": text,
                "text_sha256": text_hash(text),
                "locator": u.get("locator") or u.get("paragraph_id") or "",
                "paragraph_id": u.get("paragraph_id", ""),
                "expected_source": claim.get("expected_source") or u.get("expected_source", ""),
                "signals": signals,
                "specificity": _specificity(text, claim),
                "order": len(rows),
            }
            rows.append(row)
    return rows


def triage_order(claims):
    """Specificity first, then paper order; stable for equal scores."""
    return sorted(claims, key=lambda row: (-int(row.get("specificity") or 0),
                                           int(row.get("order") or 0)))


def _host(url):
    try:
        host = urllib.parse.urlsplit(str(url)).hostname or ""
    except ValueError:
        host = ""
    return host.casefold().removeprefix("www.")


def normalize_evidence(items):
    """Validate and normalize evidence rows; return (rows, errors)."""
    if items is None:
        return [], []
    if not isinstance(items, list):
        return [], ["evidence must be a list"]
    rows, errors = [], []
    for index, item in enumerate(items, 1):
        label = f"evidence[{index}]"
        if not isinstance(item, dict):
            errors.append(f"{label}: must be an object")
            continue
        source_type = str(item.get("source_type") or "").strip().casefold()
        if source_type not in SOURCE_TYPES:
            errors.append(f"{label}: bad source_type {source_type!r}")
        title = normalize_text(item.get("title"))[:400]
        if not title:
            errors.append(f"{label}: missing title")
        publisher = normalize_text(item.get("publisher"))[:200]
        url = str(item.get("url") or "").strip()
        if not url.lower().startswith(("http://", "https://")) or not _host(url):
            errors.append(f"{label}: missing or invalid http(s) url")
        accessed = str(item.get("accessed_at") or "").strip()
        if not re.match(r"^\d{4}-\d{2}-\d{2}", accessed):
            errors.append(f"{label}: accessed_at must be an ISO date")
        quote = normalize_text(item.get("quote"))
        if len(quote) < 8:
            errors.append(f"{label}: missing evidence quote")
        locator = normalize_text(item.get("locator"))[:200]
        rows.append({"source_type": source_type, "title": title,
                     "publisher": publisher, "url": url,
                     "accessed_at": accessed[:40], "quote": quote,
                     "locator": locator,
                     "snapshot_path": str(item.get("snapshot_path") or "")[:400],
                     "snapshot_sha256": str(item.get("snapshot_sha256") or "")[:64],
                     "snapshot_kind": str(item.get("snapshot_kind") or "")[:40]})
    return rows, errors


def evidence_strength(evidence):
    """Count authoritative and independent reliable secondary sources."""
    primary = sum(1 for item in evidence
                  if item.get("source_type") in AUTHORITATIVE)
    hosts = {_host(item.get("url")) for item in evidence
             if item.get("source_type") in RELIABLE_SECONDARY}
    hosts.discard("")
    independent = len(hosts)
    return {"primary": primary, "independent_secondary": independent,
            "sufficient": bool(primary >= 1 or independent >= 2),
            "reliable": bool(primary >= 1 or independent >= 1)}


def _base_record(claim):
    return {"claim_id": claim.get("claim_id", ""),
            "u_id": claim.get("u_id", ""),
            "text": claim.get("text", ""),
            "text_sha256": claim.get("text_sha256") or text_hash(claim.get("text", "")),
            "locator": claim.get("locator", ""),
            "expected_source": claim.get("expected_source", ""),
            "status": "not_assessed", "confidence": "", "reason": "",
            "skip_reason": "", "evidence": [], "checked_at": "",
            "complete": False, "invalid_detail": "", "v_id": ""}


def pending_record(claim):
    record = _base_record(claim)
    record["skip_reason"] = "pending_verification"
    return record


def not_assessed_record(claim, skip_reason, reason=""):
    record = _base_record(claim)
    record.update({"status": "not_assessed", "skip_reason": skip_reason,
                   "reason": reason, "checked_at": now(), "complete": True})
    return record


def invalid_record(claim, detail):
    record = _base_record(claim)
    record.update({"status": "not_assessed", "skip_reason": "worker_invalid",
                   "reason": "invalid worker response", "checked_at": now(),
                   "complete": True, "invalid_detail": str(detail)[:500]})
    return record


def normalize_response_claim(raw, claim):
    """Validate one worker claim response; return a complete canonical record."""
    if not isinstance(raw, dict):
        raise ValueError("claim result must be an object")
    verdict = str(raw.get("verdict") or "").strip().casefold()
    if verdict not in RESPONSE_STATUSES:
        raise ValueError(f"bad verdict {verdict!r}")
    confidence = str(raw.get("confidence") or "medium").strip().casefold()
    if confidence not in {"high", "medium", "low"}:
        raise ValueError(f"bad confidence {confidence!r}")
    reason = normalize_text(raw.get("reason"))[:1000]
    skip_reason = normalize_text(raw.get("skip_reason"))[:120]
    evidence, errors = normalize_evidence(raw.get("evidence"))
    status = "not_assessed" if verdict == "excluded" else verdict
    if verdict in ("excluded", "not_assessed") and not skip_reason:
        errors.append("excluded/not_assessed requires skip_reason")
    if verdict in ("supported", "contradicted"):
        strength = evidence_strength(evidence)
        if not strength["sufficient"]:
            errors.append(
                "insufficient evidence: require one primary_official source or "
                "two independent reliable secondary sources")
    if verdict == "qualified":
        if not evidence_strength(evidence)["reliable"]:
            errors.append("qualified requires at least one reliable source")
    if verdict == "contradicted" and not reason:
        errors.append("contradicted requires a reason")
    if errors:
        raise ValueError("; ".join(errors))
    record = _base_record(claim)
    record.update({"status": status, "confidence": confidence,
                   "reason": reason, "skip_reason": skip_reason,
                   "evidence": evidence, "checked_at": now(), "complete": True})
    return record


def is_final(record):
    if not isinstance(record, dict) or record.get("status") not in STATUSES:
        return False
    if not record.get("complete"):
        return False
    if (record.get("status") == "not_assessed"
            and record.get("skip_reason") in RETRY_REASONS):
        return False
    return True


def record_counts(records, opt_out=False):
    counts = {status: 0 for status in STATUSES}
    reasons = {}
    for record in records:
        status = record.get("status")
        if status not in counts:
            status = "not_assessed"
        counts[status] += 1
        if status == "not_assessed":
            reason = record.get("skip_reason") or "unspecified"
            reasons[reason] = reasons.get(reason, 0) + 1
    counts["eligible"] = len(records)
    counts["checked"] = len(records) - counts["not_assessed"]
    counts["findings"] = counts["contradicted"]
    counts["opt_out"] = bool(opt_out)
    counts["not_assessed_reasons"] = reasons
    return counts


def assign_v_ids(records):
    """Assign stable V# IDs to contradicted records in current claim order."""
    number = 0
    for record in records:
        if record.get("status") == "contradicted":
            number += 1
            record["v_id"] = f"V{number}"
        else:
            record["v_id"] = ""
    return records


def _finding_from(record):
    return {"id": record.get("v_id", ""), "claim_id": record.get("claim_id", ""),
            "u_id": record.get("u_id", ""), "text": record.get("text", ""),
            "verdict": "contradicted", "confidence": record.get("confidence", ""),
            "reason": record.get("reason", ""),
            "evidence": list(record.get("evidence") or [])}


def build_block(paper_id, records, budget=DEFAULT_BUDGET, opt_out=False,
                generated_at=""):
    counts = record_counts(records, opt_out)
    findings = [_finding_from(record) for record in records
                if record.get("status") == "contradicted" and record.get("v_id")]
    return {"schema": VERSION, "paper_id": paper_id,
            "generated_at": generated_at or now(),
            "budget": budget, "opt_out": bool(opt_out),
            "counts": counts, "claims": records, "findings": findings}


def summary_block(block):
    """Compact block stored in summary.json (counts + V findings)."""
    block = block if isinstance(block, dict) else {}
    counts = block.get("counts") or record_counts(block.get("claims") or [],
                                                   block.get("opt_out", False))
    return {"schema": block.get("schema", VERSION),
            "generated_at": block.get("generated_at", ""),
            "budget": block.get("budget", DEFAULT_BUDGET),
            "opt_out": bool(block.get("opt_out")),
            "counts": counts,
            "findings": list(block.get("findings") or [])}


def validate_block(block, eligible_ids=None):
    """Errors for a malformed or contradictory verification block."""
    errors = []
    if not isinstance(block, dict) or block.get("schema") != VERSION:
        return ["uncited claim verification block missing or wrong schema"]
    records = block.get("claims")
    if not isinstance(records, list):
        return ["uncited claim verification claims must be a list"]
    seen = set()
    for record in records:
        if not isinstance(record, dict):
            errors.append("uncited claim verification claim must be an object")
            continue
        cid = record.get("claim_id")
        if not cid or cid in seen:
            errors.append(f"{cid or '?'}: duplicate or missing claim_id")
        seen.add(cid)
        status = record.get("status")
        if status not in STATUSES:
            errors.append(f"{cid or '?'}: bad verification status {status!r}")
            continue
        if not record.get("complete"):
            errors.append(f"{cid}: verification record is not complete")
        if status == "not_assessed" and not record.get("skip_reason"):
            errors.append(f"{cid}: not_assessed requires skip_reason")
        if status in ("contradicted", "supported"):
            evidence, eerrors = normalize_evidence(record.get("evidence"))
            if eerrors:
                errors.extend(f"{cid}: {error}" for error in eerrors)
            if not evidence_strength(evidence)["sufficient"]:
                errors.append(f"{cid}: {status} lacks sufficient evidence")
        if status == "qualified":
            evidence, eerrors = normalize_evidence(record.get("evidence"))
            if eerrors:
                errors.extend(f"{cid}: {error}" for error in eerrors)
            if not evidence_strength(evidence)["reliable"]:
                errors.append(f"{cid}: qualified lacks a reliable source")
        if status == "contradicted" and not record.get("v_id"):
            errors.append(f"{cid}: contradicted record has no V id")
        if status != "contradicted" and record.get("v_id"):
            errors.append(f"{cid}: non-contradicted record has V id")
    expected = record_counts(records, block.get("opt_out", False))
    if block.get("counts") != expected:
        errors.append("uncited claim verification counts do not match claims")
    findings = block.get("findings")
    if not isinstance(findings, list):
        errors.append("uncited claim verification findings must be a list")
    else:
        finding_ids = {item.get("id") for item in findings if isinstance(item, dict)}
        expected_ids = {r.get("v_id") for r in records
                        if isinstance(r, dict) and r.get("status") == "contradicted"}
        if finding_ids != expected_ids:
            errors.append("uncited claim verification findings do not match V ids")
    if eligible_ids is not None and seen != set(eligible_ids):
        errors.append("uncited claim verification claim ids do not match eligible claims")
    return errors
