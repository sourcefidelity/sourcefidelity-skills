"""R142 web-search candidate ranking and identity gate."""
from __future__ import annotations

import re
import urllib.parse

VERSION = "web-candidates-v1"
_STOP = {"the", "and", "for", "with", "from", "that", "this", "into", "about",
         "report", "article", "press", "release", "news", "page", "site"}


def _tokens(value):
    return {word for word in re.findall(r"[a-z0-9]+", str(value or "").casefold())
            if len(word) > 2 and word not in _STOP}


def _surname(author):
    value = str(author or "").strip()
    if "," in value:
        return value.split(",", 1)[0].strip().casefold()
    parts = value.split()
    return parts[-1].casefold() if parts else ""


def title_score(left, right):
    a, b = _tokens(left), _tokens(right)
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def domain_of(url):
    try:
        return urllib.parse.urlparse(str(url or "")).netloc.casefold()
    except ValueError:
        return ""


def rank(reference, candidates):
    """Score candidates and return accepted/ambiguous/reposted/rejected groups."""
    ref = reference or {}
    ranked = []
    for candidate in candidates or []:
        if not isinstance(candidate, dict):
            continue
        url = str(candidate.get("url") or "")
        title = str(candidate.get("title") or "")
        author = str(candidate.get("author") or "")
        year = str(candidate.get("year") or candidate.get("date") or "")
        if not url or not title:
            ranked.append({"status": "rejected", "reason": "snippet_or_missing_metadata",
                           "url": url, "candidate": candidate, "score": 0.0})
            continue
        score = 0.0
        reasons = []
        tscore = title_score(ref.get("title", ""), title)
        if tscore >= 0.6:
            score += 0.5
            reasons.append("title_overlap")
        elif tscore >= 0.35:
            score += 0.2
            reasons.append("partial_title_overlap")
        ref_author = _surname(ref.get("author", ""))
        cand_author = _surname(author)
        if ref_author and cand_author and ref_author == cand_author:
            score += 0.25
            reasons.append("author_match")
        ref_year = str(ref.get("year") or "")
        if ref_year and year and ref_year in year:
            score += 0.15
            reasons.append("year_match")
        ref_domain = domain_of(ref.get("url", "")) or str(ref.get("domain") or "").casefold()
        cand_domain = domain_of(url)
        domain_match = bool(ref_domain and (ref_domain in cand_domain or cand_domain in ref_domain))
        if domain_match:
            score += 0.2
            reasons.append("domain_match")
        elif str(candidate.get("outlet") or "").casefold() in (
                str(ref.get("outlet") or "").casefold(), str(ref.get("domain") or "").casefold()):
            if candidate.get("outlet"):
                score += 0.1
                reasons.append("outlet_match")
        repost = bool(re.search(r"repost|syndicat|mirror|aggregat|alternate", 
                                f"{url} {title} {candidate.get('kind', '')}", re.I))
        if repost and not domain_match:
            ranked.append({"status": "alternate_repost", "reason": "repost_or_mirror",
                           "url": url, "candidate": candidate, "score": round(score, 3),
                           "reasons": reasons})
            continue
        accepted = (tscore >= 0.6 and score >= 0.65
                    and (domain_match or bool(ref_author and cand_author and ref_author == cand_author)))
        ranked.append({"status": "accepted" if accepted else "ambiguous",
                       "reason": "identity_gate_passed" if accepted else "identity_gate_failed",
                       "url": url, "candidate": candidate, "score": round(score, 3),
                       "reasons": reasons})
    ranked.sort(key=lambda row: (-row["score"], row["status"] != "accepted"))
    return ranked


def accepted(ranked):
    return [row for row in ranked if row.get("status") == "accepted"]
