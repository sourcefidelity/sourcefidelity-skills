"""R132 structured-source verification for checkable uncited facts."""
from __future__ import annotations

import re

VERSION = "structured-verification-v1"
CLAIM_TYPES = {
    "bibliographic": r"\b(?:doi|isbn|journal|article|book|edition|publication|"
                       r"volume|issue|pages?|author|publisher)\b",
    "numeric_statistical": r"\b(?:%|percent|rate|average|median|statistic|"
                            r"population|survey|sample|index|ratio|per cent)\b",
    "legal": r"\b(?:statute|legislation|act|court|case|jurisdiction|regulation|"
              r"tribunal|directive|judgment|article \d+)\b",
    "corporate_financial": r"\b(?:revenue|profit|market cap|share price|filing|"
                           r"sec|companies house|acquisition|merger|earnings|"
                           r"balance sheet|investment|valuation)\b",
    "scientific": r"\b(?:protein|gene|genome|cell|clinical|trial|dose|molecule|"
                   r"species|experiment|assay|protein data bank|pdb|genbank)\b",
    "historical_date": r"\b(?:century|annexed|founded|independence|treaty|war|"
                        r"dynasty|colonial|empire|reign|established in)\b",
    "geographic": r"\b(?:capital|border|province|region|municipality|coordinates|"
                   r"latitude|longitude|located|area of)\b",
    "definitional": r"\b(?:is defined as|means that|refers to|definition of|"
                    r"is the term for)\b",
}
_ADAPTERS = {
    "bibliographic": ["crossref", "datacite", "openalex"],
    "numeric_statistical": ["world_bank", "oecd", "eurostat", "imf", "fred",
                            "national_statistics"],
    "legal": ["legislation_gov_uk", "eur_lex", "courtlistener", "gazettes"],
    "corporate_financial": ["sec_edgar", "companies_house"],
    "scientific": ["clinicaltrials_gov", "pdb", "genbank", "pubmed", "arxiv"],
    "historical_date": ["national_archives", "world_bank", "oecd"],
    "geographic": ["geonames", "national_statistics"],
    "definitional": ["domain_expert"],
}


def classify_claim(text):
    """Classify a checkable claim into a structured-source type."""
    text = str(text or "")
    scores = {name: len(re.findall(pattern, text, re.I))
              for name, pattern in CLAIM_TYPES.items()}
    best = max(scores, key=scores.get) if scores else "definitional"
    if scores.get(best, 0) == 0:
        return "unclassified"
    return best


def adapters_for(claim_type):
    return list(_ADAPTERS.get(claim_type, []))


def _value_equal(left, right, units=None):
    try:
        a, b = float(str(left).replace(",", "")), float(str(right).replace(",", ""))
    except (TypeError, ValueError):
        return str(left or "").strip().casefold() == str(right or "").strip().casefold()
    if units and str(units.get("left", "")).casefold() != str(units.get("right", "")).casefold():
        return False
    return a == b


def verify(claim, candidates, claim_type=None, reviewed=False):
    """Compare a structured claim against authoritative candidates.

    `candidates` carry ``fields`` (entity, period, jurisdiction, edition,
    units, value). Only a reviewed direct conflict may become a report flag;
    no record never means false.
    """
    text = str(claim or "")
    claim_type = claim_type or classify_claim(text)
    result = {"schema": VERSION, "claim_type": claim_type,
              "adapters": adapters_for(claim_type), "status": "", "flag": False,
              "candidates": list(candidates or []), "reason": ""}
    if claim_type == "definitional":
        result["status"] = "requires_domain_expert"
        result["reason"] = "definitional claims need domain review, not a source record"
        return result
    if claim_type not in _ADAPTERS or claim_type == "unclassified":
        result["status"] = "not_covered_by_profile"
        result["reason"] = "no structured-source profile covers this claim"
        return result
    candidates = list(candidates or [])
    if not candidates:
        result["status"] = "no_authoritative_record"
        result["reason"] = "absence of a record is not evidence of falsity"
        return result
    if len(candidates) > 1:
        result["status"] = "ambiguous_record"
        result["reason"] = "multiple authoritative records need disambiguation"
        return result
    candidate = candidates[0]
    fields = candidate.get("fields") or {}
    claim_fields = candidate.get("claim_fields") or {}
    entity_ok = (not fields.get("entity") or not claim_fields.get("entity")
                 or str(fields["entity"]).casefold() in str(claim_fields["entity"]).casefold()
                 or str(claim_fields["entity"]).casefold() in str(fields["entity"]).casefold())
    period_ok = (not fields.get("period") or not claim_fields.get("period")
                 or str(fields["period"]) == str(claim_fields["period"]))
    jurisdiction_ok = (not fields.get("jurisdiction") or not claim_fields.get("jurisdiction")
                       or str(fields["jurisdiction"]).casefold() == str(claim_fields["jurisdiction"]).casefold())
    edition_ok = (not fields.get("edition") or not claim_fields.get("edition")
                  or str(fields["edition"]).casefold() == str(claim_fields["edition"]).casefold())
    value_ok = _value_equal(fields.get("value", claim_fields.get("value")),
                            claim_fields.get("value", fields.get("value")),
                            {"left": fields.get("unit", ""), "right": claim_fields.get("unit", "")})
    if entity_ok and period_ok and jurisdiction_ok and edition_ok and value_ok:
        result["status"] = "matches_authoritative"
        result["reason"] = "entity, period, jurisdiction, edition, units and value agree"
        return result
    result["status"] = "conflicts_authoritative"
    result["reason"] = "a matched authoritative record directly conflicts"
    result["flag"] = bool(reviewed)
    if not reviewed:
        result["reason"] += "; conflict must be reviewed before it can become a report flag"
    return result
