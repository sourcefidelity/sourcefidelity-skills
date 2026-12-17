"""R202 unified reference-verification state machine.

One evidence table and precedence for DOI-conflict, no-DOI article, no-URL web
and citation-conflict cases. R187/R188/R194/R197 are outcomes of this machine,
not separate routes. R190 date feasibility is recorded as a separate check.
"""
from __future__ import annotations

VERSION = "reference-verification-v1"
STATES = (
    "exists",
    "citation_conflict",
    "nonexistent_as_cited",
    "not_found_after_search",
    "search_incomplete",
)


def _host_complete(host_search):
    return bool((host_search or {}).get("identity_gate", {}).get("complete"))


def _host_no_match(host_search):
    return (host_search or {}).get("state") == "no_match" and _host_complete(host_search)


def _host_anachronistic(evidence):
    return (evidence.get("date_feasibility") or {}).get("state") == "anachronistic"


def validate_evidence(evidence):
    """Return errors for an R202 evidence object."""
    errors = []
    if not isinstance(evidence, dict):
        return ["reference evidence must be an object"]
    if evidence.get("kind") not in ("article", "book", "web", "chapter", "other"):
        errors.append("reference evidence needs a known kind")
    for key in ("routes_failed",):
        if key in evidence and not isinstance(evidence[key], list):
            errors.append(f"reference evidence {key} must be a list")
    host = evidence.get("host_search")
    if host is not None and not isinstance(host, dict):
        errors.append("reference evidence host_search must be an object")
    return errors


