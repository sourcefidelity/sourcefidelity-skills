"""R185 host-search and web-identity contract.

A search record is complete only when the required exact-title, author+title,
site-specific and archive queries have a recorded state. A title-only match is
never an identity match; a blocked or incomplete route leaves the record
incomplete instead of turning a miss into nonexistence.
"""
from __future__ import annotations

import re

from .contracts import HostSearchRecord, HOST_SEARCH_VERSION
from .claim_index import normal_text

VERSION = "host-search-v1"
REQUIRED_QUERIES = ("exact_title", "author_title", "site", "archive")


def _year(value):
    match = re.search(r"\b((?:1[6-9]|20)\d{2})\b", str(value or ""))
    return match.group(1) if match else ""


def _site(domain):
    domain = re.sub(r"^https?://", "", str(domain or "").strip(), flags=re.I).strip("/")
    return domain


def build_queries(citation, domains=None):
    """Deterministic query plan for a web reference."""
    citation = citation or {}
    title = str(citation.get("title") or "").strip()
    author = str(citation.get("author") or "").strip()
    year = _year(citation.get("year") or citation.get("date"))
    queries = [{"kind": "exact_title", "query": f'"{title}"' if title else ""}]
    queries.append({"kind": "author_title", "query": " ".join(x for x in (author, f'"{title}"' if title else "", year) if x)})
    sites = domains or citation.get("site_domains") or []
    if not sites and citation.get("url"):
        match = re.search(r"https?://([^/]+)", str(citation.get("url")))
        if match:
            sites = [match.group(1)]
    for domain in sites:
        domain = _site(domain)
        queries.append({"kind": "site", "query": f"site:{domain} " + " ".join(x for x in (author, f'"{title}"' if title else "") if x)})
    queries.append({"kind": "archive", "query": "web.archive.org " + " ".join(x for x in (f'"{title}"' if title else "", author, year) if x)})
    for item in queries:
        item["query"] = " ".join(item["query"].split())
    return queries


def match_candidate(citation, candidate):
    """Deterministic identity gate for one candidate; returns {match, reasons}."""
    citation = citation or {}
    candidate = candidate or {}
    reasons = []
    wanted_title = normal_text(citation.get("title"))
    got_title = normal_text(candidate.get("title"))
    if not wanted_title or not got_title or wanted_title != got_title:
        reasons.append("title_mismatch")
    wanted_author = normal_text(citation.get("author"))
    got_author = normal_text(candidate.get("author"))
    if wanted_author and got_author and wanted_author != got_author:
        reasons.append("author_mismatch")
    wanted_year = _year(citation.get("year") or citation.get("date"))
    got_year = _year(candidate.get("year") or candidate.get("date"))
    if wanted_year and got_year and wanted_year != got_year:
        reasons.append("year_mismatch")
    return {"match": not reasons, "reasons": reasons}


def evaluate_search(citation, results, domains=None):
    """Aggregate a host-search transcript into one contract record."""
    results = list(results or [])
    by_kind = {}
    for result in results:
        kind = result.get("kind") or result.get("query_kind") or ""
        by_kind.setdefault(kind, []).append(result)
    queries = build_queries(citation, domains)
    required = [q["kind"] for q in queries]
    states = []
    candidates = []
    identity = []
    for kind in required:
        rows = by_kind.get(kind, [])
        if not rows:
            states.append("not_run")
            continue
        for row in rows:
            states.append(row.get("state") or "not_run")
            for candidate in row.get("candidates") or []:
                verdict = match_candidate(citation, candidate)
                candidates.append({"candidate": candidate, **verdict})
                identity.append(verdict)
    matched = any(item["match"] for item in identity)
    if matched:
        state = "match"
    elif any(s in ("blocked",) for s in states):
        state = "blocked"
    elif any(s in ("incomplete", "not_run", "") for s in states):
        state = "incomplete"
    else:
        state = "no_match"
    record = HostSearchRecord(
        query="; ".join(q["query"] for q in queries),
        state=state,
        candidates=candidates,
        identity_gate={"matched": matched, "required_queries": required,
                       "complete": state in ("match", "no_match")},
        provider=str((results[0] or {}).get("provider") or ""),
        notes="",
    ).as_dict()
    record["queries"] = queries
    record["states"] = states
    return record


def is_complete(record):
    return bool((record or {}).get("identity_gate", {}).get("complete"))
