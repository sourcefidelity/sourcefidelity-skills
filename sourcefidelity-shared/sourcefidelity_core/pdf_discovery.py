"""R147 PDF discovery from HTML landing pages."""
from __future__ import annotations

import html as html_lib
import re
import urllib.parse

VERSION = "pdf-discovery-v1"
_META = re.compile(
    r"<meta[^>]+(?:name|property)=[\"'](?:citation_pdf_url|bepress_citation_pdf_url|"
    r"og:pdf|twitter:player:stream)[\"'][^>]+content=[\"']([^\"']+)[\"']", re.I)
_META_REV = re.compile(
    r"<meta[^>]+content=[\"']([^\"']+)[\"'][^>]+(?:name|property)=[\"'](?:citation_pdf_url|"
    r"bepress_citation_pdf_url|og:pdf)[\"']", re.I)
_LINK = re.compile(
    r"<(?:a|link|embed|iframe|object)\b[^>]+(?:href|src|data)=[\"']([^\"']+)[\"']", re.I)
_JSON_PDF = re.compile(
    r'"(?:pdfUrl|pdf_url|pdfLink|pdf|contentUrl|downloadUrl)"\s*:\s*"([^"]+)"', re.I)


def _clean_url(value, base_url):
    value = html_lib.unescape(str(value or "").strip()).replace("\\/", "/")
    if not value:
        return ""
    return urllib.parse.urljoin(str(base_url or ""), value)


def _is_pdf_like(url):
    lowered = url.casefold()
    return (".pdf" in lowered or "/pdf" in lowered or "download" in lowered
            or "fulltext" in lowered or "article/view/" in lowered)


def discover_pdf_links(html_text, base_url=""):
    """Return absolute PDF candidate URLs from HTML metadata, links and JSON."""
    text = str(html_text or "")
    found = []
    for pattern in (_META, _META_REV, _LINK, _JSON_PDF):
        for match in pattern.finditer(text):
            url = _clean_url(match.group(1), base_url)
            if not url or url.casefold().startswith(("javascript:", "mailto:", "#")):
                continue
            if not _is_pdf_like(url):
                continue
            if url not in found:
                found.append(url)
    # Prefer explicit metadata/JSON citations over generic anchors.
    return found
