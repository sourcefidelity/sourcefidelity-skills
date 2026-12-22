"""P2.5 scoped human confirmation records bound to a supplied-file hash."""
from __future__ import annotations

import hashlib
import json
import os
import time

VERSION = "human-confirmation-v1"
DIMENSIONS = ("identity", "edition_component", "completeness")
ANSWERS = ("confirmed", "unresolved", "denied")
_CHAPTERS = ("chapter", "section", "component", "excerpt")


def sha256_file(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def make_record(reference_id, source_key, file_sha256, answers,
                question="", answer="", confirmed_by="", confirmed_at="",
                component=""):
    """Validate one answer per dimension; a chapter never confirms whole-book completeness."""
    answers = answers or {}
    edition_component = str(answers.get("edition_component") or "")
    completeness = str(answers.get("completeness") or "")
    if any(str(answers.get(dim) or "") not in ANSWERS for dim in DIMENSIONS):
        raise ValueError("one answer per dimension required: " + ", ".join(DIMENSIONS))
    if component in _CHAPTERS and completeness == "confirmed":
        raise ValueError("a chapter confirmation cannot confirm whole-book completeness")
    if not file_sha256:
        raise ValueError("file_sha256 is required")
    return {
        "schema": VERSION, "reference_id": reference_id, "source_key": source_key,
        "file_sha256": file_sha256, "component": component,
        "answers": {dim: answers[dim] for dim in DIMENSIONS},
        "question": question, "answer": answer, "confirmed_by": confirmed_by,
        "confirmed_at": confirmed_at or time.strftime("%Y-%m-%dT%H:%M:%S%z"),
    }


def validate(record):
    errors = []
    if not isinstance(record, dict) or record.get("schema") != VERSION:
        return ["invalid human confirmation record"]
    if not record.get("file_sha256"):
        errors.append("missing file_sha256")
    answers = record.get("answers") or {}
    for dim in DIMENSIONS:
        if answers.get(dim) not in ANSWERS:
            errors.append(f"missing or invalid answer for {dim}")
    if (record.get("component") in _CHAPTERS
            and answers.get("completeness") == "confirmed"):
        errors.append("chapter confirmation cannot confirm whole-book completeness")
    return errors


def usable(record, current_file_sha256):
    """A confirmation cannot be reused after its supplied file changes."""
    if validate(record):
        return {"usable": False, "reason": "invalid_record"}
    if record.get("file_sha256") != current_file_sha256:
        return {"usable": False, "reason": "file_changed"}
    return {"usable": True, "reason": "bound_to_current_file"}


def apply_to_findings(findings, record, current_file_sha256):
    """Attach a usable confirmation to its findings reference and return a log row."""
    findings = findings if isinstance(findings, dict) else {}
    check = usable(record, current_file_sha256)
    if not check["usable"]:
        return {"applied": False, **check, "log_row": None}
    reference = next((item for item in findings.get("references", []) or []
                      if item.get("id") == record.get("reference_id")), None)
    if reference is None:
        return {"applied": False, "usable": False, "reason": "reference_not_found",
                "log_row": None}
    attached = {"question": record.get("question", ""),
                "answer": record.get("answer", ""),
                "answers": dict(record.get("answers") or {}),
                "file_sha256": record.get("file_sha256", ""),
                "confirmed_by": record.get("confirmed_by", ""),
                "confirmed_at": record.get("confirmed_at", "")}
    reference["human_confirmation"] = attached
    findings.setdefault("human_confirmations", []).append(record)
    return {"applied": True, "usable": True, "reason": "attached",
            "log_row": {"reference_id": record.get("reference_id", ""),
                        "question": record.get("question", ""),
                        "answer": record.get("answer", ""),
                        "answers": attached["answers"],
                        "file_sha256": attached["file_sha256"]}}


def save(path, record):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(record, handle, ensure_ascii=False, indent=1)
        handle.write("\n")
    return path
