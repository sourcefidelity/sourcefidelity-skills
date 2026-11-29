#!/usr/bin/env python3
"""Extract cited chapters from one supplied edited-collection PDF.

    prepare_collection_chapters.py --batch ROOT --collection PDF --keys K1,K2

Each key must be an edited-collection chapter record with a `chapter_pages` or
`page_range` printed interval. The PDF is prepared once for that interval and
the extraction is attached to every listed record. This makes a supplied
collection usable for all its cited chapters instead of only the file whose
name happened to match the PDF.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REVIEW = HERE.parents[1] / "sourcefidelity-review" / "scripts"
sys.path.insert(0, str(HERE))
import registry_store  # noqa: E402


def load(path, default=None):
    try:
        with open(path, encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError):
        return {} if default is None else default


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--batch", required=True)
    parser.add_argument("--collection", required=True)
    parser.add_argument("--keys", required=True, help="comma-separated registry keys")
    parser.add_argument("--out-key", default="", help="canonical extraction key")
    parser.add_argument("--max-ocr-pages", type=int, default=0)
    args = parser.parse_args(argv)
    root = Path(args.batch)
    collection = Path(args.collection).resolve()
    keys = [part.strip() for part in args.keys.split(",") if part.strip()]
    works = load(root / "source_registry.json").get("works", {})
    records = {key: works[key] for key in keys if key in works}
    if len(records) != len(keys):
        print(json.dumps({"error": "unknown registry key(s)",
                          "missing": sorted(set(keys) - set(records))}), file=sys.stderr)
        return 2
    ranges = set()
    for key, record in records.items():
        pages = record.get("chapter_pages") or record.get("page_range") or []
        if len(pages) != 2:
            print(f"{key}: no chapter page range", file=sys.stderr)
            return 2
        ranges.add(tuple(pages))
    if len(ranges) != 1:
        print("all keys must share one printed chapter range", file=sys.stderr)
        return 2
    low, high = ranges.pop()
    out_key = args.out_key or sorted(records)[0]
    out_dir = root / "_sources" / out_key
    command = [sys.executable, "-I", str(REVIEW / "prepare_source.py"),
               "--pdf", str(collection), "--out", str(out_dir),
               "--key", out_key, "--printed-pages", f"{low}-{high}",
               "--max-ocr-pages", str(args.max_ocr_pages)]
    result = subprocess.run(command, capture_output=True, text=True)
    if result.returncode:
        print(result.stderr[-2000:], file=sys.stderr)
        return result.returncode
    extraction = str(out_dir / "text.txt")

    def update(payload):
        for key in keys:
            record = payload.setdefault("works", {}).get(key)
            if record is None:
                continue
            record["supplied_file"] = str(collection)
            record["selected_representation"] = str(collection)
            record["extraction"] = extraction
            record["identity_status"] = "supplied_confirmed"
            record["verified_by"] = "chapter in supplied edited collection"
            record.setdefault("representations", []).append({
                "path": str(collection), "representation": "supplied",
                "route": "edited-collection chapter", "usable": True,
                "limitation": ""})
        return keys

    updated = registry_store.mutate(str(root), update)
    print(json.dumps({"keys": updated, "range": [low, high],
                      "extraction": extraction}, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
