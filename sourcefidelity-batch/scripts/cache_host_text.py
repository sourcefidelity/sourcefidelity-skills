#!/usr/bin/env python3
"""Store host-fetched web text in the batch web cache.

    cache_host_text.py --batch ROOT --url URL --text-file FILE [--title TEXT]

The host's read-only fetch tool is often the only route a publisher accepts.
This command records that text under `_work/_web/` so `make_task.py` can build
bounded claim windows from it without a second network fetch.
"""
from __future__ import annotations

import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import web_cache  # noqa: E402


def store(root, url, text, title="", final_url="", status=200,
          content_type="text/html", classification=""):
    text = str(text or "")
    if not text.strip():
        raise ValueError("host text is empty")
    result = {
        "requested_url": url,
        "final_url": final_url or url,
        "status": int(status),
        "content_type": content_type,
        "bytes": len(text.encode("utf-8")),
        "truncated": False,
        "limitation": "",
        "text": text,
    }
    if classification:
        result["classification"] = classification
    folder = web_cache.store(os.path.abspath(root), url, result)
    meta = {
        "url": url, "final_url": result["final_url"], "title": title,
        "bytes": result["bytes"], "classification": web_cache.classify_text(text),
        "folder": folder,
    }
    print(json.dumps(meta, ensure_ascii=False, indent=1))
    return meta


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--batch", required=True)
    ap.add_argument("--url", required=True)
    ap.add_argument("--text-file", required=True)
    ap.add_argument("--title", default="")
    ap.add_argument("--final-url", default="")
    ap.add_argument("--status", type=int, default=200)
    ap.add_argument("--content-type", default="text/html")
    ap.add_argument("--classification", default="",
                    help="override cache classification, e.g. full_text after a host read")
    args = ap.parse_args()
    with open(args.text_file, encoding="utf-8") as handle:
        text = handle.read()
    store(args.batch, args.url, text, args.title, args.final_url,
          args.status, args.content_type, args.classification)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
