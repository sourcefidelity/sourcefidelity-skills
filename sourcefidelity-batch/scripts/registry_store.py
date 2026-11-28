#!/usr/bin/env python3
"""One mutation seam for source_registry.json.

    registry_store.load(root) -> payload
    registry_store.save(root, payload)
    registry_store.mutate(root, change) -> change result

The registry is one artifact with several writers. This module owns its
JSON shape, load fallback and atomic replace; callers own only the records they
change. A failed save leaves the previous file untouched.
"""
from __future__ import annotations

import json
import os
import tempfile


def path(root):
    return os.path.join(root, "source_registry.json")


def load(root, default=None):
    if default is None:
        default = {}
    try:
        with open(path(root), encoding="utf-8") as handle:
            payload = json.load(handle)
    except (OSError, ValueError):
        return default
    return payload if isinstance(payload, dict) else default


def save(root, payload):
    """Atomically replace the registry; a failure leaves the old file intact."""
    target = path(root)
    directory = os.path.dirname(target) or "."
    os.makedirs(directory, exist_ok=True)
    handle = tempfile.NamedTemporaryFile(
        mode="w", encoding="utf-8", dir=directory,
        prefix=".source_registry.", suffix=".tmp", delete=False)
    temporary = handle.name
    try:
        json.dump(payload, handle, ensure_ascii=False, indent=1)
        handle.write("\n")
        handle.close()
        os.replace(temporary, target)
    finally:
        try:
            os.unlink(temporary)
        except OSError:
            pass
    return target


def status_after_admission(existing, outcome):
    """Registry identity status for one admission outcome.

    A supplied record keeps its supplied status; a complete copy promotes to
    admitted_confirmed and an identity-only copy never replaces a confirmed one.
    """
    if existing in {"supplied_confirmed", "supplied_edition_mismatch"}:
        return existing
    if outcome == "complete":
        return "admitted_confirmed"
    if existing == "admitted_confirmed":
        return existing
    return "admitted_identity_only"


def mutate(root, change):
    """Load, pass the payload to change(payload), save atomically, return its result."""
    payload = load(root, {"works": {}})
    result = change(payload)
    save(root, payload)
    return result
