"""R133 discipline-profile and claim-type routing for uncited verification."""
from __future__ import annotations

import re

VERSION = "claim-profiles-v1"
PROFILES = {
    "media": {"keywords": r"\bfilm|movie|box[ -]?office|studio|franchise|game|"
                           r"television|tv|series|audience|streaming|cinema|media|"
                           r"broadcast|publisher|console|box.?set\b",
              "required_fields": ["title", "year", "entity"],
              "languages": ["en", "zh", "ja", "ko"]},
    "law": {"keywords": r"\bstatute|legislation|court|case law|jurisdiction|"
                         r"regulation|act\b|tribunal|judgment|legal\b",
            "required_fields": ["statute_or_case", "jurisdiction", "year"],
            "languages": ["en", "zh", "fr", "de"]},
    "economics": {"keywords": r"\bgdp|inflation|revenue|market share|trade|export|"
                               r"import|investment|fiscal|tax|unemployment|price|"
                               r"economics?\b",
                  "required_fields": ["indicator", "country_or_market", "year"],
                  "languages": ["en", "zh", "fr", "de"]},
    "science": {"keywords": r"\bclinical|trial|protein|gene|genome|cell|patient|"
                              r"experiment|dose|molecule|species|sample|statistical\b",
                "required_fields": ["entity", "measure", "year"],
                "languages": ["en"]},
    "history": {"keywords": r"\bhistor|century|archive|treaty|war\b|dynasty|"
                                 r"colonial|empire|chronolog|decade|period\b",
                "required_fields": ["entity", "date_or_period", "place"],
                "languages": ["en", "zh", "fr", "de"]},
    "general": {"keywords": r".*", "required_fields": ["title", "year"],
                "languages": ["en"]},
}
_COMPILED = {name: re.compile(r"\b(?:" + rule["keywords"] + r")\b", re.I)
             for name, rule in PROFILES.items()}


def select_profile(subject="", department="", claim=""):
    """Choose a profile from subject/department/claim keywords; fall back to general."""
    text = f"{subject or ''} {department or ''} {claim or ''}"
    scores = {}
    for name, pattern in _COMPILED.items():
        if name == "general":
            continue
        scores[name] = len(pattern.findall(text))
    best = max(scores, key=scores.get) if scores else "general"
    return best if scores.get(best, 0) > 0 else "general"


def assess(claim, subject="", department="", language="en"):
    """Return the selected profile and whether the claim is covered by it."""
    profile = select_profile(subject, department, claim)
    rule = PROFILES[profile]
    covered = bool(_COMPILED[profile].search(str(claim or "")))
    if profile == "general":
        covered = bool(str(claim or "").strip())
    return {"schema": VERSION, "profile": profile,
            "status": "covered" if covered else "not_covered_by_profile",
            "required_match_fields": list(rule["required_fields"]),
            "language": str(language or "en"),
            "language_supported": str(language or "en") in rule["languages"],
            "note": "profile routing only; absence of coverage is never a negative verdict"}
