"""R181 citation-scope and attribution model.

One definition of sentence/clause spans, citation reach and attribution units.
R144/R145/R149/R171/P2.1 consume these records instead of reimplementing
sentence or citation heuristics.
"""
from __future__ import annotations

import re

from .contracts import CITATION_DIRECTIONS, CitationScope
from .sentence_split import source_sentence_spans

VERSION = "citation-scope-v1"

# Strong continuation cues only. Pronouns such as "it" or "its" can start a
# new factual claim; R149 verifies the source before any extension is adopted.
_ANAPHORA = re.compile(
    r"^\s*(?:this|these|such|that|those|the same|the above|the latter)\b",
    re.I,
)
_CLAUSE_CUT = re.compile(
    r";|,\s+(?=(?:while|whereas|but|although|though|yet)\b)",
    re.I,
)
# Citation markers supplied by extract_candidates normally carry exact spans.
# This fallback exists for callers that only have marker text.
_PAREN_CITATION = re.compile(r"\([^()\n]{0,120}?(?:1[6-9]|20)\d{2}[a-z]?[^()\n]*\)")


def _clauses(text, sentence_span):
    start, end = sentence_span
    body = text[start:end]
    clauses, cursor = [], 0
    for match in _CLAUSE_CUT.finditer(body):
        cut = match.start()
        if body[cursor:cut].strip():
            clauses.append((start + cursor, start + cut))
        cursor = match.end()
    if body[cursor:].strip():
        clauses.append((start + cursor, end))
    return clauses or [(start, end)]


def _citation_span(citation, text):
    """Return exact (start, end) for a citation record or None."""
    if not isinstance(citation, dict):
        return None
    start, end = citation.get("start"), citation.get("end")
    if isinstance(start, int) and isinstance(end, int) and 0 <= start <= end <= len(text):
        return start, end
    marker = citation.get("marker") or citation.get("text") or ""
    if marker:
        found = text.find(marker)
        if found >= 0:
            return found, found + len(marker)
    return None


def _overlaps(span, other):
    return span[0] < other[1] and other[0] < span[1]


def find_citation_spans(text, citations=None):
    """Return citation records with exact spans; fallback for marker-only input."""
    records = []
    for index, citation in enumerate(citations or []):
        span = _citation_span(citation, text)
        if span is None:
            continue
        row = dict(citation)
        row["start"], row["end"] = span
        row.setdefault("id", f"X{index + 1}")
        records.append(row)
    if records or citations:
        return sorted(records, key=lambda row: (row["start"], row["end"]))
    for index, match in enumerate(_PAREN_CITATION.finditer(text), 1):
        records.append({"id": f"X{index}", "marker": match.group(0),
                        "start": match.start(), "end": match.end()})
    return records


def build_scopes(text, citations=None, paragraph_id="P1"):
    """Build clause-level citation scopes for one paragraph.

    Rules:
    - A citation inside a clause directly covers that clause.
    - A clause with no direct citation may inherit a preceding citation only
      when it starts with an anaphoric/continuation cue, within the sentence or
      from an immediately preceding cited sentence. This is a scope hypothesis;
      R149 still verifies the cited source before a claim is covered.
    - Independent clauses with separate citations stay separate.
    """
    text = text or ""
    citation_records = find_citation_spans(text, citations)
    sentences = source_sentence_spans(text)
    if not sentences and text.strip():
        sentences = [(0, len(text))]
    sentence_scopes = []
    all_scopes = []
    scope_number = 0
    for s_index, sentence_span in enumerate(sentences):
        clauses = _clauses(text, sentence_span)
        sentence_citations = [c for c in citation_records
                              if sentence_span[0] <= c["start"] <= sentence_span[1]]
        previous_citations = []
        if s_index:
            prev_span = sentences[s_index - 1]
            previous_citations = [c for c in citation_records
                                  if prev_span[0] <= c["start"] <= prev_span[1]]
        scopes = []
        for c_index, clause_span in enumerate(clauses):
            scope_number += 1
            direct = [c for c in sentence_citations
                      if c["start"] < clause_span[1] and clause_span[0] < c["end"]]
            clause_text = text[clause_span[0]:clause_span[1]].strip()
            direction = "unresolved"
            citations_here = []
            evidence = ""
            coverage = "none"
            if direct:
                coverage = "direct"
                citations_here = direct
                c = direct[0]
                if c["start"] <= clause_span[0] and c["end"] < clause_span[1]:
                    direction = "preceding_citation_to_u"
                elif c["end"] >= clause_span[1] - 1:
                    direction = "u_to_following_citation"
                else:
                    direction = "within_sentence_direct"
            elif c_index > 0 and scopes and scopes[-1]["citations"] and _ANAPHORA.search(clause_text):
                citations_here = list(scopes[-1]["citations"])
                direction = "preceding_citation_to_u"
                evidence = "anaphora within sentence"
                coverage = "continuation"
            elif c_index == 0 and previous_citations and _ANAPHORA.search(clause_text):
                citations_here = [dict(c) for c in previous_citations]
                direction = "preceding_citation_to_u"
                evidence = "anaphora across adjacent sentence"
                coverage = "continuation"
            else:
                citations_here = []
            record = CitationScope(
                scope_id=f"{paragraph_id}-S{s_index + 1}-C{c_index + 1}",
                paragraph_id=paragraph_id,
                sentence_span=sentence_span,
                clause_span=clause_span,
                citations=citations_here,
                direction=direction,
                attribution_unit=f"{paragraph_id}-AU{scope_number}",
                continuation_evidence=evidence,
                coverage=coverage,
            ).as_dict()
            record["text"] = clause_text
            record["clause_index"] = c_index
            record["sentence_index"] = s_index
            scopes.append(record)
            all_scopes.append(record)
        sentence_scopes.append({
            "sentence_index": s_index,
            "span": list(sentence_span),
            "text": text[sentence_span[0]:sentence_span[1]].strip(),
            "citation_ids": [c.get("id") for c in sentence_citations],
            "clauses": scopes,
        })
    unattributed = [s for s in all_scopes if not s["citations"]]
    return {
        "schema": VERSION,
        "paragraph_id": paragraph_id,
        "text_length": len(text),
        "citations": citation_records,
        "sentences": sentence_scopes,
        "scopes": all_scopes,
        "unattributed": unattributed,
        "scopes_without_citations": len(unattributed),
    }


def scope_summary(result):
    """Compact counts used by validators and metrics (no source text)."""
    scopes = result.get("scopes") or []
    counts = {direction: 0 for direction in CITATION_DIRECTIONS}
    for scope in scopes:
        counts[scope.get("direction", "unresolved")] = counts.get(scope.get("direction"), 0) + 1
    return {
        "sentences": len(result.get("sentences") or []),
        "scopes": len(scopes),
        "unattributed": len(result.get("unattributed") or []),
        "directions": counts,
    }
