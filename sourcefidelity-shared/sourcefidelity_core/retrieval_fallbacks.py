"""R143 alternate retrieval URLs for blocked/shell landing pages."""
from __future__ import annotations

import html as html_lib
import re
import urllib.parse

VERSION = "retrieval-fallbacks-v1"
_LINK = re.compile(r"<link[^>]+>", re.I)
_ATTR = re.compile(r'([a-zA-Z:-]+)\s*=\s*["\']([^"\']+)["\']')
_AMP_JSON = re.compile(r'"(?:ampUrl|amp_url|printUrl|print_url)"\s*:\s*"([^"]+)"', re.I)


def alternate_urls(url, html_text=""):
    """Return AMP/print/mobile alternates for a landing URL, in priority order."""
    out = []
    base = str(url or "")
    if not base:
        return out
    for tag in _LINK.findall(str(html_text or "")):
        attrs = {key.casefold(): html_lib.unescape(value)
                 for key, value in _ATTR.findall(tag)}
        rel = attrs.get("rel", "").casefold()
        if "amphtml" in rel or ("alternate" in rel and "print" in attrs.get("media", "").casefold()):
            candidate = urllib.parse.urljoin(base, attrs.get("href", ""))
            if candidate and candidate != base and candidate not in out:
                out.append(candidate)
    for match in _AMP_JSON.finditer(str(html_text or "")):
        candidate = urllib.parse.urljoin(base, html_lib.unescape(match.group(1)))
        if candidate and candidate != base and candidate not in out:
            out.append(candidate)
    parsed = urllib.parse.urlparse(base)
    query = urllib.parse.parse_qs(parsed.query)
    if "print" not in query and "output" not in query:
        for suffix in ("?print=1", "?output=1"):
            candidate = base + suffix
            if candidate not in out:
                out.append(candidate)
    if not parsed.netloc.startswith("m."):
        mobile = urllib.parse.urlunparse(parsed._replace(netloc="m." + parsed.netloc))
        if mobile not in out:
            out.append(mobile)
    if "/amp" not in parsed.path.rstrip("/").casefold():
        candidate = base.rstrip("/") + "/amp"
        if candidate not in out:
            out.append(candidate)
    return out[:6]


def embedded_data_urls(html_text, base_url=""):
    """Return candidate API/data URLs embedded in JSON scripts (bounded)."""
    found = []
    for match in re.finditer(r'"(?:contentApi|apiUrl|dataUrl|jsonUrl|newsroomApi)"\s*:\s*"([^"]+)"', str(html_text or ""), re.I):
        candidate = urllib.parse.urljoin(str(base_url or ""), html_lib.unescape(match.group(1)))
        if candidate.startswith(("http://", "https://")) and candidate not in found:
            found.append(candidate)
    return found[:3]
