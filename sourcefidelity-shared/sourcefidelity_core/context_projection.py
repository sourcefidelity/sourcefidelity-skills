"""R199 transcript/tool-output projection for bounded review context."""
from __future__ import annotations

import hashlib
import json

VERSION = "context-projection-v1"
DEFAULT_KEEP_RECENT = 4
DEFAULT_MAX_TOOL_CHARS = 1800


def estimate_tokens(text):
    value = str(text or "")
    if not value:
        return 0
    # Conservative local estimate: ASCII ~4 chars/token, CJK ~1 char/token.
    cjk = sum(1 for ch in value if "\u3400" <= ch <= "\u9fff")
    other = len(value) - cjk
    return int(cjk + other / 4 + 0.999)


def _content_text(content):
    if isinstance(content, str):
        return content
    try:
        return json.dumps(content, ensure_ascii=False)
    except (TypeError, ValueError):
        return str(content)


def digest_content(content, max_chars=DEFAULT_MAX_TOOL_CHARS):
    """Short head/tail digest plus hash and original size; never the full text."""
    text = _content_text(content)
    if len(text) <= max_chars:
        return content
    head = max(200, max_chars // 3)
    tail = max(150, max_chars // 4)
    digest = hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]
    summary = (f"[projected tool output: {len(text)} chars, sha256={digest}]\n"
               f"{text[:head]}\n... [truncated {len(text) - head - tail} chars] ...\n"
               f"{text[-tail:]}")
    return summary


def project_messages(messages, keep_recent=DEFAULT_KEEP_RECENT,
                     max_tool_chars=DEFAULT_MAX_TOOL_CHARS):
    """Project older/large tool outputs, preserving message ids and pairing."""
    rows = [dict(message) if isinstance(message, dict) else {"content": message}
            for message in messages or []]
    stats = {"messages": len(rows), "projected": 0, "before_chars": 0,
             "after_chars": 0, "before_tokens": 0, "after_tokens": 0}
    for index, row in enumerate(rows):
        before = _content_text(row.get("content"))
        stats["before_chars"] += len(before)
        stats["before_tokens"] += estimate_tokens(before)
        role = str(row.get("role") or "")
        is_tool = role in ("tool", "function") or bool(row.get("tool_call_id"))
        recent = index >= max(0, len(rows) - keep_recent)
        after = before
        if is_tool and (not recent or len(before) > max_tool_chars * 2):
            after = digest_content(row.get("content"), max_tool_chars)
            if after != row.get("content"):
                row["content"] = after
                row["projected"] = True
                stats["projected"] += 1
        stats["after_chars"] += len(_content_text(row.get("content")))
        stats["after_tokens"] += estimate_tokens(_content_text(row.get("content")))
    stats["reduction_chars"] = round(
        1 - stats["after_chars"] / max(1, stats["before_chars"]), 3)
    stats["reduction_tokens"] = round(
        1 - stats["after_tokens"] / max(1, stats["before_tokens"]), 3)
    return rows, stats


def benchmark(messages, **kwargs):
    projected, stats = project_messages(messages, **kwargs)
    return {"schema": VERSION, "stats": stats, "messages": projected}
