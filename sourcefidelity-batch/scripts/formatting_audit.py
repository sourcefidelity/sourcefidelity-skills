#!/usr/bin/env python3
"""Raise deterministic formatting candidates (F#) for a batch paper.

    python3 -I formatting_audit.py --batch ROOT [--keys P1,P2]

Thin adapter over the formatting domain: the formatting module owns candidate
kinds and observation; this CLI resolves papers and writes _work/<paper>/formatting.json.
"""
from __future__ import annotations

import argparse
import json
import os
import pathlib
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import batch_paths  # noqa: E402
import formatting  # noqa: E402


def audit(paper_id, root):
    return formatting.audit(paper_id, root)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--batch", required=True)
    parser.add_argument("--keys", default="")
    args = parser.parse_args(argv)
    root = pathlib.Path(args.batch)
    wanted = {k.strip() for k in args.keys.split(",") if k.strip()}
    summary = {}
    for folder in batch_paths.paper_folders(root, wanted):
        if not folder.is_dir() or (wanted and folder.name not in wanted):
            continue
        try:
            result = formatting.audit(folder.name, root)
            formatting.write_audit(root, folder.name, result)
        except Exception as exc:  # one unreadable paper must not stop the batch
            summary[folder.name] = {"error": type(exc).__name__}
            continue
        summary[folder.name] = result.get("counts", {})
    print(json.dumps(summary, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
