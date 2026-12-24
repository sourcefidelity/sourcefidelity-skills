#!/usr/bin/env python3
"""Resolve batch paper destinations so an ID or a symlink cannot escape.

Paper IDs arrive from task JSON, batch manifests and the command line. Every
artifact is written to ``<batch>/<paper_id>/...``, so an ID such as ``../x``,
an absolute path, or a symlinked directory or file must be refused before any
artifact is created or replaced.
"""
from __future__ import annotations

import csv
import os
from pathlib import Path

ARTIFACTS = ("review.md", "ledger.md", "summary.json", "review.pre-reappraisal.md")
_PAPER_EVIDENCE = ("summary.json", "findings.json", "inventory.json", "paper.json")
_WORK_EVIDENCE = ("task.json", "candidates.json", "findings.json", "inventory.json",
                  "claims.json", "paper.json")


def _manifest_ids(root):
    """Paper IDs listed in batch_manifest.tsv (never infer them from filenames)."""
    path = Path(root) / "batch_manifest.tsv"
    if not path.is_file():
        return []
    try:
        with open(path, newline="", encoding="utf-8-sig") as handle:
            reader = csv.DictReader(handle, delimiter="\t")
            return [row.get("paper_id", "").strip() for row in reader
                    if row.get("paper_id", "").strip()]
    except (OSError, csv.Error, UnicodeDecodeError):
        return []


def _has_any(folder, names):
    return any((Path(folder) / name).exists() for name in names)


def paper_ids(root):
    """All paper folder names under a batch root, regardless of ID prefix.

    Uses the batch manifest plus folders that actually contain paper/work
    evidence. Legacy `P*` folders remain supported. This is deliberately
    independent of whether IDs are P01 or participant-derived names.
    """
    root = Path(root)
    if not root.is_dir():
        return []
    names = set(_manifest_ids(root))
    for child in root.iterdir():
        if (child.is_dir() and not child.name.startswith(("_", "."))
                and _has_any(child, _PAPER_EVIDENCE)):
            names.add(child.name)
    for child in root.glob("P*"):
        if child.is_dir():
            names.add(child.name)
    return sorted(names)


def paper_folders(root, keys=()):
    """Paper folders under a batch root, optionally filtered to ``keys``."""
    wanted = {str(key).strip() for key in (keys or ()) if str(key).strip()}
    root = Path(root)
    return [root / name for name in paper_ids(root)
            if not wanted or name in wanted]


def work_paper_folders(root, keys=()):
    """Paper folders under ``<root>/_work`` for non-P and legacy IDs."""
    root = Path(root)
    work = root / "_work"
    if not work.is_dir():
        return []
    wanted = {str(key).strip() for key in (keys or ()) if str(key).strip()}
    names = set(_manifest_ids(root))
    names.update(child.name for child in work.glob("P*") if child.is_dir())
    for child in work.iterdir():
        if (child.is_dir() and not child.name.startswith(("_", "."))
                and _has_any(child, _WORK_EVIDENCE)):
            names.add(child.name)
    return [work / name for name in sorted(names)
            if (work / name).is_dir() and (not wanted or name in wanted)]


def paper_id_is_plain(paper_id):
    """True when the ID names one directory directly under the batch."""
    return (isinstance(paper_id, str)
            and paper_id not in ("", ".", "..")
            and os.path.basename(paper_id) == paper_id
            and "/" not in paper_id
            and "\\" not in paper_id)


def paper_folder(root, paper_id):
    """Resolved ``<root>/<paper_id>``; refuses anything outside the batch."""
    if not paper_id_is_plain(paper_id):
        raise SystemExit(
            f"invalid paper id {paper_id!r}: must be a plain directory name")
    root_real = os.path.realpath(root)
    folder = os.path.realpath(os.path.join(root_real, paper_id))
    if os.path.dirname(folder) != root_real:
        raise SystemExit(
            f"invalid paper id {paper_id!r}: resolves outside the batch ({folder})")
    return folder


def artifact(folder, name):
    """Resolved ``folder/name``; refuses a symlink that leaves the folder."""
    folder_real = os.path.realpath(folder)
    path = os.path.realpath(os.path.join(folder_real, name))
    if os.path.dirname(path) != folder_real:
        raise SystemExit(
            f"{name} resolves outside {folder_real} ({path})")
    return path


def artifacts(folder):
    """Every artifact path for one paper, each checked against the folder."""
    return {name: artifact(folder, name) for name in ARTIFACTS}
