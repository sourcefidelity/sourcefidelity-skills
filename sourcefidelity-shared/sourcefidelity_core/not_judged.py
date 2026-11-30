"""Canonical reasons a claim is Not Judged.

A Not Judged result must say why. Access failures, missing references and
passage-search failures are different facts and are never collapsed into a
generic "model abstained".
"""
CANONICAL_REASONS = (
    "identity_unresolved",
    "no_reference_entry",
    "source_missing",
    "access_blocked",
    "no_extractable_text",
    "abstract_only",
    "no_window",
    "over_budget",
    "passage_not_found",
    "absence_not_established",
    "model_declined",
    "samples_split",
    "insufficient_samples",
    "no_relevant_full_text",
)
LEGACY_REASONS = ("source_unreadable", "model_abstained", "unclassified", "unspecified")


def is_canonical(reason):
    return reason in CANONICAL_REASONS


def label(reason):
    """Human label; legacy values stay visible rather than silently rewritten."""
    return {
        "model_declined": "model declined to judge",
        "no_extractable_text": "no extractable text",
        "access_blocked": "access blocked",
        "no_reference_entry": "no reference entry",
        "passage_not_found": "no relevant passage found",
        "absence_not_established": "absence not established",
    }.get(reason, reason.replace("_", " "))
