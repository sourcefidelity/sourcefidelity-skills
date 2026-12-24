#!/usr/bin/env python3
"""Project confirmed reviewer source identities into the source registry.

    sync_findings_identity.py --batch ROOT [--keys P1,P2]

Batch reviewers verify web pages and record `identity_outcome`, `retrieval` and
`search_status` in their findings, but the registry is built before review and
stays `unresolved`. This command carries only verified identity facts back:
confirmed outcomes set `identity_status = confirmed` (supplied/admitted statuses
are preserved), the URL is copied when missing, and the reference's search status
is recorded. It never turns a Not Judged or unread page into confirmation.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import batch_paths  # noqa: E402
import registry_store  # noqa: E402

CONFIRMED = {"confirmed", "confirmed_with_minor_differences"}


def load(path, default=None):
    try:
        with open(path, encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError):
        return {} if default is None else default


def sync(root, keys=()):
    root = Path(root)
    wanted = {key.strip() for key in keys if key.strip()}
    updates = {}
    for folder in batch_paths.paper_folders(root, wanted):
        if not folder.is_dir() or (wanted and folder.name not in wanted):
            continue
        findings = load(folder / "findings.json")
        for ref in findings.get("references") or []:
            if ref.get("identity_outcome") not in CONFIRMED:
                continue
            key = ref.get("source_key")
            if not key:
                continue
            update = updates.setdefault(key, {"refs": [], "url": "",
                                              "search_status": "", "paper": folder.name,
                                              "verbatim": ref.get("verbatim", "")})
            update["refs"].append(ref.get("id", ""))
            url = (ref.get("identifiers") or {}).get("url", "")
            if url:
                update["url"] = url
            if ref.get("search_status"):
                update["search_status"] = ref["search_status"]

    def change(data):
        works = data.setdefault("works", {})
        applied = []
        for key, update in updates.items():
            record = works.get(key)
            if not record:
                record = {"source_key": key, "identity": {
                              "author": "", "year": "", "title": "",
                              "kind": "web", "edition": "", "doi": "", "isbn": "",
                              "url": update.get("url", ""),
                              "verbatim": update.get("verbatim", ""),
                              "work_kind": "web", "container_title": "",
                              "editors": "", "pages": []},
                          "work_kind": "web", "container_title": "", "editors": "",
                          "page_range": [], "source_object_key": key, "form_issue": "",
                          "restrict_pages": False,
                          "papers": [update.get("paper", "")],
                          "paper_count": 1, "citation_count": 0, "aliases": [],
                          "supplied_file": "", "selected_representation": "",
                          "representations": [], "extraction": "", "page_map": "",
                          "identity_status": "unresolved", "native_script_route": {},
                          "verified_by": "", "search_status": "not_searched",
                          "search": {}, "match": {}, "notes": ""}
                works[key] = record
            status = record.get("identity_status") or ""
            if status not in {"supplied_confirmed", "supplied_edition_mismatch",
                              "admitted_confirmed"}:
                record["identity_status"] = "confirmed"
            if update["url"]:
                record.setdefault("identity", {})["url"] = update["url"]
            if update["search_status"]:
                record["search_status"] = update["search_status"]
            record["verified_by"] = "batch reviewer identity confirmation"
            applied.append(key)
        return applied

    applied = registry_store.mutate(str(root), change)
    print(json.dumps({"confirmed": len(applied), "keys": applied}, indent=1))
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--batch", required=True)
    parser.add_argument("--keys", default="")
    args = parser.parse_args(argv)
    keys = tuple(args.keys.split(",")) if args.keys else ()
    return sync(args.batch, keys)


if __name__ == "__main__":
    raise SystemExit(main())
