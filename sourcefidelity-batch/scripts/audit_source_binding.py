#!/usr/bin/env python3
"""R139: audit task sources for missed supplied equivalent copies."""
from __future__ import annotations

import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(HERE)),
                                "sourcefidelity-shared"))
from sourcefidelity_core import source_binding  # noqa: E402


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--batch", required=True)
    ap.add_argument("--paper", default="")
    ap.add_argument("--out", default="")
    ap.add_argument("--no-fail", action="store_true")
    args = ap.parse_args(argv)
    root = os.path.abspath(args.batch)
    report = source_binding.audit(root, args.paper or None)
    out = args.out or os.path.join(root, "_work", "source-binding-audit.json")
    with open(out, "w", encoding="utf-8") as handle:
        json.dump(report, handle, ensure_ascii=False, indent=1)
        handle.write("\n")
    print(json.dumps({"out": out, "missed": report["missed"]}, indent=1))
    return 0 if args.no_fail or not report["missed"] else 1


if __name__ == "__main__":
    sys.exit(main())
