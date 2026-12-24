"""R161/R162/R167/R168 atomic claims and structured coverage.

Splits U and cited statements into atomic claims with stable IDs while leaving
the existing occurrence/U entries and counts unchanged. Status vocabularies
distinguish uncited factual claims, uncited-reference matches, nearby-citation
coverage, prior-citation coverage, analysis, quotations without citation,
source_required and unresolved.
"""
from __future__ import annotations

import re

from .sentence_split import source_sentence_spans

VERSION = "claim-coverage-v1"
U_STATUSES = (
    "uncited_factual_claim", "uncited_reference_match", "covered_by_citation",
    "covered_by_prior_citation", "analysis", "quotation_without_citation",
    "source_required", "unresolved",
)
CITED_STATUSES = ("supported", "qualified", "not_established", "contradicted", "not_assessed")
_JUDGMENT = {
    "supports": "supported", "qualified or mixed": "qualified", "qualified": "qualified",
    "contradicts": "contradicted", "not supported": "not_established",
    "not judged": "not_assessed",
}
_VERB = re.compile(
    r"\b(earned|grossed|made|released|opened|premiered|announced|sold|reported|"
    r"increased|decreased|fell|rose|bought|acquired|sold|launched|produced|"
    r"directed|starred|featured|won|received|reached|held|had|has|is|was|were|"
    r"said|stated|argued|found|showed)\b", re.I)
_VALUE = re.compile(
    r"(\$\s?\d[\d.,]*(?:\s?(?:million|billion|thousand))?|"
    r"\d[\d.,]*\s?(?:%|million|billion|thousand|people|households|tickets|"
    r"minutes|hours|episodes|seasons)|"
    r"\b(?:19|20)\d{2}\b|"
    r"\b(?:January|February|March|April|May|June|July|August|September|October|"
    r"November|December)\s+\d{1,2},?\s+(?:19|20)\d{2}\b)", re.I)
_ENTITY = re.compile(r"\b(?:[A-Z][A-Za-z0-9'’&.-]+(?:\s+[A-Z][A-Za-z0-9'’&.-]+){0,4})\b")
_ANALYSIS = re.compile(
    r"\b(?:groundbreaking|iconic|profound|masterpiece|brilliant|flawed|"
    r"remarkable|disappointing|arguably|perhaps|I argue|we argue|sig­nificant|"
    r"significant|important|suggests that)\b", re.I)
_QUOTE = re.compile(r"[\"“][^\"”]{12,}[\"”]")
_CLAUSE_CUT = re.compile(
    r";|,\s+(?=(?i:and|but|while|whereas)\b)|"
    r"\s+and\s+(?=(?:its|their|the|a|an|this|these|it|they|[A-Z]))")


def _clauses(text):
    if not text:
        return []
    spans = source_sentence_spans(text) or [(0, len(text))]
    out = []
    for start, end in spans:
        body = text[start:end]
        cursor = 0
        for match in _CLAUSE_CUT.finditer(body):
            cut = match.start()
            if body[cursor:cut].strip():
                out.append((start + cursor, start + cut, body[cursor:cut].strip()))
            cursor = match.end()
        if body[cursor:].strip():
            out.append((start + cursor, end, body[cursor:].strip()))
    return out


def _fields(text):
    value = _VALUE.search(text)
    verb = _VERB.search(text)
    entity = ""
    for match in _ENTITY.finditer(text):
        candidate = match.group(0).strip()
        if candidate.casefold() in {"the", "this", "these", "that", "it", "its"}:
            continue
        entity = candidate
        break
    date = ""
    date_match = re.search(r"\b(?:19|20)\d{2}\b", text)
    if date_match:
        date = date_match.group(0)
    value_text = value.group(1).strip() if value else ""
    if value_text == date:
        value_text = ""
    return {
        "entity": entity,
        "predicate": verb.group(1).casefold() if verb else "",
        "value": value_text,
        "date": date,
    }


def _status(text, u):
    explicit = str(u.get("status") or u.get("u_status") or "")
    if explicit in U_STATUSES:
        return explicit
    if u.get("prior_claim_disposition") in ("covered_by_prior_citation", "duplicate_of_prior_u"):
        return "covered_by_prior_citation"
    if u.get("apparent_uncited_r_id") or u.get("uncited_reference_match"):
        return "uncited_reference_match"
    if u.get("continuation_result") == "covered":
        return "covered_by_citation"
    if _QUOTE.search(text) and not re.search(r"\((?:[^()]*\b(?:19|20)\d{2})", text):
        return "quotation_without_citation"
    if _ANALYSIS.search(text) and not _VALUE.search(text):
        return "analysis"
    if u.get("expected_source") and _VALUE.search(text):
        return "source_required"
    return "uncited_factual_claim"


