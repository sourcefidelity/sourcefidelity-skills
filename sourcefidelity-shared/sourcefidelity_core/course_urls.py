"""R140 course-platform URL parsing into work-identity hints."""
from __future__ import annotations

import re
import urllib.parse

VERSION = "course-url-v1"
_PLATFORM_HINTS = {
    "canvas": ("instructure.com", "/courses/", "/files/", "/modules/"),
    "blackboard": ("blackboard.com", "blackboardcdn.com", "/webapps/"),
    "moodle": ("moodle", "/pluginfile.php/", "/mod/resource/"),
    "brightspace": ("brightspace.com", "/content/enforced/"),
}
_COURSE_FILE = re.compile(
    r"(?:^|[/_-])(?:week|lecture|reading|seminar|session)[ _-]?\d+[/_-]?", re.I)
_YEAR = re.compile(r"(?<!\d)(?:19|20)\d{2}(?!\d)")


def is_course_url(url):
    lowered = str(url or "").casefold()
    return any(hint in lowered for hints in _PLATFORM_HINTS.values() for hint in hints)


def platform(url):
    lowered = str(url or "").casefold()
    for name, hints in _PLATFORM_HINTS.items():
        if any(hint in lowered for hint in hints):
            return name
    return ""


def parse(url, context=""):
    """Extract course-platform metadata and filename work-identity hints."""
    parsed = urllib.parse.urlparse(str(url or ""))
    raw_name = urllib.parse.unquote(parsed.path.rsplit("/", 1)[-1] or "")
    stem = re.sub(r"\.(?:pdf|docx?|pptx?|txt|html?)$", "", raw_name, flags=re.I)
    stem = _COURSE_FILE.sub("", stem).strip("._- ")
    year_match = _YEAR.search(stem) or _YEAR.search(str(context or ""))
    year = year_match.group(0) if year_match else ""
    stem_without_year = _YEAR.sub("", stem).strip("._- ")
    parts = [part for part in re.split(r"[_-]+", stem_without_year) if part and not part.isdigit()]
    author = parts[0] if parts else ""
    title = " ".join(parts[1:]) if len(parts) > 1 else stem_without_year
    return {
        "schema": VERSION,
        "course_platform": is_course_url(url),
        "platform": platform(url),
        "url": str(url or ""),
        "filename": raw_name,
        "stem": stem,
        "year": year,
        "author": author,
        "title_hint": title.replace("_", " "),
    }


def edition_relation(cited_year, supplied_year):
    cited, supplied = str(cited_year or ""), str(supplied_year or "")
    if cited.isdigit() and supplied.isdigit() and cited != supplied:
        return "different_edition"
    return "same_edition"
