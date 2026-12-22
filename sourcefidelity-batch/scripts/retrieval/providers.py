"""The five keyless adapters: OpenAlex, Internet Archive, Wayback, Lantern, Gallica.

Every function returns plain dicts and accepts an injected ``fetch`` for the
offline tests. A provider result supplies identity and an access URL; the text
still has to be fetched and classified before it can become evidence.
"""
from __future__ import annotations

import re
import urllib.parse
import xml.etree.ElementTree as ET

from retrieval import transport

fetch = transport.fetch
get_json = transport.get_json

IA_METADATA = "https://archive.org/metadata/{identifier}"
IA_TEXT = "https://archive.org/download/{identifier}/{name}"
WAYBACK = "https://archive.org/wayback/available?url={url}"
OPENALEX = "https://api.openalex.org/works"
LANTERN = "https://lantern.mediahist.org/catalog.json"
GALLICA_SRU = "https://gallica.bnf.fr/SRU"
GALLICA_TEXT = "https://gallica.bnf.fr/ark:/12148/{ark}/texteBrut"

SRU = "{http://www.loc.gov/zing/srw/}"
OAI_DC = "{http://www.openarchives.org/OAI/2.0/oai_dc/}"
DC = "{http://purl.org/dc/elements/1.1/}"


def _year(value):
    match = re.search(r"(?:19|20)\d{2}", str(value or ""))
    return match.group(0) if match else ""


def openalex_search(title, author="", year=""):
    """Best OpenAlex match and its open-access location."""
    query = " ".join(part for part in (title, author, _year(year)) if part)
    url = OPENALEX + "?" + urllib.parse.urlencode(
        {"search": query, "per-page": "1", "mailto": transport.CONTACT or "noreply@example.org"})
    data, result = get_json(url, "openalex")
    work = ((data or {}).get("results") or [{}])[0]
    return _openalex_work(work, result)


def _openalex_work(work, result):
    location = work.get("best_oa_location") or work.get("primary_location") or {}
    access = (location.get("pdf_url") or location.get("landing_page_url")
              or (work.get("open_access") or {}).get("oa_url") or "")
    locations = []
    for item in work.get("locations") or []:
        url = item.get("pdf_url") or item.get("landing_page_url") or ""
        if not url:
            continue
        locations.append({
            "is_oa": bool(item.get("is_oa")),
            "pdf_url": item.get("pdf_url") or "",
            "landing_page_url": item.get("landing_page_url") or "",
            "url": url,
            "source": ((item.get("source") or {}).get("display_name") or ""),
        })
    return {
        "provider": "openalex",
        "found": bool(work.get("id")),
        "title": work.get("title") or work.get("display_name") or "",
        "year": _year(work.get("publication_year")),
        "doi": (work.get("doi") or "").replace("https://doi.org/", ""),
        "access_url": access,
        "locations": locations,
        "is_oa": bool((work.get("open_access") or {}).get("is_oa")),
        "limitation": result.get("limitation", ""),
    }


def openalex_by_doi(doi):
    """Resolve one exact DOI to its OpenAlex OA location, not a title guess."""
    doi = str(doi or "").strip().replace("https://doi.org/", "")
    if not doi:
        return {"provider": "openalex", "found": False, "access_url": "",
                "limitation": "no_doi"}
    url = OPENALEX + "/https://doi.org/" + doi
    data, result = get_json(url, "openalex")
    work = data or {}
    return _openalex_work(work, result)


