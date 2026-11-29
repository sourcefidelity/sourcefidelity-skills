#!/usr/bin/env python3
"""Prepare every matched supplied file once, reusing existing extractions.

    python3 -I prepare_matched.py --batch ROOT [--limit N] [--dry-run]
        [--max-ocr-pages 80] [--allow-full-ocr]

Groups registry records by supplied file (real path), skips a file that already
has a `_sources/<key>/meta.json`, chooses one canonical key for duplicates, and
runs `prepare_source.py` once per file. Native text is preferred; only pages
with fewer than five words are OCR'd. OCR is bounded by default so an
image-only book cannot trigger an hours-long full scan; pass `--allow-full-ocr`
only when a complete scan is explicitly wanted.

It writes only `_sources/`; rerun `source_registry.py` afterwards so every
record sharing the file picks up the same `extraction` path.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REVIEW = os.path.join(os.path.dirname(os.path.dirname(HERE)),
                      "sourcefidelity-review", "scripts")
sys.path.insert(0, HERE)
sys.path.insert(0, REVIEW)
import source_registry as sr  # noqa: E402


# Windows pipes stdout through the ANSI code page, which cannot encode CJK
# paths, names or quoted passages; emit UTF-8 so a redirected run cannot fail.
def _utf8_streams():
    """Reconfigure stdout/stderr to UTF-8 where the stream supports it."""
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")


_utf8_streams()


PREFER = {"monograph": 0, "article": 1, "web": 2, "other": 3}


def choose(candidates):
    def rank(item):
        key, record = item
        kind = record.get("work_kind", "")
        return (PREFER.get(kind, 9), 0 if kind.startswith("chapter") else 1,
                len(key), key)
    return sorted(candidates, key=rank)[0][0]


def chapter_signature(record):
    ident = record.get("identity") or {}
    kind = str(record.get("work_kind") or "")
    if not kind.startswith("chapter"):
        return None
    return (ident.get("title", ""), ident.get("author", ""),
            tuple(record.get("chapter_pages") or record.get("page_range") or []))


def binding_conflicts(candidates):
    """Different chapters of one volume must not share one extraction."""
    signatures = {sig for _key, rec in candidates
                  if (sig := chapter_signature(rec))}
    if len(signatures) > 1:
        return sorted(signatures)
    return []


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--batch", required=True)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--max-ocr-pages", type=int, default=80,
                    help="OCR page cap per file (default 80)")
    ap.add_argument("--allow-full-ocr", action="store_true",
                    help="remove the OCR cap; use only for a deliberate full scan")
    ap.add_argument("--langs", default="",
                    help="OCR language codes passed to prepare_source.py")
    args = ap.parse_args(argv)
    ocr_limit = 0 if args.allow_full_ocr else args.max_ocr_pages
    if not args.allow_full_ocr and ocr_limit <= 0:
        ap.error("--max-ocr-pages must be positive unless --allow-full-ocr is set")
    root = os.path.abspath(args.batch)
    registry = json.load(open(os.path.join(root, "source_registry.json"),
                              encoding="utf-8")).get("works", {})
    existing = sr.extraction_index(root)
    groups = {}
    for key, record in registry.items():
        path = (record.get("selected_representation")
                or record.get("supplied_file") or "")
        if not path or not os.path.exists(path):
            continue
        real = os.path.realpath(path)
        if real in existing:
            continue
        groups.setdefault(real, []).append((key, record))

    items, conflicts = [], []
    for real, candidates in sorted(groups.items()):
        conflicted = binding_conflicts(candidates)
        if conflicted:
            conflicts.append({"file": real,
                              "records": [k for k, _ in candidates],
                              "chapters": [list(sig) for sig in conflicted]})
            continue
        key = choose(candidates)
        items.append((key, real, [k for k, _ in candidates]))
    if args.limit:
        items = items[: args.limit]
    if conflicts:
        report = os.path.join(root, "_work", "binding-conflicts.md")
        os.makedirs(os.path.dirname(report), exist_ok=True)
        lines = ["# Binding conflicts", "",
                 "These supplied files contain several cited chapters; none was",
                 "extracted as a shared file. Use prepare_collection_chapters.py",
                 "with the chapter page range instead.", ""]
        for conflict in conflicts:
            lines.append(f"- `{conflict['file']}`")
            lines.append(f"  - records: {', '.join(conflict['records'])}")
            for title, author, pages in conflict["chapters"]:
                lines.append(f"  - {author} — {title} ({pages[0]}-{pages[-1] if pages else '?'})")
        open(report, "w", encoding="utf-8").write("\n".join(lines) + "\n")

    stats = {"files": len(groups), "to_prepare": len(items),
             "prepared": 0, "failed": 0, "dry_run": args.dry_run,
             "ocr_limit": ocr_limit, "bounded_extractions": 0,
             "empty_pages_total": 0, "binding_conflicts": len(conflicts)}
    if args.dry_run:
        stats["plan"] = [{"key": key, "file": os.path.basename(path),
                          "records": records}
                         for key, path, records in items]
        print(json.dumps(stats, ensure_ascii=False, indent=1))
        return 0

    for key, path, records in items:
        out_dir = os.path.join(root, "_sources", key)
        lower = str(path).lower()
        if lower.endswith((".html", ".htm")):
            cmd = [sys.executable, "-I", os.path.join(REVIEW, "prepare_html.py"),
                   "--html", path, "--out", out_dir, "--key", key]
        elif lower.endswith((".txt", ".md")):
            cmd = [sys.executable, "-I", os.path.join(REVIEW, "prepare_text.py"),
                   "--text", path, "--out", out_dir, "--key", key]
        else:
            cmd = [sys.executable, "-I", os.path.join(REVIEW, "prepare_source.py"),
                   "--pdf", path, "--out", out_dir, "--key", key,
                   "--max-ocr-pages", str(ocr_limit)]
        proc = subprocess.run(cmd, capture_output=True, text=True)
        if proc.returncode == 0:
            stats["prepared"] += 1
            try:
                meta = json.load(open(os.path.join(out_dir, "meta.json"),
                                      encoding="utf-8"))
                empty = int(meta.get("empty_pages") or 0)
            except (OSError, ValueError):
                empty = 0
            stats["empty_pages_total"] += empty
            if ocr_limit and empty:
                stats["bounded_extractions"] += 1
                print(f"prepared {key}: {len(records)} record(s); "
                      f"OCR capped at {ocr_limit} pages, {empty} pages left empty",
                      file=sys.stderr)
            else:
                print(f"prepared {key}: {len(records)} record(s)", file=sys.stderr)
        else:
            stats["failed"] += 1
            print(f"FAILED {key}: {(proc.stderr or '')[:200]}", file=sys.stderr)
    print(json.dumps(stats, ensure_ascii=False, indent=1))
    return 0 if not stats["failed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
