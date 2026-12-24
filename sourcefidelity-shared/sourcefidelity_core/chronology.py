"""R190 chronological feasibility for event-specific citations.

A source published before the specific event it is cited for cannot support
that event claim. General theoretical claims are not flagged; same-year,
undated or missing event dates stay unresolved rather than findings.
"""
from __future__ import annotations

import re

VERSION = "chronology-feasibility-v1"
_EVENT = re.compile(
    r"\b(?:releas(?:e|ed)|premiere(?:d)?|campaign|acquisition|acquir(?:ed|ing)|"
    r"sold|sale|box[- ]office|gross(?:ed|ing)?|opening|launched|launch|"
    r"announced|aired|broadcast|streaming|distribution|licens(?:e|ed|ing)|"
    r"merger|settlement|filed|sued|quarter|revenue|tournament|election|"
    r"published|publication|cut|banned|withdrawn)\b", re.I)
_THEORY = re.compile(
    r"\b(?:argues?|theor(?:y|etical)|framework|concept(?:ual)?|perspective|"
    r"approach|literature|paradigm|model of|scholar(?:ly|s)?|analysis)\b", re.I)
_YEAR = re.compile(r"\b((?:1[6-9]|20)\d{2})\b")
_CITATION = re.compile(r"\([^()\n]{1,160}?(?:1[6-9]|20)\d{2}[a-z]?[^()\n]*\)")


def _strip_citations(text):
    return _CITATION.sub(" ", str(text or ""))


def _years(text):
    return [int(match.group(1)) for match in _YEAR.finditer(text or "")]


def source_year(record):
    identity = (record or {}).get("identity") or {}
    for field in ("year", "date", "publication_year"):
        match = _YEAR.search(str(identity.get(field) or record.get(field) or ""))
        if match:
            return int(match.group(1))
    return None


def event_year(statement):
    body = _strip_citations(statement)
    years = _years(body)
    if not years:
        return None
    # The latest explicit year is the event under discussion; earlier years
    # may be historical comparisons or the work's own release year.
    return max(years)


def classify(statement, source_years, source_accessible=True):
    """Return one chronology decision for a claim and its cited source(s)."""
    text = str(statement or "")
    event = event_year(text)
    event_specific = bool(_EVENT.search(_strip_citations(text)))
    theory = bool(_THEORY.search(text))
    years = [int(year) for year in source_years if year]
    if not event_specific:
        return {"state": "not_event_specific", "event_year": event,
                "source_years": years, "event_specific": False,
                "reason": "general_or_non_event_claim"}
    if event is None:
        return {"state": "unresolved", "event_year": None,
                "source_years": years, "event_specific": True,
                "reason": "event_date_missing"}
    if not years:
        return {"state": "unresolved", "event_year": event,
                "source_years": [], "event_specific": True,
                "reason": "source_date_missing"}
    if all(year < event for year in years):
        return {"state": "anachronistic_citation", "event_year": event,
                "source_years": years, "event_specific": True,
                "reason": "source_predates_cited_event",
                "review": True,
                "source_accessible": bool(source_accessible)}
    if any(year == event for year in years):
        return {"state": "unresolved", "event_year": event,
                "source_years": years, "event_specific": True,
                "reason": "same_year_publication"}
    return {"state": "feasible", "event_year": event,
            "source_years": years, "event_specific": True,
            "reason": "source_not_predating_event"}


def _ref_map(findings):
    return {ref.get("id"): ref for ref in (findings or {}).get("references", []) or []
            if isinstance(ref, dict) and ref.get("id")}


def _source_works(registry):
    if isinstance(registry, dict) and "works" in registry:
        return registry.get("works") or {}
    return registry or {}


def _source_for_ref(ref, works):
    if not ref:
        return {}
    for key in (ref.get("source_key"), ref.get("id")):
        if key and key in works:
            return works[key]
    return {}


def annotate_findings(findings, registry):
    """Attach chronology decisions and propagate anachronistic citations as B."""
    updated = {**(findings or {})}
    occurrences = []
    refs = _ref_map(updated)
    works = _source_works(registry)
    misrepresented = [dict(item) for item in updated.get("misrepresented", []) or []
                      if isinstance(item, dict)]
    added_mis = {(item.get("r_id"), item.get("source_key")) for item in misrepresented}
    changes = []
    for occ in updated.get("occurrences", []) or []:
        if not isinstance(occ, dict):
            occurrences.append(occ)
            continue
        row = dict(occ)
        rids = list(row.get("cited_r_ids") or [])
        rids += [src.get("r_id") for src in row.get("sources") or []
                 if isinstance(src, dict) and src.get("r_id")]
        rids = list(dict.fromkeys(rid for rid in rids if rid))
        refs_here = [refs[rid] for rid in rids if rid in refs]
        years = []
        for ref in refs_here:
            work = _source_for_ref(ref, works)
            year = source_year(work) or source_year({"identity": ref.get("identifiers") or {}})
            if year and year not in years:
                years.append(year)
        decision = classify(row.get("statement") or "", years)
        row["chronology"] = decision
        if decision["state"] == "anachronistic_citation":
            row["anachronistic_citation"] = True
            prior = row.get("judgment")
            if prior and prior != "Not Supported":
                row["prior_judgment"] = prior
            row["judgment"] = "Not Supported"
            current = row.get("summary_category") or ""
            parts = [p for p in str(current).replace(" ", "").split("+") if p]
            if "B" not in parts:
                parts.append("B")
            row["summary_category"] = "+".join(dict.fromkeys(parts))
            academic = row.get("academic_practice")
            if isinstance(academic, str):
                academic = [academic] if academic else []
            else:
                academic = list(academic or [])
            if "anachronistic citation" not in academic:
                academic.append("anachronistic citation")
            row["academic_practice"] = academic
            if not row.get("sources") and refs_here:
                row["sources"] = [{
                    "r_id": ref.get("id", ""), "source_key": ref.get("source_key", ""),
                    "evidence": f"source year {years} predates the event year {decision['event_year']}",
                    "contribution": "source predates the cited event",
                } for ref in refs_here]
            for ref in refs_here:
                key = (ref.get("id"), ref.get("source_key"))
                if key not in added_mis:
                    misrepresented.append({
                        "r_id": ref.get("id"), "source_key": ref.get("source_key"),
                        "source": ref.get("verbatim", ""),
                        "reason": "source predates the cited event",
                        "evidence": f"source {years} predates event {decision['event_year']}",
                    })
                    added_mis.add(key)
            changes.append({"occurrence": row.get("id"), "state": decision["state"],
                            "event_year": decision["event_year"], "source_years": years})
        occurrences.append(row)
    updated["occurrences"] = occurrences
    updated["misrepresented"] = misrepresented
    return updated, changes