def europepmc_by_doi(doi):
    """Europe PMC JATS full text for an OA repository copy, if one exists."""
    doi = str(doi or "").strip().replace("https://doi.org/", "")
    if not doi:
        return {"provider": "europepmc", "found": False, "access_url": "",
                "limitation": "no_doi"}
    query = urllib.parse.quote(f'DOI:"{doi}"')
    url = ("https://www.ebi.ac.uk/europepmc/webservices/rest/search?"
           f"query={query}&format=json&resultType=core&pageSize=3")
    data, result = get_json(url, "europepmc")
    rows = ((((data or {}).get("resultList") or {}).get("result")) or [])
    if not rows:
        return {"provider": "europepmc", "found": False, "access_url": "",
                "limitation": result.get("limitation", "no_results")}
    row = rows[0]
    pmcid = str(row.get("pmcid") or "")
    if not (re.fullmatch(r"PMC\d{1,10}", pmcid)
            and row.get("isOpenAccess") == "Y" and row.get("inEPMC") == "Y"):
        return {"provider": "europepmc", "found": True, "access_url": "",
                "limitation": "not_open_access"}
    return {"provider": "europepmc", "found": True,
            "access_url": ("https://www.ebi.ac.uk/europepmc/webservices/rest/"
                           f"{pmcid}/fullTextXML"),
            "kind": "xml", "pmcid": pmcid, "limitation": ""}


def crossref_pdf_links(doi):
    """PDF links Crossref records for an exact DOI, in declared order."""
    doi = str(doi or "").strip().replace("https://doi.org/", "")
    if not doi:
        return []
    data, _result = get_json("https://api.crossref.org/works/" + doi, "crossref")
    message = (data or {}).get("message") or {}
    return list(dict.fromkeys(
        link.get("URL", "") for link in message.get("link") or []
        if link.get("content-type") == "application/pdf" and link.get("URL")))


def ia_metadata(identifier):
    data, result = get_json(IA_METADATA.format(identifier=identifier), "internet_archive")
    meta = (data or {}).get("metadata") or {}
    files = (data or {}).get("files") or []
    text_name = ""
    for entry in files:
        name = entry.get("name") or ""
        if entry.get("format") in ("DjVuTXT", "Text") or name.endswith("_djvu.txt"):
            text_name = name
            break
    lending = bool(meta.get("lending___status")) or "inlibrary" in (meta.get("collection") or [])
    return {
        "provider": "internet_archive",
        "identifier": identifier,
        "title": meta.get("title", ""),
        "year": _year(meta.get("date", "")),
        "text_url": IA_TEXT.format(identifier=identifier, name=text_name) if text_name else "",
        "classification": "lending_only" if lending else ("full_text" if text_name else "unreadable"),
        "limitation": result.get("limitation", ""),
    }


def ia_search(title, year=""):
    """Search the Internet Archive catalogue for a scanned copy."""
    query = f'title:("{title}")'
    if _year(year):
        query += f" AND year:{_year(year)}"
    url = ("https://archive.org/advancedsearch.php?q=" + urllib.parse.quote(query)
           + "&fl%5B%5D=identifier&fl%5B%5D=title&rows=3&output=json")
    data, result = get_json(url, "internet_archive")
    docs = ((data or {}).get("response") or {}).get("docs") or []
    if not docs:
        return {"provider": "internet_archive", "found": False,
                "limitation": result.get("limitation", "")}
    record = ia_metadata(docs[0]["identifier"])
    record["found"] = True
    return record


def wayback_snapshot(url):
    """The closest Wayback snapshot for a cited URL."""
    data, result = get_json(WAYBACK.format(url=urllib.parse.quote(url, safe="")), "wayback")
    closest = ((data or {}).get("archived_snapshots") or {}).get("closest") or {}
    snapshot = closest.get("url") or ""
    return {"provider": "wayback", "found": bool(snapshot), "access_url": snapshot,
            "limitation": result.get("limitation", "")}


def lantern_search(query):
    """MHDL catalogue records for a work or passage."""
    params = {"q": query, "search_field": "all_fields", "per_page": "3"}
    data, result = get_json(LANTERN + "?" + urllib.parse.urlencode(params), "lantern")
    docs = ((data or {}).get("response") or {}).get("docs") or []
    records = []
    for doc in docs:
        identifier = doc.get("id") or doc.get("identifier") or ""
        if not identifier:
            continue
        records.append({
            "provider": "lantern",
            "id": identifier,
            "title": (doc.get("title_info_primary_tsi")
                      or doc.get("title_info_primary") or doc.get("title") or ""),
            "access_url": f"https://lantern.mediahist.org/catalog/{identifier}",
            "identifier": identifier,
        })
    return {"provider": "lantern", "found": bool(records), "records": records,
            "limitation": result.get("limitation", "")}


