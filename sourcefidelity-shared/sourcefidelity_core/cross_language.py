"""R166 cross-language claim/source handling for uncited screening."""
from __future__ import annotations

from . import continuation
from .script_detect import detect

VERSION = "cross-language-v1"
COMPATIBLE = {"latin", "en", "english"}


def language_of(text):
    result = detect(str(text or ""))
    return {"language": result.get("language", "unknown"),
            "script": result.get("script", ""),
            "ambiguous": bool(result.get("ambiguous"))}


def compatible(left, right):
    a, b = str(left or ""), str(right or "")
    if a in COMPATIBLE and b in COMPATIBLE:
        return True
    return bool(a and b and a == b)


def annotate(claim, source_text="", translated_claim=""):
    """Record claim/source languages and the translation limitation."""
    claim_lang = language_of(claim)
    source_lang = language_of(source_text) if source_text else {"language": "", "script": "", "ambiguous": False}
    same = compatible(claim_lang["language"], source_lang["language"])
    return {
        "schema": VERSION,
        "claim_language": claim_lang["language"],
        "claim_language_ambiguous": claim_lang["ambiguous"],
        "source_language": source_lang["language"],
        "same_language": same,
        "translation_used": bool(translated_claim),
        "translation_limitation": (
            "" if same else
            "translation supplied; translation is not evidence and original-language evidence must be retained"
            if translated_claim else
            "source language differs; no usable translation, so matching is not conclusive"),
    }


def match(claim, source_text, translated_claim=""):
    """Cross-language-safe claim verification; translation never stands in for evidence."""
    meta = annotate(claim, source_text, translated_claim)
    if not source_text:
        return {**meta, "state": "unresolved", "reason": "source_text_missing",
                "evidence": [], "original_evidence": []}
    if not meta["same_language"] and not translated_claim:
        return {**meta, "state": "cross_language_unverified",
                "reason": "translation_required", "evidence": [],
                "original_evidence": []}
    probe = translated_claim or claim
    compact = " ".join(str(probe or "").casefold().split())
    source_compact = " ".join(str(source_text or "").casefold().split())
    if compact and compact in source_compact:
        index = source_compact.find(compact)
        evidence = str(source_text)[index:index + len(compact) + 80]
        return {**meta, "state": "covered",
                "reason": "translated_phrase_match" if translated_claim else "same_language_phrase_match",
                "evidence": [evidence], "original_evidence": [evidence]}
    verdict = continuation.verify_text(probe, source_text)
    if verdict["state"] == "covered":
        return {**meta, "state": "covered",
                "reason": "translated_match" if translated_claim else "same_language_match",
                "evidence": verdict.get("evidence", []),
                "original_evidence": verdict.get("evidence", [])}
    if not meta["same_language"] and translated_claim:
        return {**meta, "state": "unresolved", "reason": "translation_not_confirmed",
                "evidence": [], "original_evidence": []}
    return {**meta, "state": "new_content", "reason": verdict.get("reason", ""),
            "evidence": [], "original_evidence": []}
