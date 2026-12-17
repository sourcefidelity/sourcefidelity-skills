"""R175 title-scope classification for body-title formatting."""
from __future__ import annotations

import re

VERSION = "title-scope-v1"
CLASSIFICATIONS = ("individual_work", "franchise_or_brand", "series_or_trilogy", "ambiguous")
_FRANCHISE = re.compile(
    r"\b(?:franchise|brand|intellectual property|\bIP\b|multimedia|universe|"
    r"merchandis(?:e|ing)|media property)\b", re.I)
_SERIES = re.compile(r"\b(?:trilogy|series|saga|quadrilogy|duology|sequel series)\b", re.I)
_AMBIGUOUS_TITLES = {
    "iron man", "toy story", "tomb raider", "uncharted", "angry birds",
    "the lord of the rings", "lord of the rings", "planet of the apes",
    "yu-gi-oh", "yu gi oh", "dungeons dragons", "dungeons & dragons",
    "warcraft", "naruto", "resident evil", "disney fairies",
    "the angry birds movie", "the angry birds movie 2", "angry birds 2",
}
_INDIVIDUAL = re.compile(
    r"\b(?:film|movie|novel|book|game|video game|album|episode|season|"
    r"directed by|starring|released|premiered|published|box office|"
    r"soundtrack|screenplay|documentary|animated)\b|\(\s*(?:19|20)\d{2}\s*(?:film|movie|novel|game|book)?\s*\)",
    re.I)


def classify(title, context=""):
    """Classify a title mention using the title and local body context."""
    title = str(title or "").strip()
    context = str(context or "")
    lower = f"{title} {context}"
    if _SERIES.search(lower):
        return "series_or_trilogy"
    if _FRANCHISE.search(lower):
        if _INDIVIDUAL.search(context):
            return "individual_work"
        return "franchise_or_brand"
    if _INDIVIDUAL.search(context) or re.search(r"\(\s*(?:19|20)\d{2}", title):
        return "individual_work"
    normalized = re.sub(r"[^a-z0-9]+", " ", title.casefold()).strip()
    if normalized in _AMBIGUOUS_TITLES and not _INDIVIDUAL.search(context):
        return "ambiguous"
    return "individual_work"


def flaggable(title, context=""):
    return classify(title, context) == "individual_work"
