"""P3.2 attribution classes and aggregate/member-only obligations."""
from __future__ import annotations

import re

VERSION = "aggregate-claims-v1"
_NUMBER = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
           "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10}
_AGGREGATE = re.compile(
    r"\b(?P<quant>all(?:\s+(?P<nword>one|two|three|four|five|six|seven|eight|nine|ten))?"
    r"|both|most|many|several|each|every|the\s+(?P<ntwo>\d+)|these|those)\s+"
    r"(?:of\s+the\s+|the\s+)?(?P<members>studies|sources|articles|works|authors|"
    r"researchers|examples|reports)\b", re.I)
_COMMENTARY = re.compile(
    r"(?i)^(?:in my (?:view|opinion)|i (?:argue|believe|think|contend)|"
    r"this (?:essay|paper|chapter|review) (?:argues|contends)|in conclusion)\b")


def classify(statement):
    text = str(statement or "")
    match = _AGGREGATE.search(text)
    if _COMMENTARY.search(text.strip()):
        return {"attribution": "student_commentary", "aggregate_scope": "",
                "statement": text, "required_members": 0, "members_named": []}
    if not match:
        return {"attribution": "source_claim", "aggregate_scope": "",
                "statement": text, "required_members": 0, "members_named": []}
    quant = match.group("quant").casefold()
    members = match.group("members")
    if match.group("ntwo"):
        required = int(match.group("ntwo"))
    elif match.group("nword"):
        required = _NUMBER.get(match.group("nword").casefold(), 0)
    elif quant in ("both", "these", "those"):
        required = 2
    else:
        required = 0
    named = re.findall(r"\b([A-Z][A-Za-z'’\-]+)(?:\s*\(\d{4}\))?", text[:match.start()])
    return {"attribution": "aggregate", "aggregate_scope": match.group(0),
            "statement": text, "required_members": required,
            "members_named": named[-required:] if required else named}


def evaluate(statement, contributing_sources=()):
    """Record member-only support and unresolved aggregate ranges."""
    classification = classify(statement)
    sources = list(contributing_sources or [])
    result = {**classification,
              "support": ("not_a_source_claim"
                          if classification["attribution"] == "student_commentary"
                          else "member_only_support"
                          if classification["attribution"] == "aggregate"
                          else "source_support"),
              "contributing_sources": sources,
              "unresolved_ranges": []}
    if classification["attribution"] == "aggregate":
        required = classification["required_members"]
        if required and len(sources) < required:
            result["unresolved_ranges"].append({
                "range": classification["aggregate_scope"],
                "required": required, "available": len(sources),
                "reason": "aggregate wording exceeds contributing sources"})
        result["support"] = "member_only_support"
    return result
