"""One bounded request envelope for one claim.

The payload is the model-facing packet. The envelope binds the payload hash; all
emitters write the same shape and all workers return the same digest binding.
Recovery contributes only extra packet fields and its verdict policy.
"""
from __future__ import annotations

import hashlib
import json

VERSION = "bounded-request-v1"


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":"), allow_nan=False).encode("utf-8")


def digest(packet):
    return hashlib.sha256(canonical(packet)).hexdigest()


def envelope(packet):
    return {"packet_sha256": digest(packet), **packet}


def payload(request):
    if not isinstance(request, dict):
        raise ValueError("request must be an object")
    value = dict(request)
    declared = value.pop("packet_sha256", "")
    if not declared or declared != digest(value):
        raise ValueError("request packet hash mismatch")
    return value


def encode(packet):
    return canonical(envelope(packet))


def decode(raw):
    value = json.loads(raw.decode("utf-8") if isinstance(raw, bytes) else raw)
    return payload(value)


def estimate_tokens(value):
    """CJK-aware local token estimate for a packet value or string."""
    if isinstance(value, str):
        text = value
    else:
        text = canonical(value).decode("utf-8", "replace")
    cjk = sum(1 for ch in text if "\u3400" <= ch <= "\u9fff"
              or "\u3040" <= ch <= "\u30ff" or "\uac00" <= ch <= "\ud7af")
    return int(cjk + (len(text) - cjk) / 4 + 0.999)


def budget_status(packet, max_tokens=0):
    """Report local packet token size and whether it exceeds a budget."""
    tokens = estimate_tokens(packet)
    over = bool(max_tokens and tokens > int(max_tokens))
    return {"tokens": tokens, "max_tokens": int(max_tokens or 0),
            "over_budget": over,
            "status": "over_budget" if over else "within_budget"}


def bounded_failure(message, limit=240):
    """Bounded failure text without local paths or URLs (P3.4)."""
    import re
    text = str(message or "")
    text = re.sub(r"https?://\S+", "<url>", text)
    text = re.sub(r"(?:[A-Za-z]:\\|/)[^\s:,;]+", "<path>", text)
    text = " ".join(text.split())
    if len(text) > limit:
        text = text[: max(0, limit - 1)] + "…"
    return text