def gallica_search(title, author="", year=""):
    """BnF Gallica SRU search; returns ark identifiers and OCR text URLs."""
    query = f'gallica all "{title}"'
    if author:
        query += f' and gallica all "{author}"'
    params = {"operation": "searchRetrieve", "version": "1.2", "query": query,
              "maximumRecords": "3"}
    result = fetch(GALLICA_SRU + "?" + urllib.parse.urlencode(params), "gallica")
    records = []
    if not result.get("limitation") and result.get("text"):
        try:
            root = ET.fromstring(result["text"])
            for record in root.iter(SRU + "record"):
                dc = record.find(".//" + OAI_DC + "dc")
                if dc is None:
                    continue
                title_text = (dc.findtext(DC + "title") or "").strip()
                identifiers = [node.text or "" for node in dc.findall(DC + "identifier")]
                ark = ""
                for value in identifiers:
                    match = re.search(r"ark:/12148/([A-Za-z0-9]+)", value)
                    if match:
                        ark = match.group(1)
                        break
                if title_text:
                    records.append({
                        "provider": "gallica", "title": title_text,
                        "year": _year(dc.findtext(DC + "date") or ""),
                        "ark": ark,
                        "access_url": f"https://gallica.bnf.fr/ark:/12148/{ark}" if ark else "",
                    })
        except ET.ParseError:
            result["limitation"] = "not_xml"
    return {"provider": "gallica", "found": bool(records), "records": records,
            "limitation": result.get("limitation", "")}


def gallica_text(ark):
    text, result = transport.get_text(GALLICA_TEXT.format(ark=ark), "gallica")
    return {"provider": "gallica", "ark": ark, "text": text,
            "limitation": result.get("limitation", "")}


# P2.8 keyless provider additions (ERIC, Gutenberg, Wikisource, Library of
# Congress, generic DSpace/OAI). Parsers are pure; injected transport functions
# keep CI offline and a failed provider returns a limitation, not absence.

ERIC = "https://api.ies.ed.gov/eric/"
GUTENDEX = "https://gutendex.com/books/"
WIKISOURCE = "https://en.wikisource.org/w/api.php"
LOC = "https://www.loc.gov/books/"
MHA = "https://lantern.mediahist.org/catalog/"


def eric_search(query):
    params = {"search": query, "format": "json", "rows": "3",
              "fields": "id,title,author,publicationdateyear,url,description"}
    data, result = get_json(ERIC + "?" + urllib.parse.urlencode(params), "eric")
    records = []
    for doc in ((data or {}).get("response") or {}).get("docs") or []:
        title = _text_value(doc.get("title"))
        if not title:
            continue
        records.append({"provider": "eric", "id": doc.get("id", ""), "title": title,
                        "author": _text_value(doc.get("author")),
                        "year": _year(doc.get("publicationdateyear")),
                        "access_url": _text_value(doc.get("url")),
                        "description": _text_value(doc.get("description"))})
    return {"provider": "eric", "found": bool(records), "records": records,
            "limitation": "" if records or not result.get("limitation") else result["limitation"]}


def gutenberg_search(query):
    data, result = get_json(GUTENDEX + "?" + urllib.parse.urlencode({"search": query}), "gutenberg")
    records = []
    for row in (data or {}).get("results") or []:
        title = str(row.get("title") or "").strip()
        if not title:
            continue
        formats = row.get("formats") or {}
        access = formats.get("text/html") or formats.get("text/plain; charset=utf-8") or next(
            (url for url in formats.values() if isinstance(url, str) and url), "")
        records.append({"provider": "gutenberg", "id": str(row.get("id") or ""),
                        "title": title,
                        "author": ", ".join(str(a.get("name") or "") for a in row.get("authors") or []
                                            if isinstance(a, dict)),
                        "year": _year(row.get("copyright") or ""),
                        "access_url": access})
    return {"provider": "gutenberg", "found": bool(records), "records": records,
            "limitation": result.get("limitation", "")}


