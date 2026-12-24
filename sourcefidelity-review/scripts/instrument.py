#!/usr/bin/env python3
"""Print the installed instrument stamp for a review scope block.

    python -I scripts/instrument.py --stamp
    python -I scripts/instrument.py --installed

Reads the installer record (or `VERSION` and git metadata as a fallback).
This helper never makes a network request and performs no update check.
"""

import argparse
import json
import os
import subprocess


HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(HERE)
ROOT = os.path.dirname(SKILL)


def _read_json(path):
    try:
        # utf-8-sig accepts the BOM PowerShell's Set-Content writes.
        with open(path, encoding="utf-8-sig") as handle:
            data = json.load(handle)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def installed():
    """Version, commit and channel for the running install."""
    data = _read_json(os.path.join(ROOT, ".sourcefidelity", "installed.json"))
    version = data.get("version") or ""
    if not version:
        try:
            with open(os.path.join(ROOT, "VERSION"), encoding="utf-8") as handle:
                version = handle.read().strip()
        except OSError:
            version = ""
    commit = data.get("commit") or ""
    if not commit:
        try:
            commit = subprocess.run(
                ["git", "-C", ROOT, "rev-parse", "--short", "HEAD"],
                capture_output=True, text=True, timeout=5).stdout.strip()
        except (OSError, subprocess.SubprocessError):
            commit = ""
    return {"version": version, "commit": commit,
            "channel": data.get("channel") or "dev"}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--installed", action="store_true",
                        help="print the installed version as JSON")
    parser.add_argument("--stamp", action="store_true",
                        help="print the scope-block stamp (default)")
    args = parser.parse_args(argv)
    current = installed()
    if args.installed:
        print(json.dumps(current, ensure_ascii=False))
        return 0
    suffix = f" (commit {current['commit']})" if current["commit"] else ""
    print(f"sourcefidelity-review v{current['version'] or 'unknown'}{suffix}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
