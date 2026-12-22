"""P3.1 reserve-passage search before accepting a negative claim-level verdict."""
from __future__ import annotations

import re

from .sentence_split import source_sentence_spans

VERSION = "reserve-search-v1"


def _paragraphs(text):
    return [part.strip() for part in re.split(r"\n\s*\n+", str(text or "")) if part.strip()]


def reserve_passages(full_text, selected_texts=(), limit=6):
    """Return unselected passages from a full-text source (bounded)."""
    selected = " ".join(str(text or "") for text in selected_texts)
    selected_norm = re.sub(r"\s+", " ", selected)
    out = []
    for index, paragraph in enumerate(_paragraphs(full_text)):
        if not paragraph:
            continue
        compact = re.sub(r"\s+", " ", paragraph)
        if compact and compact in selected_norm:
            continue
        for start, end in source_sentence_spans(paragraph):
            sentence = paragraph[start:end].strip()
            if len(sentence.split()) < 6:
                continue
            if sentence in selected_norm:
                continue
            out.append({"passage_id": f"reserve-{index}-{len(out) + 1}",
                        "text": sentence, "paragraph_index": index,
                        "start": start, "end": end})
            if len(out) >= limit:
                return out
    return out


def wider_search(claim, full_text, selected_texts=(), verifier=None, max_passages=6):
    """Look once at unused passages after a negative first selection.

    `verifier(claim, passage)` returns a verdict dict or truthy evidence.
    """
    reserve = reserve_passages(full_text, selected_texts, limit=max_passages)
    result = {"schema": VERSION, "wider_search_required": bool(reserve),
              "wider_search_status": "not_needed" if not reserve else "searched",
              "wider_search_extra_calls": 0, "wider_search_passages": reserve,
              "wider_search_evidence": [], "wider_search_limitation": ""}
    if not reserve:
        result["wider_search_limitation"] = "no unused passages remain; negative kept"
        return result
    if verifier is None:
        return result
    result["wider_search_extra_calls"] = 1
    for passage in reserve:
        verdict = verifier(claim, passage)
        if verdict:
            result["wider_search_status"] = "flipped_support"
            result["wider_search_evidence"].append({
                "passage_id": passage["passage_id"], "text": passage["text"],
                "verdict": verdict if not isinstance(verdict, dict) else verdict})
            break
    if result["wider_search_status"] == "searched":
        result["wider_search_status"] = "negative_after_wider_search"
    return result