def atomic_claims(text, parent_id, expected_source="", status="uncited_factual_claim"):
    claims = []
    for number, (start, end, clause) in enumerate(_clauses(text), 1):
        fields = _fields(clause)
        if not clause.strip():
            continue
        claims.append({
            "claim_id": f"{parent_id}.{number}",
            "parent_id": parent_id,
            "text": clause,
            "span": [start, end],
            "entity": fields["entity"],
            "predicate": fields["predicate"],
            "value": fields["value"],
            "date": fields["date"],
            "expected_source": expected_source,
            "status": status,
            "evidence": [],
        })
    return claims


def _cited_status(judgment):
    return _JUDGMENT.get(str(judgment or "").strip().casefold(), "not_assessed")


def annotate_findings(findings):
    """Attach R161/R162/R168 U coverage and R167 cited coverage in place-safe form."""
    updated = {**(findings or {})}
    uncited = []
    for item in (findings or {}).get("uncited", []) or []:
        if not isinstance(item, dict):
            uncited.append(item)
            continue
        row = dict(item)
        text = row.get("statement") or row.get("text") or ""
        status = _status(text, row)
        claims = atomic_claims(text, row.get("id", "U"), row.get("expected_source", ""), status)
        if claims:
            claims[0]["status"] = status
        row["claim_status"] = status
        row["claim_coverage"] = claims
        if not any(row.get(field) for field in
                   ("academic_practice", "issue_type", "issue_types", "flags", "b_issue")):
            row["academic_practice"] = ["uncited substantive passage"]
        uncited.append(row)
    updated["uncited"] = uncited
    occurrences = []
    for item in (findings or {}).get("occurrences", []) or []:
        if not isinstance(item, dict):
            occurrences.append(item)
            continue
        row = dict(item)
        text = row.get("statement") or ""
        status = _cited_status(row.get("judgment"))
        claims = atomic_claims(text, row.get("id", "C"), "", status)
        if claims:
            for claim in claims:
                claim["source_r_ids"] = list(row.get("cited_r_ids") or [])
                claim["evidence"] = [src.get("evidence", "") for src in row.get("sources") or []
                                     if isinstance(src, dict) and src.get("evidence")]
        row["claim_coverage"] = claims
        occurrences.append(row)
    updated["occurrences"] = occurrences
    return updated


def status_counts(findings):
    """Counts of U statuses from claim_coverage (or U-level status fallback)."""
    counts = {status: 0 for status in U_STATUSES}
    for item in (findings or {}).get("uncited", []) or []:
        if not isinstance(item, dict):
            continue
        claims = item.get("claim_coverage") or []
        if claims:
            for claim in claims:
                status = claim.get("status")
                if status in counts:
                    counts[status] += 1
        else:
            status = item.get("claim_status") or item.get("status") or "uncited_factual_claim"
            if status in counts:
                counts[status] += 1
    return counts


def cited_counts(findings):
    counts = {status: 0 for status in CITED_STATUSES}
    for item in (findings or {}).get("occurrences", []) or []:
        for claim in (item or {}).get("claim_coverage") or []:
            status = claim.get("status")
            if status in counts:
                counts[status] += 1
    return counts


def validate_coverage(findings):
    errors = []
    seen = set()
    for item in (findings or {}).get("uncited", []) or []:
        if not isinstance(item, dict):
            continue
        claims = item.get("claim_coverage")
        if not isinstance(claims, list) or not claims:
            errors.append(f"{item.get('id')}: missing claim_coverage")
            continue
        for claim in claims:
            if claim.get("status") not in U_STATUSES:
                errors.append(f"{claim.get('claim_id')}: bad U claim status")
            if claim.get("claim_id") in seen:
                errors.append(f"{claim.get('claim_id')}: duplicate claim id")
            seen.add(claim.get("claim_id"))
            if claim.get("parent_id") != item.get("id"):
                errors.append(f"{claim.get('claim_id')}: parent mismatch")
    for item in (findings or {}).get("occurrences", []) or []:
        if not isinstance(item, dict):
            continue
        claims = item.get("claim_coverage")
        if not isinstance(claims, list) or not claims:
            errors.append(f"{item.get('id')}: missing cited claim_coverage")
            continue
        for claim in claims:
            if claim.get("status") not in CITED_STATUSES:
                errors.append(f"{claim.get('claim_id')}: bad cited claim status")
            if claim.get("claim_id") in seen:
                errors.append(f"{claim.get('claim_id')}: duplicate claim id")
            seen.add(claim.get("claim_id"))
    return errors
