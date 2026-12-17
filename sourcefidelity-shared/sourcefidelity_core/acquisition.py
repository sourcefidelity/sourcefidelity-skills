"""R203 acquisition, retry and citation-eligibility coordinator.

One policy for supplied, DOI, open-access, direct and Wayback routes. A source
is citation-eligible only when a cited occurrence actually points at it;
an uncited reference entry alone does not unlock OA recovery or re-judgment.
"""
from __future__ import annotations

from .contracts import AcquisitionRecord, ACQUISITION_VERSION

VERSION = "acquisition-v1"
DEFAULT_ROUTES = ("supplied", "doi", "open_access", "direct", "wayback")
MAX_TRANSIENT_ATTEMPTS = 2
_TRANSIENT_HTTP = {403, 408, 425, 429}


def failure_class(http_status=None, error="", fetch_state=""):
    """Classify one failed route attempt as transient, permanent or unknown."""
    try:
        status = int(http_status) if http_status not in (None, "") else None
    except (TypeError, ValueError):
        status = None
    if status in (404, 410):
        return "permanent"
    if status in _TRANSIENT_HTTP or (status is not None and 500 <= status <= 599):
        return "transient"
    text = f"{error} {fetch_state}".casefold()
    if any(word in text for word in ("timeout", "timed out", "tls", "ssl", "reset",
                                     "connection", "temporar", "429", "blocked", "403")):
        return "transient"
    if "404" in text or "410" in text or "not found" in text:
        return "permanent"
    return "unknown"


def citation_eligible(source):
    """Eligibility comes from cited-occurrence membership, not reference count."""
    source = source or {}
    occurrences = source.get("cited_occurrences")
    if isinstance(occurrences, list):
        return len(occurrences) > 0
    if isinstance(source.get("cited_count"), int):
        return source["cited_count"] > 0
    return bool(source.get("cited") is True)


def _route_rows(routes, attempts):
    attempted = {row.get("route"): row for row in (attempts or []) if row.get("route")}
    rows = []
    for route in routes or DEFAULT_ROUTES:
        route_name = route.get("route") if isinstance(route, dict) else route
        row = dict(route) if isinstance(route, dict) else {"route": route_name}
        prior = attempted.get(route_name) or {}
        row.setdefault("attempts", prior.get("attempts", 0))
        row.setdefault("status", prior.get("status", "not_attempted"))
        rows.append(row)
    return rows


def coordinate(source, routes=None, attempts=None):
    """Plan or advance acquisition for one source; never drops citation status."""
    source = source or {}
    eligible = citation_eligible(source)
    rows = _route_rows(routes, attempts)
    first_retry = None
    next_row = None
    for row in rows:
        status = str(row.get("status") or "not_attempted").casefold()
        if status == "retrieved":
            return {"schema": VERSION, "source_key": source.get("source_key", ""),
                    "citation_eligible": eligible, "state": "retrieved",
                    "next_route": "", "retry_after": False,
                    "rebuild_required": eligible,
                    "attempts": attempts or [],
                    "limitation": ""}
        if status == "not_attempted" and next_row is None:
            next_row = row["route"]
        if status in ("failed", "blocked", "retryable", "error"):
            kind = row.get("failure_class") or failure_class(
                row.get("http_status"), row.get("error", ""), row.get("fetch_state", ""))
            count = int(row.get("attempts") or 1)
            if kind == "transient" and count < MAX_TRANSIENT_ATTEMPTS and first_retry is None:
                first_retry = row["route"]
    chosen = first_retry or next_row
    if chosen:
        state = "retryable" if first_retry else "not_attempted"
        return {"schema": VERSION, "source_key": source.get("source_key", ""),
                "citation_eligible": eligible, "state": state,
                "next_route": chosen, "retry_after": bool(first_retry),
                "rebuild_required": False, "attempts": attempts or [],
                "limitation": ""}
    failed = [row for row in rows if str(row.get("status") or "").casefold() != "not_attempted"]
    if failed:
        return {"schema": VERSION, "source_key": source.get("source_key", ""),
                "citation_eligible": eligible, "state": "failed",
                "next_route": "", "retry_after": False,
                "rebuild_required": False, "attempts": attempts or [],
                "limitation": "all acquisition routes failed or were permanently unavailable"}
    return {"schema": VERSION, "source_key": source.get("source_key", ""),
            "citation_eligible": eligible, "state": "not_attempted",
            "next_route": "", "retry_after": False, "rebuild_required": False,
            "attempts": attempts or [], "limitation": "no acquisition route configured"}


def retry_failed_entries(entries):
    """Return entries whose failed route is still transient and under the cap."""
    retry = []
    for entry in entries or []:
        if str(entry.get("status") or "").casefold() not in ("failed", "blocked", "error"):
            continue
        kind = failure_class(entry.get("http_status"), entry.get("error", ""), entry.get("fetch_state", ""))
        if kind == "transient" and int(entry.get("attempts") or 1) < MAX_TRANSIENT_ATTEMPTS:
            retry.append(entry)
    return retry


def record_for(source, state="not_attempted", route="", attempts=None, limitation=""):
    return AcquisitionRecord(
        source_key=str((source or {}).get("source_key") or ""),
        state=state,
        citation_eligible=citation_eligible(source),
        attempts=list(attempts or []),
        route=route,
        limitation=limitation,
    ).as_dict()
