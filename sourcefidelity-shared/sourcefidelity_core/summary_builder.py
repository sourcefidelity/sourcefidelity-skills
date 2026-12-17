"""R204 unified summary generation and validation.

R196's display rule lives here; R150/R151/R172 supply structured findings, and
all counts come from the same deduplicated finding set.
"""
from __future__ import annotations

import re

from .claim_index import normal_text
from .contracts import SummaryGroup, SUMMARY_GROUP_VERSION, validate_contract

VERSION = "summary-builder-v1"
_SAFETY = re.compile(
    r"nonexistent|fabricated|misrepresent|contradict|misattribut|wrong.work|"
    r"citation.conflict|anachron", re.I)
_ID = re.compile(r"\b[CURH]\d+(?:\.\d+)?\b")


def is_safety_critical(finding):
    if finding.get("safety_critical"):
        return True
    text = f"{finding.get('issue_type', '')} {finding.get('description', '')}"
    return bool(_SAFETY.search(text))


def _finding_key(finding):
    if finding.get("dedup_key"):
        return str(finding["dedup_key"])
    if finding.get("primary_id"):
        return f"primary:{finding['primary_id']}"
    return "|".join(str(finding.get(k, "")) for k in ("category", "issue_type", "description"))


def group_findings(findings):
    """Group findings by category+issue_type, deduplicating repeats and choosing examples."""
    groups = {}
    order = []
    seen = set()
    for finding in findings or []:
        if not isinstance(finding, dict):
            continue
        key = _finding_key(finding)
        if key in seen:
            continue
        seen.add(key)
        category = str(finding.get("category") or "").upper()
        issue_type = normal_text(finding.get("issue_type") or "other finding")
        group_key = (category, issue_type)
        if group_key not in groups:
            groups[group_key] = {"items": [], "safety": False}
            order.append(group_key)
        description = str(finding.get("description") or "").strip()
        if not description:
            description = issue_type
        groups[group_key]["items"].append(description)
        groups[group_key]["safety"] = groups[group_key]["safety"] or is_safety_critical(finding)
    result = []
    for category, issue_type in order:
        data = groups[(category, issue_type)]
        count = len(data["items"])
        safety = data["safety"]
        if count <= 2:
            examples = data["items"][:]
        elif safety:
            examples = data["items"][:]
        else:
            examples = data["items"][:2]
        if any(_ID.search(example) for example in examples):
            # Keep the summary ID-free; callers must supply descriptions.
            examples = [re.sub(r"\b[CURH]\d+(?:\.\d+)?\s*", "", example).strip()
                        for example in examples]
        group = SummaryGroup(
            category=category, issue_type=issue_type, count=count,
            examples=examples, named_individually=safety).as_dict()
        result.append(group)
    return result


def _render_group(group):
    label = group["issue_type"].capitalize()
    count = group["count"]
    examples = group.get("examples") or []
    if count == 0:
        return ""
    if count <= 2:
        body = "; ".join(examples)
        return f"- {label} ({count}): {body}."
    if group.get("named_individually"):
        body = "; ".join(examples)
        return f"- {label} ({count}): {body}."
    body = "; ".join(f"e.g. {example}" for example in examples[:2])
    return f"- {label} ({count}): {body}."


def render(groups):
    """Render grouped findings without C/R/U/H ids."""
    out = []
    for category in ("A", "B"):
        rows = [g for g in groups or [] if g.get("category") == category]
        if not rows:
            continue
        total = sum(int(g.get("count") or 0) for g in rows)
        out.append(f"Category {category} — {total} findings")
        for row in rows:
            line = _render_group(row)
            if line:
                out.append(line)
        out.append("")
    return "\n".join(out).strip()


def build_summary(findings):
    """Return structured groups, rendered text and exact category totals."""
    groups = group_findings(findings)
    counts = {"A": 0, "B": 0}
    for group in groups:
        counts[group["category"]] = counts.get(group["category"], 0) + group["count"]
    return {
        "schema": VERSION,
        "groups": groups,
        "counts": counts,
        "rendered": render(groups),
    }


def validate_summary(summary):
    errors = []
    for group in (summary or {}).get("groups", []):
        errors.extend(validate_contract("summary_group", group))
    for category, total in (summary or {}).get("counts", {}).items():
        computed = sum(g.get("count", 0) for g in summary.get("groups", [])
                       if g.get("category") == category)
        if computed != total:
            errors.append(f"category {category} count does not match groups")
    return errors