def evaluate(evidence):
    """Return one R202 decision with evidence and a review flag."""
    evidence = evidence or {}
    errors = validate_evidence(evidence)
    if errors:
        return {"schema": VERSION, "state": "search_incomplete", "confidence": "unknown",
                "reason": "invalid_evidence", "decisive_signals": evidence,
                "errors": errors, "requires_review": True}

    kind = evidence.get("kind") or "other"
    actual = evidence.get("actual_work") or {}
    actual_relation = actual.get("relation") or evidence.get("actual_work_relation") or ""
    if actual and actual.get("matched") and actual.get("submitted_details_match") is False:
        return _decision("citation_conflict", "confirmed", "real_work_with_different_details",
                         evidence, "actual work exists; submitted title/date/URL differ")
    if actual and actual.get("matched") and actual_relation == "same_intended_work":
        return _decision("citation_conflict", "confirmed", "real_work_with_different_details",
                         evidence, "actual work exists; submitted details differ")
    if actual and actual.get("matched") and actual_relation == "other_work":
        evidence = {**evidence, "doi_conflict": True, "doi_other_work": True}

    failed = [row for row in (evidence.get("routes_failed") or []) if row]
    host = evidence.get("host_search")
    host_done = _host_complete(host)
    host_state = (host or {}).get("state") or "not_run"

    # 1. An anachronistic citation is a source/claim mismatch, not nonexistence.
    if _host_anachronistic(evidence):
        return _decision("citation_conflict", "probable", "anachronistic_citation",
                         evidence, "source predates the cited event")

    # 2. Exact identity match: real work exists as cited.
    if evidence.get("identity_match") or (actual and actual.get("matched")
                                          and actual.get("submitted_details_match") is True):
        return _decision("exists", "confirmed", "identity_match", evidence,
                         "work exists as cited")

    # 3. DOI resolves to another work: either the intended work is elsewere
    #    (citation conflict) or complete search shows it does not exist.
    doi_conflict = bool(evidence.get("doi_conflict") or evidence.get("doi_other_work"))
    if doi_conflict:
        if evidence.get("intended_work_match") or actual.get("intended_match"):
            return _decision("citation_conflict", "confirmed", "doi_resolves_to_other_work",
                             evidence, "intended work exists under another identifier")
        if kind == "article" and not failed and (evidence.get("issue_checked") or evidence.get("contents_status")):
            return _decision("nonexistent_as_cited", "confirmed",
                             "doi_resolves_to_other_work_and_absence",
                             evidence, "DOI resolves elsewhere; cited article/title absent")
        if not failed and host_done and host_state == "no_match" and evidence.get("title_checked"):
            return _decision("nonexistent_as_cited", "probable",
                             "doi_resolves_to_other_work_no_intended_record",
                             evidence, "DOI resolves elsewhere; no intended work located")
        return _decision("search_incomplete", "probable", "doi_conflict_routes_incomplete",
                         evidence, "DOI conflict but required absence routes are incomplete")

    # 4. No-DOI article/book: only complete journal/title/page checks can
    #    establish nonexistence. A miss alone is never sufficient.
    complete_article = (
        not failed
        and evidence.get("title_checked")
        and evidence.get("journal_checked")
        and host_done and host_state == "no_match"
        and evidence.get("contents_status") in
            ("vacant_gap", "vacant_out_of_extent", "absent_single_catalogue",
             "absent", "occupied_no_title_match")
    )
    if kind == "article" and complete_article:
        return _decision("nonexistent_as_cited", "confirmed",
                         "complete_article_coordinates_absent",
                         evidence, "journal/issue/title/page checks show no cited article")
    if kind == "book" and not failed and evidence.get("contents_status") == "absent" \
            and evidence.get("catalogues_checked") and host_done and host_state == "no_match":
        return _decision("nonexistent_as_cited", "confirmed",
                         "two_catalogues_zero_and_title_absent",
                         evidence, "catalogues and host search show no cited book")

    # 5. No-URL web: complete host/archive/site negative searches make a
    #    probable no-record-located finding, never confirmed nonexistence.
    if kind == "web" and not evidence.get("url") and not evidence.get("doi"):
        if not failed and host_done and host_state == "no_match" \
                and evidence.get("archive_checked") and evidence.get("archive_found") is False \
                and evidence.get("site_checked"):
            return _decision("not_found_after_search", "probable",
                             "complete_web_negative_search",
                             evidence, "no URL record located after complete searches")
        if host_state == "blocked" or failed:
            return _decision("search_incomplete", "probable", "web_routes_blocked",
                             evidence, "a required web search route failed or was blocked")
        return _decision("search_incomplete", "probable", "web_routes_incomplete",
                         evidence, "required exact/site/archive searches are incomplete")

    # 6. Dead URL without an archive is probable, but never confirmed absent.
    if kind == "web" and evidence.get("url"):
        if evidence.get("link_state") == "dead" and evidence.get("archive_found") is False \
                and host_done and host_state == "no_match" and not failed:
            return _decision("not_found_after_search", "probable",
                             "dead_url_no_archive_no_identity",
                             evidence, "dead URL, no archive and complete negative search")
        if evidence.get("link_state") == "wrong_work":
            return _decision("citation_conflict", "confirmed", "wrong_work_link",
                             evidence, "submitted URL resolves to another work")

    return _decision("search_incomplete", "probable", "routes_incomplete",
                     evidence, "required verification routes are incomplete")


def _decision(state, confidence, reason, evidence, detail):
    return {
        "schema": VERSION,
        "state": state,
        "confidence": confidence,
        "reason": reason,
        "detail": detail,
        "decisive_signals": {
            key: evidence.get(key) for key in (
                "kind", "doi_conflict", "contents_status", "journal_checked",
                "title_checked", "archive_checked", "archive_found", "url",
                "link_state", "routes_failed", "actual_work_relation")
            if evidence.get(key) is not None
        },
        "requires_review": state in ("citation_conflict", "search_incomplete"),
    }


def decision_table():
    """Documented precedence for docs/tests."""
    return [
        "real work exists but submitted details differ -> citation_conflict",
        "exact identity match -> exists",
        "DOI resolves to another work + intended work found -> citation_conflict",
        "DOI resolves elsewhere + complete title/issue absence -> nonexistent_as_cited",
        "no DOI + complete journal/title/page checks negative -> nonexistent_as_cited",
        "no URL web + complete host/archive/site negative -> not_found_after_search",
        "withdrawn/dead URL + no archive + complete negative -> not_found_after_search",
        "missing/blocked/incomplete route -> search_incomplete",
        "anachronistic source/event -> citation_conflict (requires_review)",
    ]
