#!/usr/bin/env python3
"""Dispose deterministic formatting candidates and add confirmed A findings.

    python3 -I formatting_apply.py --batch ROOT [--keys P1,P2] [--dry-run]

Thin adapter over the formatting domain: disposition rules, grouping and the
transactional findings write live in the formatting module.
"""
from __future__ import annotations

import argparse
import json
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import batch_paths  # noqa: E402
import formatting  # noqa: E402

dispose = formatting.dispose


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--batch", required=True)
    parser.add_argument("--keys", default="")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)
    root = pathlib.Path(args.batch)
    wanted = {k.strip() for k in args.keys.split(",") if k.strip()}
    out = {}
    for folder in batch_paths.paper_folders(root, wanted):
        if not folder.is_dir() or (wanted and folder.name not in wanted):
            continue
        out[folder.name] = formatting.dispose(folder.name, str(root), args.dry_run)
    print(json.dumps(out, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
