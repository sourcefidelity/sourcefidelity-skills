"""One readiness policy for a registry identity.

Consumers ask whether a record's identity may support a use instead of matching
identity-status strings themselves. Copy scope, edition and evidence eligibility
remain separate decisions: this module answers the identity question only.
"""
from __future__ import annotations

VERSION = "identity-readiness-v1"
USES = ("judgment_window", "recovery", "abstract", "coverage", "reappraisal")

AFFIRMATIVE = frozenset({"confirmed", "supplied_confirmed", "admitted_confirmed"})
IDENTITY_ONLY = frozenset({"supplied_identity_only", "admitted_identity_only"})
ABSTRACT_READY = frozenset({"confirmed", "supplied_confirmed", "admitted_confirmed",
                            "supplied_identity_only", "admitted_identity_only",
                            "possible_match", "resolved_external"})
COVERAGE_READY = frozenset({"confirmed", "supplied_confirmed", "admitted_confirmed",
                            "supplied_identity_only", "admitted_identity_only",
                            "resolved_external"})


def decide(record, use):
    """Return {allowed, reason, status, use} for one identity use."""
    if use not in USES:
        raise ValueError(f"unknown identity use: {use}")
    record = record or {}
    status = str(record.get("identity_status") or "").strip()
    if use in ("judgment_window", "recovery", "reappraisal"):
        allowed = status in AFFIRMATIVE
    elif use == "abstract":
        allowed = status in ABSTRACT_READY
    else:  # coverage
        allowed = status in COVERAGE_READY
    if allowed:
        return {"allowed": True, "reason": "", "status": status, "use": use}
    if status in IDENTITY_ONLY:
        reason = "identity_only"
    elif status in ("resolved_external", "possible_match"):
        reason = "identity_not_full_text"
    else:
        reason = "identity_unresolved"
    return {"allowed": False, "reason": reason, "status": status, "use": use}


def acquisition_outcome(record):
    """Display outcome used by the acquisition list, derived from identity status."""
    status = str((record or {}).get("identity_status") or "")
    if status == "supplied_edition_mismatch":
        return "edition_mismatch"
    if status in IDENTITY_ONLY:
        return "identity_only"
    return "confirmed"
