"""Archived copies of a submitted web page (wayback-snapshot-v1).

The application's policy: a cited page that refuses automated requests is often
preserved by the Internet Archive. Only the exact submitted URL is looked up;
the capture is fetched under the same public-fetch policy and must pass the same
identity and completeness checks. The original failure and the capture provenance
remain part of the cache record.
"""
from __future__ import annotations

import json
import re
from urllib.parse import quote

POLICY = "wayback-snapshot-v1"
AVAILABILITY_URL = "https://archive.org/wayback/available"
SNAPSHOT_URL = "https://web.archive.org/web/{timestamp}id_/{url}"


def archived_snapshot(url, fetch, timeout=15.0):
    """Return {snapshot_url, timestamp, policy_version} or None.

    `fetch(url, timeout=..., max_bytes=..., include_body=True)` must return a
    public-fetch result with a `body` bytes field.
    """
    if not re.match(r"^https?://", str(url or ""), re.IGNORECASE):
        return None
    availability = f"{AVAILABILITY_URL}?url={quote(url, safe='')}"
    try:
        result = fetch(availability, timeout=timeout, max_bytes=1_000_000,
                       include_body=True)
        if (result.get("status") or 0) != 200:
            return None
        payload = json.loads((result.get("body") or b"").decode("utf-8", "replace"))
    except (OSError, ValueError, TypeError):
        return None
    closest = (((payload or {}).get("archived_snapshots") or {}).get("closest")
               or {})
    timestamp = str(closest.get("timestamp") or "")
    if (not closest.get("available")
            or str(closest.get("status")) != "200"
            or not re.fullmatch(r"\d{8,14}", timestamp)):
        return None
    return {"snapshot_url": SNAPSHOT_URL.format(timestamp=timestamp, url=url),
            "timestamp": timestamp, "policy_version": POLICY}
