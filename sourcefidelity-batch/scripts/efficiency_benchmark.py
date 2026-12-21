#!/usr/bin/env python3
"""R198/R199 transcript projection benchmark (token/time baseline)."""
from __future__ import annotations

import argparse
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(HERE)),
                                "sourcefidelity-shared"))
from sourcefidelity_core import context_projection  # noqa: E402


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--transcript", required=True,
                    help="JSON list of messages or {messages: [...]}")
    ap.add_argument("--out", default="")
    ap.add_argument("--keep-recent", type=int, default=context_projection.DEFAULT_KEEP_RECENT)
    ap.add_argument("--max-tool-chars", type=int,
                    default=context_projection.DEFAULT_MAX_TOOL_CHARS)
    args = ap.parse_args(argv)
    payload = json.load(open(args.transcript, encoding="utf-8"))
    messages = payload.get("messages", payload) if isinstance(payload, dict) else payload
    start = time.monotonic()
    result = context_projection.benchmark(
        messages, keep_recent=args.keep_recent, max_tool_chars=args.max_tool_chars)
    result["stats"]["elapsed_ms"] = round((time.monotonic() - start) * 1000, 2)
    if args.out:
        with open(args.out, "w", encoding="utf-8") as handle:
            json.dump(result, handle, ensure_ascii=False, indent=1)
    print(json.dumps(result["stats"], indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
