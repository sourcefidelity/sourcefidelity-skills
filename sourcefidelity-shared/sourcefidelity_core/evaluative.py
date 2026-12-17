"""R180 qualitative/evaluative uncited-claim audit.

Screens substantive sentences in cited paragraphs for source-dependency cues
(institutional authority, loyalty, trust, enforcement, presence, licensing,
brand, causal/functional claims) and requires every such sentence to be a U,
cited or explicitly reasoned analysis.
"""
from __future__ import annotations

import re

from .sentence_split import source_sentence_spans

VERSION = "evaluative-audit-v1"
_CUES = {
    "authority": r"\b(?:authority|authoritative|credib(?:le|ility)|legitimacy|reputation)\b",
    "loyalty": r"\b(?:loyalty|loyal|fan base|fandom|audience trust|trusted)\b",
    "trust": r"\b(?:trust|confidence|credibility)\b",
    "enforcement": r"\b(?:enforcement|enforc|regulat(?:e|ion|ory)|licens(?:e|ing)|intellectual property|copyright|anti[- ]piracy)\b",
    "presence": r"\b(?:presence|established|decades[- ]long|long[- ]standing|history of)\b",
    "institutional": r"\b(?:institution|institutional|corporate|government|regulator|industry|studio|network|broadcaster|platform)\b",
    "market": r"\b(?:market|revenue|profit|commercial|economic|investment|funding)\b",
    "brand": r"\b(?:brand|branding|recognition|franchise|iconic|household name)\b",
    "cultural": r"\b(?:cultural|culturally|audience|public|consumer|demand|loyalty)\b",
    "causal": r"\b(?:because|therefore|thus|leads? to|results? in|causes?|drives?|shapes?|protects?|supports?|enables?|ensures?)\b",
    "functional": r"\b(?:function|functions|role|serves|mechanism|reinforces?|maintains?|sustains?)\b",
}
_CUE_RES = {name: re.compile(pattern, re.I) for name, pattern in _CUES.items()}
_FACT = re.compile(r"\b(?:19|20)\d{2}\b|\$\s?\d|\d+(?:\.\d+)?\s?%|\b\d{1,3}(?:,\d{3})+\b")
_ANALYSIS_OUTCOMES = {"possible_analysis", "analysis"}
_REASON_FIELDS = ("analysis_reason", "reason", "rationale", "adjudication_reason")


def cues(text):
    return [name for name, pattern in _CUE_RES.items() if pattern.search(str(text or ""))]


def substantive(text):
    return len(str(text or "").split()) >= 8


def audit_findings(findings):
    """Attach an evaluative/cue sentence audit to findings."""
    findings = findings or {}
    occurrences = [item for item in findings.get("occurrences", []) or []
                   if isinstance(item, dict)]
    uncited = [item for item in findings.get("uncited", []) or []
               if isinstance(item, dict)]
    cited_paragraphs = {}
    for occ in occurrences:
        cited_paragraphs.setdefault(occ.get("paragraph_id", ""), []).append(occ)
    entries, missing = [], []
    for pid, occs in cited_paragraphs.items():
        paragraphs = {p.get("id"): p.get("text", "")
                      for p in findings.get("paragraphs", []) or [] if isinstance(p, dict)}
        text = paragraphs.get(pid)
        if not text:
            text = " ".join(str(occ.get("statement") or "") for occ in occs)
        for start, end in source_sentence_spans(text):
            sentence = text[start:end].strip()
            if not substantive(sentence):
                continue
            found_cues = cues(sentence)
            if not found_cues:
                continue
            row = {"paragraph_id": pid, "sentence": sentence, "start": start,
                   "end": end, "cues": found_cues, "disposition": "",
                   "u_id": "", "analysis_reason": "", "factual_span": ""}
            u_match = next((item for item in uncited
                            if item.get("paragraph_id") == pid
                            and (sentence in str(item.get("statement") or item.get("text") or "")
                                 or str(item.get("text") or "") in sentence)), None)
            if u_match:
                row["u_id"] = u_match.get("id", "")
                outcome = str(u_match.get("outcome") or u_match.get("claim_status") or "")
                if outcome in _ANALYSIS_OUTCOMES:
                    row["disposition"] = "analysis"
                    row["analysis_reason"] = next(
                        (str(u_match.get(field) or "") for field in _REASON_FIELDS
                         if str(u_match.get(field) or "").strip()), "")
                    row["factual_span"] = str(u_match.get("factual_span") or "")
                else:
                    row["disposition"] = "uncited_factual_claim"
            elif any(
                    (str(occ.get("statement") or "") and
                     (str(occ.get("statement") or "") in sentence
                      or sentence in str(occ.get("statement") or "")))
                    or (str(occ.get("marker") or "") and
                        str(occ.get("marker") or "") in sentence)
                    for occ in occs):
                row["disposition"] = "cited"
            else:
                row["disposition"] = "missing"
                missing.append({"paragraph_id": pid, "sentence": sentence})
            entries.append(row)
    findings["evaluative_audit"] = {
        "schema": VERSION,
        "entries": entries,
        "missing": missing,
        "counts": {
            "sentences": len(entries),
            "cited": sum(1 for row in entries if row["disposition"] == "cited"),
            "u": sum(1 for row in entries if row["disposition"] == "uncited_factual_claim"),
            "analysis": sum(1 for row in entries if row["disposition"] == "analysis"),
            "missing": len(missing),
        },
    }
    return findings


def validate_audit(findings):
    errors = []
    audit = (findings or {}).get("evaluative_audit")
    if not isinstance(audit, dict):
        return errors
    for row in audit.get("entries", []) or []:
        if row.get("disposition") == "missing":
            errors.append(f"{row.get('paragraph_id')}: evaluative sentence has no citation/U/analysis disposition")
        if row.get("disposition") == "analysis":
            if not str(row.get("analysis_reason") or "").strip():
                errors.append(f"{row.get('u_id') or row.get('paragraph_id')}: analysis disposition lacks a reason")
            if row.get("factual_span") or _FACT.search(row.get("sentence", "")):
                errors.append(f"{row.get('u_id') or row.get('paragraph_id')}: analysis disposition contains a factual/date/value claim")
    return errors