def wikisource_search(query):
    params = {"action": "query", "list": "search", "srsearch": query,
              "format": "json", "srlimit": "3"}
    data, result = get_json(WIKISOURCE + "?" + urllib.parse.urlencode(params), "wikisource")
    records = []
    for row in ((data or {}).get("query") or {}).get("search") or []:
        title = str(row.get("title") or "").strip()
        if title:
            records.append({"provider": "wikisource", "pageid": row.get("pageid", ""),
                            "title": title,
                            "access_url": "https://en.wikisource.org/wiki/" +
                                          urllib.parse.quote(title.replace(" ", "_"))})
    return {"provider": "wikisource", "found": bool(records), "records": records,
            "limitation": result.get("limitation", "")}


def wikisource_text(title):
    params = {"action": "query", "prop": "extracts", "explaintext": "1",
              "titles": title, "format": "json"}
    data, result = get_json(WIKISOURCE + "?" + urllib.parse.urlencode(params), "wikisource")
    pages = ((data or {}).get("query") or {}).get("pages") or {}
    text = ""
    for page in pages.values():
        text = str(page.get("extract") or "")
        break
    return {"provider": "wikisource", "title": title, "text": text,
            "limitation": result.get("limitation", "")}


def loc_search(query):
    params = {"q": query, "fo": "json", "c": "3"}
    data, result = get_json(LOC + "?" + urllib.parse.urlencode(params), "loc")
    records = []
    for row in (data or {}).get("results") or []:
        title = str(row.get("title") or "").strip()
        if not title:
            continue
        records.append({"provider": "loc", "id": str(row.get("id") or ""),
                        "title": title, "author": str(row.get("contributor") or ""),
                        "year": _year(row.get("date") or ""),
                        "access_url": str(row.get("id") or "")})
    return {"provider": "loc", "found": bool(records), "records": records,
            "limitation": result.get("limitation", "")}


def oai_search(base_url, metadata_prefix="oai_dc"):
    """Generic DSpace/OAI-PMH ListRecords reader."""
    params = {"verb": "ListRecords", "metadataPrefix": metadata_prefix}
    result = fetch(base_url + ("&" if "?" in base_url else "?") +
                   urllib.parse.urlencode(params), "oai")
    records = []
    if result.get("text"):
        try:
            root = ET.fromstring(result["text"])
            for record in root.iter():
                if not isinstance(record.tag, str) or not record.tag.endswith("record"):
                    continue
                dc = record.find(".//" + OAI_DC + "dc")
                if dc is None:
                    continue
                title = (dc.findtext(DC + "title") or "").strip()
                if not title:
                    continue
                ids = [node.text or "" for node in dc.findall(DC + "identifier")]
                url = next((value for value in ids if value.startswith(("http://", "https://"))), "")
                records.append({"provider": "oai", "title": title,
                                "author": (dc.findtext(DC + "creator") or "").strip(),
                                "year": _year(dc.findtext(DC + "date") or ""),
                                "access_url": url})
        except ET.ParseError:
            result["limitation"] = "not_xml"
    return {"provider": "oai", "found": bool(records), "records": records,
            "limitation": result.get("limitation", "")}


def page_window(text, page_number, locator=""):
    """P2.8: turn one full-text page into a locator-ready evidence window."""
    body = str(text or "").strip()
    if not body:
        return {"ready": False, "text": "", "locator": locator or f"p. {page_number}",
                "limitation": "empty page text"}
    return {"ready": True, "text": body, "locator": locator or f"p. {page_number}",
            "page": page_number, "start": 0, "end": len(body), "limitation": ""}


def _text_value(value):
    if isinstance(value, list):
        return "; ".join(str(item) for item in value if item is not None)
    return str(value or "")
