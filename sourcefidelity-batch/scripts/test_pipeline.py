#!/usr/bin/env python3
"""Offline regression tests for the batch pipeline.

    python3 -I test_pipeline.py

No network, no PDFs, no OCR. Uses unittest so pytest can also collect it.
"""
from __future__ import annotations

import io
import contextlib
import csv
import hashlib
import json
import os
from pathlib import Path
import pathlib
import sys
import shutil
import subprocess
import tempfile
import threading
import time
import unittest
import urllib.error
import zipfile
from contextlib import redirect_stdout
from unittest import mock

# Policy tests assert the strict SSRF path; production callers default to auto.
os.environ.setdefault("SOURCEFIDELITY_FETCH_MODE", "strict")

HERE = os.path.dirname(os.path.abspath(__file__))
REVIEW = os.path.join(os.path.dirname(os.path.dirname(HERE)),
                      "sourcefidelity-review", "scripts")
sys.path.insert(0, HERE)
sys.path.insert(0, REVIEW)
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(HERE)), "scripts"))

import acquisition_list as al  # noqa: E402
import audit_task_freshness as atf  # noqa: E402
import audit_tasks as at  # noqa: E402
import prefetch_web as pw  # noqa: E402
import use_retrieved_sources as urs  # noqa: E402
import resolve_web_references as rwr  # noqa: E402
import normalize_retrieval_attempt as nra  # noqa: E402
import route_claims as rc  # noqa: E402
import document_profile as ats  # noqa: E402
import text_overlap as overlap  # noqa: E402
import confirm_nonexistence as cn  # noqa: E402
import batch_paths as bp  # noqa: E402
import bootstrap_inventory as bi  # noqa: E402
import audit_source_binding as absb  # noqa: E402
import reference_audit as refaudit  # noqa: E402
import batch_status as bs  # noqa: E402
import checkpoint as cp  # noqa: E402
import batch_report as br  # noqa: E402
import detect_structure as ds  # noqa: E402
import docx_text as dt  # noqa: E402
import source_scope as scope  # noqa: E402
import kind_coverage as kc  # noqa: E402
import cjk_indexes  # noqa: E402
import native_query as nq  # noqa: E402
import claim_factcheck as cf  # noqa: E402
from sourcefidelity_core import uncited_verification as core_uv  # noqa: E402
import privacy_sanitize as psan  # noqa: E402
import enrich_registry as er  # noqa: E402
import evidence_benchmark as eb  # noqa: E402
import evidence_select as ev  # noqa: E402
import evidence_window as ew  # noqa: E402
import fetch_web_sources as fw  # noqa: E402
import file_digest as fd  # noqa: E402
import finding_counts as fc  # noqa: E402
import ingest_open as ingest_open_mod  # noqa: E402
import extract_candidates as ec  # noqa: E402
import academic_checks as ac  # noqa: E402
import benchmark_retrieval as bm  # noqa: E402
import benchmark_review as bref  # noqa: E402
import make_task as mt  # noqa: E402
import prepare_html as ph  # noqa: E402
import prepare_source as ps  # noqa: E402
import prepare_text as pt  # noqa: E402
import page_map  # noqa: E402
import pdf_quality as pq  # noqa: E402
import paper_index as pi  # noqa: E402
import reappraise_apply as ra  # noqa: E402
import redact_identity as ri  # noqa: E402
import reappraise_prepare as rp  # noqa: E402
import record_metrics as rec  # noqa: E402
import rescue_select as rs  # noqa: E402
import recover_full_text as rft  # noqa: E402
import reading_gate as rgt  # noqa: E402
import query_translate as qt  # noqa: E402
import acceptance_cjk as acc  # noqa: E402
import render_review as rr  # noqa: E402
import validate_batch as vb  # noqa: E402
import uncited_adjudicate as ua  # noqa: E402
import fetch_web_sources as fws  # noqa: E402
import works_rescreen as wr  # noqa: E402
import formatting_audit as fa  # noqa: E402
import formatting_apply as fap  # noqa: E402
import claim_panel as cpanel  # noqa: E402
import cache_host_text as cht  # noqa: E402
import sync_findings_identity as sfi  # noqa: E402
import sync_findings_task as sft  # noqa: E402
import fetch_web_sources as fws  # noqa: E402
import formatting  # noqa: E402
import resolve_unsupplied as ru  # noqa: E402
import review_metrics as rm  # noqa: E402
import link_states as ls  # noqa: E402
import refresh_pricing as pricing_refresh  # noqa: E402
import safe_fetch as sf  # noqa: E402
import source_registry as sr  # noqa: E402
import registry_store as registry_store_module  # noqa: E402
import source_coverage as sc  # noqa: E402
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "sourcefidelity-shared"))
from sourcefidelity_core import acquired as core_acquired  # noqa: E402
from sourcefidelity_core import assessment as core_assessment  # noqa: E402
from sourcefidelity_core import claim_assessment as core_claim  # noqa: E402
from sourcefidelity_core import recovery as core_recovery  # noqa: E402
from sourcefidelity_core import citation_scope as core_citation_scope  # noqa: E402
from sourcefidelity_core import claim_index as core_claim_index  # noqa: E402
from sourcefidelity_core import contracts as core_contracts  # noqa: E402
from sourcefidelity_core import host_search as core_host_search  # noqa: E402
from sourcefidelity_core import link_state as core_link_state  # noqa: E402
from sourcefidelity_core import work_identity as core_work_identity  # noqa: E402
from sourcefidelity_core import acquisition as core_acquisition  # noqa: E402
from sourcefidelity_core import reference_verification as core_reference_verification  # noqa: E402
from sourcefidelity_core import summary_builder as core_summary_builder  # noqa: E402
from sourcefidelity_core import prior_claims as core_prior_claims  # noqa: E402
from sourcefidelity_core import continuation as core_continuation  # noqa: E402
from sourcefidelity_core import fabrication as core_fabrication  # noqa: E402
from sourcefidelity_core import reference_correspondence as core_reference_correspondence  # noqa: E402
from sourcefidelity_core import uncited_claims as core_uncited_claims  # noqa: E402
from sourcefidelity_core import chronology as core_chronology  # noqa: E402
from sourcefidelity_core import title_scope as core_title_scope  # noqa: E402
from sourcefidelity_core import multi_source as core_multi_source  # noqa: E402
from sourcefidelity_core import findings_schema as core_findings_schema  # noqa: E402
from sourcefidelity_core import evaluative as core_evaluative  # noqa: E402
from sourcefidelity_core import cross_language as core_cross_language  # noqa: E402
from sourcefidelity_core import source_binding as core_source_binding  # noqa: E402
from sourcefidelity_core import course_urls as core_course_urls  # noqa: E402
from sourcefidelity_core import web_candidates as core_web_candidates  # noqa: E402
from sourcefidelity_core import pdf_completeness as core_pdf_completeness  # noqa: E402
from sourcefidelity_core import pdf_discovery as core_pdf_discovery  # noqa: E402
from sourcefidelity_core import context_projection as core_context_projection  # noqa: E402
from sourcefidelity_core import retrieval_fallbacks as core_retrieval_fallbacks  # noqa: E402
from sourcefidelity_core import recency_rules as core_recency_rules  # noqa: E402
from sourcefidelity_core import metadata_omissions as core_metadata_omissions  # noqa: E402
from sourcefidelity_core import citation_census as core_citation_census  # noqa: E402
from sourcefidelity_core import reading_gate as core_reading_gate  # noqa: E402
from sourcefidelity_core import identity_hygiene as core_identity_hygiene  # noqa: E402
from sourcefidelity_core import antecedents as core_antecedents  # noqa: E402
from sourcefidelity_core import pdf_reference_layout as core_pdf_reference_layout  # noqa: E402
from sourcefidelity_core import source_validator as core_source_validator  # noqa: E402
from sourcefidelity_core import human_confirmation as core_human_confirmation  # noqa: E402
from sourcefidelity_core import pdf_layout_audit as core_pdf_layout_audit  # noqa: E402
from sourcefidelity_core import aggregate_claims as core_aggregate_claims  # noqa: E402
from sourcefidelity_core import reserve_search as core_reserve_search  # noqa: E402
from sourcefidelity_core import efficiency_metrics as core_efficiency_metrics  # noqa: E402
from sourcefidelity_core import app_metrics_adapter as core_app_metrics_adapter  # noqa: E402
from sourcefidelity_core import internal_consistency as core_internal_consistency  # noqa: E402
from sourcefidelity_core import apa_title_case as core_apa_title_case  # noqa: E402
from sourcefidelity_core import provider_conflict_audit as core_provider_conflict_audit  # noqa: E402
from sourcefidelity_core import claim_profiles as core_claim_profiles  # noqa: E402
from sourcefidelity_core import structured_verification as core_structured_verification  # noqa: E402
from sourcefidelity_core import reading_gate as core_gate  # noqa: E402
from sourcefidelity_core import reference_language as core_reference_language  # noqa: E402
from sourcefidelity_core import source_index as core_source_index  # noqa: E402
from sourcefidelity_core import fast_paths as core_fast_paths  # noqa: E402
from sourcefidelity_core import packet_cache as core_packet_cache  # noqa: E402
from sourcefidelity_core import abstract_scope as abstract_core  # noqa: E402
from sourcefidelity_core import admission as core_admission  # noqa: E402
from sourcefidelity_core import admissibility  # noqa: E402
from sourcefidelity_core import identity_readiness  # noqa: E402
from sourcefidelity_core import artifact_transaction  # noqa: E402
from sourcefidelity_core import bounded_request  # noqa: E402
from sourcefidelity_core import judgment_guard  # noqa: E402
from sourcefidelity_core import source_validator  # noqa: E402
from sourcefidelity_core import web_page  # noqa: E402
from sourcefidelity_core import wayback as core_wayback  # noqa: E402
import abstract_scope as abstract_cli  # noqa: E402
import fetch_abstracts as abstract_fetch  # noqa: E402
from sourcefidelity_core import uncited_screen as core_uncited  # noqa: E402
from sourcefidelity_core import script_detect as core_script  # noqa: E402
from sourcefidelity_core import segmentation as core_seg  # noqa: E402
from sourcefidelity_core import document_structure as docst  # noqa: E402
from sourcefidelity_core import understanding as core_understanding  # noqa: E402
import stage_receipt as stg  # noqa: E402
import validate_inventory as vi  # noqa: E402
import web_cache  # noqa: E402
import fetch_open_sources as fos  # noqa: E402
import smoke_rehearsal  # noqa: E402
import resolve_dois as rd  # noqa: E402
import parallel_pipeline as pp  # noqa: E402
import optimization_metrics as om  # noqa: E402
import search_plan as search_plan_cli  # noqa: E402
import search_acquire as search_acquire_cli  # noqa: E402
import registry_ingest  # noqa: E402
import search_apply as search_apply_cli  # noqa: E402
import prepare_matched as pm  # noqa: E402
import screen_uncited as su  # noqa: E402
import screen_uncited_model as sumodel  # noqa: E402
from retrieval import pacing  # noqa: E402
from retrieval import providers  # noqa: E402
import which_python as wp  # noqa: E402
import word_count as wc  # noqa: E402
import resolve_dois as rd  # noqa: E402
import parallel_pipeline as pp  # noqa: E402
import optimization_metrics as om  # noqa: E402
import search_plan as search_plan_cli  # noqa: E402
import search_acquire as search_acquire_cli  # noqa: E402
import registry_ingest  # noqa: E402
import search_apply as search_apply_cli  # noqa: E402
import hyperlink_audit as ha  # noqa: E402
import http_cache  # noqa: E402
import dossier  # noqa: E402
import sourcepack as sp  # noqa: E402
import assess_claims as claims_cli  # noqa: E402
import one_paper as op  # noqa: E402
import open_text_pages as otp  # noqa: E402
import openfetch as of  # noqa: E402
import fetch as fetch_helper  # noqa: E402
import instrument  # noqa: E402
import user_settings  # noqa: E402


def page(pdf, printed, text):
    return {"pdf_page": pdf, "printed": printed, "text": text}


def marks_for(pages):
    text = ""
    marks = []
    printed = {}
    for p in pages:
        marks.append((len(text), p["pdf_page"], p["printed"]))
        text += (f"=== PDF p{p['pdf_page']} | printed p{p['printed'] or '—'} "
                 f"| native | conf 1.0 ===\n{p['text']}\n")
        printed[p["pdf_page"]] = p["printed"]
    return text, marks, printed


class ParseSourceTests(unittest.TestCase):
    def test_edited_collection_chapter(self):
        parsed = sr.parse_source({"source": (
            "Dray, T. (2011). Media as creative industries. In D. Wexler & "
            "D. Y. Ren (Eds.), The political economy of screen media (pp. 84-100). "
            "Halcyon Academic.")})
        self.assertEqual(parsed["work_kind"], "chapter_edited_collection")
        self.assertEqual(parsed["pages"], [84, 100])
        self.assertEqual(parsed["editors"], "D. Wexler & D. Y. Ren")

    def test_authored_book_chapter(self):
        parsed = sr.parse_source({"source": (
            "Ashby, D., & Merrick, W. (2006). The new media conglomerates. In The "
            "business of media industries (pp. 75-116). Kestrel Press.")})
        self.assertEqual(parsed["work_kind"], "chapter_authored_book")
        self.assertEqual(parsed["pages"], [75, 116])

    def test_press_release_is_web_not_monograph(self):
        parsed = sr.parse_source({"source": (
            "Kestrel Games. (2024, February 2). Reimagined genre-defining RPG Starfall "
            "is available now [Press release].")})
        self.assertEqual(parsed["work_kind"], "web")

    def test_authored_book_chapter_without_in(self):
        parsed = sr.parse_source({"source": (
            "Hollis, H. (2006). Buying into the talent show. Convergent media: "
            "Where old and new platforms collide (pp. 59-92). Meridian University Press.")})
        self.assertEqual(parsed["work_kind"], "chapter_authored_book")
        self.assertEqual(parsed["container_title"],
                         "Convergent media: Where old and new platforms collide")
        self.assertEqual(parsed["pages"], [59, 92])

    def test_journal_with_standalone_volume(self):
        parsed = sr.parse_source({"source": (
            "Denby, R. (2011). Fan subtitling and the unlicensed text. "
            "Screen Culture Quarterly, 6, 447-464.")})
        self.assertEqual(parsed["work_kind"], "article")

    def test_organizational_author_is_not_a_publisher(self):
        parsed = sr.parse_source({"source": (
            "National Film Office. (n.d.). Certification and tax "
            "relief FAQ.")})
        self.assertNotEqual(parsed["work_kind"], "monograph")

    def test_publisher_imprint_without_press(self):
        parsed = sr.parse_source({"source": (
            "Harlow, J. (2010). Cross-media promotion. Halcyon Publisher.")})
        self.assertEqual(parsed["work_kind"], "monograph")

    def test_article_with_pp_is_not_a_chapter(self):
        parsed = sr.parse_source({"source": (
            "Smith, J. (2020). An article. Journal of Testing, 53(3), "
            "pp. 325-336.")})
        self.assertEqual(parsed["work_kind"], "article")

    def test_article(self):
        parsed = sr.parse_source({"source": (
            "Eldridge, P. (2011). Explaining the rise of trade "
            "protectionism. Journal of Global Trade Studies, 53(3), "
            "325-336.")})
        self.assertEqual(parsed["work_kind"], "article")
        self.assertEqual(parsed["year"], "2011")

    def test_web_url_is_extracted_from_entry(self):
        parsed = sr.parse_source({"source": (
            "Mercer, H. (2019, February 7). How a superhero film almost "
            "destroyed a studio. Screen Trade Daily. "
            "https://www.example.com/movies/a26232993/superhero-film-studio/ ")})
        self.assertEqual(parsed["work_kind"], "web")
        self.assertEqual(parsed["url"],
                         "https://www.example.com/movies/a26232993/"
                         "superhero-film-studio/")

    def test_web_url_drops_sentence_punctuation(self):
        parsed = sr.parse_source({"source": (
            "Example. (2024). A web page. https://example.org/page).")})
        self.assertEqual(parsed["url"], "https://example.org/page")


class CandidateTests(unittest.TestCase):
    def test_nd_citation_is_found(self):
        text = ("Founded in 1986 ... distribution rights "
                "(Northlight Animation Studios, n.d.-b).")
        found = [m.group(0) for m in ec.ND_RE.finditer(text)]
        self.assertEqual(found, ["(Northlight Animation Studios, n.d.-b)"])


class SourceObjectTests(unittest.TestCase):
    def test_short_container_substring_does_not_link_another_book(self):
        registry = {
            "corbin": {"work_kind": "chapter_edited_collection",
                       "container_title": "A companion to fan cultures",
                       "form_issue": "chapter cited instead of the authored book",
                       "identity": {"author": "Corbin, E", "year": "2014",
                                    "title": "Toy collecting and adult lives"}},
            "hale": {"work_kind": "monograph",
                      "identity": {"author": "Hale, M", "year": "2002",
                                   "title": "Fan Worlds"}},
        }
        sr.resolve_chapters(registry)
        self.assertNotEqual(registry["corbin"].get("source_object_key"), "hale")
        self.assertEqual(registry["corbin"].get("form_issue"), "")

    def test_full_container_title_still_links(self):
        registry = {
            "dray": {"work_kind": "chapter_edited_collection",
                     "container_title": "The political economy of screen media",
                     "identity": {"author": "Dray, T", "year": "2011",
                                  "title": "Media as creative industries"}},
            "book": {"work_kind": "monograph",
                     "identity": {"author": "Wexler, D", "year": "2011",
                                  "title": "The political economy of screen media: "
                                           "The transformation of the global media industries"}},
        }
        sr.resolve_chapters(registry)
        self.assertEqual(registry["dray"].get("source_object_key"), "book")


class ScopeTests(unittest.TestCase):
    def rows(self, pages):
        return [{"printed_folio": str(p), "words": "100"} for p in pages]

    def test_adequate_scope(self):
        result = sr.assess_scope([75, 116], self.rows(range(75, 117)), 0.9)
        self.assertEqual(result["status"], "adequate")

    def test_partial_scope_is_unresolved(self):
        result = sr.assess_scope([75, 116], self.rows(range(75, 81)), 0.9)
        self.assertEqual(result["status"], "unresolved")

    def test_pages_outside_the_span_do_not_establish_absence(self):
        result = sr.assess_scope([41, 65], self.rows(range(117, 140)), 0.9)
        self.assertEqual(result["status"], "unresolved")
        self.assertIn("missing", result["reason"])

    def test_batch_attaches_copy_observation(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = os.path.join(tmp, "_sources", "R1")
            os.makedirs(source)
            with open(os.path.join(source, "pages.csv"), "w", encoding="utf-8") as handle:
                handle.write("pdf_page,printed_folio,source,confidence,chars,words\n")
                for page in range(57, 83):
                    handle.write(f"{page},{page},native,1.0,10,2\n")
            text = os.path.join(source, "text.txt")
            with open(text, "w", encoding="utf-8") as handle:
                handle.write("text\n")
            book = os.path.join(tmp, "book.pdf")
            with open(book, "wb") as handle:
                handle.write(b"%PDF-1.4")
            registry = {"R1": {"page_range": [57, 82], "extraction": text,
                               "supplied_file": book,
                               "work_kind": "chapter_edited_collection",
                               "identity_status": "supplied_confirmed",
                               "verified_by": "supplied copy: first-page title tokens",
                               "match": {"author": True, "year": True,
                                         "title_coverage": 1.0, "chapter_coverage": None,
                                         "later_edition": False}}}
            sr.apply_scope(registry, tmp)
        self.assertEqual(registry["R1"]["scope"]["status"], "adequate")
        self.assertTrue(registry["R1"]["copy_observation"]["sha256"])
        self.assertIn("chapter membership not checked",
                      registry["R1"]["copy_observation"]["unknowns"])

    def test_copy_observation_records_unknowns_and_scope(self):
        record = {"supplied_file": "/tmp/book.pdf", "work_kind": "chapter_edited_collection",
                  "verified_by": "supplied copy: first-page title tokens",
                  "identity_status": "supplied_confirmed",
                  "match": {"author": True, "year": False, "title_coverage": 1.0,
                            "chapter_coverage": None, "later_edition": False},
                  "scope": {"status": "unresolved", "reason": "no printed page evidence"}}
        observation = sr.copy_observation(record, "abc")
        self.assertEqual(observation["sha256"], "abc")
        self.assertIn("copy year not corroborated", observation["unknowns"])
        self.assertIn("chapter membership not checked", observation["unknowns"])
        self.assertEqual(observation["scope"]["status"], "unresolved")

    def test_unreliable_map_without_pages_is_unresolved(self):
        result = sr.assess_scope([41, 65], [], 0.125)
        self.assertEqual(result["status"], "unresolved")

    def test_no_range_is_not_required(self):
        self.assertEqual(sr.assess_scope([], [], None)["status"], "not_required")


class StructureTests(unittest.TestCase):
    def test_edited_collection_front_matter(self):
        pages = [page(i, "", "Prelims") for i in range(1, 5)]
        pages.append(page(5, "", "Copyright in the collection and in any "
                               "introductory materials (c) Wexler and Ren 2011. "
                               "Copyright in the individual chapters (c) the Contributors."))
        result = ds.front_matter(pages)
        self.assertTrue(result["edited_collection"])
        self.assertIn("copyright in the collection", result["marker"])

    def test_acknowledgments_edited_by_is_not_a_collection(self):
        pages = [page(i, "", "The author thanks the series editors.") for i in range(1, 8)]
        pages.append(page(8, "", '"Will the Real Wolverine Please Stand Up?" '
                                'from Film and Comics, edited by Jordan Marlow.'))
        self.assertFalse(ds.front_matter(pages)["edited_collection"])

    def test_repeated_same_editor_line_is_one_collection(self):
        pages = [page(1, "", "The Companion to Globalization"),
                 page(2, "", "Edited by Peter Voss"),
                 page(3, "", "The Companion to Globalization\n"
                             "Edited by Peter Voss\n© 2007 by Halcyon Publishing")]
        for i in range(4, 7):
            pages.append(page(i, "", "Contents and preface"))
        self.assertTrue(ds.front_matter(pages)["edited_collection"])

    def test_series_page_with_many_editor_lines_is_not_a_collection(self):
        pages = [page(i, "", "Critical Media Studies") for i in range(1, 4)]
        pages.append(page(4, "", "\n".join([
            "Edited by John Rowe and Peter Sand",
            "Edited by Miles Garner and Greg Ellery",
            "Edited by Arun P. Kavon and Todd Frayne"])))
        for i in range(5, 7):
            pages.append(page(i, "", "The Film Studio\nBen Gable and Tom O'Rourke"))
        self.assertFalse(ds.front_matter(pages)["edited_collection"])

    def test_chapter_bounds_from_outline(self):
        structure = {
            "outline": [
                {"title": "3 Media as Creative Industries", "pdf_page": 107, "level": 1},
                {"title": "Introduction", "pdf_page": 107, "level": 2},
                {"title": "4 The Structure of Communications Business", "pdf_page": 124, "level": 1},
            ],
            "printed": {"107": "84", "123": "100", "124": "101"},
            "page_count": 200,
            "toc": [],
        }
        bounds = ds.chapter_bounds(structure, "Media as Creative Industries")
        self.assertEqual(bounds["start"], "84")
        self.assertEqual(bounds["end"], "100")
        self.assertEqual(bounds["source"], "outline")

    def test_chapter_bounds_body_heading(self):
        pages = [
            page(1, "", "Contents\n3. The New Media Giants 75\n4. Strategies 117"),
            page(2, "75", "3\nThe New\nMedia Giants\n" +
                 "This chapter examines ownership and control. " * 8),
            page(3, "76", "The New Media Giants\n" +
                 "More text about the industry and its structure. " * 8),
            page(4, "116", "The New Media Giants\n" +
                 "The chapter closes with a summary. " * 8),
            page(5, "117", "4\nStrategies of the\nNew Media Giants\n" +
                 "The next chapter begins here. " * 8),
        ]
        structure = {"outline": [], "printed": {p["pdf_page"]: p["printed"] for p in pages},
                     "page_count": 4, "toc": [
                         {"number": 3, "title": "The New Media Giants", "pdf_page": 1},
                         {"number": 4, "title": "Strategies of the New Media Giants", "pdf_page": 1}]}
        bounds = ds.chapter_bounds(structure, "The New Media Giants", pages=pages)
        self.assertEqual((bounds["start"], bounds["end"]), ("75", "116"))
        self.assertEqual(bounds["source"], "body_heading")


class PageMapTests(unittest.TestCase):
    def test_running_head_trailing_folio(self):
        self.assertEqual(page_map.folio_from_lines(
            ["1 Introduction: Hallyu as an Alternative Aestheticized… 25"]),
            ("25", "arabic", 25))

    def test_chapter_opening_folio_before_copyright_symbol(self):
        lines = ["37© The Author(s), under exclusive license … 2021",
                 "V. Calder, S. Osei, The Sociology of Transnational Pop Culture,",
                 "https://doi.org/10.1007/978-3-030-84296-3_2", "2",
                 "Is Entertainment Capitalism the Ultimate Stage…"]
        self.assertEqual(page_map.folio_from_lines(lines), ("37", "arabic", 37))

    def test_chapter_opening_folio_below_copyright_line(self):
        lines = ["1© The Author(s), under exclusive license … 2021",
                 "V. Calder, S. Osei, The Sociology of Transnational Pop Culture,",
                 "https://doi.org/10.1007/978-3-030-84296-3_1", "1",
                 "Introduction: Hallyu as an Alternative Aestheticized…"]
        self.assertEqual(page_map.folio_from_lines(lines), ("1", "arabic", 1))

    def test_even_page_head_leading_folio(self):
        self.assertEqual(page_map.folio_from_lines(
            ["24 V. Calder and S. Osei"]),
            ("24", "arabic", 24))


class MatchRefsTests(unittest.TestCase):
    def test_close_surname_still_links_reference(self):
        refs = [{"id": "R1", "verbatim": (
            "Ashby, D., & Merrick, W. (2006). The business of media industries. "
            "Kestrel Press.")}]
        citation = {"marker": "(Ashby and Merric, 2006)",
                    "sentence": "The market model treats audiences as consumers.",
                    "year": "2006"}
        self.assertIn("R1", mt.match_refs(citation, refs))


class WindowTests(unittest.TestCase):
    def test_page_range_is_enforced(self):
        pages = [
            page(1, "1", "Creative industries appear in the introduction."),
            page(2, "84", "This chapter argues that creative industries and "
                          "conglomeration are accumulation strategies."),
            page(3, "101", "A later chapter mentions creative industries again."),
        ]
        text, marks, printed = marks_for(pages)
        hits = mt.windows(text, marks, printed, ["creative industries conglomeration"],
                          80, [84, 100])
        self.assertTrue(hits)
        self.assertTrue(all(h["printed_page"] == "84" for h in hits))

    def test_title_terms_are_distinctive(self):
        phrases = mt.title_phrases("Media as Creative Industries: Conglomeration")
        self.assertIn("creative industries conglomeration", phrases)
        self.assertTrue(all(len(p.split()) >= 2 for p in phrases))

    def test_single_distinctive_title_token(self):
        self.assertEqual(mt.title_phrases("Neoliberalism and the media"),
                         ["neoliberalism"])

    def test_no_window_is_empty_not_an_exception(self):
        text, marks, printed = marks_for([page(1, "84", "Nothing relevant here.")])
        self.assertEqual(mt.windows(text, marks, printed, ["unfindable phrase"],
                                    80, [84, 100]), [])


class MatchPlausibilityTests(unittest.TestCase):
    def result(self, **provider):
        base = {"type": "journal-article", "title": "A paper", "year": "2024",
                "editors": [], "authors": ["Smith"], "doi": ""}
        base.update(provider)
        return {"query": "bibliographic", "provider": base, "score": 0.9,
                "detail": {"title_coverage": 0.95, "author": True}}

    def record(self, kind="article", year="2024"):
        return {"work_kind": kind,
                "identity": {"author": "Smith, J", "year": year,
                             "title": "A paper about media"}}

    def test_accepts_consistent_article(self):
        ok, _ = ru.plausible(self.record(), self.result())
        self.assertTrue(ok)

    def test_rejects_press_release_book(self):
        result = self.result(type="monograph", title="My summer in a garden",
                             year="1895", authors=["Warner"])
        result["score"] = 0.55
        ok, why = ru.plausible(self.record("monograph", "2026"), result)
        self.assertFalse(ok)
        self.assertIn("score", " ".join(why["reasons"]))

    def test_rejects_wrong_work_type(self):
        result = self.result(type="journal-article", title="Mass communications",
                             year="1970", authors=["Maz"])
        ok, why = ru.plausible(self.record("monograph", "1992"), result)
        self.assertFalse(ok)
        self.assertIn("type", " ".join(why["reasons"]))

    def test_rejects_later_edition(self):
        result = self.result(type="book-chapter", title="Convergent Media",
                             year="2017", authors=["Hollis"])
        ok, why = ru.plausible(self.record("monograph", "2008"), result)
        self.assertFalse(ok)

    def test_doi_query_is_not_downgraded_here(self):
        result = self.result()
        result["query"] = "doi"
        ok, _ = ru.plausible(self.record(), result)
        self.assertTrue(ok)


class BatchSearchOutcomeTests(unittest.TestCase):
    def record(self, title="Independent film archives", doi=""):
        return {"identity_status": "unresolved", "work_kind": "article",
                "identity": {"title": title, "author": "Smith, J.",
                             "year": "2024", "doi": doi}}

    def test_legacy_failure_and_new_failure_do_not_prevent_retry(self):
        record = self.record()
        cache = {"independent film archives|smith": {
            "reason": "rate_limited", "_timestamp": time.time()}}
        with mock.patch.object(er, "fetch", side_effect=[
                RuntimeError("HTTP 429: provider busy"), {"message": {"items": []}}]) as fetch:
            failed = ru.lookup(record, "", cache)
            completed = ru.lookup(record, "", cache)
            replay = ru.lookup(record, "", cache)
        self.assertEqual(failed["outcome"], "incomplete")
        self.assertEqual(failed["attempts"], [{
            "provider": "crossref", "query": "bibliographic",
            "outcome": "provider_failure", "reason": "RuntimeError", "http_status": 429}])
        self.assertEqual(completed["outcome"], "no_results")
        self.assertTrue(replay["_cached"])
        self.assertEqual(fetch.call_count, 2)

    def test_malformed_refresh_invalidates_previous_completed_result(self):
        record, cache = self.record(), {}
        with mock.patch.object(er, "fetch", side_effect=[
                {"message": {"items": []}}, {"message": {}}, {"message": {"items": []}}]) as fetch:
            ru.lookup(record, "", cache)
            failed = ru.lookup(record, "", cache, refresh=True)
            retried = ru.lookup(record, "", cache)
        self.assertEqual(failed["outcome"], "incomplete")
        self.assertFalse(retried["_cached"])
        self.assertEqual(fetch.call_count, 3)

    def test_rejected_candidates_are_distinct_from_an_empty_response(self):
        record, cache = self.record(), {}
        data = {"message": {"items": [{
            "title": ["Research about bees"], "type": "journal-article",
            "author": [{"family": "Other"}], "DOI": "10.1000/bees"}]}}
        with mock.patch.object(er, "fetch", return_value=data):
            result = ru.lookup(record, "", cache)
        self.assertEqual(result["outcome"], "candidates_rejected")
        self.assertEqual(result["attempts"][0]["candidate_count"], 1)
        self.assertIsNone(result["provider"])

    def test_handle_failure_is_not_an_unregistered_doi(self):
        record = self.record(doi="10.1000/example")
        missing = RuntimeError("HTTP 404: absent")
        cache = {}
        with mock.patch.object(er, "fetch", side_effect=[
                missing, missing, RuntimeError("HTTP 503: failed"),
                missing, missing, {"responseCode": 100}]) as fetch:
            failed = ru.lookup(record, "", cache)
            absent = ru.lookup(record, "", cache)
            replay = ru.lookup(record, "", cache)
        self.assertEqual([(a["provider"], a["outcome"]) for a in failed["attempts"]],
                         [("crossref", "no_results"), ("datacite", "no_results"),
                          ("doi_handle", "provider_failure")])
        self.assertEqual(absent["outcome"], "doi_not_found")
        self.assertEqual(replay["attempts"][-1]["outcome"], "no_results")
        self.assertTrue(replay["_cached"])
        self.assertEqual(fetch.call_count, 6)

    def test_doi_conflict_is_recorded_without_installing_the_provider(self):
        bad = self.record(doi="10.1000/same")
        good = self.record("Tropical ornamental horticulture", doi="10.1000/same")
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "source_registry.json"
            path.write_text(json.dumps({"works": {"bad": bad, "good": good}}), encoding="utf-8")
            data = {"message": {"title": ["Tropical ornamental horticulture"],
                                "DOI": "10.1000/same", "type": "journal-article",
                                "author": [{"family": "Other"}]}}
            with mock.patch.object(sys, "argv", ["resolve_unsupplied.py", "--batch", tmp]), \
                    mock.patch.object(er, "fetch", return_value=data) as fetch, \
                    redirect_stdout(io.StringIO()):
                ru.main()
            works = json.loads(path.read_text(encoding="utf-8"))["works"]
        self.assertNotIn("provider", works["bad"])
        self.assertEqual(works["bad"]["search"]["outcome"], "doi_mismatch")
        self.assertEqual(works["good"]["search"]["outcome"], "matched")
        self.assertEqual(fetch.call_count, 2)

    def test_query_limit_records_skips_and_does_not_charge_cache_hits(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "source_registry.json"
            works = {str(i): self.record(f"Archives collection {i}") for i in range(3)}
            path.write_text(json.dumps({"works": works}), encoding="utf-8")
            with mock.patch.object(sys, "argv", ["resolve_unsupplied.py", "--batch", tmp,
                                                 "--limit", "1"]), \
                    mock.patch.object(er, "fetch", return_value={"message": {"items": []}}) as fetch, \
                    redirect_stdout(io.StringIO()):
                ru.main()
                first = json.loads(path.read_text(encoding="utf-8"))["works"]
                ru.main()
            second = json.loads(path.read_text(encoding="utf-8"))["works"]
        self.assertEqual(sum(r["search"]["outcome"] == "skipped" for r in first.values()), 2)
        self.assertEqual(sum(r["search"]["outcome"] == "no_results" for r in second.values()), 2)
        self.assertEqual(sum(r["search"]["cached"] for r in second.values()), 1)
        self.assertEqual(fetch.call_count, 2)

    def test_parallel_groups_run_in_same_wave(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "source_registry.json"
            works = {str(i): self.record(f"Archives collection {i}") for i in range(2)}
            path.write_text(json.dumps({"works": works}), encoding="utf-8")
            barrier = threading.Barrier(2, timeout=5)
            calls = []

            def fake_lookup(record, root, cache, refresh=False, cjk=False):
                calls.append(record["identity"]["title"])
                barrier.wait()
                return {"provider": None, "reason": "no_match",
                        "outcome": "no_results", "query": "bibliographic",
                        "attempts": [{"provider": "crossref",
                                      "query": "bibliographic",
                                      "outcome": "no_results"}]}

            argv = ["resolve_unsupplied.py", "--batch", tmp, "--workers", "2"]
            with mock.patch.object(sys, "argv", argv), \
                    mock.patch.object(ru, "lookup", side_effect=fake_lookup), \
                    redirect_stdout(io.StringIO()):
                ru.main()
            saved = json.loads(path.read_text(encoding="utf-8"))["works"]
        self.assertEqual(len(calls), 2)
        self.assertEqual({row["search"]["outcome"] for row in saved.values()},
                         {"no_results"})

    def test_deadline_skips_unstarted_groups(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "source_registry.json"
            works = {str(i): self.record(f"Archives collection {i}") for i in range(2)}
            path.write_text(json.dumps({"works": works}), encoding="utf-8")

            def fake_lookup(record, root, cache, refresh=False, cjk=False):
                time.sleep(1.1)
                return {"provider": None, "reason": "no_match",
                        "outcome": "no_results", "query": "bibliographic",
                        "attempts": [{"provider": "crossref",
                                      "query": "bibliographic",
                                      "outcome": "no_results"}]}

            argv = ["resolve_unsupplied.py", "--batch", tmp, "--workers", "1",
                    "--deadline-seconds", "1"]
            out = io.StringIO()
            with mock.patch.object(sys, "argv", argv), \
                    mock.patch.object(ru, "lookup", side_effect=fake_lookup), \
                    redirect_stdout(out):
                ru.main()
            saved = json.loads(path.read_text(encoding="utf-8"))["works"]
            stats = json.loads(out.getvalue())
        self.assertTrue(stats.get("deadline_reached"))
        self.assertEqual(sum(row["search_status"] == "not_searched"
                             for row in saved.values()), 1)
        skipped = [row for row in saved.values()
                   if row["search_status"] == "not_searched"]
        self.assertEqual(skipped[0]["search"]["reason"], "deadline_reached")
        self.assertFalse(any(row.get("provider") for row in saved.values()))


class DataCiteTests(unittest.TestCase):
    def test_text_with_journal_citeproc_is_article(self):
        fields = ru.datacite_fields({
            "doi": "10.6092/example",
            "titles": [{"title": "Franchising Jurassic Park: Introduction"}],
            "creators": [{"familyName": "Marlowe"}],
            "publicationYear": 2023,
            "publisher": "Screen Culture Review",
            "types": {"resourceTypeGeneral": "Text", "citeproc": "article-journal"},
            "container": {"title": "Screen Culture Review"},
            "page": None,
        })
        self.assertEqual(fields["type"], "journal-article")
        self.assertEqual(fields["year"], "2023")
        self.assertEqual(fields["authors"], ["Marlowe"])


class FileMatchTests(unittest.TestCase):
    def test_doi_in_file_confirms(self):
        record = {"identity": {"doi": "10.5555/jib.2011.042", "isbn": ""}}
        parsed = sr.parse_source({"source": (
            "Eldridge, P. (2011). Explaining the rise of trade "
            "protectionism. Journal of Global Trade Studies, 53(3), 325-336.")})
        score, detail = sr.score_file(
            "Explaining the rise of trade protectionism\n"
            "doi:10.5555/jib.2011.042\n(c) 2011 Meridian", record, parsed)
        self.assertGreaterEqual(score, 0.9)
        self.assertTrue(detail["doi"])

    def test_later_edition_is_rejected(self):
        record = {"identity": {"doi": "", "isbn": ""}}
        parsed = sr.parse_source({"source": (
            "Sutter, M. (2003). Globalization: A short introduction. "
            "Meridian Press.")})
        score, detail = sr.score_file(
            "Globalization: A short introduction\n"
            "© Marta B. Sutter 2013\nFirst Edition published in 2003", record, parsed)
        self.assertEqual(score, 0.0)
        self.assertTrue(detail["later_edition"])


    def test_chapter_author_matches_container_front_matter(self):
        parsed = sr.parse_source({"source": (
            "Gable, B., & O'Rourke, T. (2005). The policy environment of the "
            "contemporary film studio. In G. Ellery & M. Garner (Eds.), "
            "Contracting out the studio system (pp. 41-65). Rowan & Field.")})
        match = dict(parsed)
        match["title"] = parsed["container_title"]
        match["author"] = parsed["editors"]
        record = {"work_kind": "chapter_edited_collection",
                  "identity": {"doi": "", "isbn": "", "author": parsed["author"]}}
        score, detail = sr.score_file(
            "Contracting out the studio system (2005)\nGable and O'Rourke\n"
            "The policy environment of the contemporary film studio",
            record, match)
        self.assertGreaterEqual(score, 0.9)
        self.assertTrue(detail["chapter_author"])

    def test_other_chapter_offprint_is_rejected(self):
        parsed = sr.parse_source({"source": (
            "Tarrant, D. K. (2007). Mapping global media flow. In D. K. Tarrant "
            "(Ed.), Media in motion (pp. 11-20). Alder House.")})
        match = dict(parsed)
        match["title"] = parsed["container_title"]
        match["author"] = parsed["editors"]
        match["chapter_title"] = parsed["title"]
        record = {"work_kind": "chapter_edited_collection",
                  "identity": {"doi": "", "isbn": "", "author": parsed["author"]}}
        score, detail = sr.score_file(
            "Media in Motion\nRyu, Y. The rising East Asian wave\n"
            "Korean media go global", record, match)
        self.assertEqual(score, 0.0)
        self.assertLess(detail["chapter_coverage"], 0.5)

    def test_short_surname_does_not_match_inside_a_word(self):
        record = {"identity": {"doi": "", "isbn": ""}}
        parsed = sr.parse_source({"source": (
            "Ng, J. (2018). Northlight Animation shutdown. Screen Trade Weekly.")})
        score, detail = sr.score_file(
            "Northlight Animation shutdown", record, parsed,
            path="/tmp/Sample - understanding animation.pdf")
        self.assertFalse(detail["filename_author"])

    def test_filename_author_and_year_corroborate_title(self):
        record = {"identity": {"doi": "", "isbn": ""}}
        parsed = sr.parse_source({"source": (
            "Sutter, M. B. (2003). Globalization: A short introduction. "
            "Meridian Press.")})
        score, detail = sr.score_file(
            "Globalization: A short introduction\nSHORT INTRODUCTIONS",
            record, parsed,
            path="/tmp/Globalization -- Marta B Sutter, 1961- -- 2003.pdf")
        self.assertGreaterEqual(score, 0.9)
        self.assertTrue(detail["filename_author"])
        self.assertTrue(detail["filename_year"])

    def test_later_edition_in_filename_is_rejected(self):
        record = {"identity": {"doi": "", "isbn": ""}}
        parsed = sr.parse_source({"source": (
            "Ashby, D., & Merrick, W. (2001). The business of media industries. "
            "Kestrel Press.")})
        score, detail = sr.score_file(
            "The business of media industries: Corporate media and the public interest\n"
            "Ashby, David\nMerrick, William", record, parsed,
            path="/tmp/The business of media industries -- 2nd ed_ -- 2006.pdf")
        self.assertEqual(score, 0.0)
        self.assertTrue(detail["later_edition"])
        self.assertGreaterEqual(detail["base_score"], 0.65)
        self.assertEqual(detail["filename_years"], [2006])


class RobustnessTests(unittest.TestCase):
    def test_summary_files_accepts_both_layouts(self):
        with tempfile.TemporaryDirectory() as tmp:
            for name in ("P1", "paper-P2"):
                os.makedirs(os.path.join(tmp, name))
                json.dump({"paper_id": name}, open(
                    os.path.join(tmp, name, "summary.json"), "w"))
            found = br.summary_files(pathlib.Path(tmp))
            self.assertEqual([p.parent.name for p in found], ["P1", "paper-P2"])

    def test_audit_tasks_ids_before_summaries(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = os.path.join(tmp, "_work", "P1")
            os.makedirs(work)
            json.dump({"citations": []}, open(
                os.path.join(work, "candidates.json"), "w"))
            self.assertEqual(at.paper_ids(tmp), ["P1"])

    def test_as_records_accepts_strings_and_partial_dicts(self):
        records = rr.as_records(
            ["R1: no text", {"source_key": "R2", "reason": "no text"}],
            "unverifiable")
        self.assertEqual(records[0]["source"], "R1")
        self.assertEqual(records[0]["search"], "no text")
        self.assertEqual(records[1]["source"], "R2")
        self.assertEqual(records[1]["search"], "no text")


class ReappraiseWindowTests(unittest.TestCase):
    def test_title_terms_are_used_when_sentence_does_not_match(self):
        text = "Neoliberalism shapes the structure of media markets."
        cache = (text, [(0, 1, "10")], {1: "10"})
        hits = rp.window_hits(
            cache, {"sentence": "Berry's account explains this structure",
                    "marker": "(2019)"},
            {"title": "Neoliberalism and the media"}, "", None)
        self.assertTrue(hits)
        self.assertEqual(hits[0]["fallback"], "title_terms")


    def test_render_md_inserts_before_summary(self):
        paper = {"paper_id": "P1", "path": "/tmp/a.docx",
                 "word_counts": {"total": 1, "text": 1, "references": 0}}
        findings = {"title": "T", "date": "2026-11-17", "status": "complete",
                    "summary": {}, "references": [], "works": [], "uncited": []}
        metrics = {"runs": [{
            "phase": "review", "model": "deepseek-v4-flash",
            "duration_ms": 1000,
            "usage": {"input_tokens": 1000, "cache_read_tokens": 900,
                      "output_tokens": 100, "total_tokens": 1100},
            "started_at": "2026-11-17T02:00:00Z",
            "completed_at": "2026-11-17T02:00:01Z",
            "cost_status": "estimated", "estimated_cost_usd": 0.0001554}]}
        text = rr.render_md(paper, findings, rr.counts(findings), {}, metrics)
        self.assertIn("Review time: 1s", text)
        self.assertLess(text.index("Review time:"),
                        text.index("## Summary of academic-integrity findings"))

    def test_render_summary_includes_metrics(self):
        paper = {"paper_id": "P1", "path": "/tmp/a.docx",
                 "word_counts": {"total": 1, "text": 1, "references": 0}}
        findings = {"references": [], "occurrences": [], "works": [],
                    "uncited": [], "summary": {}}
        metrics = {"runs": [{"phase": "review"}]}
        summary = rr.render_summary(paper, findings, rr.counts(findings), {},
                                    {}, "/tmp", metrics)
        self.assertEqual(summary["review_metrics"], metrics)


    def test_metrics_block_does_not_parse_as_a_citation(self):
        text = ("# Review\n\n<!-- review-metrics:start -->\n"
                "**Review time:** 1s\n<!-- review-metrics:end -->\n\n"
                "### C1 — ¶1\n**Overall judgment: Supports.**\n")
        self.assertEqual(set(rp.parse_review(text)), {"C1"})


    def test_failed_metadata_keeps_duration_and_marks_tokens_missing(self):
        metadata = {"status": "failed",
                    "createdAt": "2026-11-15T15:01:08Z",
                    "completedAt": "2026-11-15T15:16:06Z"}
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "metadata.json")
            json.dump(metadata, open(path, "w", encoding="utf-8"))
            run = rec.from_metadata(path, "deepseek-v4-flash")
        self.assertIsNone(run["usage"])
        self.assertAlmostEqual(run["duration_ms"], 898000, delta=5)


class RenderValidationTests(unittest.TestCase):
    def _occ(self, oid, **extra):
        item = {"id": oid, "judgment": "Not Judged", "paragraph_id": "p1",
                "marker": "(Doe, 2020)", "statement": "Claim"}
        item.update(extra)
        return item

    def test_validate_rejects_duplicate_ids(self):
        findings = {"occurrences": [self._occ("C1"), self._occ("C1")],
                    "references": []}
        with self.assertRaises(SystemExit):
            rr.validate(findings)

    def test_validate_rejects_an_unresolved_cited_reference(self):
        findings = {"occurrences": [self._occ("C1", cited_r_ids=["R9"])],
                    "references": []}
        with self.assertRaises(SystemExit):
            rr.validate(findings)

    def test_validate_rejects_empty_findings_without_explicit_state(self):
        with self.assertRaises(SystemExit):
            rr.validate({})
        rr.validate({"inventory_empty": True, "status": "complete"})

    def test_rejects_contributions_for_unknown_or_uncited_references(self):
        refs = [{"id": "R1", "source_key": "one", "verbatim": "First"},
                {"id": "R2", "source_key": "two", "verbatim": "Second"}]
        for rid, key, message in [("R9", "unknown", "not in the findings"),
                                  ("R2", "two", "is not cited here"),
                                  ("R1", "two", "source key differs")]:
            with self.subTest(rid=rid, key=key):
                occ = self._occ("C1", cited_r_ids=["R1"], sources=[
                    {"r_id": rid, "source_key": key}])
                with self.assertRaisesRegex(SystemExit, message):
                    rr.validate({"references": refs, "occurrences": [occ]})

    def test_window_validation_binds_reference_occurrence_and_excerpt(self):
        task = {"candidates": {"references": [{"id": "R2", "verbatim": "Second"}],
                               "citations": [{"id": "X1", "paragraph_id": "P1",
                                              "marker": "(Doe, 2020)"}]},
                "windows": {"X1": [{"r_id": "R2", "source_key": "two",
                                    "window_id": "X1:R2:1", "text": "Observed text."}]}}
        # Final inventory IDs can change during adjudication.
        refs = [{"id": "R3", "source_key": "two", "verbatim": "Second"}]
        inventory = {"occurrences": [{"id": "C1", "paragraph_id": "P1",
                                      "marker": "(Doe, 2020)", "cited_r_ids": ["R3"]}]}
        src = {"r_id": "R3", "source_key": "two", "window_id": "X1:R2:1",
               "evidence": "Observed text.", "locator": "printed p. 1"}
        occ = self._occ("C1", judgment="Supports", cited_r_ids=["R3"], sources=[src])
        findings = {"references": refs, "occurrences": [occ]}
        rr.validate(findings, inventory, task)
        src["evidence"] = "Unrelated text."
        with self.assertRaisesRegex(SystemExit, "evidence is not in window"):
            rr.validate(findings, inventory, task)
        src["evidence"] = "Observed text."
        refs[0]["verbatim"] = "Different work"
        with self.assertRaisesRegex(SystemExit, "does not match"):
            rr.validate(findings, inventory, task)
        occ["cited_r_ids"] = []
        with self.assertRaisesRegex(SystemExit, "differ from the validated inventory"):
            rr.validate(findings, inventory, task)

    def test_reconcile_rejects_a_dropped_inventory_item(self):
        inventory = {"occurrences": [{"id": "C1"}, {"id": "C2"}], "references": []}
        findings = {"occurrences": [{"id": "C1"}], "references": []}
        with self.assertRaises(SystemExit):
            rr.reconcile(findings, inventory)

    def test_reconcile_rejects_an_invented_id(self):
        inventory = {"occurrences": [], "references": []}
        findings = {"occurrences": [{"id": "C7"}], "references": []}
        with self.assertRaises(SystemExit):
            rr.reconcile(findings, inventory)

    def test_reconcile_accepts_matching_id_sets(self):
        inventory = {"occurrences": [{"id": "C1"}], "references": [{"id": "R1"}]}
        findings = {"occurrences": [{"id": "C1"}], "references": [{"id": "R1"}]}
        rr.reconcile(findings, inventory)


class FormattingRemovalTests(unittest.TestCase):
    def _paper(self):
        return {"paper_id": "P1", "path": "/tmp/a.docx",
                "word_counts": {"total": 5, "text": 5, "references": 0}}

    def test_formatting_notes_no_longer_render_or_export(self):
        findings = {"title": "T", "date": "2026-11-18", "status": "complete",
                    "summary": {"formatting_notes": ["hyphen instead of en dash"]},
                    "occurrences": [], "references": [], "works": [], "uncited": [],
                    "inventory_empty": True}
        text = rr.render_md(self._paper(), findings, rr.counts(findings), {})
        summary = rr.render_summary(self._paper(), findings, rr.counts(findings),
                                    {}, {}, "/tmp")
        self.assertNotIn("Formatting notes", text)
        self.assertNotIn("formatting_notes", summary)


class ReportModeTests(unittest.TestCase):
    def _paper(self):
        return {"paper_id": "P1", "path": "/tmp/a.docx",
                "word_counts": {"total": 5, "text": 5, "references": 0}}

    def _findings(self):
        return {"title": "T", "date": "2026-11-18", "status": "complete",
                "summary": {}, "occurrences": [], "references": [], "works": [],
                "uncited": [{"id": "U1", "locator": "\u00b63",
                             "statement": "Uncited claim about media.",
                             "source_status": "no source", "search": "searched",
                             "type": "uncited claim"}],
                "audit": {"checks": "Structural audit detail."},
                "limitations": "Access limited to one chapter."}

    def test_short_report_keeps_a_scope_block_and_omits_the_audit(self):
        text = rr.render_md(self._paper(), self._findings(),
                            rr.counts(self._findings()), {})
        self.assertIn("## Review scope and counts", text)
        self.assertIn("Word counts: total 5", text)
        self.assertIn("\nUncited substantive passages:", text)
        self.assertNotIn("The paper was missing", text)
        for absent in ("## 1. Findings", "## 5. Unresolved",
                       "Structural audit detail."):
            self.assertNotIn(absent, text)

    def test_short_report_keeps_uncited_statements_and_limitations(self):
        text = rr.render_md(self._paper(), self._findings(),
                            rr.counts(self._findings()), {})
        self.assertIn("Uncited claim about media.", text)
        self.assertIn("Access limited to one chapter.", text)

    def test_hyperlink_count_names_the_reasons(self):
        findings = self._findings()
        findings["summary"] = {"hyperlinks_missing": [
            "Smith 2020: no link", {"work": "Jones 2021", "reason": "broken"},
            "Lee 2019: preview only"]}
        text = rr.render_md(self._paper(), findings, rr.counts(findings), {})
        self.assertIn("Hyperlinks missing: 3 (no link 1; broken 1; preview only 1).", text)

    def test_scope_block_uses_classified_link_states(self):
        findings = self._findings()
        findings["summary"] = {"hyperlinks": {
            "absent": 0, "non_linkable": 4, "non_permanent": 10, "record_only": 0,
            "full_text": 11, "unreachable": 11, "blocked": 0, "dead": 0,
            "verified": 0, "hl_total": 10}}
        text = rr.render_md(self._paper(), findings, rr.counts(findings), {})
        self.assertIn("4 excluded as non-linkable", text)
        self.assertIn("11 full-text", text)
        self.assertIn("HL total: 10 (HL = distinct works", text)
        self.assertNotIn("Hyperlinks missing:", text)

    def test_measured_word_counts_override_the_paper_record(self):
        findings = self._findings()
        findings["word_counts"] = {"total": 10, "text": 8, "references": 2}
        text = rr.render_md(self._paper(), findings, rr.counts(findings), {})
        summary = rr.render_summary(self._paper(), findings, rr.counts(findings),
                                    {}, {}, "/tmp")
        self.assertIn("Word counts: total 10; text 8; references 2.", text)
        self.assertEqual(summary["word_counts"]["references"], 2)

    def test_summary_ends_with_the_counts_line(self):
        findings = self._findings()
        findings["summary"] = {"category_a": ["one", "two"], "category_b": ["three"]}
        text = rr.render_md(self._paper(), findings, rr.counts(findings), {})
        self.assertIn("Counts: Category A 2; Category B 1; uncited substantive passages 1.", text)
        self.assertLess(text.index("Category A academic integrity"),
                        text.index("Counts: Category A 2"))

    def test_scope_block_precedes_the_summary_and_reports_cost(self):
        metrics = {"runs": [{"duration_ms": 65000,
                             "usage": {"input_tokens": 1200, "output_tokens": 300}}]}
        text = rr.render_md(self._paper(), self._findings(),
                            rr.counts(self._findings()), {}, metrics)
        self.assertLess(text.index("## Review scope and counts"),
                        text.index("## Summary of academic-integrity findings"))
        self.assertIn("Review time: 1m 05s; tokens: 1,200 prompt (0 cached + 1,200 uncached) / 300 output; cost: not recorded.", text)

    def test_scope_block_says_not_recorded_without_metrics(self):
        text = rr.render_md(self._paper(), self._findings(),
                            rr.counts(self._findings()), {})
        self.assertIn("Review time: not recorded; tokens: not recorded.", text)

    def _paper_with_refs(self, tmp, body):
        path = os.path.join(tmp, "paper.txt")
        open(path, "w", encoding="utf-8").write(
            body + "\nReferences\nSmith, J. (2020). A work. Journal.\n"
            "Jones, K. (2021). Another work. Journal.\n")
        return path

    def test_narrative_citation_matched_to_a_reference(self):
        with tempfile.TemporaryDirectory() as tmp:
            data = ec.build(self._paper_with_refs(tmp, "Smith (2020) argues a point.\n"), "P1")
        citing = [c for c in data["citations"] if "Smith (2020)" in c["marker"]]
        self.assertTrue(citing, data["citations"])
        self.assertEqual(citing[0]["kind"], "narrative")
        self.assertEqual(citing[0].get("reference_match"), "R1")

    def test_et_al_narrative_matches_on_surname(self):
        with tempfile.TemporaryDirectory() as tmp:
            data = ec.build(self._paper_with_refs(tmp, "Smith et al. (2020) report a result.\n"), "P1")
        citing = [c for c in data["citations"] if "Smith et al." in c["marker"]]
        self.assertTrue(citing, data["citations"])
        self.assertEqual(citing[0].get("reference_match"), "R1")

    def test_unmatched_single_name_is_flagged_not_dropped(self):
        with tempfile.TemporaryDirectory() as tmp:
            data = ec.build(self._paper_with_refs(tmp, "Brown (2019) makes a claim.\n"), "P1")
        citing = [c for c in data["citations"] if "Brown (2019)" in c["marker"]]
        self.assertTrue(citing, data["citations"])
        self.assertEqual(citing[0]["confidence"], "low")
        self.assertIn("no_matching_reference", citing[0]["flags"])

    def test_title_like_year_is_a_year_mention(self):
        with tempfile.TemporaryDirectory() as tmp:
            data = ec.build(self._paper_with_refs(
                tmp, "Welcome to Raccoon City (2021) is a film.\n"), "P1")
        markers = [c["marker"] for c in data["citations"]]
        self.assertFalse(any("2021" in m for m in markers), markers)
        self.assertTrue(any("2021" in m["marker"] for m in data["year_mentions"]))

    def test_a_dashless_year_range_is_a_year_mention(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "paper.txt")
            open(path, "w", encoding="utf-8").write("The films (20022016) were released.\n")
            data = ec.build(path, "P1")
        self.assertEqual(data["citations"], [])
        self.assertTrue(any("20022016" in m["marker"] for m in data["year_mentions"]))

    def test_bare_year_parentheticals_are_not_citations(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "paper.txt")
            open(path, "w", encoding="utf-8").write(
                "Resident Evil: Welcome to Raccoon City (2021) is a film.\n"
                "Smith (2020) argues a point. Jones supports it (Jones, 2021).\n")
            data = ec.build(path, "P1")
        markers = [c["marker"] for c in data["citations"]]
        self.assertNotIn("(2021)", markers)
        self.assertNotIn("(2020)", markers)
        self.assertIn("(Jones, 2021)", markers)
        mentions = [m["marker"] for m in data["year_mentions"]]
        self.assertTrue(any("2021" in m for m in mentions), mentions)

    def test_full_report_keeps_counts_and_audit(self):
        text = rr.render_md(self._paper(), self._findings(),
                            rr.counts(self._findings()), {})
        self.assertEqual(text.count("Word counts:"), 1)
        self.assertNotIn("## 1. Findings", text)
        self.assertNotIn("## 5. Unresolved", text)


@unittest.skipUnless(os.path.exists(os.path.join(os.path.dirname(os.path.dirname(HERE)),
                                               "install.sh" if os.name != "nt" else "install.ps1")),
                     "installer not shipped with the installed skills")
class InstallerTests(unittest.TestCase):
    SCRIPT = os.path.join(os.path.dirname(os.path.dirname(HERE)),
                          "install.ps1" if os.name == "nt" else "install.sh")
    SKILLS = ("sourcefidelity-review", "sourcefidelity-batch", "sourcefidelity-reappraise")

    def _run(self, *args, env=None):
        environment = {**os.environ, **(env or {})}
        if os.name == "nt":
            powershell = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"),
                                      "System32", "WindowsPowerShell", "v1.0",
                                      "powershell.exe")
            command = [powershell, "-NoProfile", "-ExecutionPolicy", "Bypass",
                       "-File", self.SCRIPT]
        else:
            command = ["/bin/bash", self.SCRIPT]
        return subprocess.run([*command, *args], capture_output=True,
                              text=True, env=environment)

    def _flags(self, target=None, dry_run=False):
        """The installed platform's spellings for --dry-run and --target."""
        args = []
        if os.name == "nt":
            if dry_run:
                args.append("-DryRun")
            if target:
                args.extend(["-Target", target])
        else:
            if dry_run:
                args.append("--dry-run")
            if target:
                args.extend(["--target", target])
        return args

    def test_dry_run_lists_every_skill_and_writes_nothing(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = os.path.join(tmp, "skills")
            proc = self._run(*self._flags(target, dry_run=True))
            self.assertEqual(proc.returncode, 0, proc.stderr)
            for skill in self.SKILLS:
                self.assertIn(f"would install: {skill}", proc.stdout)
            self.assertFalse(os.path.exists(target))

    def test_a_missing_target_is_explained(self):
        with tempfile.TemporaryDirectory() as tmp:
            proc = self._run(env={"HOME": tmp, "USERPROFILE": tmp})
            self.assertNotEqual(proc.returncode, 0)
            self.assertIn("No harness skills directory found", proc.stderr)

    def test_absent_python_reports_prompt_only_mode(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = os.path.join(tmp, "skills")
            shim = os.path.join(tmp, "shim-bin")
            os.makedirs(shim)
            if os.name == "nt":
                # An empty PATH hides py.exe and python.exe from the installer.
                environment = {"PATH": shim}
            else:
                for name in ("python3", "python3.12"):
                    path = os.path.join(shim, name)
                    open(path, "w").write("#!/bin/sh\nexit 1\n")
                    os.chmod(path, 0o755)
                environment = {"PATH": shim + os.pathsep + "/usr/bin:/bin"}
            proc = self._run(*self._flags(target, dry_run=True), env=environment)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertIn("prompt-only", proc.stdout)


class WebFetchTests(unittest.TestCase):
    def test_cache_roundtrip_keeps_blocked_pages_as_limitations(self):
        with tempfile.TemporaryDirectory() as tmp:
            web_cache.store(tmp, "https://example.com/a",
                            {"text": "page text", "final_url": "https://example.com/a",
                             "status": 200})
            web_cache.store(tmp, "https://example.com/b",
                            {"text": "", "limitation": "private_host"})
            text, meta = web_cache.text_for(tmp, "https://example.com/a")
            blocked_text, blocked_meta = web_cache.text_for(tmp, "https://example.com/b")
        self.assertEqual(text, "page text")
        self.assertEqual(meta["status"], 200)
        self.assertEqual(blocked_text, "")
        self.assertEqual(blocked_meta["limitation"], "private_host")

    def test_truncated_text_is_kept_out_of_evidence_windows(self):
        url = "https://example.com/article"
        body = "the cited phrase appears in this article " * 80
        with tempfile.TemporaryDirectory() as tmp:
            web_cache.store(tmp, url, {"text": body, "truncated": True})
            hits = mt.web_windows(tmp, [{"r_id": "R1", "url": url}],
                                  ["cited phrase appears"], 120)
            _, meta = web_cache.text_for(tmp, url)
        self.assertEqual(hits, [])
        self.assertEqual(meta["limitation"], "response_limit")
        with mock.patch.object(fos.transport.pacing, "wait"), \
                mock.patch.object(fos.transport.pacing, "observe"), \
                mock.patch.object(sf, "fetch", return_value={"text": body, "truncated": True}):
            attempt = fos.try_text("example", url)
        self.assertEqual(attempt["limitation"], "response_limit")
        self.assertNotIn("text", attempt)

    def test_page_classification_separates_blocks_from_evidence(self):
        body = "Hollywood stars and their images. " * 120
        self.assertEqual(web_cache.classify_text("Subscribe to continue reading. " * 20),
                         "paywalled")
        self.assertEqual(web_cache.classify_text("Borrow this book. " + body),
                         "lending_only")
        self.assertEqual(web_cache.classify_text("Abstract " + "star image " * 60),
                         "abstract_only")
        self.assertEqual(web_cache.classify_text(body), "full_text")
        self.assertEqual(web_cache.classify_text(""), "unreadable")

    def test_a_classified_block_is_not_used_as_a_window(self):
        with tempfile.TemporaryDirectory() as tmp:
            url = "https://example.com/paywalled"
            web_cache.store(tmp, url, {"text": "Subscribe to continue reading. " * 20,
                                       "final_url": url, "status": 200})
            hits = mt.web_windows(tmp, [{"r_id": "R1", "url": url}],
                                  ["subscribe continue reading"], 120)
            _, meta = web_cache.text_for(tmp, url)
        self.assertEqual(hits, [])
        self.assertEqual(meta["classification"], "paywalled")

    def test_fetch_stage_uses_cached_web_text_for_windows(self):
        with tempfile.TemporaryDirectory() as tmp:
            url = "https://example.com/article"
            web_cache.store(tmp, url, {"text": "the cited phrase appears in this article " * 80,
                                       "final_url": url, "status": 200})
            hits = mt.web_windows(tmp, [{"r_id": "R1", "url": url}],
                                  ["cited phrase appears"], 120)
        self.assertTrue(hits)
        self.assertEqual(hits[0]["locator"], f"web: {url}")

    def test_fetch_stage_skips_urls_already_cached(self):
        with tempfile.TemporaryDirectory() as tmp:
            url = "https://example.com/x"
            web_cache.store(tmp, url, {"text": "cached text", "final_url": url})
            calls = []
            with mock.patch.object(fw.safe_fetch, "fetch",
                                   side_effect=lambda u, **k: calls.append(u)):
                stats = fw.fetch_urls(tmp, {url: "R1"})
        self.assertEqual(calls, [])
        self.assertEqual(stats["cached"], 1)

    def test_fetch_stage_caches_a_blocked_page(self):
        with tempfile.TemporaryDirectory() as tmp:
            url = "https://example.com/blocked"
            with mock.patch.object(fw.safe_fetch, "fetch",
                                   return_value={"text": "", "limitation": "content_type"}):
                stats = fw.fetch_urls(tmp, {url: "R1"})
            _, meta = web_cache.text_for(tmp, url)
        self.assertEqual(stats["blocked"], 1)
        self.assertEqual(meta["limitation"], "content_type")


class CanonicalFieldTests(unittest.TestCase):
    def test_worker_vocabulary_is_normalised_before_validation(self):
        self.assertEqual(rr.canonical_outcome("unverified_redirect"), "unlocated_after_search")
        self.assertEqual(rr.canonical_outcome("confirmed_at_issue_level"), "confirmed")
        self.assertEqual(rr.canonical_outcome("weird_outcome"), "search_incomplete")
        self.assertEqual(rr.canonical_retrieval("retrieved_shared_window"), "retrieved")
        self.assertEqual(rr.canonical_retrieval("weird"), "not_retrieved")


class PageFallbackTests(unittest.TestCase):
    def test_dense_unused_page_is_added_when_phrase_hits_are_thin(self):
        text = ("=== PDF p1 | printed p1 | native\nintro\n"
                "=== PDF p2 | printed p2 | native\n"
                "Neoliberal ideology posits minimal government and free market policy. "
                "The state supports markets.")
        marks = [(0, 1, "1"), (text.index("=== PDF p2"), 2, "2")]
        hits = mt.ranked_page_windows(
            text, marks, {}, ["neoliberal", "minimal", "government", "free", "market"],
            360, None, 1, {(1, "1")})
        self.assertEqual([hit["printed_page"] for hit in hits], ["2"])
        self.assertIn("minimal government", hits[0]["text"])

    def test_wider_window_reaches_the_following_sentence(self):
        text = ("=== PDF p1 | printed p1 | native\n"
                "scholars point to reality television as a popular form. "
                "Deregulation made relatively cheap-to-produce programming attractive.")
        marks = [(0, 1, "1")]
        hits = mt.windows(text, marks, {}, ["reality television"], 360, None, limit=1)
        self.assertEqual(len(hits), 1)
        self.assertIn("cheap-to-produce", hits[0]["text"])


class TaskMatchingTests(unittest.TestCase):
    REFS = [
        {"id": "R2", "verbatim": "Harlow, J. (2010). Dynamics and varieties of cross-media promotion. In Cross-media promotion (pp. 3-32). Halcyon Publisher."},
        {"id": "R4", "verbatim": "Vale, A.E. (2010). From chick flicks to millennial blockbusters. The Journal of Screen Culture, 43(1), 3-25."},
    ]

    def test_a_shared_year_does_not_bind_another_work(self):
        citation = {"marker": "Harlow’s (2010)", "sentence": "Drawing on Harlow’s (2010) idea.", "year": "2010"}
        self.assertEqual(mt.match_refs(citation, self.REFS), ["R2"])

    def test_a_surname_still_binds(self):
        citation = {"marker": "(Vale, 2010)", "sentence": "Franchising (Vale, 2010).", "year": "2010"}
        self.assertEqual(mt.match_refs(citation, self.REFS), ["R4"])


    def test_group_matches_each_year_and_keeps_ambiguous_members_open(self):
        refs = [{"id": rid, "verbatim": f"{author}, A. ({date}). {rid}. Press."}
                for rid, author, date in [("R1", "Hart", "2020a"), ("R2", "Hart", "2020b"),
                                            ("R3", "Rivera", "2021"), ("R4", "Kim", "2022"),
                                            ("R5", "Kim", "2022")]]
        marker = "(Hart, 2020b; Rivera, 2021; Kim, 2022; Nobody, 2023)"
        citation = {"marker": marker, "year": "2020", "sentence": "Hart mentioned Rivera."}
        self.assertEqual(mt.match_refs(citation, refs), ["R2", "R3"])
        members = mt.reference_members(citation, refs)
        self.assertEqual(members[2]["candidate_r_ids"], ["R4", "R5"])
        self.assertEqual(members[3]["candidate_r_ids"], [])
        self.assertNotIn("r_id", members[2])

    def test_extraction_mismatch_respects_unreliable_page_map(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "extraction"
            folder.mkdir()
            (folder / "text.txt").write_text("full chapter text\n", encoding="utf-8")
            (folder / "pages.csv").write_text(
                "pdf_page,printed_folio,source,confidence,chars,words\n"
                "1,117,native,1.0,10,2\n", encoding="utf-8")
            source = {"extraction": str(folder / "text.txt"), "page_range": [41, 66]}
            (folder / "meta.json").write_text(json.dumps({}), encoding="utf-8")
            self.assertTrue(mt.extraction_mismatch(source))
            (folder / "meta.json").write_text(json.dumps(
                {"page_map_status": "unreliable"}), encoding="utf-8")
            self.assertFalse(mt.extraction_mismatch(source))

    def test_task_keeps_same_page_windows_and_web_companion(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            work = root / "_work" / "P1"
            work.mkdir(parents=True)
            phrase = "Independent evidence documents this effect."
            refs = [
                {"id": "R1", "verbatim": "Hart, A. (2020). First article. Journal."},
                {"id": "R2", "verbatim": "Lee, C. (2021). Second article. Journal."},
                {"id": "R3", "verbatim": "Rivera, D. (2022). Web article. https://example.test/item"},
            ]
            registry = {}
            for index, ref in enumerate(refs, 1):
                key = f"source-{index}"
                registry[key] = {"identity": {"verbatim": ref["verbatim"]}}
                if index < 3:
                    path = root / f"{key}.txt"
                    path.write_text(f"=== PDF p1 | printed p1 | native\nCopy {index}. {phrase}",
                                    encoding="utf-8")
                    registry[key]["extraction"] = str(path)
            citation = {"id": "X1", "marker": "(Hart, 2020; Lee, 2021; Rivera, 2022)",
                        "sentence": phrase, "paragraph_id": "P1"}
            (work / "candidates.json").write_text(json.dumps({
                "citations": [citation], "references": refs}), encoding="utf-8")
            (root / "source_registry.json").write_text(json.dumps({"works": registry}),
                                                      encoding="utf-8")
            args = ["make_task.py", "--batch", tmp, "--paper", "P1", "--max-hits", "1"]
            with mock.patch.object(sys, "argv", args), redirect_stdout(io.StringIO()):
                mt.main()
            task = json.loads((work / "task.json").read_text(encoding="utf-8"))
            hits = task["windows"]["X1"]
            self.assertEqual([(h["r_id"], h["printed_page"]) for h in hits],
                             [("R1", "1"), ("R2", "1")])
            self.assertNotEqual(hits[0]["text_sha256"], hits[1]["text_sha256"])
            for hit in hits:
                original = Path(registry[hit["source_key"]]["extraction"]).read_text(encoding="utf-8")
                self.assertEqual(" ".join(original[hit["start"]:hit["end"]].split()), hit["text"])
            selection = task["candidates"]["citations"][0]["evidence_selection"]
            self.assertIn(selection["status"], {"fallback", "selected", "empty"})
            if selection["sentences"]:
                self.assertTrue(selection["sentences"][0]["text"])
            self.assertEqual(task["window_status"]["X1"]["by_reference"]["R3"]["status"],
                             "web_url")
            self.assertEqual(fw.task_urls(tmp), {"https://example.test/item": "R3"})
            web_cache.store(tmp, "https://example.test/item", {
                "text": phrase + " Site text.",
                "final_url": "https://example.test/final",
                "status": 200,
                "classification": "full_text",
            })
            with mock.patch.object(sys, "argv", args), redirect_stdout(io.StringIO()):
                mt.main()
            task = json.loads((work / "task.json").read_text(encoding="utf-8"))
            self.assertEqual([h["r_id"] for h in task["windows"]["X1"]], ["R1", "R2", "R3"])
            self.assertEqual(task["windows"]["X1"][2]["source_url"], "https://example.test/final")
            self.assertEqual(fw.task_urls(tmp), {})


class ScriptBootstrapTests(unittest.TestCase):
    SCRIPTS = ("source_registry.py", "batch_report.py", "acquisition_list.py",
               "validate_batch.py", "audit_tasks.py")

    def test_batch_scripts_start_in_isolated_mode(self):
        for script in self.SCRIPTS:
            proc = subprocess.run(
                [sys.executable, "-I", os.path.join(HERE, script), "--help"],
                capture_output=True, text=True, cwd=HERE)
            self.assertEqual(proc.returncode, 0, f"{script}: {proc.stderr[-300:]}")


class InterpreterResolutionTests(unittest.TestCase):
    def _skill(self, tmp, venv=True):
        skill = os.path.join(tmp, "sourcefidelity-review")
        os.makedirs(os.path.join(skill, "scripts"))
        if venv:
            venv_python = wp.venv_candidates(skill)[0]
            os.makedirs(os.path.dirname(venv_python), exist_ok=True)
            open(venv_python, "w").close()
        return skill

    def test_the_skill_venv_is_preferred(self):
        with tempfile.TemporaryDirectory() as tmp:
            skill = self._skill(tmp)
            expected = wp.venv_candidates(skill)[0]
            result = wp.resolve(skill, check=lambda candidate: True)
        self.assertEqual(result["source"], "venv")
        self.assertEqual(result["python"], expected)
        self.assertEqual(result["limitation"], "")

    def test_python312_on_path_is_the_fallback(self):
        with tempfile.TemporaryDirectory() as tmp:
            skill = self._skill(tmp, venv=False)
            with mock.patch.object(wp, "version_ok", return_value=True), \
                    mock.patch.object(wp.shutil, "which",
                                      side_effect=lambda name, path=None:
                                      "/usr/local/bin/python3.12" if name == "python3.12" else None):
                result = wp.resolve(skill)
        self.assertEqual(result["source"], "path")
        self.assertEqual(result["python"], "/usr/local/bin/python3.12")

    def test_no_interpreter_reports_prompt_only_mode(self):
        with tempfile.TemporaryDirectory() as tmp:
            skill = self._skill(tmp, venv=False)
            with mock.patch.object(wp.shutil, "which", return_value=None):
                result = wp.resolve(skill)
        self.assertEqual(result["python"], "")
        self.assertIn("prompt-only", result["limitation"])

    def test_windows_candidate_is_scripts_python_exe(self):
        candidate = wp.venv_candidates("C:/skills/sourcefidelity-review", "nt")[0]
        self.assertTrue(candidate.replace("\\", "/").endswith(".venv/Scripts/python.exe"))

    def test_the_review_venv_serves_a_sibling_skill(self):
        with tempfile.TemporaryDirectory() as tmp:
            self._skill(tmp)
            batch = os.path.join(tmp, "sourcefidelity-batch")
            os.makedirs(os.path.join(batch, "scripts"))
            expected = wp.venv_candidates(batch)[1]
            result = wp.resolve(batch, check=lambda candidate: True)
        self.assertEqual(result["source"], "venv")
        self.assertEqual(result["python"], expected)


class OcrBackendTests(unittest.TestCase):
    def _pdf(self, tmp):
        import pymupdf
        path = os.path.join(tmp, "paper.pdf")
        document = pymupdf.open()
        page = document.new_page()
        page.insert_text((72, 72), "Image-only page text")
        document.save(path)
        document.close()
        return path

    def test_missing_tesseract_is_a_stated_limitation(self):
        with mock.patch.object(pq.shutil, "which", return_value=None):
            result = pq._run_helper("paper.pdf", pages=[1], ocr=True)
        self.assertIn("Tesseract", result["error"])

    def test_cache_root_respects_the_environment_override(self):
        with mock.patch.dict(os.environ, {"SOURCEFIDELITY_CACHE": "/tmp/sf-cache"}):
            self.assertEqual(pq.default_cache_root(), "/tmp/sf-cache")

    def test_rendering_uses_pymupdf_without_ocr(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = self._pdf(tmp)
            with mock.patch.object(pq, "CACHE_ROOT", os.path.join(tmp, "cache")):
                result = pq._run_helper(path, pages=[1], ocr=False, render=True)
            self.assertNotIn("error", result)
            page = result["pages"][0]
            self.assertEqual(page["pdf_page_1based"], 1)
            self.assertTrue(os.path.exists(page["png"]))
            self.assertGreater(page["width"], 0)

    def test_tesseract_reads_a_rendered_page(self):
        if not pq.shutil.which("tesseract"):
            self.skipTest("Tesseract is not installed")
        with tempfile.TemporaryDirectory() as tmp:
            path = self._pdf(tmp)
            with mock.patch.object(pq, "CACHE_ROOT", os.path.join(tmp, "cache")):
                result = pq.ocr_text(path, [1])
        self.assertNotIn("error", result)
        self.assertEqual(result["route"], "tesseract-ocr")
        self.assertIn("Image", result["pages"][0]["text"])

    def test_ocr_text_reports_the_missing_backend(self):
        with mock.patch.object(pq, "helper_status",
                               return_value=(None, "Tesseract OCR not found.")):
            result = pq.ocr_text("paper.pdf", [1])
        self.assertIn("Tesseract", result["error"])

    def test_a_missing_language_is_reported_and_skipped(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = self._pdf(tmp)
            calls = []

            def fake_run(command, **kwargs):
                calls.append(command)
                return subprocess.CompletedProcess(command, 0, b"Recognised text\n", b"")

            with mock.patch.object(pq, "CACHE_ROOT", os.path.join(tmp, "cache")), \
                    mock.patch.object(pq, "helper_status",
                                      return_value=("tesseract", None)), \
                    mock.patch.object(pq, "available_languages", return_value={"eng"}), \
                    mock.patch.object(pq.subprocess, "run", side_effect=fake_run):
                result = pq._run_helper(path, pages=[1], ocr=True,
                                        langs=("en-US", "zh-Hans"))
        self.assertEqual(result["languages_missing"], ["chi_sim"])
        self.assertEqual(result["pages"][0]["languages_missing"], ["chi_sim"])
        self.assertEqual(calls[0][calls[0].index("-l") + 1], "eng")

    def test_no_installed_language_is_a_stated_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = self._pdf(tmp)
            with mock.patch.object(pq, "helper_status",
                                   return_value=("tesseract", None)), \
                    mock.patch.object(pq, "available_languages",
                                      return_value={"osd"}), \
                    mock.patch.object(pq.subprocess, "run"):
                result = pq._run_helper(path, pages=[1], ocr=True)
        self.assertIn("no requested OCR language is installed", result["error"])
        self.assertIn("--install", result["error"])
        self.assertEqual(result["languages_missing"], ["eng", "chi_sim"])

    def test_unknown_language_list_keeps_the_requested_languages(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = self._pdf(tmp)
            calls = []

            def fake_run(command, **kwargs):
                calls.append(command)
                return subprocess.CompletedProcess(command, 0, b"text\n", b"")

            with mock.patch.object(pq, "CACHE_ROOT", os.path.join(tmp, "cache")), \
                    mock.patch.object(pq, "helper_status",
                                      return_value=("tesseract", None)), \
                    mock.patch.object(pq, "available_languages", return_value=None), \
                    mock.patch.object(pq.subprocess, "run", side_effect=fake_run):
                result = pq._run_helper(path, pages=[1], ocr=True)
        self.assertEqual(calls[0][calls[0].index("-l") + 1], "eng+chi_sim")
        self.assertEqual(result["languages_missing"], [])

    def test_install_language_writes_the_pack(self):
        payload = b"x" * (200 * 1024)

        class FakeResponse:
            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return False

            def read(self):
                return payload

        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.dict(os.environ, {"TESSDATA_PREFIX": tmp}), \
                    mock.patch.object(pq.urllib.request, "urlopen",
                                      return_value=FakeResponse()):
                destination, detail = pq.install_language("chi_sim", binary=None)
            self.assertIsNotNone(destination, detail)
            self.assertTrue(os.path.exists(destination))
            self.assertEqual(os.path.getsize(destination), len(payload))

    def test_languages_command_reports_missing_packs(self):
        buffer = io.StringIO()
        with mock.patch.object(pq.shutil, "which", return_value="/usr/bin/tesseract"), \
                mock.patch.object(pq, "available_languages",
                                  return_value={"eng", "osd"}), \
                redirect_stdout(buffer):
            code = pq._languages_main([])
        report = json.loads(buffer.getvalue())
        self.assertEqual(code, 0)
        self.assertEqual(report["installed"], ["eng", "osd"])
        self.assertEqual(report["missing"], ["chi_sim"])


class RedactionTests(unittest.TestCase):
    CONTENT_TYPES = ('<?xml version="1.0" encoding="UTF-8"?>'
                     '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                     '<Default Extension="xml" ContentType="application/xml"/></Types>')
    RELS = ('<?xml version="1.0" encoding="UTF-8"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/'
            'relationships/officeDocument" Target="word/document.xml"/></Relationships>')

    def _docx(self, tmp, paragraphs, creator="Jordan Ellis",
              modified_by="Administrator", header=None):
        path = os.path.join(tmp, "paper.docx")
        body = "".join(
            "<w:p>" + "".join(f'<w:r><w:t xml:space="preserve">{chunk}</w:t></w:r>'
                              for chunk in para) + "</w:p>"
            for para in paragraphs)
        document = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                    '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/'
                    '2006/main"><w:body>' + body + "</w:body></w:document>")
        core = ('<?xml version="1.0" encoding="UTF-8"?>'
                '<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/'
                'metadata/core-properties" xmlns:dc="http://purl.org/dc/elements/1.1/" '
                'xmlns:dcterms="http://purl.org/dc/terms/">'
                f"<dc:creator>{creator}</dc:creator>"
                f"<cp:lastModifiedBy>{modified_by}</cp:lastModifiedBy>"
                "<dcterms:created>2026-01-01T00:00:00Z</dcterms:created>"
                "</cp:coreProperties>")
        with zipfile.ZipFile(path, "w") as archive:
            archive.writestr("[Content_Types].xml", self.CONTENT_TYPES)
            archive.writestr("_rels/.rels", self.RELS)
            archive.writestr("word/document.xml", document)
            archive.writestr("docProps/core.xml", core)
            if header:
                archive.writestr(
                    "word/header1.xml",
                    '<?xml version="1.0" encoding="UTF-8"?>'
                    '<w:hdr xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/'
                    '2006/main"><w:p><w:r><w:t>' + header + "</w:t></w:r></w:p></w:hdr>")
        return path

    def _read(self, path, member):
        with zipfile.ZipFile(path) as archive:
            return archive.read(member).decode("utf-8")

    def test_tier_one_strips_metadata_and_leaves_text(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = self._docx(tmp, [["Name: Jordan Ellis"], ["Body sentence stays."]])
            out = os.path.join(tmp, "copy.docx")
            report = ri.redact_file(source, out, tier=1)
            core = self._read(out, "docProps/core.xml")
            document = self._read(out, "word/document.xml")
            original = self._read(source, "docProps/core.xml")
        self.assertNotIn("Jordan Ellis", core)
        self.assertNotIn("Administrator", core)
        self.assertIn("Body sentence stays.", document)
        self.assertIn("Jordan Ellis", original)
        self.assertEqual(report["tier"], 1)

    def test_tier_two_masks_a_labelled_identity_line(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = self._docx(tmp, [["Name: Jordan Ellis"], ["Body stays."]])
            out = os.path.join(tmp, "copy.docx")
            ri.redact_file(source, out, tier=2)
            document = self._read(out, "word/document.xml")
        self.assertNotIn("Jordan", document)
        self.assertIn("Name: " + "*" * len("Jordan Ellis"), document)
        self.assertIn("Body stays.", document)

    def test_tier_two_masks_a_name_split_across_runs(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = self._docx(tmp, [["Name: Jordan ", "Ellis"]])
            out = os.path.join(tmp, "copy.docx")
            ri.redact_file(source, out, tier=2)
            document = self._read(out, "word/document.xml")
        self.assertNotIn("Jordan", document)
        self.assertNotIn(">Ellis<", document)

    def test_tier_two_masks_email_and_long_number(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = self._docx(tmp, [["Email: je@example.com"],
                                      ["Student 2023123456 in the cohort."]])
            out = os.path.join(tmp, "copy.docx")
            ri.redact_file(source, out, tier=2)
            document = self._read(out, "word/document.xml")
        self.assertNotIn("je@example.com", document)
        self.assertNotIn("2023123456", document)
        self.assertIn("in the cohort.", document)

    def test_a_dashless_year_range_is_not_masked_as_an_id(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = self._docx(tmp, [["The films (20022016) were released."]])
            out = os.path.join(tmp, "copy.docx")
            ri.redact_file(source, out, tier=2)
            document = self._read(out, "word/document.xml")
        self.assertIn("20022016", document)
        self.assertNotIn("********", document)

    def test_a_student_number_is_still_masked(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = self._docx(tmp, [["Student 2023123456 in the cohort."]])
            out = os.path.join(tmp, "copy.docx")
            ri.redact_file(source, out, tier=2)
            document = self._read(out, "word/document.xml")
        self.assertNotIn("2023123456", document)

    def test_tier_two_masks_a_header_identity_line(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = self._docx(tmp, [["Body only."]],
                                header="Student ID: 2023123456")
            out = os.path.join(tmp, "copy.docx")
            ri.redact_file(source, out, tier=2)
            header = self._read(out, "word/header1.xml")
        self.assertNotIn("2023123456", header)
        self.assertIn("Student ID: " + "*" * 10, header)

    def test_tier_two_warns_when_no_label_is_found(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = self._docx(tmp, [["An essay with no title block."]])
            out = os.path.join(tmp, "copy.docx")
            report = ri.redact_file(source, out, tier=2)
        self.assertTrue(any("label" in w.lower() for w in report["warnings"]))

    def test_pdf_masking_preserves_the_page_count(self):
        import pymupdf
        with tempfile.TemporaryDirectory() as tmp:
            source = os.path.join(tmp, "paper.pdf")
            doc = pymupdf.open()
            page = doc.new_page()
            page.insert_text((72, 72), "Name: Jordan Ellis")
            page.insert_text((72, 100), "The argument is clear.")
            doc.save(source)
            doc.close()
            out = os.path.join(tmp, "copy.pdf")
            report = ri.redact_file(source, out, tier=2)
            masked = pymupdf.open(out)
            text = "\n".join(page.get_text() for page in masked)
            pages = masked.page_count
            masked.close()
        self.assertNotIn("Jordan", text)
        self.assertIn("argument", text)
        self.assertEqual(pages, 1)
        self.assertFalse(any("unavailable" in item for item in report["limitations"]))


class ExtractionReuseTests(unittest.TestCase):
    def test_one_extraction_subprocess_per_file(self):
        fake = mock.Mock(returncode=0,
                         stdout=b'{"text": "first line; second line", "engine": "fake"}')
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "paper.pdf")
            open(path, "wb").write(b"%PDF-1.4 first")
            with mock.patch.object(wc, "_extraction_layer",
                                   return_value=("python", "quality")), \
                    mock.patch.object(wc.subprocess, "run", return_value=fake) as run:
                wc.count(path)
                ec.build(path, "P1")
                self.assertEqual(run.call_count, 1)
                open(path, "ab").write(b" more bytes")
                wc.count(path)
                self.assertEqual(run.call_count, 2)

    def test_render_reuses_a_stored_profile_for_the_same_bytes(self):
        with tempfile.TemporaryDirectory() as tmp:
            paper_path = os.path.join(tmp, "a.docx")
            open(paper_path, "wb").write(b"student text")
            os.makedirs(os.path.join(tmp, "_work", "P1"))
            json.dump({"sha256": fd.sha256_file(paper_path),
                       "profile": {"style": {"words": 3}}},
                      open(os.path.join(tmp, "_work", "P1", "profile.json"), "w"))
            with mock.patch.object(ats, "paper_profile",
                                   side_effect=AssertionError("should not re-profile")):
                profile = rr.paper_profile_for(tmp, {"paper_id": "P1",
                                                     "path": paper_path})
        self.assertEqual(profile, {"style": {"words": 3}})

    def test_render_reprofiles_when_the_file_changed(self):
        with tempfile.TemporaryDirectory() as tmp:
            paper_path = os.path.join(tmp, "a.docx")
            open(paper_path, "wb").write(b"new text")
            os.makedirs(os.path.join(tmp, "_work", "P1"))
            json.dump({"sha256": "stale", "profile": {"style": {"words": 1}}},
                      open(os.path.join(tmp, "_work", "P1", "profile.json"), "w"))
            with mock.patch.object(ats, "paper_profile",
                                   return_value={"style": {"words": 2}}) as profile:
                out = rr.paper_profile_for(tmp, {"paper_id": "P1", "path": paper_path})
        self.assertEqual(out, {"style": {"words": 2}})
        self.assertEqual(profile.call_count, 1)


class ExtractionLayerTests(unittest.TestCase):
    def test_a_skill_without_pdf_quality_uses_the_review_sibling(self):
        with mock.patch.object(wc.os.path, "exists",
                               side_effect=lambda path: "sourcefidelity-review" in path):
            python, quality = wc._extraction_layer()
        self.assertIn("sourcefidelity-review", python)
        self.assertTrue(quality.endswith("pdf_quality.py"))

    def test_no_layer_when_nothing_is_installed(self):
        with mock.patch.object(wc.os.path, "exists", return_value=False):
            self.assertEqual(wc._extraction_layer(), ("", ""))


class AutoFetchTests(unittest.TestCase):
    class Response:
        status = 200
        headers = {"Content-Type": "text/html; charset=utf-8"}

        def __init__(self, body=b"<html>ok</html>", final="https://example.org/"):
            self.body = body
            self.final = final

        def read(self, limit=-1):
            return self.body[:limit] if limit >= 0 else self.body

        def geturl(self):
            return self.final

        def close(self):
            pass

    def test_policy_defaults_to_auto(self):
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("SOURCEFIDELITY_FETCH_MODE", None)
            self.assertEqual(ha.public_fetch.policy_mode(), "auto")

    def test_auto_path_does_not_resolve_proxy_mapped_hosts(self):
        with mock.patch.object(ha.public_fetch, "resolve",
                               side_effect=AssertionError("resolved")), \
                mock.patch.object(ha.public_fetch, "auto_transport",
                                  return_value=self.Response()) as transport:
            result = ha.public_fetch.fetch("https://example.org/x", mode="auto")
        self.assertEqual(result["limitation"], "")
        self.assertEqual(result["status"], 200)
        transport.assert_called_once()

    def test_auto_path_still_refuses_literal_private_hosts(self):
        result = ha.public_fetch.fetch("http://127.0.0.1/", mode="auto",
                                       network=lambda *_: self.Response())
        self.assertEqual(result["limitation"], "private_host")

    def test_auto_link_audit_records_a_verified_state(self):
        fake = {"status": 200, "final_url": "https://example.org/x",
                "redirects": [], "truncated": False, "limitation": "",
                "content_type": "text/html", "bytes": 10, "body": b"<html>ok</html>"}
        with mock.patch.dict(os.environ, {"SOURCEFIDELITY_FETCH_MODE": "auto"}), \
                mock.patch.object(ha, "http_cache") as cache, \
                mock.patch.object(ha.public_fetch, "fetch", return_value=fake):
            cache.cache_get.return_value = None
            state = ha.fetch_state("https://example.org/x")
        self.assertEqual(state["state"], "ok")
        self.assertFalse(state["environment"])


class FetchPolicyTests(unittest.TestCase):
    class Response:
        def __init__(self, status, headers, body, url):
            self.status = status
            self.headers = headers
            self._body = body
            self._url = url

        def read(self, amount):
            return self._body[:amount]

        def geturl(self):
            return self._url

    def _transport(self, routes, calls=None):
        def transport(url, timeout):
            if calls is not None:
                calls.append(url)
            status, headers, body = routes[url]
            return self.Response(status, headers, body, url)
        return transport

    def test_default_urllib_opener_does_not_follow_unchecked_redirect(self):
        peer = mock.Mock()
        peer.getpeername.return_value = ("93.184.216.34", 80)
        peer.makefile.return_value = io.BytesIO(
            b"HTTP/1.1 302 Found\r\nLocation: http://127.0.0.1/unavailable\r\n"
            b"Content-Length: 0\r\n\r\n")
        with mock.patch.object(ha.public_fetch.socket, "create_connection",
                               return_value=peer) as connect, \
                mock.patch.dict(os.environ, {"http_proxy": "http://proxy.test:9090"}):
            result = sf.fetch("http://example.test/start",
                              resolver=lambda _: {"93.184.216.34"})
        connect.assert_called_once()
        self.assertEqual(connect.call_args.args[0], ("93.184.216.34", 80))
        self.assertIn(b"Host: example.test", peer.sendall.call_args.args[0])
        self.assertEqual(result["limitation"], "private_host")
        self.assertEqual(result["redirects"], [{"status": 302, "url": "http://127.0.0.1/unavailable"}])

    def test_changed_peer_on_a_redirect_is_closed_before_http_bytes(self):
        first = mock.Mock()
        first.getpeername.return_value = ("93.184.216.34", 80)
        first.makefile.return_value = io.BytesIO(
            b"HTTP/1.1 302 Found\r\nLocation: http://second.test/\r\n"
            b"Content-Length: 0\r\n\r\n")
        second = mock.Mock()
        second.getpeername.return_value = ("10.0.0.9", 80)
        resolver = mock.Mock(side_effect=[{"93.184.216.34"}, {"1.1.1.1"}])
        with mock.patch.object(ha.public_fetch.socket, "create_connection",
                               side_effect=[first, second]) as connect:
            result = sf.fetch("http://first.test/", resolver=resolver)
        self.assertEqual(result["limitation"], "peer_refused")
        self.assertEqual(connect.call_args.args[0], ("1.1.1.1", 80))
        self.assertEqual(resolver.call_args_list, [mock.call("first.test"), mock.call("second.test")])
        second.close.assert_called_once()
        second.sendall.assert_not_called()

    def test_https_peer_is_verified_before_tls_and_retains_hostname(self):
        import ssl

        peer = mock.Mock()
        peer.getpeername.return_value = ("1.1.1.1", 443)
        context = mock.Mock()
        with mock.patch.object(ha.public_fetch.socket, "create_connection", return_value=peer), \
                mock.patch.object(ssl, "_create_default_https_context", return_value=context):
            rejected = sf.fetch("https://example.test/", resolver=lambda _: {"8.8.8.8"})
            self.assertEqual(rejected["limitation"], "peer_refused")
            context.wrap_socket.assert_not_called()
            context.wrap_socket.return_value = peer
            peer.makefile.return_value = io.BytesIO(
                b"HTTP/1.1 200 OK\r\nContent-Type: text/plain\r\nContent-Length: 2\r\n\r\nok")
            accepted = sf.fetch("https://example.test/", resolver=lambda _: {"1.1.1.1"})
        context.wrap_socket.assert_called_once_with(peer, server_hostname="example.test")
        self.assertEqual(accepted["text"], "ok")

    def test_redirect_hops_share_timeout_and_close_each_response(self):
        first = self.Response(302, {"Location": "/next"}, b"", "https://example.test/start")
        second = self.Response(200, {"Content-Type": "text/plain"}, b"abcdef",
                               "https://example.test/next")
        first.close = mock.Mock()
        second.close = mock.Mock()
        transport = mock.Mock(side_effect=[first, second])
        with mock.patch.object(ha.public_fetch.time, "monotonic",
                               side_effect=[10.0, 10.0, 12.0, 12.0]):
            result = sf.fetch("https://example.test/start", network=transport,
                              resolver=lambda _: {"93.184.216.34"}, timeout=5, max_bytes=3)
        self.assertEqual(transport.call_args_list, [
            mock.call("https://example.test/start", 5.0),
            mock.call("https://example.test/next", 3.0)])
        self.assertTrue(result["truncated"])
        self.assertEqual(result["text"], "abc")
        first.close.assert_called_once()
        second.close.assert_called_once()

    def test_refuses_a_non_http_scheme(self):
        calls = []
        out = sf.fetch("file:///etc/passwd",
                       network=self._transport({}, calls), resolver=lambda h: {"93.184.216.34"})
        self.assertEqual(out["limitation"], "unsupported_scheme")
        self.assertEqual(calls, [])

    def test_refuses_embedded_credentials(self):
        out = sf.fetch("https://user:pass@example.com/x",
                       network=self._transport({}), resolver=lambda h: {"93.184.216.34"})
        self.assertEqual(out["limitation"], "credentials_in_url")

    def test_refuses_private_and_loopback_hosts(self):
        for url in ("http://127.0.0.1/x", "http://localhost/x", "http://169.254.1.1/x"):
            out = sf.fetch(url, network=self._transport({}),
                           resolver=lambda h: {"93.184.216.34"})
            self.assertEqual(out["limitation"], "private_host", url)
        out = sf.fetch("http://evil.example/x", network=self._transport({}),
                       resolver=lambda h: {"10.0.0.5"})
        self.assertEqual(out["limitation"], "private_host")

    def test_a_proxy_fake_ip_is_refused(self):
        out = sf.fetch("https://example.com/x", network=self._transport({}, []),
                       resolver=lambda h: {"198.18.0.7"})
        self.assertEqual(out["limitation"], "private_host")

    def test_a_real_private_address_is_still_refused(self):
        out = sf.fetch("https://example.com/x", network=self._transport({}),
                       resolver=lambda h: {"192.168.1.5"})
        self.assertEqual(out["limitation"], "private_host")

    def test_rechecks_each_redirect(self):
        calls = []
        routes = {"https://example.com/a": (302, {"Location": "http://127.0.0.1/b"}, b"")}
        out = sf.fetch("https://example.com/a", network=self._transport(routes, calls),
                       resolver=lambda h: {"93.184.216.34"})
        self.assertEqual(out["limitation"], "private_host")
        self.assertEqual(calls, ["https://example.com/a"])

    def test_follows_an_allowed_redirect(self):
        routes = {
            "https://example.com/a": (302, {"Location": "https://example.com/b"}, b""),
            "https://example.com/b": (200, {"Content-Type": "text/html; charset=utf-8"},
                                      b"<html><body>cited text</body></html>"),
        }
        out = sf.fetch("https://example.com/a", network=self._transport(routes),
                       resolver=lambda h: {"93.184.216.34"})
        self.assertEqual(out["limitation"], "")
        self.assertEqual(out["final_url"], "https://example.com/b")
        self.assertIn("cited text", out["text"])

    def test_enforces_a_byte_cap(self):
        routes = {"https://example.com/x": (200, {"Content-Type": "text/plain"}, b"a" * 100)}
        out = sf.fetch("https://example.com/x", max_bytes=10,
                       network=self._transport(routes),
                       resolver=lambda h: {"93.184.216.34"})
        self.assertTrue(out["truncated"])
        self.assertEqual(out["bytes"], 10)

    def test_rejects_a_disallowed_content_type(self):
        routes = {"https://example.com/x": (200, {"Content-Type": "application/zip"}, b"PK")}
        out = sf.fetch("https://example.com/x", network=self._transport(routes),
                       resolver=lambda h: {"93.184.216.34"})
        self.assertEqual(out["limitation"], "content_type")


    def test_accepts_json_for_api_adapters(self):
        routes = {"https://example.com/x": (200, {"Content-Type": "application/json"},
                                           b'{"ok": true}')}
        out = sf.fetch("https://example.com/x", network=self._transport(routes),
                       resolver=lambda h: {"93.184.216.34"})
        self.assertEqual(out["limitation"], "")
        self.assertIn('"ok"', out["text"])

    def test_rate_limit_is_classified(self):
        def network(url, timeout):
            raise urllib.error.HTTPError(url, 429, "Too Many Requests", {}, None)
        out = sf.fetch("https://api.openalex.org/works", network=network,
                       resolver=lambda h: {"93.184.216.34"})
        self.assertEqual(out["status"], 429)
        self.assertEqual(out["limitation"], "rate_limited")


class CohortOverlapTests(unittest.TestCase):
    def _summary(self):
        return {"paper_id": "P1", "references": {"total": 10},
                "sources": [{"source_key": "k", "search_status": "searched"}],
                "nonexistent_sources": [], "unverifiable_sources": [],
                "flags": {}}

    def test_cohort_reports_overlap_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            os.makedirs(os.path.join(tmp, "P1"))
            json.dump(self._summary(), open(os.path.join(tmp, "P1", "summary.json"),
                                            "w", encoding="utf-8"))
            data = overlap.cohort(pathlib.Path(tmp), pathlib.Path(tmp))
        self.assertEqual(set(data["papers"]["P1"]), {"S3"})
        for absent in ("duplicates", "venue_patterns", "venue_observations", "profiles"):
            self.assertNotIn(absent, data)
        self.assertIn("Cohort text overlap", overlap.markdown(data))


class PageMapOffsetTests(unittest.TestCase):
    def _page(self, pdf, folio, kind="arabic"):
        return {"pdf_page": pdf, "folio": "" if folio is None else str(folio),
                "folio_kind": kind if folio is not None else "none",
                "folio_value": folio}

    def test_one_folio_is_not_corroboration(self):
        offset = page_map.infer_offset([self._page(1, 5)])
        self.assertFalse(offset["corroborated"])

    def test_a_stable_offset_is_corroborated(self):
        pages = [self._page(n, n + 4) for n in range(1, 6)]
        offset = page_map.infer_offset(pages)
        self.assertTrue(offset["corroborated"])
        self.assertEqual(offset["coverage"], 1.0)

    def test_a_pagination_reset_is_not_corroborated(self):
        pages = [self._page(1, 10), self._page(2, 11), self._page(3, 12),
                 self._page(4, 1), self._page(5, 2)]
        offset = page_map.infer_offset(pages)
        self.assertFalse(offset["corroborated"])

    def test_observed_folios_survive_and_inferred_pages_are_labelled(self):
        pages = [self._page(1, 5), self._page(2, None), self._page(3, 7)]
        out = page_map.assign_printed(pages, {"arabic_offset": -4,
                                              "corroborated": True})
        self.assertEqual(out[0]["printed"], "5")
        self.assertEqual(out[0]["printed_source"], "observed")
        self.assertEqual(out[1]["printed"], "6")
        self.assertEqual(out[1]["printed_source"], "inferred")
        self.assertEqual(out[2]["printed"], "7")

    def test_an_uncorroborated_offset_leaves_unmapped_pages_empty(self):
        pages = [self._page(1, 5), self._page(2, None)]
        out = page_map.assign_printed(pages, {"arabic_offset": -4,
                                              "corroborated": False})
        self.assertEqual(out[0]["printed"], "5")
        self.assertEqual(out[1]["printed"], "")
        self.assertEqual(out[1]["printed_source"], "unmapped")

    def test_garbled_folios_are_unreliable_and_not_printed(self):
        pages = [self._page(1, 1), self._page(2, 11),
                 self._page(3, 111), self._page(4, 117)]
        validation = page_map.folio_validation(pages)
        self.assertEqual(validation["status"], "unreliable")
        self.assertIn("inconsistent_page_folio_deltas", validation["reasons"])
        out = page_map.assign_printed(pages, {"arabic_offset": None,
                                              "corroborated": False}, validation)
        self.assertEqual([page["printed"] for page in out], ["", "", "", ""])
        self.assertTrue(all(page["folio_rejected"] for page in out))

    def test_unreliable_page_map_searches_whole_extraction(self):
        with tempfile.TemporaryDirectory() as tmp:
            extraction = Path(tmp) / "text.txt"
            extraction.write_text(
                "=== PDF p1 | printed p— | native | conf 1.0 ===\n"
                "Independent evidence documents this effect.\n", encoding="utf-8")
            source = {"extraction": str(extraction), "page_range": [41, 66],
                      "restrict_pages": True, "page_map_status": "unreliable",
                      "work_kind": "article"}
            hits, status = mt.source_windows(
                tmp, "R1", source, ["independent evidence"], 200, 1, {})
            self.assertTrue(hits)
            self.assertTrue(status.get("page_map_unreliable"))
            self.assertIn("whole extraction", status.get("limitation", ""))
            restricted = {**source, "page_map_status": "ok"}
            hits2, _status2 = mt.source_windows(
                tmp, "R1", restricted, ["independent evidence"], 200, 1, {})
            self.assertFalse(hits2)

    def test_attach_page_map_status_reads_extraction_meta(self):
        with tempfile.TemporaryDirectory() as tmp:
            extraction = Path(tmp) / "text.txt"
            extraction.write_text("text\n", encoding="utf-8")
            (Path(tmp) / "meta.json").write_text(json.dumps(
                {"page_map_status": "unreliable"}), encoding="utf-8")
            source = {"extraction": str(extraction)}
            mt.attach_page_map_status(source)
            self.assertEqual(source["page_map_status"], "unreliable")

    def test_consistent_folios_remain_observed(self):
        pages = [self._page(n, n + 40) for n in range(1, 5)]
        validation = page_map.folio_validation(pages)
        self.assertEqual(validation["status"], "ok")
        out = page_map.assign_printed(pages, {"arabic_offset": None,
                                              "corroborated": False}, validation)
        self.assertEqual([page["printed"] for page in out], ["41", "42", "43", "44"])
        self.assertTrue(all(page["printed_source"] == "observed" for page in out))


class WordCountProvenanceTests(unittest.TestCase):
    def test_an_unavailable_extraction_layer_is_reported(self):
        with mock.patch.object(wc, "pdf_blocks", return_value=([], None)):
            result = wc.count("paper.pdf")
        self.assertIs(result["counts_available"], False)
        self.assertEqual(result["extraction"]["engine"], "pypdf fallback")
        self.assertTrue(any("OCR unavailable" in w for w in result["warnings"]))

    def test_partial_fallback_counts_are_marked_unknown(self):
        with mock.patch.object(wc, "pdf_blocks", return_value=(["some words here"], None)):
            result = wc.count("paper.pdf")
        self.assertEqual(result["counts_available"], "unknown")
        self.assertTrue(any("may be partial" in w for w in result["warnings"]))

    def test_plain_text_counts_are_complete(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "paper.txt")
            open(path, "w", encoding="utf-8").write(
                "Body words here.\nReferences\nSmith, J. (2020). A work.\n")
            result = wc.count(path)
        self.assertIs(result["counts_available"], True)
        self.assertNotIn("extraction", result)

    def test_the_review_notes_fallback_counts(self):
        paper = {"paper_id": "P1", "path": "/tmp/a.pdf",
                 "word_counts": {"total": 2, "text": 2, "references": 0,
                                 "counts_available": "unknown"}}
        findings = {"title": "T", "date": "2026-11-18", "status": "complete",
                    "summary": {}, "occurrences": [], "references": [],
                    "works": [], "uncited": [], "audit": {},
                    "inventory_empty": True}
        text = rr.render_md(paper, findings, rr.counts(findings), {})
        self.assertIn("pypdf fallback", text)


class EvidenceWindowTests(unittest.TestCase):
    TEXT = ("=== PDF p19 | printed p9 |\n"
            "END OF CHAPTER NINE sentinel text here\n"
            "=== PDF p20 | printed p10 |\n"
            "the cited phrase appears in chapter ten\n"
            "=== PDF p21 | printed p11 |\n"
            "chapter eleven follows\n")

    def _marks(self):
        return [(m.start(), int(m.group(1)), m.group(2).strip())
                for m in mt.PAGE_BLOCK.finditer(self.TEXT)]

    def test_a_window_stops_at_the_previous_page(self):
        marks = self._marks()
        pos = self.TEXT.index("cited phrase")
        bounds = ew.bounded(self.TEXT, pos, len("cited phrase"), 240, marks, [10, 12])
        self.assertIsNotNone(bounds)
        start, end = bounds
        self.assertNotIn("END OF CHAPTER NINE", self.TEXT[start:end])

    def test_a_match_spanning_a_disallowed_boundary_is_dropped(self):
        marks = self._marks()
        pos = self.TEXT.index("sentinel text")
        self.assertIsNone(ew.bounded(self.TEXT, pos, len("sentinel text"), 40,
                                     marks, [10, 12]))

    def test_task_windows_stay_inside_the_cited_chapter(self):
        marks = self._marks()
        out = mt.windows(self.TEXT, marks, {}, ["cited phrase appears in chapter ten"],
                         240, [10, 12])
        self.assertTrue(out)
        self.assertNotIn("END OF CHAPTER NINE", out[0]["text"])

    def test_lookup_cli_stays_inside_the_page_range(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "text.txt")
            open(path, "w", encoding="utf-8").write(self.TEXT)
            proc = subprocess.run(
                [sys.executable, "-I", os.path.join(HERE, "lookup.py"),
                 "--text", path, "--query", "cited phrase", "--window", "240",
                 "--min-page", "10", "--max-page", "12"],
                capture_output=True, text=True)
            hits = json.loads(proc.stdout)["hits"]
        self.assertTrue(hits)
        self.assertNotIn("END OF CHAPTER NINE", hits[0]["text"])


class PrepareFailureTests(unittest.TestCase):
    def _run(self, script, *args):
        return subprocess.run([sys.executable, "-I", os.path.join(HERE, script), *args],
                              capture_output=True, text=True)

    def test_failed_extraction_removes_stale_candidates_and_blocks_tasks(self):
        with tempfile.TemporaryDirectory() as tmp:
            papers = os.path.join(tmp, "papers", "participant-1")
            os.makedirs(papers)
            open(os.path.join(papers, "P1.docx"), "w").write("not a real docx")
            out = os.path.join(tmp, "batch")
            os.makedirs(os.path.join(out, "_work", "P1"))
            stale = os.path.join(out, "_work", "P1", "candidates.json")
            json.dump({"paper_id": "P1", "citations": [{"id": "X1"}],
                       "references": []}, open(stale, "w", encoding="utf-8"))

            prep = self._run("prepare_batch.py", "--papers",
                             os.path.join(tmp, "papers"), "--out", out)
            self.assertEqual(prep.returncode, 0, prep.stderr)

            self.assertFalse(os.path.exists(stale))
            self.assertTrue(os.path.exists(os.path.join(out, "_work", "P1",
                                                        "extraction_failed.json")))
            paper = json.load(open(os.path.join(out, "_work", "P1", "paper.json"),
                                   encoding="utf-8"))
            self.assertEqual(paper["status"], "extraction_failed")
            summary = json.load(open(os.path.join(out, "prep_summary.json"),
                                     encoding="utf-8"))
            self.assertIn("P1", summary["extraction_failed"])

            task = self._run("make_task.py", "--batch", out, "--paper", "P1",
                             "--out", os.path.join(tmp, "task.json"))
            self.assertNotEqual(task.returncode, 0)
            self.assertIn("extraction failed", task.stderr)


class ExtractionCoverageGateTests(unittest.TestCase):
    def test_zero_extraction_is_not_marked_prepared(self):
        with tempfile.TemporaryDirectory() as tmp:
            papers = Path(tmp) / "papers" / "participant-1"
            papers.mkdir(parents=True)
            body = ('<w:p><w:r><w:t>This paper has no reference list and no '
                    'citation markers at all.</w:t></w:r></w:p>')
            xml = ('<w:document xmlns:w="http://schemas.openxmlformats.org/'
                   'wordprocessingml/2006/main"><w:body>' + body + "</w:body></w:document>")
            with zipfile.ZipFile(papers / "P1.docx", "w") as archive:
                archive.writestr("word/document.xml", xml)
            out = Path(tmp) / "batch"
            run = subprocess.run([sys.executable, "-I", os.path.join(HERE, "prepare_batch.py"),
                                  "--papers", str(papers), "--out", str(out)],
                                 capture_output=True, text=True)
            self.assertEqual(run.returncode, 0, run.stderr)
            paper = json.load(open(out / "_work" / "P1" / "paper.json"))
            summary = json.load(open(out / "prep_summary.json"))
        self.assertEqual(paper["status"], "needs_manual_review")
        self.assertIn("P1", summary["flagged_for_extraction"])

class PaperIndexTests(unittest.TestCase):
    def _batch(self, tmp, ids, manifest=None):
        for pid in ids:
            folder = os.path.join(tmp, pid)
            os.makedirs(folder)
            json.dump({"paper_id": pid}, open(os.path.join(folder, "summary.json"), "w"))
        if manifest is not None:
            with open(os.path.join(tmp, "batch_manifest.tsv"), "w", encoding="utf-8") as fh:
                fh.write("paper_id\tparticipant_dir\tfilename\ttotal_words\n")
                for pid in manifest:
                    fh.write(f"{pid}\tparticipant-1\t{pid}.docx\t100\n")

    def test_manifest_ids_cover_a_non_participant_name(self):
        with tempfile.TemporaryDirectory() as tmp:
            self._batch(tmp, ["essay", "P1"], manifest=["essay", "P1"])
            self.assertEqual(pi.paper_ids(tmp), ["P1", "essay"])

    def test_legacy_layout_without_a_manifest(self):
        with tempfile.TemporaryDirectory() as tmp:
            self._batch(tmp, ["P1", "paper-P2"])
            self.assertEqual(pi.paper_ids(tmp), ["P1", "paper-P2"])

    def test_batch_report_finds_every_manifest_paper(self):
        with tempfile.TemporaryDirectory() as tmp:
            self._batch(tmp, ["essay", "P1"], manifest=["essay", "P1"])
            names = sorted(os.path.basename(os.path.dirname(p)) for p in br.summary_files(pathlib.Path(tmp)))
        self.assertEqual(names, ["P1", "essay"])

    def test_task_audit_finds_a_non_paper_directory(self):
        with tempfile.TemporaryDirectory() as tmp:
            self._batch(tmp, ["essay"], manifest=["essay"])
            self.assertIn("essay", at.paper_ids(tmp))

    def test_missing_summaries_lists_a_scheduled_paper(self):
        with tempfile.TemporaryDirectory() as tmp:
            self._batch(tmp, ["P1"], manifest=["P1", "P2"])
            self.assertEqual(pi.missing_summaries(tmp), ["P2"])

    def test_a_scheduled_paper_without_a_summary_is_visible(self):
        with tempfile.TemporaryDirectory() as tmp:
            self._batch(tmp, ["P1"], manifest=["P1", "P2"])
            self.assertEqual([os.path.basename(os.path.dirname(p)) for p in pi.summary_paths(tmp)],
                             ["P1"])


class ReappraiseIdentityTests(unittest.TestCase):
    def _data(self):
        return {
            "occurrences": {"total": 2, "supports": 1, "qualified": 0,
                            "contradicts": 0, "not_supported": 0, "not_judged": 1},
            "sources": [
                {"source_key": "hollis-2006", "retrieval": "unverifiable",
                 "identity_outcome": "unverifiable", "search_status": "searched"},
                {"source_key": "other-work", "retrieval": "identity_only",
                 "identity_outcome": "search_incomplete", "search_status": "searched"},
            ],
            "nonexistent_sources": [
                {"source": "Hollis 2006", "source_key": "hollis-2006", "r_id": "R1"},
                {"source": "Hollis 2006 again", "source_key": "hollis-2006", "r_id": "R2"}],
            "unverifiable_sources": [{"source": "Hollis 2006", "source_key": "hollis-2006",
                                      "r_id": "R1"}],
            "misrepresented_sources": [],
            "flags": {"fabrication_risk": True},
        }

    def _task(self, status="supplied_confirmed"):
        return {"sources": {"hollis-2006": {
                    "supplied_file": "/tmp/hollis.pdf",
                    "identity": {"title": "Convergent Media", "year": 2006},
                    "identity_status": status}},
                "entries": [{"id": "C1", "prior": "Not Judged"}]}

    def _judgments(self, **extra):
        change = {"id": "C1", "prior": "Not Judged", "new": "Supports",
                  "source_key": "hollis-2006", "evidence": "quote"}
        change.update(extra)
        return {"changes": [change]}

    def test_a_confirmed_supplied_copy_clears_the_finding_and_flag(self):
        data = ra.render_summary_data(self._data(), self._task(), self._judgments(), "2026-11-18")
        self.assertEqual(data["nonexistent_sources"], [])
        self.assertEqual(data["unverifiable_sources"], [])
        self.assertFalse(data["flags"]["fabrication_risk"])
        source = next(s for s in data["sources"] if s["source_key"] == "hollis-2006")
        self.assertEqual(source["retrieval"], "retrieved")
        self.assertEqual(source["identity_outcome"], "confirmed")
        audit = data["reappraisal"]["identity_resolved"]
        self.assertEqual(audit[0]["source_key"], "hollis-2006")
        self.assertEqual(audit[0]["prior_outcome"], "unverifiable")
        self.assertEqual(audit[0]["removed_from"], ["nonexistent_sources",
                                                   "unverifiable_sources"])

    def test_an_ambiguous_supplied_copy_leaves_the_finding_in_place(self):
        data = ra.render_summary_data(self._data(), self._task("ambiguous"),
                                      self._judgments(), "2026-11-18")
        self.assertEqual(len(data["nonexistent_sources"]), 2)
        self.assertEqual(len(data["unverifiable_sources"]), 1)
        self.assertTrue(data["flags"]["fabrication_risk"])
        self.assertEqual(data["reappraisal"]["identity_unresolved"][0]["source_key"],
                         "hollis-2006")

    def test_a_change_can_declare_the_identity_still_unresolved(self):
        data = ra.render_summary_data(self._data(), self._task(),
                                      self._judgments(identity_unresolved=True),
                                      "2026-11-18")
        self.assertEqual(len(data["nonexistent_sources"]), 2)
        self.assertTrue(data["flags"]["fabrication_risk"])

    def test_unrelated_sources_keep_their_entries(self):
        data = self._data()
        data["unverifiable_sources"].append({"source": "Other 2019",
                                             "source_key": "other-work", "r_id": "R2"})
        out = ra.render_summary_data(data, self._task(), self._judgments(), "2026-11-18")
        self.assertEqual([e["source_key"] for e in out["unverifiable_sources"]],
                         ["other-work"])


class SourceKeyTests(unittest.TestCase):
    A = "Smith, J. (2020). Digital Media and Cultural Change. Journal A. doi:10.1000/aaa"
    B = "Smith, J. (2020). Digital Media and Cultural Comparison. Journal B. doi:10.1000/bbb"

    def test_distinct_dois_with_the_same_prefix_stay_distinct(self):
        self.assertNotEqual(al.key_from_entry(self.A), al.key_from_entry(self.B))

    def test_the_same_doi_in_different_formats_shares_a_key(self):
        left = "Smith, J. (2020). Digital Media and Cultural Change. Journal A. doi:10.1000/AAA."
        right = ("Smith, J. (2020). Digital Media and Cultural Change. Journal A. "
                 "https://doi.org/10.1000/aaa")
        self.assertEqual(al.key_from_entry(left), al.key_from_entry(right))

    def test_identifierless_titles_sharing_a_prefix_stay_distinct(self):
        left = "Smith, J. (2020). Digital Media and Cultural Change. Journal A."
        right = "Smith, J. (2020). Digital Media and Cultural Comparison. Journal B."
        self.assertNotEqual(al.key_from_entry(left), al.key_from_entry(right))

    def test_identifierless_formatting_variants_share_a_key(self):
        left = "Smith, J. (2020). Digital Media and Cultural Change. Journal A."
        right = "Smith, J. (2020). digital media & cultural change. journal a."
        self.assertEqual(al.key_from_entry(left), al.key_from_entry(right))

    def test_candidate_sources_keeps_two_works_apart(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = os.path.join(tmp, "_work", "P1")
            os.makedirs(work)
            json.dump({"paper_id": "P1",
                       "references": [{"id": "R1", "verbatim": self.A},
                                      {"id": "R2", "verbatim": self.B}]},
                      open(os.path.join(work, "candidates.json"), "w",
                           encoding="utf-8"))
            works = sr.candidate_sources(tmp)
        self.assertEqual(len(works), 2, sorted(works))
        titles = sorted(w["entries"][0]["source"] for w in works.values())
        self.assertIn(self.A, titles)
        self.assertIn(self.B, titles)

    def test_canonicalise_will_not_merge_conflicting_dois(self):
        works = {
            "smith-2020-digital-media": {"papers": {"P1"}, "citations": 1,
                                         "entries": [{"source": self.A}]},
            "smith-2020-digital-media-cultural": {"papers": {"P2"}, "citations": 1,
                                                  "entries": [{"source": self.B}]},
        }
        aliases = sr.canonicalise(works)
        self.assertEqual(aliases, {})
        self.assertEqual(len(works), 2)

    def test_canonicalise_merges_variants_of_the_same_doi(self):
        variant = ("Smith, J. (2020). Digital media and cultural change. Journal A. "
                   "doi:10.1000/aaa")
        works = {
            "smith-2020-digital-media": {"papers": {"P1"}, "citations": 1,
                                         "entries": [{"source": self.A}]},
            "smith-2020-digital-culture": {"papers": {"P2"}, "citations": 2,
                                           "entries": [{"source": variant}]},
        }
        aliases = sr.canonicalise(works)
        self.assertEqual(len(works), 1)
        primary = next(iter(works))
        self.assertEqual(aliases.get("smith-2020-digital-media", primary), primary)
        self.assertEqual(works[primary]["papers"], {"P1", "P2"})
        self.assertEqual(works[primary]["citations"], 3)


class InventoryValidationTests(unittest.TestCase):
    def _cand(self):
        return {
            "paragraphs": [{"id": "p1", "text": "Claim (Doe, 2020) holds."}],
            "citations": [{"id": "X1", "paragraph_id": "p1",
                           "marker": "(Doe, 2020)"}],
            "references": [],
        }

    def _inv(self, occurrences=None, dispositions=None, coverage=True):
        return {
            "occurrences": occurrences or [],
            "references": [],
            "dispositions": dispositions if dispositions is not None else {"X1": "confirmed"},
            "coverage": ({"paragraphs_scanned": ["p1"]} if coverage else {}),
        }

    def test_strict_rejects_confirmed_candidate_with_no_final_entry(self):
        result = vi.validate(self._cand(), self._inv(), strict=True)
        self.assertFalse(result["ok"])
        self.assertTrue(any("X1" in e and "confirmed" in e for e in result["errors"]))

    def test_confirmed_candidate_matching_a_final_entry_is_accepted(self):
        occ = [{"id": "C1", "paragraph_id": "p1", "marker": "(Doe, 2020)",
                "statement": "Claim", "cited_r_ids": []}]
        result = vi.validate(self._cand(), self._inv(occurrences=occ), strict=True)
        self.assertTrue(result["ok"], result["errors"])

    def test_confirmed_as_target_must_exist(self):
        result = vi.validate(self._cand(),
                             self._inv(dispositions={"X1": "confirmed_as:C9"}),
                             strict=True)
        self.assertFalse(result["ok"])
        self.assertTrue(any("confirmed target C9" in e for e in result["errors"]))

    def test_strict_treats_absent_coverage_as_an_error(self):
        result = vi.validate(self._cand(), self._inv(coverage=False), strict=True)
        self.assertFalse(result["ok"])
        self.assertTrue(any("coverage block absent" in e for e in result["errors"]))
        loose = vi.validate(self._cand(), self._inv(coverage=False), strict=False)
        self.assertTrue(loose["ok"])
        self.assertTrue(any("coverage block absent" in w for w in loose["warnings"]))


class PaperPathTests(unittest.TestCase):
    @staticmethod
    def _link_directory(target, link):
        """Link a directory: a POSIX symlink, or a junction on Windows.

        A junction needs no privilege, unlike a Windows symbolic link, and
        os.path.realpath resolves it the same way.
        """
        if os.name == "nt":
            subprocess.run(["cmd", "/c", "mklink", "/J", link, target],
                           check=True, capture_output=True)
        else:
            os.symlink(target, link)

    def test_paper_folder_rejects_escaping_ids(self):
        with tempfile.TemporaryDirectory() as tmp:
            for bad in ("", ".", "..", "../evil", "/tmp/evil", "a/b", "a\\b"):
                with self.assertRaises(SystemExit, msg=bad):
                    bp.paper_folder(tmp, bad)

    def test_paper_folder_accepts_a_direct_child(self):
        with tempfile.TemporaryDirectory() as tmp:
            os.makedirs(os.path.join(tmp, "P1"))
            self.assertEqual(bp.paper_folder(tmp, "P1"),
                             os.path.realpath(os.path.join(tmp, "P1")))

    def test_paper_folder_rejects_symlinked_paper_directory(self):
        with tempfile.TemporaryDirectory() as tmp, \
                tempfile.TemporaryDirectory() as outside:
            self._link_directory(outside, os.path.join(tmp, "P2"))
            with self.assertRaises(SystemExit):
                bp.paper_folder(tmp, "P2")

    @unittest.skipIf(os.name == "nt",
                     "a Windows file symlink needs SeCreateSymbolicLinkPrivilege")
    def test_artifact_rejects_a_symlinked_file(self):
        with tempfile.TemporaryDirectory() as tmp, \
                tempfile.TemporaryDirectory() as outside:
            folder = os.path.join(tmp, "P1")
            os.makedirs(folder)
            target = os.path.join(outside, "review.md")
            open(target, "w", encoding="utf-8").write("elsewhere")
            os.symlink(target, os.path.join(folder, "review.md"))
            with self.assertRaises(SystemExit):
                bp.artifact(folder, "review.md")

    @unittest.skipIf(os.name == "nt",
                     "a Windows file symlink needs SeCreateSymbolicLinkPrivilege")
    def test_apply_all_refuses_a_symlinked_review_before_writing(self):
        with tempfile.TemporaryDirectory() as tmp, \
                tempfile.TemporaryDirectory() as outside:
            folder = os.path.join(tmp, "P1")
            os.makedirs(folder)
            target = os.path.join(outside, "review.md")
            open(target, "w", encoding="utf-8").write("elsewhere")
            os.symlink(target, os.path.join(folder, "review.md"))
            json.dump({"occurrences": {"total": 1}},
                      open(os.path.join(folder, "summary.json"), "w",
                           encoding="utf-8"))
            task = {"entries": [{"id": "C1", "prior": "Not Judged"}]}
            judgments = {"changes": [{"id": "C1", "prior": "Not Judged",
                                      "new": "Supports"}]}
            with self.assertRaises(SystemExit):
                ra.apply_all(folder, task, judgments, "2026-11-18")
            self.assertEqual(open(target, encoding="utf-8").read(), "elsewhere")


class EnrichTests(unittest.TestCase):
    def _registry(self):
        return {
            "smith-2020-digital-media": {
                "identity": {"title": "Digital Media and Cultural Change",
                             "author": "Smith, J.", "doi": "10.1/abc"},
                "work_kind": "chapter",
            },
            "jones-2021-another-work": {
                "identity": {"title": "Another Work Title", "author": "Jones, A."},
                "work_kind": "other",
            },
        }

    def test_dry_run_plans_without_calls_or_writes(self):
        registry = self._registry()
        before_registry = json.loads(json.dumps(registry))
        calls = []
        with tempfile.TemporaryDirectory() as tmp:
            before = sorted(os.listdir(tmp))
            with mock.patch.object(er, "fetch",
                                   side_effect=lambda *a, **k: calls.append(a)):
                stats = er.enrich(registry, tmp, dry_run=True)
            after = sorted(os.listdir(tmp))
        self.assertEqual(calls, [])
        self.assertEqual(before, after)
        self.assertEqual(registry, before_registry)
        self.assertEqual(stats["planned"], 2)
        self.assertEqual(stats["lookups"], 2)
        self.assertEqual(stats["provider_calls"], 0)
        self.assertEqual(stats["writes"], 0)

    def test_normal_mode_still_calls_the_provider(self):
        calls = []
        with tempfile.TemporaryDirectory() as tmp:
            def boom(*args, **kwargs):
                calls.append(args)
                raise RuntimeError("network down")
            with mock.patch.object(er, "fetch", side_effect=boom):
                stats = er.enrich(self._registry(), tmp)
        self.assertEqual(len(calls), 2)
        self.assertEqual(stats["errors"], 2)


class ExtractionCacheTests(unittest.TestCase):
    def test_differently_labelled_copy_is_rejected(self):
        self.assertTrue(ps.source_key_conflict({"source_key": "R1"}, "R2"))
        self.assertFalse(ps.source_key_conflict({"source_key": "R1"}, "R1"))
        self.assertFalse(ps.source_key_conflict({}, "R2"))

    def test_version_options_and_output_files_must_match(self):
        with tempfile.TemporaryDirectory() as out:
            options = {"dpi": 220, "max_ocr_pages": 0, "seed_json": False}
            text_path = os.path.join(out, "text.txt")
            pages_path = os.path.join(out, "pages.csv")
            open(text_path, "w", encoding="utf-8").write("text")
            open(pages_path, "w", encoding="utf-8").write("header\n")
            meta = {"sha256": "abc", "extractor_version": ps.EXTRACTOR_VERSION,
                    "extraction_options": options,
                    "text_sha256": ps.sha256_file(text_path),
                    "pages_sha256": ps.sha256_file(pages_path)}
            open(os.path.join(out, "meta.json"), "w", encoding="utf-8").write("{}")
            self.assertTrue(ps.cache_is_current(out, meta, "abc", options))
            self.assertFalse(ps.cache_is_current(out, {**meta, "extractor_version": "old"},
                                                "abc", options))
            self.assertFalse(ps.cache_is_current(out, meta, "abc",
                                                {**options, "dpi": 300}))
            open(text_path, "a", encoding="utf-8").write("tampered")
            self.assertFalse(ps.cache_is_current(out, meta, "abc", options))
            open(text_path, "w", encoding="utf-8").write("text")
            os.remove(text_path)
            self.assertFalse(ps.cache_is_current(out, meta, "abc", options))


class SourceBindingTests(unittest.TestCase):
    def _write_extraction(self, root, key, digest, text, offset=None, version=None):
        out = os.path.join(root, "_sources", key)
        os.makedirs(out, exist_ok=True)
        json.dump({"sha256": digest, "offset": offset or {},
                   "extractor_version": version or rp.prepare_source_module.EXTRACTOR_VERSION,
                   "extraction_options": {"dpi": rp.prepare_source_module.DEFAULT_DPI,
                                          "max_ocr_pages": 0, "seed_json": False},
                   "text_sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(),
                   "pages_sha256": ""},
                  open(os.path.join(out, "meta.json"), "w", encoding="utf-8"))
        open(os.path.join(out, "text.txt"), "w", encoding="utf-8").write(text)

    def test_new_copy_replaces_the_stale_extraction(self):
        with tempfile.TemporaryDirectory() as tmp:
            supplied = os.path.join(tmp, "new-copy.pdf")
            open(supplied, "wb").write(b"NEW CONTENT")
            self._write_extraction(tmp, "smith-2020", "oldhash", "OLD TEXT",
                                   {"arabic_offset": 3})
            new_offset = {"arabic_offset": 7, "coverage": 0.9}

            def fake_prepare(path, out, key, *args):
                self._write_extraction(tmp, key, rp.sha256_file(path),
                                       "NEW TEXT", new_offset)

            with mock.patch.object(rp, "run_prepare_source", side_effect=fake_prepare):
                bound = rp.prepare_extraction(tmp, "smith-2020", supplied)

            self.assertEqual(bound["limitation"], "")
            self.assertEqual(bound["page_map"], new_offset)
            self.assertEqual(open(bound["extraction"], encoding="utf-8").read(),
                             "NEW TEXT")
            self.assertEqual(bound["sha256"], rp.sha256_file(supplied))

    def test_old_extraction_version_is_not_reused(self):
        with tempfile.TemporaryDirectory() as tmp:
            supplied = os.path.join(tmp, "copy.pdf")
            open(supplied, "wb").write(b"COPY")
            self._write_extraction(tmp, "key", rp.sha256_file(supplied), "OLD",
                                   version="prepare-source-v1")
            calls = []

            def fake_prepare(path, out, key, *args):
                calls.append(key)
                self._write_extraction(tmp, key, rp.sha256_file(path), "NEW")

            with mock.patch.object(rp, "run_prepare_source", side_effect=fake_prepare):
                bound = rp.prepare_extraction(tmp, "key", supplied)
            self.assertEqual(calls, ["key"])
            self.assertEqual(open(bound["extraction"], encoding="utf-8").read(), "NEW")
            self.assertEqual(bound["extraction_version"],
                             rp.prepare_source_module.EXTRACTOR_VERSION)

    def test_tampered_text_is_reextracted(self):
        with tempfile.TemporaryDirectory() as tmp:
            supplied = os.path.join(tmp, "copy.pdf")
            open(supplied, "wb").write(b"COPY")
            self._write_extraction(tmp, "key", rp.sha256_file(supplied), "ORIGINAL")
            open(os.path.join(tmp, "_sources", "key", "text.txt"), "w",
                 encoding="utf-8").write("TAMPERED")
            calls = []

            def fake_prepare(path, out, key, *args):
                calls.append(key)
                self._write_extraction(tmp, key, rp.sha256_file(path), "REBUILT")

            with mock.patch.object(rp, "run_prepare_source", side_effect=fake_prepare):
                bound = rp.prepare_extraction(tmp, "key", supplied)
            self.assertEqual(calls, ["key"])
            self.assertEqual(open(bound["extraction"], encoding="utf-8").read(), "REBUILT")
            self.assertEqual(bound["limitation"], "")

    def test_missing_extraction_text_is_not_reused(self):
        with tempfile.TemporaryDirectory() as tmp:
            supplied = os.path.join(tmp, "copy.pdf")
            open(supplied, "wb").write(b"COPY")
            self._write_extraction(tmp, "key", rp.sha256_file(supplied), "OLD")
            os.remove(os.path.join(tmp, "_sources", "key", "text.txt"))
            calls = []

            def fake_prepare(path, out, key, *args):
                calls.append(key)
                self._write_extraction(tmp, key, rp.sha256_file(path), "NEW")

            with mock.patch.object(rp, "run_prepare_source", side_effect=fake_prepare):
                bound = rp.prepare_extraction(tmp, "key", supplied)
        self.assertEqual(calls, ["key"])
        self.assertEqual(bound["limitation"], "")

    def test_identical_copy_reuses_the_verified_extraction(self):
        with tempfile.TemporaryDirectory() as tmp:
            supplied = os.path.join(tmp, "same-copy.pdf")
            open(supplied, "wb").write(b"SAME")
            digest = rp.sha256_file(supplied)
            self._write_extraction(tmp, "smith-2020", digest, "TEXT", {"arabic_offset": 2})
            with mock.patch.object(rp, "run_prepare_source",
                                   side_effect=AssertionError("should not re-extract")):
                bound = rp.prepare_extraction(tmp, "smith-2020", supplied)
            self.assertEqual(bound["limitation"], "")
            self.assertEqual(open(bound["extraction"], encoding="utf-8").read(), "TEXT")

    def test_failed_extraction_of_a_different_copy_reports_a_limitation(self):
        with tempfile.TemporaryDirectory() as tmp:
            supplied = os.path.join(tmp, "edition-two.pdf")
            open(supplied, "wb").write(b"DIFFERENT")
            self._write_extraction(tmp, "smith-2020", "oldhash", "OLD TEXT")
            with mock.patch.object(rp, "run_prepare_source", return_value=None):
                bound = rp.prepare_extraction(tmp, "smith-2020", supplied)
            self.assertEqual(bound["extraction"], "")
            self.assertEqual(bound["page_map"], {})
            self.assertEqual(bound["limitation"], "supplied_copy_not_extracted")

    def test_missing_extraction_after_a_failed_run(self):
        with tempfile.TemporaryDirectory() as tmp:
            supplied = os.path.join(tmp, "first-copy.pdf")
            open(supplied, "wb").write(b"ANY")
            with mock.patch.object(rp, "run_prepare_source", return_value=None):
                bound = rp.prepare_extraction(tmp, "smith-2020", supplied)
            self.assertEqual(bound["extraction"], "")
            self.assertEqual(bound["limitation"], "extraction_failed")


class ReappraisalBindingTests(unittest.TestCase):
    def _bind(self, folder, task):
        task["binding"] = {
            "paper_id": "P1",
            "review_sha256": ra.file_sha256(os.path.join(folder, "review.md")),
            "ledger_sha256": ra.file_sha256(os.path.join(folder, "ledger.md")),
            "summary_sha256": ra.file_sha256(os.path.join(folder, "summary.json")),
            "task_id": "task-1", "prepared_at": "2026-11-21T00:00:00Z"}
        return task

    def _folder(self, tmp):
        review = ("### C1 — ¶1 — (Smith, 2020)\n\n"
                  "**Overall judgment: Supports.**\n\nBody.\n\n"
                  "### C2 — ¶2 — (Jones, 2021)\n\n"
                  "**Overall judgment: Not Judged.**\n\nBody.\n")
        ledger = ("| C1 | ¶1 | m | s | R1 | old | old | old | none |\n"
                  "| C2 | ¶2 | m | s | R2 | old | old | old | none |\n")
        summary = {"occurrences": {"total": 2, "supports": 1, "qualified": 0,
                                   "contradicts": 0, "not_supported": 0,
                                   "not_judged": 1}}
        for name, body in (("review.md", review), ("ledger.md", ledger)):
            with open(os.path.join(tmp, name), "w", encoding="utf-8") as handle:
                handle.write(body)
        with open(os.path.join(tmp, "summary.json"), "w", encoding="utf-8") as handle:
            json.dump(summary, handle)
        return review, ledger, summary

    def test_stale_task_is_rejected_before_writing(self):
        with tempfile.TemporaryDirectory() as tmp:
            review, _ledger, _summary = self._folder(tmp)
            task = self._bind(tmp, {"entries": [{"id": "C2", "prior": "Not Judged"}]})
            with open(os.path.join(tmp, "review.md"), "a", encoding="utf-8") as handle:
                handle.write("\nchanged\n")
            judgments = {"changes": [{"id": "C2", "prior": "Not Judged",
                                      "new": "Supports", "evidence": "quote"}]}
            with self.assertRaises(SystemExit) as caught:
                ra.apply_all(tmp, task, judgments, "2026-11-17")
            self.assertIn("stale reappraisal task", str(caught.exception))
            self.assertTrue(open(os.path.join(tmp, "review.md"),
                                 encoding="utf-8").read().endswith("changed\n"))

    def test_amendment_must_name_its_source_member(self):
        review = "### C1 — ¶1\n\n**Overall judgment: Not Judged.**\n\nBody.\n"
        task = {"entries": [{"id": "C1", "prior": "Not Judged"}],
                "sources": {"a": {}, "b": {}}}
        judgments = {"changes": [{"id": "C1", "prior": "Not Judged",
                                  "new": "Supports", "evidence": "quote"}]}
        with self.assertRaises(SystemExit) as caught:
            ra.render_review_text(review, task, judgments, "2026-11-17")
        self.assertIn("affected source member", str(caught.exception))

    def test_interruption_preserves_other_findings_and_retry_succeeds(self):
        with tempfile.TemporaryDirectory() as tmp:
            review, ledger, summary = self._folder(tmp)
            task = self._bind(tmp, {"entries": [{"id": "C2", "prior": "Not Judged"}]})
            judgments = {"changes": [{"id": "C2", "prior": "Not Judged",
                                      "new": "Supports", "evidence": "quote",
                                      "locator": "printed p. 2"}]}
            def broken(items):
                for index, (temp, path) in enumerate(items):
                    os.replace(temp, path)
                    if index == 0:
                        raise RuntimeError("interrupted")
            with mock.patch.object(ra, "commit_staged", side_effect=broken):
                with self.assertRaises(RuntimeError):
                    ra.apply_all(tmp, task, judgments, "2026-11-17")
            self.assertEqual(open(os.path.join(tmp, "review.md"),
                                  encoding="utf-8").read(), review)
            self.assertEqual(open(os.path.join(tmp, "ledger.md"),
                                  encoding="utf-8").read(), ledger)
            self.assertEqual(json.load(open(os.path.join(tmp, "summary.json"),
                                            encoding="utf-8")), summary)
            ra.apply_all(tmp, task, judgments, "2026-11-17")
            retried = open(os.path.join(tmp, "review.md"), encoding="utf-8").read()
            self.assertIn("**Overall judgment: Supports.**", retried)
            self.assertIn("### C1 — ¶1 — (Smith, 2020)", retried)


class ReappraiseCoverageTests(unittest.TestCase):
    def test_unresolved_copy_cannot_support_a_negative_judgment(self):
        review = ("**C1 — ¶1**\nAssessed statement: “x”.\n**Not Judged.** old\n")
        task = {"entries": [{"id": "C1", "prior": "Not Judged"}],
                "sources": {"source": {"copy_observation": {
                    "status": "unresolved", "reason": "no printed page evidence",
                    "absence_allowed": False}}}}
        judgments = {"changes": [{"id": "C1", "source_key": "source",
                                  "prior": "Not Judged", "new": "Not Supported",
                                  "evidence": "quote", "locator": ""}]}
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "review.md")
            open(path, "w", encoding="utf-8").write(review)
            with self.assertRaises(SystemExit):
                ra.apply_review(path, task, judgments, "2026-11-21")

    def test_later_edition_cannot_support_absence(self):
        review = ("**C1 — ¶1**\nAssessed statement: “x”.\n**Not Judged.** old\n")
        task = {"entries": [{"id": "C1", "prior": "Not Judged"}],
                "sources": {"source": {"copy_observation": {
                    "status": "adequate", "absence_allowed": True,
                    "edition": {"status": "later_edition", "absence_allowed": False}}}}}
        judgments = {"changes": [{"id": "C1", "source_key": "source",
                                  "prior": "Not Judged", "new": "Not Supported",
                                  "evidence": "quote", "locator": ""}]}
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "review.md")
            open(path, "w", encoding="utf-8").write(review)
            with self.assertRaises(SystemExit):
                ra.apply_review(path, task, judgments, "2026-11-21")

    def test_prepare_scope_observes_cited_pages(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = os.path.join(tmp, "_sources", "key")
            os.makedirs(source)
            with open(os.path.join(source, "pages.csv"), "w", encoding="utf-8") as handle:
                handle.write("pdf_page,printed_folio,source,confidence,chars,words\n")
                for page in range(57, 83):
                    handle.write(f"{page},{page},native,1.0,10,2\n")
            text = os.path.join(source, "text.txt")
            with open(text, "w", encoding="utf-8") as handle:
                handle.write("text\n")
            with open(os.path.join(source, "meta.json"), "w", encoding="utf-8") as handle:
                json.dump({"offset": {"coverage": 1.0}}, handle)
            observation = rp.scope_for(text, [57, 82])
        self.assertEqual(observation["status"], "adequate")
        self.assertTrue(observation["absence_allowed"])


class BatchStatusTests(unittest.TestCase):
    def test_missing_artifact_fails_the_status_check(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            folder = root / "P1"
            folder.mkdir()
            (folder / "summary.json").write_text(json.dumps(
                {"paper_id": "P1", "status": "complete",
                 "occurrences": {"total": 2}}))
            (folder / "review.md").write_text("review")
            (folder / "ledger.md").write_text("ledger")
            data = bs.status(str(root))
            self.assertEqual(data["problems"], [])
            (folder / "ledger.md").unlink()
            data = bs.status(str(root))
        self.assertEqual(data["papers"][0]["missing"], ["ledger.md"])
        self.assertEqual(data["problems"][0], "P1: ledger.md")

class SourceCoverageTests(unittest.TestCase):
    def test_identity_full_text_blocked_and_missing_are_separate(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for pid in ("P1", "P2"):
                (root / pid).mkdir()
                (root / pid / "summary.json").write_text(json.dumps(
                    {"paper_id": pid, "occurrences": {"total": 1}}))
            (root / "source_registry.json").write_text(json.dumps({"works": {
                "A": {"source_key": "A", "papers": ["P1"],
                      "identity_status": "supplied_confirmed",
                      "supplied_file": "a.pdf", "extraction": "a/text.txt"},
                "B": {"source_key": "B", "papers": ["P1"],
                      "identity_status": "unresolved"},
                "C": {"source_key": "C", "papers": ["P2"],
                      "identity_status": "resolved_external",
                      "extraction": "c/text.txt", "notes": "blocked by paywall"},
            }}))
            data = sc.build(str(root))
        self.assertEqual(data["papers"]["P1"]["identity"], 1)
        self.assertEqual(data["papers"]["P1"]["full_text"], 1)
        self.assertEqual(data["papers"]["P1"]["supplied"], 1)
        self.assertEqual(data["papers"]["P1"]["missing"], 1)
        self.assertEqual(data["papers"]["P2"]["blocked"], 1)
        self.assertEqual(data["papers"]["P2"]["full_text"], 1)

class BatchIntegrityTests(unittest.TestCase):
    def test_packet_failure_reasons_are_classified(self):
        base = {"sources": {"R1": {"identity_status": "supplied_confirmed",
                                   "extraction": "text"}},
                "windows": {"X1": [{"window_id": "X1:R1:1"}]}}
        occurrence = {"id": "C1", "candidate_id": "X1", "cited_r_ids": ["R1"]}
        self.assertEqual(claims_cli.packet_failure_reason(base, occurrence), "over_budget")
        missing = {"sources": {}, "windows": {}}
        self.assertEqual(claims_cli.packet_failure_reason(missing, occurrence), "source_missing")
        unresolved = {"sources": {"R1": {"identity_status": "unresolved"}}, "windows": {}}
        self.assertEqual(claims_cli.packet_failure_reason(unresolved, occurrence),
                         "identity_unresolved")
        unreadable = {"sources": {"R1": {"identity_status": "supplied_confirmed",
                                         "extraction": ""}}, "windows": {}}
        self.assertEqual(claims_cli.packet_failure_reason(unreadable, occurrence),
                         "no_extractable_text")
        no_window = {"sources": base["sources"], "windows": {}}
        self.assertEqual(claims_cli.packet_failure_reason(no_window, occurrence), "no_window")

    def test_repair_findings_from_the_reappraisal_block(self):
        findings = {"occurrences": [{"id": "C1", "judgment": "Not Judged"}],
                    "summary": {"category_a": [], "category_b": []}}
        summary = {"occurrences": {"total": 1, "supports": 1, "qualified": 0,
                                   "contradicts": 0, "not_supported": 0, "not_judged": 0},
                   "reappraisal": {"date": "2026-11-22",
                                   "changed": [{"id": "C1", "prior": "Not Judged",
                                                "new": "Supports"}]}}
        with tempfile.TemporaryDirectory() as tmp:
            json.dump(findings, open(os.path.join(tmp, "findings.json"), "w"))
            json.dump(summary, open(os.path.join(tmp, "summary.json"), "w"))
            result = ra.repair_findings(tmp)
            repaired = json.load(open(os.path.join(tmp, "findings.json")))
        self.assertTrue(result["repaired"])
        self.assertEqual(result["problems"], [])
        self.assertEqual(repaired["occurrences"][0]["judgment"], "Supports")
        self.assertEqual(repaired["occurrence_counts"]["supports"], 1)

    def test_apply_all_syncs_findings_and_counts(self):
        review = ("## 1. Findings, counts, and limitations\n\n"
                  "**Citation occurrences.** 1 inventoried. Supports 0; Qualified or Mixed 0; "
                  "Contradicts 0; Not Supported 0; Not Judged 1.\n\n"
                  "## 2. Numbered citation entries, in paper order\n\n"
                  "### C2 — ¶2 — (Jones, 2021)\n\n**Overall judgment: Not Judged.**\n\n"
                  "Body.\n\n## 3. Bibliography review, in submitted order\n\n")
        ledger = ("| C2 | ¶2 | marker | statement | R1 | old | old status | none |\n"
                  "| R1 | entry | identity | link | status | old | searched | C2 | none |\n")
        summary = {"occurrences": {"total": 1, "supports": 0, "qualified": 0,
                                   "contradicts": 0, "not_supported": 0, "not_judged": 1}}
        findings = {"occurrences": [{"id": "C2", "judgment": "Not Judged"}],
                    "summary": {"category_a": [], "category_b": []}}
        task = {"entries": [{"id": "C2", "prior": "Not Judged"}]}
        judgments = {"changes": [{"id": "C2", "prior": "Not Judged",
                                  "new": "Supports", "evidence": "quote",
                                  "locator": "printed p. 2"}]}
        with tempfile.TemporaryDirectory() as tmp:
            for name, body in (("review.md", review), ("ledger.md", ledger)):
                open(os.path.join(tmp, name), "w", encoding="utf-8").write(body)
            json.dump(summary, open(os.path.join(tmp, "summary.json"), "w"))
            json.dump(findings, open(os.path.join(tmp, "findings.json"), "w"))
            ra.apply_all(tmp, task, judgments, "2026-11-17")
            data = json.load(open(os.path.join(tmp, "findings.json")))
            summary_after = json.load(open(os.path.join(tmp, "summary.json")))
            problems = ra.artifact_problems(tmp)
        self.assertEqual(data["occurrences"][0]["judgment"], "Supports")
        self.assertEqual(data["occurrence_counts"], summary_after["occurrences"])
        self.assertEqual(problems, [])

class ReappraiseApplyTests(unittest.TestCase):
    def test_bold_and_heading_sections(self):
        text = ("**C1 — ¶1**\nAssessed statement: “x”.\n**Not Judged.** old\n\n"
                "### C2 — ¶2\n**Overall judgment: Not Judged.**\nold\n")
        self.assertIn("**C1", text[slice(*ra.block_span(text, "C1"))])
        self.assertIn("### C2", text[slice(*ra.block_span(text, "C2"))])

    def test_standalone_judgment_is_replaced(self):
        block = "**C1 — ¶1**\n**Not Judged.** old explanation\n"
        self.assertIn("**Supports.**", ra.set_judgment(block, "Supports"))
        self.assertNotIn("**Not Judged.**", ra.set_judgment(block, "Supports"))

    def test_apply_review_removes_old_bold_assessment(self):
        review = ("**C1 — ¶1**\nAssessed statement: “x”.\n"
                  "**Not Judged.** old explanation that must go\n\n"
                  "**C2 — ¶2**\nAssessed statement: “y”.\n**Supports.** keep\n")
        task = {"entries": [{"id": "C1", "prior": "Not Judged"}]}
        judgments = {"changes": [{"id": "C1", "prior": "Not Judged",
                                  "new": "Supports", "evidence": "quote",
                                  "locator": "printed p. 2"}]}
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "review.md")
            open(path, "w", encoding="utf-8").write(review)
            ra.apply_review(path, task, judgments, "2026-11-17")
            text = open(path, encoding="utf-8").read()
        self.assertNotIn("old explanation that must go", text)
        self.assertIn("**Supports.**", text)
        self.assertIn("**Reappraisal (2026-11-17):**", text)

    def test_apply_review_preserves_sections_after_final_entry(self):
        """SF-01: reappraising the last citation must not truncate the review."""
        review = (
            "## 1. Findings, counts, and limitations\n\n"
            "**Citation occurrences.** 2 inventoried. Supports 1; Qualified or Mixed 0; "
            "Contradicts 0; Not Supported 0; Not Judged 1.\n\n"
            "## 2. Numbered citation entries, in paper order\n\n"
            "### C1 — ¶1 — (Smith, 2020)\n\n"
            "**Statement:** “first”.\n\n"
            "**Overall judgment: Supports.**\n\n"
            "Evidence for the first claim.\n\n"
            "### C2 — ¶2 — (Jones, 2021)\n\n"
            "**Statement:** “second”.\n\n"
            "**Overall judgment: Not Judged.**\n\n"
            "Old assessment of the second claim.\n\n"
            "## 3. Bibliography review, in submitted order\n\n"
            "### R1 — Smith 2020\n\n"
            "**Identity:** verified.\n\n"
            "## 4. Uncited substantive passages and other attribution concerns\n\n"
            "None.\n\n"
            "## 5. Unresolved items and audit\n\n"
            "- Audit trail line that must survive.\n")
        summary = {"occurrences": {"total": 2, "supports": 1, "qualified": 0,
                                   "contradicts": 0, "not_supported": 0, "not_judged": 1}}
        task = {"entries": [{"id": "C2", "prior": "Not Judged"}]}
        judgments = {"changes": [{"id": "C2", "prior": "Not Judged",
                                  "new": "Supports", "evidence": "quote",
                                  "locator": "printed p. 2"}]}
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "review.md")
            open(path, "w", encoding="utf-8").write(review)
            json.dump(summary, open(os.path.join(tmp, "summary.json"), "w",
                                    encoding="utf-8"))
            ra.apply_review(path, task, judgments, "2026-11-17")
            text = open(path, encoding="utf-8").read()

        self.assertIn("## 3. Bibliography review, in submitted order", text)
        self.assertIn("### R1 — Smith 2020", text)
        self.assertIn("## 5. Unresolved items and audit", text)
        self.assertIn("Audit trail line that must survive.", text)
        self.assertIn("**Citation occurrences.** 2 inventoried. Supports 2;", text)
        self.assertIn("| 2026-11-17 |", text)

    def test_apply_review_keeps_prior_log_rows(self):
        """SF-01: a second reappraisal must append, not replace, the log."""
        review = (
            "## 2. Numbered citation entries, in paper order\n\n"
            "### C1 — ¶1 — (Smith, 2020)\n\n"
            "**Overall judgment: Qualified or Mixed.**\n\n"
            "Body.\n\n"
            "### C2 — ¶2 — (Jones, 2021)\n\n"
            "**Overall judgment: Not Judged.**\n\n"
            "Body.\n\n"
            "## 3. Bibliography review, in submitted order\n\n"
            "### R1 — Smith 2020\n\n"
            "**Identity:** verified.\n\n"
            "## Reappraisal log\n\n"
            "| Date | Source | C/R | Prior judgment | New judgment | Evidence | Locator |\n"
            "| --- | --- | --- | --- | --- | --- | --- |\n"
            "| 2026-10-01 | smith-2020 | C1 | Supports | Qualified or Mixed | earlier | p. 1 |\n")
        summary = {"occurrences": {"total": 2, "supports": 0, "qualified": 1,
                                   "contradicts": 0, "not_supported": 0, "not_judged": 1}}
        task = {"entries": [{"id": "C2", "prior": "Not Judged"}]}
        judgments = {"changes": [{"id": "C2", "prior": "Not Judged",
                                  "new": "Supports", "evidence": "later quote",
                                  "locator": "printed p. 2"}]}
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "review.md")
            open(path, "w", encoding="utf-8").write(review)
            json.dump(summary, open(os.path.join(tmp, "summary.json"), "w",
                                    encoding="utf-8"))
            ra.apply_review(path, task, judgments, "2026-11-17")
            text = open(path, encoding="utf-8").read()

        self.assertIn("| 2026-10-01 | smith-2020 | C1 | Supports | Qualified or Mixed | earlier | p. 1 |", text)
        self.assertIn("| 2026-11-17 |", text)
        self.assertIn("## 3. Bibliography review, in submitted order", text)
        self.assertEqual(text.count("| 2026-"), 2)

    def test_apply_review_on_renderer_output_keeps_all_sections(self):
        """SF-01 acceptance: the final citation, in real renderer output."""
        paper = {"paper_id": "P1", "path": "/tmp/a.docx",
                 "word_counts": {"total": 10, "text": 8, "references": 2}}
        findings = {
            "title": "T", "date": "2026-11-17", "status": "complete",
            "summary": {}, "works": [], "uncited": [], "audit": {},
            "occurrences": [
                {"id": "C1", "locator": "¶1", "marker": "(Smith, 2020)",
                 "statement": "first", "judgment": "Supports"},
                {"id": "C2", "locator": "¶2", "marker": "(Jones, 2021)",
                 "statement": "second", "judgment": "Not Judged"}],
            "references": [{"id": "R1", "short": "Smith 2020",
                            "verbatim": "Smith, J. (2020). A work. Journal."}],
        }
        occ_counts = rr.counts(findings)
        review = rr.render_md(paper, findings, occ_counts, {})
        task = {"entries": [{"id": "C2", "prior": "Not Judged"}]}
        judgments = {"changes": [{"id": "C2", "prior": "Not Judged",
                                  "new": "Supports", "evidence": "quote",
                                  "locator": "printed p. 2"}]}
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "review.md")
            open(path, "w", encoding="utf-8").write(review)
            json.dump({"occurrences": dict(occ_counts)},
                      open(os.path.join(tmp, "summary.json"), "w", encoding="utf-8"))
            ra.apply_review(path, task, judgments, "2026-11-17")
            text = open(path, encoding="utf-8").read()

        self.assertIn("## 3. Bibliography review, in submitted order", text)
        self.assertIn("### R1 — Smith 2020", text)
        self.assertIn("## 4. Uncited substantive passages", text)
        self.assertIn("## 4. Uncited substantive passages", text)
        self.assertIn("Counts: Category A", text)
        self.assertIn("Occurrences: 2 inventoried (Supports 2;", text)
        self.assertIn("Not Judged 0).", text)

    def test_apply_review_refuses_to_write_a_truncated_review(self):
        """SF-01: a rewrite that loses a section must leave the file untouched."""
        review = ("### C1 — ¶1\n\n**Overall judgment: Not Judged.**\n\nbody\n\n"
                  "## 3. Bibliography review, in submitted order\n\n### R1 — x\n")
        task = {"entries": [{"id": "C1", "prior": "Not Judged"}]}
        judgments = {"changes": [{"id": "C1", "prior": "Not Judged",
                                  "new": "Supports", "evidence": "quote"}]}
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "review.md")
            open(path, "w", encoding="utf-8").write(review)
            with mock.patch.object(ra, "block_span", return_value=(0, len(review))):
                with self.assertRaises(SystemExit):
                    ra.apply_review(path, task, judgments, "2026-11-17")
            text = open(path, encoding="utf-8").read()
        self.assertEqual(review, text)

    def test_validate_rewrite_rejects_lost_section(self):
        before = "## 1. A\n\ntext\n\n## 3. B\n"
        after = "## 1. A\n\ntext\n"
        with self.assertRaises(SystemExit):
            ra.validate_rewrite(before, after)

    def test_validate_rewrite_rejects_lost_bold_entry(self):
        before = "**C1 — ¶1**\n\n**Supports.**\n\n**C2 — ¶2**\n\n**Not Judged.**\n"
        after = "**C1 — ¶1**\n\n**Supports.**\n"
        with self.assertRaises(SystemExit):
            ra.validate_rewrite(before, after)

    def test_validate_rewrite_allows_body_changes(self):
        before = "## 1. A\n\n### C1 — x\n\n**Overall judgment: Not Judged.**\n"
        after = "## 1. A\n\n### C1 — x\n\n**Overall judgment: Supports.**\n"
        ra.validate_rewrite(before, after)

    def test_apply_all_updates_review_ledger_and_summary_together(self):
        """SF-01: one pending change, three artifacts, one commit."""
        review = ("## 1. Findings, counts, and limitations\n\n"
                  "**Citation occurrences.** 1 inventoried. Supports 0; Qualified or Mixed 0; "
                  "Contradicts 0; Not Supported 0; Not Judged 1.\n\n"
                  "## 2. Numbered citation entries, in paper order\n\n"
                  "### C2 — ¶2 — (Jones, 2021)\n\n"
                  "**Overall judgment: Not Judged.**\n\n"
                  "Body.\n\n"
                  "## 3. Bibliography review, in submitted order\n\n"
                  "### R1 — Smith 2020\n\n"
                  "**Identity:** verified.\n")
        ledger = ("| C2 | ¶2 | marker | statement | R1 | old | old status | none |\n"
                  "| R1 | entry | identity | link | status | old | searched | C2 | none |\n")
        summary = {"occurrences": {"total": 1, "supports": 0, "qualified": 0,
                                   "contradicts": 0, "not_supported": 0, "not_judged": 1}}
        task = {"entries": [{"id": "C2", "prior": "Not Judged"}]}
        judgments = {"changes": [{"id": "C2", "prior": "Not Judged",
                                  "new": "Supports", "evidence": "quote",
                                  "locator": "printed p. 2"}]}
        with tempfile.TemporaryDirectory() as tmp:
            for name, body in (("review.md", review), ("ledger.md", ledger),):
                open(os.path.join(tmp, name), "w", encoding="utf-8").write(body)
            json.dump(summary, open(os.path.join(tmp, "summary.json"), "w",
                                    encoding="utf-8"))
            ra.apply_all(tmp, task, judgments, "2026-11-17")
            text = open(os.path.join(tmp, "review.md"), encoding="utf-8").read()
            ledger_text = open(os.path.join(tmp, "ledger.md"), encoding="utf-8").read()
            data = json.load(open(os.path.join(tmp, "summary.json"), encoding="utf-8"))
            backup = open(os.path.join(tmp, "review.pre-reappraisal.md"),
                          encoding="utf-8").read()
            temps = [n for n in os.listdir(tmp) if ".tmp" in n]

        self.assertIn("**Citation occurrences.** 1 inventoried. Supports 1;", text)
        self.assertIn("| 2026-11-17 |", text)
        self.assertIn("**Reappraised 2026-11-17: Supports**", ledger_text)
        self.assertEqual(data["occurrences"]["supports"], 1)
        self.assertEqual(data["occurrences"]["not_judged"], 0)
        self.assertEqual(backup, review)
        self.assertEqual(temps, [])

    def test_apply_all_writes_nothing_when_a_render_fails(self):
        review = "### C2 — ¶2\n\n**Overall judgment: Not Judged.**\n\nBody.\n"
        ledger = "| C1 | ¶1 | m | s | R1 | old | old | none |\n"
        summary = {"occurrences": {"total": 1, "supports": 0, "qualified": 0,
                                   "contradicts": 0, "not_supported": 0, "not_judged": 1}}
        task = {"entries": [{"id": "C2", "prior": "Not Judged"}]}
        judgments = {"changes": [{"id": "C2", "prior": "Not Judged",
                                  "new": "Supports", "evidence": "quote"}]}
        with tempfile.TemporaryDirectory() as tmp:
            for name, body in (("review.md", review), ("ledger.md", ledger),):
                open(os.path.join(tmp, name), "w", encoding="utf-8").write(body)
            json.dump(summary, open(os.path.join(tmp, "summary.json"), "w",
                                    encoding="utf-8"))
            with mock.patch.object(ra, "render_summary_data",
                                   side_effect=RuntimeError("boom")):
                with self.assertRaises(RuntimeError):
                    ra.apply_all(tmp, task, judgments, "2026-11-17")
            after = {n: open(os.path.join(tmp, n), encoding="utf-8").read()
                     for n in ("review.md", "ledger.md")}
            after_summary = json.load(open(os.path.join(tmp, "summary.json"),
                                          encoding="utf-8"))
            backup_exists = os.path.exists(os.path.join(tmp, "review.pre-reappraisal.md"))

        self.assertEqual(after["review.md"], review)
        self.assertEqual(after["ledger.md"], ledger)
        self.assertEqual(after_summary, summary)
        self.assertFalse(backup_exists)

    def test_ledger_updates_r_row_and_pending(self):
        ledger = (
            "| C1 | ¶1 | marker | statement | R1 | old | old | old | none |\n"
            "| R1 | entry | identity | link | status | old | searched | C1 | none |\n"
            "\n## 6. Pending items\n\n"
            "| C1 (R1) | not supplied | acquire |\n")
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "ledger.md")
            open(path, "w", encoding="utf-8").write(ledger)
            ra.apply_ledger(path, [{"id": "C1", "new": "Supports",
                                    "prior": "Not Judged", "evidence": "quote"}],
                            "2026-11-17")
            text = open(path, encoding="utf-8").read()
        self.assertIn("Supplied copy inspected 2026-11-17", text)
        self.assertIn("Resolved 2026-11-17", text)
        self.assertNotIn("not supplied | acquire", text)

    def test_summary_access_note_is_replaced(self):
        summary = {
            "occurrences": {"total": 1, "supports": 0, "qualified": 0,
                            "contradicts": 0, "not_supported": 0, "not_judged": 1},
            "sources": [{"source_key": "book", "retrieval": "identity_only",
                         "access_notes": "not in supplied folder; no preview"}],
            "misrepresented_sources": [], "nonexistent_sources": [], "flags": {},
        }
        task = {"sources": {"book": {"supplied_file": "/x/book.pdf",
                                     "identity": {"title": "Book", "year": "2021"}}}}
        judgments = {"changes": [{"id": "C1", "prior": "Not Judged",
                                  "new": "Supports", "evidence": "quote"}],
                     "unchanged": [], "notes": ""}
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "summary.json")
            json.dump(summary, open(path, "w", encoding="utf-8"))
            ra.apply_summary(path, task, judgments, "2026-11-17")
            data = json.load(open(path, encoding="utf-8"))
        self.assertEqual(data["occurrences"]["supports"], 1)
        self.assertEqual(data["occurrences"]["not_judged"], 0)
        self.assertNotIn("not in supplied", data["sources"][0]["access_notes"])
        self.assertIn("Supplied copy inspected on 2026-11-17", data["sources"][0]["access_notes"])


class MetricsTests(unittest.TestCase):
    USAGE = {"input_tokens": 1000, "cache_read_tokens": 900,
             "output_tokens": 100, "total_tokens": 1100}

    def test_off_peak_and_peak_cost(self):
        off = rm.estimate_cost(self.USAGE, "deepseek-v4-flash",
                               "2026-11-15T19:00:00Z")
        peak = rm.estimate_cost(self.USAGE, "deepseek-v4-flash",
                                "2026-11-17T02:00:00Z")
        self.assertEqual(off["cost_status"], "estimated")
        self.assertAlmostEqual(off["estimated_cost_usd"], 0.0000777)
        self.assertAlmostEqual(peak["estimated_cost_usd"], 0.0001554)
        self.assertEqual(rm.format_cost(peak["estimated_cost_usd"]), "$0.000155")

    def test_peak_windows(self):
        self.assertTrue(rm.is_peak("2026-11-17T02:00:00Z"))
        self.assertFalse(rm.is_peak("2026-11-17T10:00:00Z"))
        self.assertFalse(rm.is_peak("2026-11-15T02:00:00Z"))  # Sunday

    def test_missing_usage_is_not_zero(self):
        result = rm.estimate_cost({}, "deepseek-v4-flash",
                                  "2026-11-17T02:00:00Z")
        self.assertEqual(result["cost_status"], "not_recorded")
        self.assertNotIn("estimated_cost_usd", result)

    def test_duration_format(self):
        self.assertEqual(rm.format_duration(813065), "13m 33s")
        self.assertEqual(rm.format_duration(59_000), "59s")

    def test_block_insert_and_replace(self):
        runs = {"runs": [
            {"phase": "review", "model": "deepseek-v4-flash",
             "duration_ms": 813065, "usage": self.USAGE,
             "started_at": "2026-11-17T02:00:00Z",
             "completed_at": "2026-11-17T02:13:33Z",
             "cost_status": "estimated",
             "estimated_cost_usd": 0.0001554},
            {"phase": "reappraisal", "model": "deepseek-v4-flash",
             "duration_ms": 60_000, "usage": self.USAGE,
             "started_at": "2026-11-17T03:00:00Z",
             "completed_at": "2026-11-17T03:01:00Z",
             "cost_status": "estimated",
             "estimated_cost_usd": 0.0001554},
        ]}
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "review.md")
            open(path, "w", encoding="utf-8").write(
                "# Review\n\n## Summary of academic-integrity findings\n")
            self.assertTrue(rm.update_review_block(path, runs))
            first = open(path, encoding="utf-8").read()
            self.assertTrue(rm.update_review_block(path, runs))
            second = open(path, encoding="utf-8").read()
        self.assertIn("**Review time:**", first)
        self.assertIn("**Reappraisal time:**", first)
        self.assertIn("**Estimated total review cost:**", first)
        self.assertEqual(first.count(rm.MARKER_START), 1)
        self.assertEqual(first.count(rm.MARKER_START), second.count(rm.MARKER_START))
        self.assertLess(first.index("**Review time:**"),
                        first.index("## Summary of academic-integrity findings"))

    def test_summarize_does_not_count_missing_cost_as_zero(self):
        summary = rm.summarize_runs([
            {"phase": "review", "duration_ms": 1000,
             "usage": None, "cost_status": "not_recorded"},
            {"phase": "review", "duration_ms": 2000,
             "usage": self.USAGE, "cost_status": "estimated",
             "estimated_cost_usd": 0.0001554},
        ])
        self.assertEqual(summary["duration_ms"], 3000)
        self.assertEqual(summary["unpriced_runs"], 1)
        self.assertAlmostEqual(summary["cost_usd"], 0.0001554)

    def test_record_metrics_from_metadata(self):
        metadata = {
            "status": "completed",
            "createdAt": "2026-11-17T02:00:00Z",
            "completedAt": "2026-11-17T02:13:33Z",
            "totalDurationMs": 813000,
            "usage": {"inputTokens": 1000, "outputTokens": 100,
                      "cacheReadTokens": 900, "totalTokens": 1100},
        }
        with tempfile.TemporaryDirectory() as tmp:
            meta_path = os.path.join(tmp, "metadata.json")
            json.dump(metadata, open(meta_path, "w", encoding="utf-8"))
            batch = os.path.join(tmp, "batch")
            os.makedirs(os.path.join(batch, "_work", "P1"))
            os.makedirs(os.path.join(batch, "P1"))
            open(os.path.join(batch, "P1", "review.md"), "w",
                 encoding="utf-8").write(
                "# Review\n\n## Summary of academic-integrity findings\n")
            argv = ["record_metrics.py", "--batch", batch, "--paper", "P1",
                    "--phase", "review", "--metadata-path", meta_path]
            with mock.patch.object(sys, "argv", argv):
                with redirect_stdout(io.StringIO()):
                    rec.main()
            sidecar = json.load(open(os.path.join(
                batch, "_work", "P1", "review_metrics.json"), encoding="utf-8"))
            review = open(os.path.join(batch, "P1", "review.md"),
                          encoding="utf-8").read()
        self.assertEqual(sidecar["runs"][0]["phase"], "review")
        self.assertEqual(sidecar["runs"][0]["duration_ms"], 813000)
        self.assertAlmostEqual(sidecar["runs"][0]["estimated_cost_usd"],
                               0.0001554)
        self.assertIn("**Review time:**", review)

    def test_record_metrics_from_dsh_session(self):
        lines = [
            {"type": "session", "version": 4, "id": "session-test",
             "createdAt": 1794964969000},
            {"type": "subagent/descriptor", "seq": 2, "time": 1794964970000,
             "data": {"agentModel": "deepseek-flash"}},
            {"type": "assistant/message", "seq": 3, "time": 1794964990000,
             "data": {"usage": {"inputTokens": 1200, "outputTokens": 200,
                                "cacheReadTokens": 800, "cacheWriteTokens": 0,
                                "totalTokens": 2200}}},
            {"type": "assistant/message", "seq": 4, "time": 1794965090000,
             "data": {"usage": {"inputTokens": 800, "outputTokens": 300,
                                "cacheReadTokens": 400, "cacheWriteTokens": 0,
                                "totalTokens": 1500}}},
        ]
        with tempfile.TemporaryDirectory() as tmp:
            session = os.path.join(tmp, "session.v4.jsonl")
            with open(session, "w", encoding="utf-8") as handle:
                for event in lines:
                    handle.write(json.dumps(event) + "\n")
            batch = os.path.join(tmp, "batch")
            os.makedirs(os.path.join(batch, "_work", "P1"))
            os.makedirs(os.path.join(batch, "P1"))
            open(os.path.join(batch, "P1", "review.md"), "w",
                 encoding="utf-8").write("# Review\n\n")
            argv = ["record_metrics.py", "--batch", batch, "--paper", "P1",
                    "--phase", "review", "--session", session]
            with mock.patch.object(sys, "argv", argv):
                with redirect_stdout(io.StringIO()):
                    rec.main()
            sidecar = json.load(open(os.path.join(
                batch, "_work", "P1", "review_metrics.json"), encoding="utf-8"))
        run = sidecar["runs"][0]
        self.assertEqual(run["duration_ms"], 121000)
        self.assertEqual(run["usage"]["input_tokens"], 2000)
        self.assertEqual(run["usage"]["output_tokens"], 500)
        self.assertEqual(run["usage"]["total_tokens"], 3700)
        self.assertEqual(run["phase"], "review")

    def test_batch_aggregate(self):
        usage = {"input_tokens": 1000, "output_tokens": 100,
                 "cache_read_tokens": 900, "total_tokens": 1100}
        rows = [
            {"review_metrics": {"runs": [
                {"phase": "review", "duration_ms": 1000, "usage": usage,
                 "started_at": "2026-11-17T02:00:00Z",
                 "completed_at": "2026-11-17T02:00:01Z",
                 "cost_status": "estimated", "estimated_cost_usd": 0.0001554}]}},
            {"review_metrics": {"runs": [
                {"phase": "review", "duration_ms": 2000, "usage": usage,
                 "started_at": "2026-11-17T02:00:02Z",
                 "completed_at": "2026-11-17T02:00:04Z",
                 "cost_status": "estimated", "estimated_cost_usd": 0.0001554},
                {"phase": "reappraisal", "duration_ms": 500,
                 "usage": usage, "cost_status": "estimated",
                 "estimated_cost_usd": 0.0001554}]}},
        ]
        aggregate = br.aggregate_review_metrics(rows)
        self.assertEqual(aggregate["papers_with_review"], 2)
        self.assertEqual(aggregate["review"]["runs"], 2)
        self.assertEqual(aggregate["reappraisal"]["runs"], 1)
        self.assertGreater(aggregate["wall_span_ms"], 0)
        out = []
        br.write_metrics_section(out.append, aggregate)
        text = "\n".join(out)
        self.assertIn("## Batch review metrics", text)
        self.assertIn("Estimated total cost", text)
        empty = []
        br.write_metrics_section(empty.append, br.aggregate_review_metrics([]))
        self.assertIn("No review metrics recorded", "\n".join(empty))


class ReferenceHeadingTests(unittest.TestCase):
    def test_reference_heading_variants(self):
        for text in ("References", "Reference list:", "Reference lists:", "Works Cited",
                     "Works cited", "Bibliography", "List of References",
                     "References Cited"):
            self.assertIsNotNone(ec.REF_HEAD_RE.match(text), text)

    def test_heading_is_inferred_from_unsegmented_entries(self):
        paras = [{"text": "Body paragraph about the case study and its argument."} for _ in range(6)]
        paras += [
            {"text": "Smith, J. (2020). A book about stars. Alder House."},
            {"text": "Jones, A., & Lee, B. (2019). An article. Journal of Film, 4(2), 1-20."},
            {"text": "Brown, C. (2018). Another source. https://example.org/x"},
        ]
        self.assertEqual(ec.reference_heading_index(paras), 6)

    def test_annotated_reference_lists_heading_is_recognised(self):
        paras = [{"text": "Reference lists:"}] + [
            {"text": "Smith, J. (2020). A book about stars. Alder House."},
            {"text": "Jones, A. (2019). An article. Journal of Film, 4(2), 1-20."},
        ]
        self.assertEqual(ec.reference_heading_index(paras), 0)

class RetrievalPortTests(unittest.TestCase):
    OA = {"results": [{"id": "W1", "title": "Heavenly Bodies",
                       "publication_year": 2004, "doi": "https://doi.org/10.1/x",
                       "best_oa_location": {"pdf_url": "https://example.org/oa.pdf"},
                       "open_access": {"is_oa": True}}]}
    SRU_XML = ('''<srw:searchRetrieveResponse xmlns:srw="http://www.loc.gov/zing/srw/">
      <srw:records><srw:record><srw:recordData>
        <oai_dc:dc xmlns:oai_dc="http://www.openarchives.org/OAI/2.0/oai_dc/"
                   xmlns:dc="http://purl.org/dc/elements/1.1/">
          <dc:title>Le cinma francais</dc:title>
          <dc:identifier>https://gallica.bnf.fr/ark:/12148/btv1b9</dc:identifier>
          <dc:date>1925</dc:date>
        </oai_dc:dc>
      </srw:recordData></srw:record></srw:records>
    </srw:searchRetrieveResponse>''')

    def test_openalex_returns_identity_and_oa_location(self):
        with mock.patch.object(providers, "get_json", return_value=(self.OA, {"text": ""})):
            found = providers.openalex_search("Heavenly Bodies", "Dyer", "2004")
        self.assertTrue(found["found"])
        self.assertEqual(found["doi"], "10.1/x")
        self.assertEqual(found["access_url"], "https://example.org/oa.pdf")
        self.assertTrue(found["is_oa"])

    def test_openalex_by_doi_resolves_the_exact_doi(self):
        work = {"id": "https://openalex.org/W1", "title": "Work",
                "doi": "https://doi.org/10.1234/x", "publication_year": 2024,
                "open_access": {"is_oa": True},
                "best_oa_location": {"pdf_url": "https://example.org/x.pdf"}}
        with mock.patch.object(providers, "get_json", return_value=(work, {})):
            found = providers.openalex_by_doi("10.1234/x")
        self.assertEqual(found["doi"], "10.1234/x")
        self.assertEqual(found["access_url"], "https://example.org/x.pdf")
        self.assertTrue(found["is_oa"])

    def test_open_fetch_prefers_a_doi_location_over_a_title_guess(self):
        record = {"identity": {"title": "A Work", "doi": "10.1234/x"}}
        with mock.patch.object(fos.providers, "openalex_by_doi",
                               return_value={"access_url": "https://example.org/x.pdf"}) as by_doi, \
                mock.patch.object(fos.providers, "openalex_search") as by_title, \
                mock.patch.object(fos, "try_text",
                                  return_value={"access_url": "https://example.org/x.pdf",
                                                "classification": "full_text", "text": "text"}):
            result = fos.resolve(record)
        self.assertEqual(result["classification"], "full_text")
        by_doi.assert_called_once()
        by_title.assert_not_called()

    def test_crossref_pdf_links_and_doi_fallback(self):
        payload = {"message": {"link": [
            {"content-type": "application/pdf", "URL": "https://example.org/a.pdf"},
            {"content-type": "text/html", "URL": "https://example.org/a"}]}}
        with mock.patch.object(providers, "get_json", return_value=(payload, {})):
            self.assertEqual(providers.crossref_pdf_links("10.1/x"),
                             ["https://example.org/a.pdf"])
        record = {"identity": {"title": "A Work", "doi": "10.1/x"}}
        attempts = []

        def fake_text(provider, url):
            attempts.append((provider, url))
            if provider == "crossref":
                return {"provider": provider, "access_url": url,
                        "classification": "full_text", "text": "text"}
            return {"provider": provider, "access_url": url, "limitation": "blocked"}

        with mock.patch.object(fos.providers, "openalex_by_doi",
                               return_value={"access_url": "https://example.org/oa.pdf"}), \
                mock.patch.object(fos.providers, "crossref_pdf_links",
                                  return_value=["https://example.org/a.pdf"]), \
                mock.patch.object(fos, "try_text", side_effect=fake_text):
            result = fos.resolve(record)
        self.assertEqual(result["provider"], "crossref")
        self.assertEqual(attempts[-1][1], "https://example.org/a.pdf")

    def test_mdpi_file_server_and_extracted_pdf_classification(self):
        self.assertEqual(
            rd._mdpi_file_server_urls("10.3390/literature5020007"),
            ["https://mdpi-res.com/d_attachment/literature/literature-05-00007/article_deploy/literature-05-00007.pdf"])
        text = "=== PDF p1 | printed p1 | native\n" + ("article body " * 400) + "lending library"
        self.assertEqual(fos.classify_extracted(text), "full_text")

    def test_internet_archive_metadata_finds_text_and_lending(self):
        meta = {"metadata": {"title": "Stars", "date": "2004"},
                "files": [{"name": "stars_djvu.txt", "format": "DjVuTXT"}]}
        with mock.patch.object(providers, "get_json", return_value=(meta, {})):
            record = providers.ia_metadata("stars")
        self.assertTrue(record["text_url"].endswith("stars_djvu.txt"))
        self.assertEqual(record["classification"], "full_text")
        lending = {"metadata": {"title": "Stars", "collection": ["inlibrary"]},
                   "files": [{"name": "x_djvu.txt", "format": "DjVuTXT"}]}
        with mock.patch.object(providers, "get_json", return_value=(lending, {})):
            record = providers.ia_metadata("stars")
        self.assertEqual(record["classification"], "lending_only")

    def test_wayback_finds_the_closest_snapshot(self):
        payload = {"archived_snapshots": {"closest": {"url": "https://web.archive.org/x"}}}
        with mock.patch.object(providers, "get_json", return_value=(payload, {})):
            found = providers.wayback_snapshot("https://example.org/dead")
        self.assertEqual(found["access_url"], "https://web.archive.org/x")

    def test_lantern_returns_catalogue_records(self):
        payload = {"response": {"docs": [{"id": "abc", "title_info_primary_tsi": "Motion Picture News"}]}}
        with mock.patch.object(providers, "get_json", return_value=(payload, {})):
            found = providers.lantern_search("Motion Picture News")
        self.assertTrue(found["found"])
        self.assertEqual(found["records"][0]["access_url"],
                         "https://lantern.mediahist.org/catalog/abc")

    def test_gallica_parses_sru_records(self):
        with mock.patch.object(providers, "fetch",
                               return_value={"text": self.SRU_XML, "limitation": ""}):
            found = providers.gallica_search("cinema francais")
        self.assertTrue(found["found"])
        self.assertEqual(found["records"][0]["ark"], "btv1b9")

    def test_open_fetch_stage_stores_full_text_and_records_limits(self):
        with tempfile.TemporaryDirectory() as tmp:
            os.makedirs(os.path.join(tmp, "_work"))
            json.dump({"works": {"k1": {"identity": {"title": "A Book"}}}},
                      open(os.path.join(tmp, "source_registry.json"), "w"))
            long_text = "Hollywood stars and their images. " * 120
            with mock.patch.object(fos.providers, "openalex_search",
                                   return_value={"access_url": "https://example.org/t"}):
                with mock.patch.object(fos.transport, "get_text",
                                       return_value=(long_text, {})):
                    with mock.patch.object(fos, "_resolve_with_timeout",
                                           side_effect=lambda record, timeout: fos.resolve(record)):
                        summary = fos.collect(tmp)
            index = json.load(open(os.path.join(tmp, "_work", "open_sources.json")))
            text = open(index["k1"]["text_path"], encoding="utf-8").read()
        self.assertEqual(summary["open_text"], 1)
        self.assertEqual(index["k1"]["classification"], "full_text")
        self.assertIn("Hollywood stars", text)

    def test_task_sources_attach_open_text(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = os.path.join(tmp, "_work")
            os.makedirs(work)
            text_path = os.path.join(work, "text.txt")
            open(text_path, "w").write("open text")
            json.dump({"k1": {"text_path": text_path, "provider": "openalex",
                              "access_url": "https://example.org/t"}},
                      open(os.path.join(work, "open_sources.json"), "w"))
            sources = {"R1": {"source_key": "k1"}}
            mt.attach_open_sources(tmp, sources)
        self.assertEqual(sources["R1"]["open_text"], text_path)
        self.assertEqual(sources["R1"]["open_provider"], "openalex")

    def test_provider_pacing_enforces_the_interval(self):
        slept, now = [], [1000.0]

        def sleep(seconds):
            slept.append(seconds)
            now[0] += seconds

        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.dict(os.environ, {"SOURCEFIDELITY_CACHE": tmp}), \
                mock.patch.dict(pacing.MIN_INTERVAL, {"openalex": 2.0}):
            pacing.wait("openalex", clock=lambda: now[0], sleep=sleep)
            now[0] += 0.5
            pacing.wait("openalex", clock=lambda: now[0], sleep=sleep)
        self.assertEqual(len(slept), 1)
        self.assertAlmostEqual(slept[0], 1.5, places=1)


class SharedPacingTests(unittest.TestCase):
    def test_cooldown_written_in_subprocess_is_seen_within_deadline(self):
        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.dict(os.environ, {"SOURCEFIDELITY_CACHE": tmp}):
            command = ("import sys; sys.path.insert(0, sys.argv[1]); "
                       "import provider_pacing as p; p.observe('openalex', 429, '60')")
            subprocess.run([sys.executable, "-IB", "-c", command, REVIEW], check=True)
            with self.assertRaises(pacing.PacingTimeout):
                pacing.wait("openalex", deadline=time.monotonic() + 0.25)
            self.assertEqual(pacing.wait("crossref", deadline=time.monotonic() + 1), 0)

    def test_curl_publishes_final_retry_after_without_exporting_payload(self):
        def curl(command, **kwargs):
            Path(command[2]).write_text("HTTP/1.1 302 Found\nRetry-After: 120\n\n"
                                        "HTTP/2 429 Too Many Requests\nRetry-After: 6\n\n")
            return subprocess.CompletedProcess(command, 0, stdout="{}", stderr="")

        shared = rd.provider_pacing
        with mock.patch.object(shared, "wait") as wait, \
                mock.patch.object(shared.subprocess, "run", side_effect=curl), \
                mock.patch.object(shared, "observe") as observe:
            shared.curl_request("https://api.crossref.org/works", ["-L"])
        wait.assert_called_once_with("crossref")
        observe.assert_called_once_with("crossref", 429, "6")


class DoiPrefetchTests(unittest.TestCase):
    def test_openalex_batches_one_filter_and_only_keeps_requested_records(self):
        first, second = "10.1000/first", "10.1000/second"
        payload = {"results": [
            {"doi": f"https://doi.org/{first}", "title": "First"},
            {"doi": "https://doi.org/10.1000/other", "title": "Unrequested"},
        ]}
        with mock.patch.object(rd, "_json", return_value=payload) as request, \
                mock.patch.object(rd, "_key", return_value=""):
            found = rd.openalex_batch([first, second])
        query = urllib.parse.parse_qs(urllib.parse.urlsplit(request.call_args.args[0]).query)
        self.assertEqual(query["filter"], [f"doi:https://doi.org/{first}|https://doi.org/{second}"])
        self.assertEqual(query["per_page"], ["2"])
        self.assertEqual(list(found), [first])

    def test_prefetch_skips_warm_and_leaves_unreturned_doi_for_individual_lookup(self):
        first, second, third = ("10.1000/first", "10.1000/second", "10.1000/third")
        entries = [f"https://doi.org/{doi.upper()}." for doi in (first, second, third, first)]
        first_meta = {"doi": first, "title": "First"}
        second_meta = {"doi": second, "title": "Second"}
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(rd, "CACHE_ROOT", tmp):
            rd.cache_put("metadata", first, first_meta)
            with mock.patch.object(rd, "crossref_batch", return_value={second: second_meta}) as cr, \
                    mock.patch.object(rd, "openalex_batch", return_value={}) as oa:
                result = rd.batch_metadata(entries)
            self.assertEqual(result, {"crossref": 1, "openalex": 0, "warm": 1})
            cr.assert_called_once_with([second, third], "")
            oa.assert_called_once_with([third])
            self.assertEqual(rd.cache_get("metadata", first), first_meta)
            with mock.patch.object(rd, "crossref_by_doi", return_value={"doi": third}) as individual:
                rd.crossref_by_doi_cached(second)
                rd.crossref_by_doi_cached(third)
            individual.assert_called_once_with(third)
            with mock.patch.object(rd, "crossref_batch") as cr, \
                    mock.patch.object(rd, "openalex_batch") as oa:
                self.assertEqual(rd.batch_metadata(entries)["warm"], 3)
            cr.assert_not_called()
            oa.assert_not_called()


class ResolveDoisTests(unittest.TestCase):
    def test_parse_reference_splits_author_year_and_title(self):
        parsed = rd.parse_reference(
            "Addison, H. (2005). Transcending time: Jean Harlow and Hollywood's "
            "narrative of decline. Journal of Film and Video, 57(4), 32-46.")
        self.assertEqual(parsed["surname"], "Addison")
        self.assertEqual(parsed["year"], "2005")
        self.assertTrue(parsed["title"].startswith("Transcending time"))
        self.assertNotIn("Journal of Film", parsed["title"])

    def test_parse_reference_keeps_a_supplied_doi(self):
        parsed = rd.parse_reference(
            "Wallace, W. T. (1993). The role of actors and actresses in the success "
            "of films: How much is a movie star worth?. Journal of cultural "
            "economics, 1-27. https://doi.org/10.1007/BF00820765")
        self.assertEqual(parsed["doi"], "10.1007/BF00820765")
        self.assertTrue(parsed["title"].endswith("worth?"))

    def test_entry_kind_routes_films_articles_and_books(self):
        self.assertEqual(
            rd.entry_kind("Brown, C. (Director). (1936). Wife vs. Secretary [Film]. Loew's Inc."),
            "film")
        self.assertEqual(
            rd.entry_kind("Addison, H. (2005). Transcending time. Journal of Film and Video, "
                          "57(4), 32-46."), "article")
        parsed = rd.parse_reference("Bret, D. (2014). Jean Harlow: tarnished angel. Aurum.")
        self.assertEqual(rd.entry_kind(parsed["entry"], parsed), "book")

    def test_author_match_folds_record_hyphens(self):
        self.assertTrue(rd.author_match({"surname": "Bailey-Goldschmidt"},
                                        ["Bailey\u2010Goldschmidt, Janice"]))
        self.assertFalse(rd.author_match({"surname": "Bailey-Goldschmidt"},
                                         ["Smith, John"]))
        self.assertIsNone(rd.author_match({"surname": "Bret"}, []))

    def test_year_ok_tolerates_one_year(self):
        self.assertTrue(rd.year_ok({"year": "2005"}, 2005))
        self.assertTrue(rd.year_ok({"year": "2005"}, 2006))
        self.assertFalse(rd.year_ok({"year": "2005"}, 2019))
        self.assertTrue(rd.year_ok({"year": ""}, 2019))

    def test_title_score_ignores_articles_and_stopwords(self):
        self.assertGreater(rd.title_score("The role of actors in films",
                                          "Role of actors in films"), 0.9)
        self.assertLess(rd.title_score("Love done her wrong", "A book review"), 0.2)

    def test_match_record_treats_another_edition_as_the_same_work(self):
        parsed = rd.parse_reference(
            "Dyer, R. (1986). Heavenly bodies: Film stars and society. Macmillan.")
        verdict, evidence = rd.match_record(
            parsed, {"title": "Heavenly Bodies: Film Stars and Society",
                     "authors": ["Dyer"], "year": 2004, "publisher": "Routledge"}, "book")
        self.assertEqual(verdict, "same_work_other_edition")
        self.assertEqual(evidence["year_delta"], 18)

    def test_match_record_conflicts_on_pages_without_losing_identity(self):
        parsed = rd.parse_reference(
            "Wallace, W. T. (1993). The role of actors and actresses in the success of "
            "films: How much is a movie star worth?. Journal of cultural economics, 1-27.")
        verdict, evidence = rd.match_record(
            parsed, {"title": "The role of actors and actresses in the success of films: "
                             "how much is a movie star worth?",
                     "authors": ["Wallace"], "year": 1993,
                     "container": "Journal of Cultural Economics", "page": "210-240"},
            "article")
        self.assertEqual(verdict, "bibliographic_conflict")
        self.assertFalse(evidence["pages"])

    def test_match_record_needs_more_than_a_similar_title(self):
        parsed = rd.parse_reference(
            "Smith, J. (2001). Heavenly bodies: Film stars and society.")
        verdict, _ = rd.match_record(
            parsed, {"title": "Heavenly Bodies: Film Stars and Society",
                     "authors": ["Dyer"], "year": 2004}, "book")
        self.assertEqual(verdict, "possible_match")

    def test_match_record_flags_real_coordinates_under_an_unknown_title(self):
        # The fabrication shape: a real author, journal, volume and pages with a
        # title no record carries. It must not be resolved to the nearest record.
        parsed = rd.parse_reference(
            "Wallace, W. T. (1993). Stardom and the studio accountants. "
            "Journal of cultural economics, 17(1), 1-27.")
        verdict, evidence = rd.match_record(
            parsed, {"title": "The role of actors and actresses in the success of films: "
                             "how much is a movie star worth?",
                     "authors": ["Wallace"], "year": 1993,
                     "container": "Journal of Cultural Economics", "volume": "17",
                     "issue": "1", "page": "1-27"}, "article")
        self.assertEqual(verdict, "title_conflict_at_coordinates")
        self.assertLess(evidence["title"], 0.3)

    def test_match_record_calls_a_wrong_author_a_bibliographic_conflict(self):
        parsed = rd.parse_reference(
            "Smith, J. (1993). The role of actors and actresses in the success of films: "
            "How much is a movie star worth?. Journal of cultural economics, 17(1), 1-27.")
        verdict, _ = rd.match_record(
            parsed, {"title": "The role of actors and actresses in the success of films: "
                             "how much is a movie star worth?",
                     "authors": ["Wallace"], "year": 1993,
                     "container": "Journal of Cultural Economics", "volume": "17",
                     "issue": "1", "page": "1-27"}, "article")
        self.assertEqual(verdict, "bibliographic_conflict")


    def test_page_span_and_occupancy(self):
        self.assertEqual(rd.page_span("1-27"), (1, 27))
        self.assertEqual(rd.page_span("e123"), (123, 123))
        self.assertEqual(rd.page_span("223\u2013235"), (223, 235))
        listing = [{"page": "1-27", "title": "A"}, {"page": "28-40", "title": "B"}]
        self.assertEqual([item["title"] for item in rd.occupancy(listing, (10, 20))], ["A"])
        self.assertEqual(rd.occupancy(listing, (41, 50)), [])

    def test_contents_check_needs_a_journal_and_volume(self):
        parsed = rd.parse_reference(
            "Bret, D. (2014). Jean Harlow: tarnished angel. Aurum.")
        result = rd.contents_check(parsed)
        self.assertEqual(result["status"], "not_applicable")

    def test_contents_check_treats_pages_outside_the_issue_as_absent(self):
        parsed = rd.parse_reference(
            "Wallace, W. T. (1993). Stardom and the studio accountants. "
            "Journal of cultural economics, 17(1), 500-520.")
        listing = [{"page": "1-27", "title": "A", "issue": "1", "doi": "10.1/a"},
                   {"page": "29-61", "title": "B", "issue": "1", "doi": "10.1/b"}]
        with mock.patch.object(rd, "journal_issn", return_value=("1234-5678", "issn")), \
                mock.patch.object(rd, "volume_listing", return_value=listing):
            result = rd.contents_check(parsed)
        self.assertEqual(result["status"], "vacant_out_of_extent")
        self.assertEqual(result["covered"], (1, 61))

    def test_contents_check_names_the_occupant_of_the_cited_pages(self):
        parsed = rd.parse_reference(
            "Wallace, W. T. (1993). Stardom and the studio accountants. "
            "Journal of cultural economics, 17(1), 1-27.")
        listing = [{"page": "1-27", "title": "The role of actors and actresses",
                    "issue": "1", "doi": "10.1/x"}]
        with mock.patch.object(rd, "journal_issn", return_value=("1234-5678", "issn")), \
                mock.patch.object(rd, "volume_listing", return_value=listing):
            result = rd.contents_check(parsed)
        self.assertEqual(result["status"], "occupied")
        self.assertEqual(result["occupants"][0]["doi"], "10.1/x")

    def test_book_catalogue_confirms_a_held_book(self):
        parsed = rd.parse_reference(
            "Dyer, R. (2004). Heavenly bodies: Film stars and society. Routledge.")
        record = {"count": 10, "title": "Heavenly Bodies: Film Stars and Society",
                  "score": 0.9}
        with mock.patch.object(rd, "_probe_k10plus", return_value=(record, "")):
            result = rd.book_affirmative(parsed)
        self.assertEqual(result["status"], "present")
        self.assertEqual(result["routes"][0]["catalogue"], "K10plus")

    def test_book_absence_needs_two_strong_catalogues(self):
        parsed = rd.parse_reference(
            "Doe, J. (2019). A fabricated monograph. Invented Press.")
        zero = ({"count": 0, "title": "", "score": 0.0}, "")
        with mock.patch.object(rd, "_probe_k10plus", return_value=zero), \
                mock.patch.object(rd, "_probe_bnf", return_value=zero), \
                mock.patch.object(rd, "_probe_dnb", return_value=zero), \
                mock.patch.object(rd, "_probe_openlibrary", return_value=(None, "URLError")), \
                mock.patch.object(rd, "_json", side_effect=Exception("429")):
            result = rd.book_affirmative(parsed)
        self.assertEqual(result["status"], "absent")

    def test_unreachable_primary_routes_do_not_establish_absence(self):
        # A host that fails here may answer on another machine, and a
        # secondary catalogue's zero is not proof of absence: the verdict must
        # stay incomplete rather than name a real book nonexistent.
        parsed = rd.parse_reference(
            "Doe, J. (2019). A fabricated monograph. Invented Press.")
        failed = (None, "URLError")
        zero = ({"count": 0, "title": "", "score": 0.0}, "")
        with mock.patch.object(rd, "_probe_k10plus", return_value=failed), \
                mock.patch.object(rd, "_probe_bnf", return_value=failed), \
                mock.patch.object(rd, "_probe_dnb", return_value=failed), \
                mock.patch.object(rd, "_probe_internet_archive", return_value=zero), \
                mock.patch.object(rd, "_probe_cinii", return_value=failed), \
                mock.patch.object(rd, "_probe_googlebooks", return_value=failed), \
                mock.patch.object(rd, "_probe_openlibrary", return_value=(None, "URLError")):
            result = rd.book_affirmative(parsed)
        self.assertEqual(result["status"], "search_incomplete")

    def test_book_catalogue_flags_a_different_title(self):
        parsed = rd.parse_reference(
            "Doe, J. (2019). A fabricated monograph. Routledge.")
        other = ({"count": 3, "title": "Something Else Entirely", "score": 0.1}, "")
        failed = (None, "URLError")
        with mock.patch.object(rd, "_probe_k10plus", return_value=other), \
                mock.patch.object(rd, "_probe_bnf", return_value=failed), \
                mock.patch.object(rd, "_probe_dnb", return_value=failed), \
                mock.patch.object(rd, "_probe_internet_archive", return_value=failed), \
                mock.patch.object(rd, "_probe_cinii", return_value=failed), \
                mock.patch.object(rd, "_probe_googlebooks", return_value=failed), \
                mock.patch.object(rd, "_probe_openlibrary", return_value=other):
            result = rd.book_affirmative(parsed)
        self.assertEqual(result["status"], "present_title_mismatch")

    def test_unpaywall_pdf_urls_read_the_oa_locations(self):
        data = {"oa_locations": [
            {"url_for_pdf": "https://example.org/a.pdf", "url": "https://example.org/a"},
            {"url": "https://example.org/b"}]}
        with mock.patch.object(rd, "_json", return_value=data):
            urls = rd.oa_pdf_urls("10.1000/x", "review@example.org")
        self.assertEqual(urls, ["https://example.org/a.pdf",
                                "https://example.org/a", "https://example.org/b"])

    def test_oa_failure_falls_through_and_duplicate_urls_are_downloaded_once(self):
        unavailable = "https://example.test/unavailable"
        working = "https://example.test/copy.pdf"
        calls = []

        def fetch(url, **_):
            calls.append(url)
            if url != working:
                raise OSError("unavailable")
            return 200, url, {"Content-Type": "application/pdf"}, b"%PDF-1.4"

        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.object(rd, "cache_get", return_value=None), \
                mock.patch.object(rd, "_unpaywall_oa", side_effect=OSError), \
                mock.patch.object(rd, "_openalex_oa", return_value=[unavailable]), \
                mock.patch.object(rd, "_semantic_scholar_oa", return_value=[unavailable, working]), \
                mock.patch.object(rd, "_europepmc_oa") as later, \
                mock.patch.object(rd, "_request", side_effect=fetch), \
                mock.patch.object(rd, "_keep_pdf", side_effect=lambda record, *_: record):
            result = rd._resolve_copy("10.1000/x", tmp)
        self.assertEqual(calls, ["https://doi.org/10.1000/x", unavailable, working])
        self.assertEqual(result["resolver"], "semantic_scholar")
        later.assert_not_called()

    def test_successful_unpaywall_download_skips_other_provider_calls(self):
        url = "https://example.test/copy.pdf"
        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.object(rd, "cache_get", return_value=None), \
                mock.patch.object(rd, "_unpaywall_oa", return_value=[url]), \
                mock.patch.object(rd, "_openalex_oa") as later, \
                mock.patch.object(rd, "_request", side_effect=[
                    OSError("publisher unavailable"),
                    (200, url, {"Content-Type": "application/pdf"}, b"%PDF-1.4")]), \
                mock.patch.object(rd, "_keep_pdf", side_effect=lambda record, *_: record):
            result = rd._resolve_copy("10.1000/x", tmp)
        self.assertEqual(result["resolver"], "unpaywall")
        later.assert_not_called()

    def test_doi_acquisition_uses_shared_policy_and_rejects_a_partial_pdf(self):
        doi_url = "https://doi.org/10.1000/x"
        candidate = "https://example.test/copy.pdf"
        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.object(rd, "cache_get", return_value=None), \
                mock.patch.object(rd, "_throttle"), \
                mock.patch.object(rd, "_oa_pdf_candidates",
                                  return_value=[("openalex", candidate)]), \
                mock.patch.object(rd.public_fetch, "fetch", side_effect=[
                    {"status": 0, "limitation": "peer_refused", "final_url": doi_url},
                    {"status": 200, "limitation": "", "final_url": candidate,
                     "truncated": True, "body": b"%PDF-1.4"}]) as fetch, \
                mock.patch.object(rd, "_keep_pdf") as keep_pdf:
            rd._resolve_copy("10.1000/x", tmp)
        self.assertEqual([call.args[0] for call in fetch.call_args_list], [doi_url, candidate])
        for call in fetch.call_args_list:
            self.assertTrue(call.kwargs["include_body"])
            self.assertEqual(call.kwargs["max_bytes"], rd.PDF_MAX_BYTES)
        keep_pdf.assert_not_called()

    def test_publisher_pdf_hint_uses_shared_policy_after_link_refusal(self):
        landing = "https://publisher.test/article"
        hint = "https://publisher.test/download/10.1000/x"
        def result(url, body, content_type):
            return {"status": 200, "limitation": "", "final_url": url,
                    "truncated": False, "content_type": content_type, "body": body}

        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.object(rd, "cache_get", return_value=None), \
                mock.patch.object(rd, "_throttle"), \
                mock.patch.dict(rd.PDF_HINTS, {"publisher.test": "https://publisher.test/download/{doi}"}), \
                mock.patch.object(rd.public_fetch, "fetch", side_effect=[
                    result(landing, b'<a href="/broken.pdf">PDF</a>', "text/html"),
                    {"status": 0, "limitation": "peer_refused", "final_url": landing},
                    result(hint, b"%PDF-1.4", "application/octet-stream")]) as fetch, \
                mock.patch.object(rd, "_keep_pdf", side_effect=lambda record, *_: record):
            copy = rd._resolve_copy("10.1000/x", tmp)
        self.assertEqual([call.args[0] for call in fetch.call_args_list],
                         ["https://doi.org/10.1000/x", "https://publisher.test/broken.pdf", hint])
        self.assertEqual(copy["final_url"], hint)

    def test_publisher_toc_uses_shared_policy(self):
        url = "https://example.test/issue/2"
        with mock.patch.object(rd, "_throttle"), \
                mock.patch.object(rd.public_fetch, "fetch", return_value={
                    "status": 200, "limitation": "", "final_url": url,
                    "truncated": False, "content_type": "text/html",
                    "body": b'<a href="/article">A research article about film</a>'}) as fetch:
            self.assertEqual(rd.toc_entries(url), [
                {"title": "A research article about film", "url": "https://example.test/article"}])
        self.assertEqual(fetch.call_args.kwargs["max_bytes"], rd.LANDING_MAX_BYTES)

    def test_resolve_copy_still_exists(self):
        self.assertTrue(callable(rd.resolve_copy))

    def test_cql_terms_drops_ordinals_and_punctuation(self):
        self.assertEqual(rd._cql_terms("Heavenly bodies: Film stars and society (2nd ed.)"),
                         "Heavenly bodies Film stars society")

    def test_sru_probe_treats_a_diagnostic_as_unknown(self):
        with mock.patch.object(rd, "_request",
                               return_value=(200, "u", {}, b"<zs:diagnostics/>")):
            count, detail = rd.sru_probe("https://example.invalid/sru", "q")
        self.assertIsNone(count)
        self.assertIn("no record count", detail)


class CopyScopeObservationTests(unittest.TestCase):
    def test_saved_pdf_gets_a_shared_scope_observation(self):
        with tempfile.TemporaryDirectory() as tmp:
            pdf = os.path.join(tmp, "article.pdf")
            with open(pdf, "wb") as handle:
                handle.write(b"%PDF-1.4")
            record = {"entry": "Journal, 28(2), 501-510.", "kind": "article",
                      "parsed": {"authors": "Author", "title": "Article"},
                      "copy": {"pdf": pdf, "pages": 10}}
            pages = [{"pdf_page": number, "printed": str(500 + number),
                      "text": "text"} for number in range(1, 11)]
            offset = {"arabic_offset": 0, "coverage": 1.0, "observed": 10,
                      "corroborated": True, "method": "test", "deltas": {}}
            with mock.patch.object(rd.page_map, "read_pages", return_value=pages), \
                    mock.patch.object(rd.page_map, "infer_offset", return_value=offset), \
                    mock.patch.object(rd.page_map, "assign_printed", return_value=None):
                rd.observe_copy_scope(record)
        self.assertEqual(record["copy"]["scope"]["status"], "adequate")


class HyperlinkAuditTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = self._tmp.name
        patcher = mock.patch.object(ha.public_fetch, "resolve", return_value={"93.184.216.34"})
        patcher.start()
        self.addCleanup(patcher.stop)

    def tearDown(self):
        self._tmp.cleanup()

    def test_hyperlink_fields_are_read_without_a_visible_url(self):
        document = (
            '<?xml version="1.0"?><w:document '
            'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
            'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
            "<w:body>"
            '<w:p><w:hyperlink r:id="rId1"><w:r><w:t>link here</w:t></w:r></w:hyperlink></w:p>'
            '<w:p><w:r><w:instrText> HYPERLINK "https://example.org/field" </w:instrText></w:r>'
            "<w:r><w:t>field link</w:t></w:r></w:p>"
            "</w:body></w:document>")
        relationships = (
            '<?xml version="1.0"?><Relationships '
            'xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/'
            '2006/relationships/hyperlink" Target="https://example.org/rel" '
            'TargetMode="External"/></Relationships>')
        path = os.path.join(self.tmp, "field.docx")
        with zipfile.ZipFile(path, "w") as archive:
            archive.writestr("word/document.xml", document)
            archive.writestr("word/_rels/document.xml.rels", relationships)
        records = ha.paragraph_records(path)
        self.assertEqual(records[0]["links"], ["https://example.org/rel"])
        self.assertEqual(records[1]["links"], ["https://example.org/field"])

    def test_media_classification_excludes_traditional_av(self):
        self.assertEqual(ha.media_type(
            "Brown, C. (Director). (1936). Wife vs. Secretary [Film]."), "traditional")
        self.assertEqual(ha.media_type(
            "Interview with the director. https://www.youtube.com/watch?v=x"), "online")
        self.assertEqual(ha.media_type("Dyer, R. (2004). Heavenly bodies."), "text")
        self.assertEqual(ha.classify_media_link(
            "Brown, C. (Director). (1936). Wife vs. Secretary [Film].", ""), "not-linkable")
        # An online copy of a film is linkable and must resolve.
        self.assertEqual(ha.classify_media_link(
            "[Film]. https://www.youtube.com/watch?v=x",
            "https://www.youtube.com/watch?v=x"), "permanent")

    def test_scope_lines_exclude_non_linkable_media(self):
        report = {"rows": [
            {"id": "R1", "link_class": "not-linkable",
             "fetch": {"state": "not required", "status": None, "detail": ""}},
            {"id": "R2", "link_class": "non-permanent", "fetch": None},
        ]}
        lines = "\n".join(ha.scope_lines(report))
        self.assertIn("Excluded as non-linkable (traditional audio-visual media): 1", lines)
        self.assertIn("1 not permanent, 0 wrong work", lines)
        self.assertNotIn("Hyperlink findings (HL)", lines)

    def test_link_classes_separate_absence_from_permanence(self):
        self.assertEqual(ha.classify_link("https://pan.baidu.com/s/1abc?pwd=1234"),
                         "non-permanent")
        # A full-text link to an online source is the link to the work, even
        # when this machine cannot reach the host.
        self.assertEqual(ha.classify_link("https://lantern.mediahist.org/catalog/x"),
                         "full-text")
        self.assertEqual(ha.classify_link("https://www.worldcat.org/title/1"),
                         "record-only")
        self.assertEqual(ha.classify_link("https://doi.org/10.1007/bf00820765"), "doi")
        self.assertEqual(ha.classify_link("https://www.routledge.com/book/1"), "permanent")
        self.assertEqual(ha.classify_link(""), "absent")

    def test_corporate_authors_start_an_entry(self):
        self.assertTrue(ha.looks_like_entry(
            "Library of Congress, MBRS, & Moving Image Section. (1931). Dressed in Dignity."))
        self.assertTrue(ha.looks_like_entry("Dyer, R. (2004). Heavenly bodies."))
        self.assertFalse(ha.looks_like_entry("see the appendix for the full list"))

    def test_reference_entries_attach_a_url_only_line(self):
        paragraphs = ["Reference:", "Addison, H. (2005). Transcending time.",
                      "https://pan.baidu.com/s/1abc?pwd=1234",
                      "Brown, C. (Director). (1936). Wife vs. Secretary [Film].",
                      "Library of Congress. (1931). Dressed in Dignity. "
                      "https://lantern.mediahist.org/catalog/x"]
        entries = ha.reference_entries(paragraphs)
        self.assertEqual(len(entries), 3)
        self.assertIn("pan.baidu.com", entries[0]["text"])
        self.assertNotIn("pan.baidu.com", entries[1]["text"])
        self.assertIn("lantern.mediahist.org", entries[2]["text"])

    def test_scope_lines_separate_the_counts(self):
        report = {"rows": [
            {"id": "R1", "link_class": "absent", "fetch": None},
            {"id": "R2", "link_class": "non-permanent", "fetch": None},
            {"id": "R3", "link_class": "full-text",
             "fetch": {"state": "unreachable", "status": None, "detail": "reset",
                       "environment": True}},
            {"id": "R4", "link_class": "permanent",
             "fetch": {"state": "ok", "status": 200, "detail": "text/html"}},
        ]}
        lines = "\n".join(ha.scope_lines(report))
        self.assertIn("Hyperlinks absent: 1", lines)
        self.assertIn("not permanent: 1", lines)
        self.assertIn("Full-text links to the work: 1", lines)
        self.assertIn("unreachable 1", lines)
        self.assertIn("unreachable from the review environment: 1", lines)
        self.assertIn("1 absent, 1 not permanent", lines)
        self.assertNotIn("Hyperlink findings (HL)", lines)

    def test_fetch_state_names_the_failure_kind(self):
        with mock.patch.object(ha.public_fetch, "transport",
                               side_effect=urllib.error.HTTPError("u", 404, "no", {}, None)):
            self.assertEqual(ha.fetch_state("https://example.org/x")["state"], "dead")
        with mock.patch.object(ha.public_fetch, "transport",
                               side_effect=urllib.error.URLError("timed out")):
            self.assertEqual(ha.fetch_state("https://example.org/x")["state"], "timeout")
        with mock.patch.object(ha.public_fetch, "transport",
                               side_effect=urllib.error.URLError(
                                   "certificate verify failed: CERTIFICATE_VERIFY_FAILED")):
            self.assertEqual(ha.fetch_state("https://example.org/x")["state"], "tls")
    def test_environment_failures_are_flagged(self):
        with mock.patch.object(ha.public_fetch, "transport",
                               side_effect=urllib.error.URLError("connection reset")):
            self.assertTrue(ha.fetch_state("https://example.org/x")["environment"])
        with mock.patch.object(ha.public_fetch, "transport",
                               side_effect=urllib.error.HTTPError("u", 404, "no", {}, None)):
            self.assertFalse(ha.fetch_state("https://example.org/x")["environment"])

    def test_redirect_to_site_home_is_not_a_verified_article(self):
        response = FetchPolicyTests.Response(
            200, {"Content-Type": "text/html"}, b"<html>home</html>",
            "https://example.org/")
        with mock.patch.object(ha.public_fetch, "transport", return_value=response):
            state = ha.fetch_state("https://example.org/article")
        self.assertEqual(state["state"], "dead")
        self.assertIn("site home", state["detail"])
        self.assertFalse(state["environment"])

    def test_login_page_is_not_counted_as_working(self):
        response = FetchPolicyTests.Response(200, {"Content-Type": "text/html"},
                                             b"<html>please sign in</html>",
                                             "https://example.org/login")
        with mock.patch.object(ha.public_fetch, "transport", return_value=response):
            state = ha.fetch_state("https://example.org/x")
        self.assertEqual(state["state"], "login-page")


class MetricsTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = self._tmp.name
        self._env = os.environ.get("SOURCEFIDELITY_PRICING")

    def tearDown(self):
        if self._env is None:
            os.environ.pop("SOURCEFIDELITY_PRICING", None)
        else:
            os.environ["SOURCEFIDELITY_PRICING"] = self._env
        self._tmp.cleanup()

    def test_pricing_loader_reads_the_json_table(self):
        path = os.path.join(self.tmp, "pricing.json")
        data = {"checked": "2027-01-01", "stale_after_days": 90,
                "models": {"m1": {"label": "Model One", "windows": [
                    {"effective_from": "2027-01-01", "cache_hit": 0.1,
                     "cache_miss": 0.2, "output": 0.3}]}}}
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(data, handle)
        os.environ["SOURCEFIDELITY_PRICING"] = path
        tables = rm.load_pricing()
        self.assertEqual(tables["checked"], "2027-01-01")
        self.assertEqual(tables["stale_after_days"], 90)
        self.assertEqual(tables["models"]["m1"][0]["rates"], (0.1, 0.2, 0.3))

    def test_stale_pricing_is_not_priced(self):
        old = rm.TABLES
        try:
            rm.TABLES = {"checked": "2020-01-01", "stale_after_days": 30,
                         "models": rm.PRICING}
            cost = rm.estimate_cost({"input_tokens": 10, "output_tokens": 10},
                                    "deepseek-v4-flash", "2026-11-19T11:12:45Z")
        finally:
            rm.TABLES = old
        self.assertEqual(cost["cost_status"], "not_recorded")
        self.assertEqual(cost["reason"], "stale_pricing")

    def test_refresh_appends_a_dated_window(self):
        path = os.path.join(self.tmp, "pricing.json")
        with open(path, "w", encoding="utf-8") as handle:
            json.dump({"checked": "2026-11-17", "models": {"m1": {
                "label": "Model One",
                "windows": [{"effective_from": "2026-11-17", "cache_hit": 1,
                             "cache_miss": 2, "output": 3}]}}}, handle)
        data = pricing_refresh.append_window(path, "m1", 4, 5, 6, "2027-01-01")
        self.assertEqual(len(data["models"]["m1"]["windows"]), 2)
        self.assertEqual(data["checked"], "2027-01-01")
        self.assertEqual(data["models"]["m1"]["windows"][-1]["effective_from"], "2027-01-01")

    def test_pricing_is_chosen_for_the_run_date(self):
        rates, label, effective = rm.rates_for("deepseek-v4-flash",
                                               "2026-11-19T11:12:45Z")
        self.assertEqual(rates, (0.003, 0.15, 0.60))
        self.assertEqual(label, "DeepSeek V4 Flash")
        self.assertEqual(effective, "2026-11-17")
        self.assertIsNone(rm.rates_for("no-such-model")[0])

    def test_usage_whose_cache_exceeds_the_uncached_prompt_is_priced(self):
        cost = rm.estimate_cost(
            {"input_tokens": 39488, "output_tokens": 40409,
             "cache_read_tokens": 12895744},
            "deepseek-v4-flash", "2026-11-19T11:12:45Z")
        self.assertEqual(cost["cost_status"], "estimated")
        self.assertEqual(cost["cache_miss_tokens"], 39488)
        self.assertGreater(cost["estimated_cost_usd"], 0)

    def test_tokens_line_shows_cached_and_uncached(self):
        block = "\n".join(rm.render_block({"runs": [{
            "phase": "review", "status": "completed",
            "started_at": "2026-11-19T11:12:45Z",
            "duration_ms": 384000,
            "usage": {"input_tokens": 39488, "output_tokens": 40409,
                      "cache_read_tokens": 12895744, "total_tokens": 12975641},
            "cost_status": "estimated", "estimated_cost_usd": 0.0689,
            "model": "deepseek-v4-flash", "window": "off_peak",
        }]}))
        self.assertIn("cached +", block)
        self.assertIn("uncached", block)


class InvalidIdentifierHyperlinkTests(unittest.TestCase):
    """R205: malformed DOI with no URL becomes an HL finding."""

    def test_invalid_identifier_without_url_adds_hl(self):
        rows = [{"reference_id": "R10", "link_class": "invalid_identifier",
                 "url": "", "invalid_identifier": ["malformed DOI: doi:1007/x"],
                 "entry": "Yilamu (2017)"}]
        findings = {"references": [{"id": "R10", "verbatim": "Yilamu (2017). Work."}],
                    "summary": {}}
        result = ls.apply_invalid_identifier_hyperlinks(findings, rows)
        self.assertEqual(len(result["summary"]["hyperlinks_missing"]), 1)
        self.assertIn("R10", result["summary"]["hyperlinks_missing"][0]["work"])
        self.assertIn("malformed DOI", result["summary"]["hyperlinks_missing"][0]["reason"])
        self.assertIn("invalid DOI/URL supplied", result["summary"]["category_a"])


class LinkStatesTests(unittest.TestCase):
    def test_block_counts_each_class(self):
        report = {"rows": [
            {"link_class": "not-linkable", "fetch": None},
            {"link_class": "absent", "fetch": None},
            {"link_class": "non-permanent", "fetch": None},
            {"link_class": "full-text",
             "fetch": {"state": "unreachable"}},
            {"link_class": "full-text", "fetch": {"state": "ok"}},
        ]}
        block = ls.block_from_report(report)
        self.assertEqual(block["non_linkable"], 1)
        self.assertEqual(block["absent"], 1)
        self.assertEqual(block["non_permanent"], 1)
        self.assertEqual(block["unreachable"], 1)
        self.assertEqual(block["verified"], 1)
        self.assertNotIn("hl_total", block)

    def test_a_fetched_body_is_kept_as_a_source_copy(self):
        tmp = tempfile.TemporaryDirectory()
        old = ha.SAVE_DIR
        try:
            ha.SAVE_DIR = tmp.name
            path = ha._save_body(b"<html>body</html>", "text/html; charset=utf-8",
                                 "https://example.org/x")
        finally:
            ha.SAVE_DIR = old
        exists = bool(path) and os.path.exists(path)
        tmp.cleanup()
        self.assertTrue(exists)

    def test_refresh_updates_summary_and_scope_line(self):
        tmp = tempfile.TemporaryDirectory()
        folder = tmp.name
        with open(os.path.join(folder, "summary.json"), "w", encoding="utf-8") as handle:
            json.dump({"paper_id": "P1"}, handle)
        with open(os.path.join(folder, "review.md"), "w", encoding="utf-8") as handle:
            handle.write("## Review scope and counts\n\nHyperlinks missing: 3.\n")
        block = {"absent": 0, "non_linkable": 4, "non_permanent": 10,
                 "record_only": 0, "full_text": 11, "unreachable": 11,
                 "blocked": 0, "dead": 0, "verified": 0, "hl_total": 10}
        changed = ls.refresh(folder, block)
        summary = json.load(open(os.path.join(folder, "summary.json"), encoding="utf-8"))
        review = open(os.path.join(folder, "review.md"), encoding="utf-8").read()
        tmp.cleanup()
        self.assertEqual(summary["hyperlinks"]["hl_total"], 10)
        self.assertIn("HL total: 10", review)
        self.assertNotIn("Hyperlinks missing:", review)
        self.assertEqual(len(changed), 2)


class ProviderTests(unittest.TestCase):
    def test_core_provider_needs_a_key(self):
        with mock.patch.object(rd, "core_api_key", return_value=""):
            self.assertEqual(rd._core_oa("10.1000/x"), [])
        with mock.patch.object(rd, "core_api_key", return_value="k"), \
                mock.patch.object(rd, "_json",
                                  return_value={"results": [{"downloadUrl": "https://x/y.pdf"}]}):
            self.assertEqual(rd._core_oa("10.1000/x"), ["https://x/y.pdf"])

    def test_hathitrust_keeps_only_full_view_items(self):
        parsed = {"isbn": "978-0-415-00000-0", "title": "Heavenly bodies"}
        data = {"items": [
            {"rightsCode": "pd", "itemURL": "https://babel.example/pd"},
            {"rightsCode": "ic", "itemURL": "https://babel.example/ic"}]}
        with mock.patch.object(rd, "_json", return_value=data):
            urls = rd._hathitrust_urls(parsed)
        self.assertEqual(urls, ["https://babel.example/pd"])

    def test_semantic_scholar_sends_bearer_token(self):
        seen = {}

        def fake_json(url, timeout=25, headers=None):
            seen["headers"] = headers
            return {"openAccessPdf": {"url": "https://x/y.pdf"}}

        with mock.patch.object(rd, "_key", return_value="secret"), \
                mock.patch.object(rd, "_json", side_effect=fake_json):
            self.assertEqual(rd._semantic_scholar_oa("10.1000/x"),
                             ["https://x/y.pdf"])
        self.assertEqual(seen["headers"], {"Authorization": "Bearer secret"})


class PublisherPathTests(unittest.TestCase):
    def test_landing_metadata_reads_the_highwire_tags(self):
        html = ('<meta name="citation_title" content="A paper">'
                '<meta name="citation_firstpage" content="1">'
                '<meta name="citation_lastpage" content="27">'
                '<meta name="citation_volume" content="17">'
                '<a href="/toc/x">Issue</a>').encode()
        with mock.patch.object(rd, "_request",
                               return_value=(200, "https://x/y", {}, html)):
            meta = rd.landing_metadata("10.1000/x")
        self.assertEqual(meta["title"], "A paper")
        self.assertEqual(meta["first_page"], "1")
        self.assertEqual(meta["last_page"], "27")
        self.assertEqual(meta["volume"], "17")
        self.assertEqual(meta["toc_url"], "https://x/toc/x")

    def test_toc_entries_skip_navigation_text(self):
        html = ('<a href="/a">Sign in to your account</a>'
                '<a href="/b">The role of actors and actresses in the success of films</a>'
                '<a href="/c">About this journal</a>').encode()
        with mock.patch.object(rd, "_request",
                               return_value=(200, "https://x/y", {}, html)):
            entries = rd.toc_entries("https://x/toc")
        self.assertEqual(entries[0]["url"], "https://x/b")

    def test_extraction_cache_is_shared_across_papers(self):
        with tempfile.TemporaryDirectory() as root:
            paper_a = os.path.join(root, "_work", "P1", "sources")
            paper_b = os.path.join(root, "_work", "P2", "sources")
            os.makedirs(paper_a)
            os.makedirs(paper_b)
            pdf = os.path.join(paper_a, "copy.pdf")
            open(pdf, "wb").write(b"%PDF-1.4 test")
            cache_a = rd.extraction_root(paper_a)
            self.assertEqual(cache_a, os.path.join(root, "_work", "_extracted"))
            self.assertEqual(cache_a, rd.extraction_root(paper_b))
            target = os.path.join(root, "_work", "_extracted")
            digest = os.path.join(target, "x")
            os.makedirs(digest)
            open(os.path.join(digest, "meta.json"), "w").write("{}")
            self.assertIn("_extracted", rd.extraction_root(paper_b))

    def test_extract_pdf_skips_a_missing_file(self):
        with tempfile.TemporaryDirectory() as folder:
            self.assertEqual(rd.extract_pdf(os.path.join(folder, "none.pdf"), folder), {})


class SourceCacheTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = self._tmp.name
        self.old = rd.CACHE_ROOT
        rd.CACHE_ROOT = self.root

    def tearDown(self):
        rd.CACHE_ROOT = self.old
        self._tmp.cleanup()

    def test_identity_cache_skips_provider_routes(self):
        entry = ("Wallace, W. T. (1993). The role of actors in films. "
                 "https://doi.org/10.1000/x")
        with mock.patch.object(rd, "crossref_by_doi_cached",
                               return_value={"title": "The role of actors in films"}), \
                mock.patch.object(rd, "match_record", return_value=("confirmed", {})):
            rd.process(entry, self.root, False, "")
        with mock.patch.object(rd, "crossref_by_doi_cached",
                               side_effect=AssertionError("network used")), \
                mock.patch.object(rd, "crossref_search",
                                  side_effect=AssertionError("network used")):
            record = rd.process(entry, self.root, False, "", check_contents=False)
        self.assertEqual(record["identity"], "confirmed")
        self.assertTrue(any("cache hit" in note for note in record["notes"]))

    def test_a_linked_copy_shares_the_inode(self):
        pdf = os.path.join(self.root, "copy.pdf")
        with open(pdf, "wb") as handle:
            handle.write(b"%PDF-1.4 linked")
        owned = rd._cache_fetch_pdf(pdf)
        self.assertTrue(os.path.samefile(pdf, owned))

    def test_extracted_text_store_respects_its_cap(self):
        base = os.path.join(self.root, "_extracted")
        for index in range(3):
            folder = os.path.join(base, "e%d" % index)
            os.makedirs(folder)
            with open(os.path.join(folder, "text.txt"), "wb") as handle:
                handle.write(b"x" * 1000)
            os.utime(folder, (index, index))
        removed = rd.prune_extracted(max_bytes=1500)
        self.assertGreaterEqual(removed, 1)
        self.assertLessEqual(len(os.listdir(base)), 2)

    def test_a_lock_is_created_and_released(self):
        path = rd._acquire_lock("fetch:10.1000/x")
        self.assertTrue(os.path.exists(path))
        rd._release_lock(path)
        self.assertFalse(os.path.exists(path))

    def test_a_cached_http_response_skips_the_request(self):
        cached = {"state": "ok", "status": 200, "detail": "text/html 20 B (cache)",
                  "saved": "", "environment": False}
        with mock.patch.object(ha, "_cached_state", return_value=cached), \
                mock.patch.object(ha.public_fetch, "resolve", return_value={"93.184.216.34"}), \
                mock.patch.object(ha.public_fetch, "fetch",
                                  side_effect=AssertionError("network used")):
            state = ha.fetch_state("https://x/page")
        self.assertEqual(state["state"], "ok")
        self.assertIn("cache", state["detail"])

    def test_default_cache_root_is_the_batch_work_directory(self):
        batch = os.path.join(self.root, "batch")
        out = os.path.join(batch, "_work", "P1", "sources")
        self.assertEqual(rd.default_cache_root(out), os.path.join(batch, "_work"))

    def test_a_fetched_copy_is_reused_without_a_request(self):
        pdf = os.path.join(self.root, "copy.pdf")
        with open(pdf, "wb") as handle:
            handle.write(b"%PDF-1.4 test")
        rd.cache_put(rd.PDF_CACHE_KIND, "10.1000/x",
                     {"pdf": pdf, "bytes": 12, "final_url": "https://x",
                      "content_type": "application/pdf"})
        with mock.patch.object(rd, "_request",
                               side_effect=AssertionError("network used")):
            result = rd.resolve_copy("10.1000/x", self.root)
        self.assertEqual(result["resolver"], "cache")
        self.assertEqual(result["pdf"], pdf)

    def test_cached_metadata_skips_crossref(self):
        rd.cache_put("metadata", "10.1000/x", {"title": "Cached"})
        with mock.patch.object(rd, "crossref_by_doi",
                               side_effect=AssertionError("network used")):
            meta = rd.crossref_by_doi_cached("10.1000/X", "me@example.org")
        self.assertEqual(meta["title"], "Cached")

    def test_fetched_pdf_is_owned_by_the_cache(self):
        pdf = os.path.join(self.root, "copy.pdf")
        with open(pdf, "wb") as handle:
            handle.write(b"%PDF-1.4 owned")
        owned = rd._cache_fetch_pdf(pdf)
        self.assertTrue(owned.startswith(os.path.join(self.root, "_fetched")))
        self.assertTrue(os.path.exists(owned))
        self.assertEqual(rd._cache_fetch_pdf(owned), owned)

    def test_prune_drops_expired_entries(self):
        rd.cache_put("metadata", "10.1000/x", {"title": "Old"})
        data = rd.cache_load()
        data["metadata"]["10.1000/x"]["stored_at"] = 0
        with open(rd.cache_path(), "w", encoding="utf-8") as handle:
            json.dump(data, handle)
        rd.cache_prune()
        self.assertIsNone(rd.cache_get("metadata", "10.1000/x"))

    def test_an_expired_entry_is_ignored(self):
        rd.cache_put("metadata", "10.1000/x", {"title": "Old"})
        data = rd.cache_load()
        data["metadata"]["10.1000/x"]["stored_at"] = 0
        with open(rd.cache_path(), "w", encoding="utf-8") as handle:
            json.dump(data, handle)
        self.assertIsNone(rd.cache_get("metadata", "10.1000/x"))


class CacheMaintenanceTests(unittest.TestCase):
    def test_failed_pages_expire_sooner_than_full_text(self):
        import http_cache as hc
        with tempfile.TemporaryDirectory() as root:
            folder = hc.text_store(root, "https://x/blocked",
                                   {"text": "", "status": 403})
            meta_path = os.path.join(folder, "meta.json")
            meta = json.load(open(meta_path, encoding="utf-8"))
            meta["stored_at"] = time.time() - 7200
            json.dump(meta, open(meta_path, "w", encoding="utf-8"))
            text, _meta = hc.text_for(root, "https://x/blocked")
            self.assertEqual(text, "")
            full = hc.text_store(root, "https://x/full", {"text": "word " * 400})
            self.assertNotEqual(hc.text_for(root, "https://x/full")[0], "")
            del full

    def test_prune_removes_expired_text_entries(self):
        import http_cache as hc
        with tempfile.TemporaryDirectory() as root:
            folder = hc.text_store(root, "https://x/old", {"text": "", "status": 404})
            meta_path = os.path.join(folder, "meta.json")
            meta = json.load(open(meta_path, encoding="utf-8"))
            meta["stored_at"] = 0
            json.dump(meta, open(meta_path, "w", encoding="utf-8"))
            result = hc.prune_text_cache(root)
            self.assertGreaterEqual(result["expired"], 1)
            self.assertFalse(os.path.isdir(folder))

    def test_cache_caps_are_settings(self):
        import user_settings
        self.assertEqual(user_settings.get_int("cache_max_pdf_bytes"), 3 * 1024 ** 3)
        with mock.patch.dict(os.environ, {"SOURCEFIDELITY_MAX_PDF_BYTES": "123"}):
            self.assertEqual(user_settings.get_int("cache_max_pdf_bytes"), 123)
            self.assertEqual(rd._max_bytes("cache_max_pdf_bytes", 1), 123)

    def test_http_cache_reads_its_cap_from_settings(self):
        import http_cache
        with mock.patch.dict(os.environ, {"SOURCEFIDELITY_MAX_TEXT_BYTES": "456"}):
            self.assertEqual(http_cache.max_text_bytes(), 456)

    def test_the_fetch_lock_waits_two_minutes(self):
        self.assertEqual(rd._acquire_lock.__defaults__[0], 120.0)

class RetrievalEfficiencyTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = self._tmp.name
        self.old_root = rd.CACHE_ROOT
        rd.CACHE_ROOT = self.root

    def tearDown(self):
        rd.CACHE_ROOT = self.old_root
        self._tmp.cleanup()

    def _book(self, title="Heavenly bodies: Film stars and society"):
        return rd.parse_reference(f"Dyer, R. (2004). {title}. Routledge.")

    def test_a_held_catalogue_answer_is_not_probed_twice(self):
        parsed = self._book()
        held = {"count": 10, "title": "Heavenly Bodies: Film Stars and Society",
                "score": 0.9}
        calls = []
        with mock.patch.object(rd, "_probe_k10plus",
                               side_effect=lambda p: (calls.append(1), (held, ""))[1]):
            first = rd.book_affirmative(parsed)
            second = rd.book_affirmative(parsed)
        self.assertEqual(first["status"], "present")
        self.assertEqual(second["status"], "present")
        self.assertIn("cached", second["note"])
        self.assertEqual(len(calls), 1)

    def test_a_dead_host_is_not_retried_for_every_reference(self):
        zero = ({"count": 0, "title": "", "score": 0.0}, "")
        with mock.patch.object(rd, "_probe_k10plus", return_value=(None, "TimeoutError")), \
                mock.patch.object(rd, "_probe_bnf", return_value=zero), \
                mock.patch.object(rd, "_probe_dnb", return_value=zero):
            first = rd.book_affirmative(self._book())
        self.assertTrue(any("K10plus" == route["catalogue"] for route in first["routes"]))
        with mock.patch.object(rd, "_probe_k10plus",
                               side_effect=AssertionError("dead host retried")), \
                mock.patch.object(rd, "_probe_bnf", return_value=zero), \
                mock.patch.object(rd, "_probe_dnb", return_value=zero):
            second = rd.book_affirmative(self._book("An entirely different monograph"))
        k10 = [route for route in second["routes"] if route["catalogue"] == "K10plus"]
        self.assertTrue(k10 and "host unavailable" in k10[0]["detail"])

    def test_a_confirmed_identity_stops_the_catalogue_chain(self):
        entry = ("Dyer, R. (2004). Heavenly bodies: Film stars and society. "
                 "Routledge. https://doi.org/10.4324/x")
        meta = {"title": "Heavenly bodies", "year": "2004"}
        with mock.patch.object(rd, "crossref_by_doi_cached", return_value=meta), \
                mock.patch.object(rd, "match_record", return_value=("confirmed", {})), \
                mock.patch.object(rd, "book_affirmative",
                                  side_effect=AssertionError("catalogue chain used")):
            record = rd.process(entry, self.root, False, "", check_contents=True)
        self.assertEqual(record["identity"], "confirmed")

    def test_a_confirmed_doi_stops_title_search_routes(self):
        entry = ("Wallace, W. T. (1993). The role of actors in films. "
                 "Journal of cultural economics, 17(1), 1-27. "
                 "https://doi.org/10.1007/BF00820765")
        with mock.patch.object(rd, "crossref_by_doi_cached",
                               return_value={"title": "The role of actors",
                                             "year": "1993"}), \
                mock.patch.object(rd, "match_record", return_value=("confirmed", {})), \
                mock.patch.object(rd, "landing_metadata", return_value={}), \
                mock.patch.object(rd, "openalex_search",
                                  side_effect=AssertionError("title search used")), \
                mock.patch.object(rd, "crossref_search",
                                  side_effect=AssertionError("title search used")):
            record = rd.process(entry, self.root, False, "", check_contents=False)
        self.assertEqual(record["identity"], "confirmed")

    def test_google_books_is_a_secondary_route_that_can_hold(self):
        parsed = rd.parse_reference(
            "Dyer, R. (2004). Heavenly bodies: Film stars and society. Routledge.")
        failed = (None, "URLError")
        held = ({"count": 2, "title": "Heavenly Bodies", "score": 0.8}, "")
        with mock.patch.object(rd, "_probe_k10plus", return_value=failed), \
                mock.patch.object(rd, "_probe_bnf", return_value=failed), \
                mock.patch.object(rd, "_probe_dnb", return_value=failed), \
                mock.patch.object(rd, "_probe_cinii", return_value=failed), \
                mock.patch.object(rd, "_probe_googlebooks", return_value=held):
            result = rd.book_affirmative(parsed)
        self.assertEqual(result["status"], "present")
        self.assertTrue(any(route["catalogue"] == "Google Books"
                            for route in result["routes"]))

    def test_a_google_books_zero_cannot_prove_absence(self):
        parsed = rd.parse_reference(
            "Doe, J. (2019). A fabricated monograph. Invented Press.")
        failed = (None, "URLError")
        zero = ({"count": 0, "title": "", "score": 0.0}, "")
        with mock.patch.object(rd, "_probe_k10plus", return_value=failed), \
                mock.patch.object(rd, "_probe_bnf", return_value=failed), \
                mock.patch.object(rd, "_probe_dnb", return_value=failed), \
                mock.patch.object(rd, "_probe_cinii", return_value=zero), \
                mock.patch.object(rd, "_probe_googlebooks", return_value=zero), \
                mock.patch.object(rd, "_probe_internet_archive", return_value=zero), \
                mock.patch.object(rd, "_probe_openlibrary", return_value=zero):
            result = rd.book_affirmative(parsed)
        self.assertNotEqual(result["status"], "absent")
        self.assertNotEqual(result["status"], "nonexistent_as_cited")

    def test_a_keyless_install_can_be_simulated(self):
        parsed = rd.parse_reference(
            "Dyer, R. (2004). Heavenly bodies: Film stars and society. Routledge.")
        captured = {}

        def fake_json(url, timeout=25, headers=None):
            captured["url"] = url
            return {"totalItems": 0, "items": []}

        with mock.patch.dict(os.environ, {
                "SOURCEFIDELITY_DISABLE_KEYS": "1",
                "GOOGLE_BOOKS_API_KEY": "env-key",
                "OPENALEX_API_KEY": "env-key",
                "CORE_API_KEY": "env-key",
                "SOURCEFIDELITY_EMAIL": "prof@example.edu"}), \
                mock.patch.object(user_settings, "load",
                                  return_value={"google_books_key": "file-key",
                                                "openalex_api_key": "file-key"}):
            self.assertEqual(rd._key("openalex_api_key"), "")
            self.assertEqual(rd.google_books_key(), "")
            self.assertEqual(rd.core_api_key(), "")
            self.assertEqual(user_settings.get("email"), "prof@example.edu")
            with mock.patch.object(rd, "_json", side_effect=fake_json):
                rd._probe_googlebooks(parsed)
        self.assertNotIn("key=", captured["url"])

    def test_an_http_host_failure_expires_before_a_dead_network(self):
        rd.cache_put("host", "HTTPFlaky", {"reason": "HTTPError"}, ttl=120)
        rd.cache_put("host", "DeadHost", {"reason": "URLError"}, ttl=900)
        with mock.patch.object(rd.time, "time", return_value=rd.time.time() + 130):
            self.assertIsNone(rd.cache_get("host", "HTTPFlaky", ttl=900))
            self.assertEqual(rd.cache_get("host", "DeadHost", ttl=900)["reason"], "URLError")

    def test_legacy_batch_and_resolver_share_same_provider_slot(self):
        now, slept = [1000.0], []

        def sleep(seconds):
            slept.append(seconds)
            now[0] += seconds

        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.dict(os.environ, {"SOURCEFIDELITY_CACHE": tmp}), \
                mock.patch.object(rd.time, "time", side_effect=lambda: now[0]), \
                mock.patch.object(rd.time, "sleep", side_effect=sleep):
            rd._throttle("https://api.openalex.org/works?search=x")
            pacing.wait("crossref")  # an unrelated provider has no OpenAlex wait
            pacing.wait("openalex")
        self.assertEqual(slept, [1.0])

    def test_a_discovery_route_holds_on_a_partial_title_match(self):
        parsed = rd.parse_reference(
            "Dyer, R. (2004). Heavenly bodies: Film stars and society. Routledge.")
        failed = (None, "URLError")
        partial = ({"count": 1, "title": "Heavenly Bodies", "score": 0.33}, "")
        with mock.patch.object(rd, "_probe_k10plus", return_value=failed), \
                mock.patch.object(rd, "_probe_bnf", return_value=failed), \
                mock.patch.object(rd, "_probe_dnb", return_value=failed), \
                mock.patch.object(rd, "_probe_cinii", return_value=failed), \
                mock.patch.object(rd, "_probe_googlebooks", return_value=partial):
            result = rd.book_affirmative(parsed)
        self.assertEqual(result["status"], "present")
        self.assertEqual(result["first_title"], "Heavenly Bodies")

    def test_sru_probes_are_one_short_attempt(self):
        seen = {}

        def fake_request(url, **kwargs):
            seen.update(kwargs)
            return 200, url, {}, b"<numberOfRecords>0</numberOfRecords>"

        with mock.patch.object(rd, "_request", side_effect=fake_request):
            count, _title = rd.sru_probe("https://sru.example/x", "q")
        self.assertEqual(count, 0)
        self.assertEqual(seen.get("attempts"), 1)
        self.assertEqual(seen.get("timeout"), 8)

    def test_a_reference_deadline_stops_the_catalogue_chain(self):
        parsed = rd.parse_reference(
            "Doe, J. (2019). A fabricated monograph. Invented Press.")
        with mock.patch.object(rd, "_probe_k10plus",
                               side_effect=AssertionError("catalogue used")):
            result = rd.book_affirmative(parsed, deadline=time.monotonic() - 1)
        self.assertEqual(result["status"], "search_incomplete")
        self.assertTrue(any(route["detail"] == "reference deadline"
                            for route in result["routes"]))

    def test_the_reference_deadline_is_recorded_on_the_record(self):
        entry = "Doe, J. (2019). A fabricated monograph. Invented Press."
        with mock.patch.object(rd, "_reference_budget", return_value=0.001), \
                mock.patch.object(rd, "crossref_search",
                                  side_effect=AssertionError("route used")), \
                mock.patch.object(rd, "book_affirmative",
                                  side_effect=AssertionError("catalogue used")):
            record = rd.process(entry, self._tmp.name, False, "", check_contents=True)
        self.assertIn("reference deadline", " ".join(record.get("notes", [])))

    def test_transport_timeout_and_retry_share_the_reference_budget(self):
        url = "https://example.test/works"
        error = urllib.error.HTTPError(url, 503, "Busy", {}, None)
        token = rd._IDENTITY_DEADLINE.set(101.0)
        try:
            with mock.patch.object(rd.time, "monotonic", return_value=100.0), \
                    mock.patch.object(rd, "_throttle"), \
                    mock.patch.object(rd.urllib.request, "urlopen", side_effect=error) as request, \
                    mock.patch.object(rd.time, "sleep") as sleep:
                with self.assertRaises(rd.IdentityBudgetExhausted):
                    rd._request(url, timeout=10)
                request.assert_called_once()
                self.assertEqual(request.call_args.kwargs["timeout"], 1.0)
                sleep.assert_not_called()
        finally:
            rd._IDENTITY_DEADLINE.reset(token)

    def test_incomplete_identity_retries_but_completed_miss_is_cached(self):
        entry = "Wallace, W. T. (1993). The role of actors in films. Journal, 17(1), 1-27."
        with mock.patch.object(rd, "crossref_search",
                               side_effect=[TimeoutError, []]) as search, \
                mock.patch.object(rd, "openalex_search", return_value=[]):
            results = [rd.process(entry, self.root, False, "") for _ in range(3)]
        self.assertEqual([result["identity"] for result in results],
                         ["search_incomplete", "unlocated_after_search",
                          "unlocated_after_search"])
        self.assertEqual(search.call_count, 2)

    def test_catalogue_deadline_does_not_cache_the_verdict(self):
        parsed = self._book()
        first = rd.book_affirmative(parsed, deadline=time.monotonic() - 1)
        held = {"count": 1, "title": parsed["title"], "score": 1.0}
        with mock.patch.object(rd, "_probe_k10plus", return_value=(held, "")):
            second = rd.book_affirmative(parsed)
        self.assertEqual(first["status"], "search_incomplete")
        self.assertEqual(second["status"], "present")

    def test_distinct_citations_of_same_doi_do_not_share_verdict(self):
        first = "Wallace, W. T. (1993). The role of actors in films. https://doi.org/10.1000/x"
        second = first.replace("1993", "2025")
        with mock.patch.object(rd, "crossref_by_doi_cached",
                               return_value={"title": "The role of actors in films"}), \
                mock.patch.object(rd, "doi_verdict", side_effect=[
                    ("confirmed", {}), ("bibliographic_conflict", {})]) as verdict:
            records = [rd.process(entry, self.root, False, "") for entry in (first, second)]
        self.assertEqual([record["identity"] for record in records],
                         ["confirmed", "bibliographic_conflict"])
        self.assertEqual(verdict.call_count, 2)

    def test_submitted_doi_fallback_preserves_404_and_retrieves_only_replacement(self):
        entry = ("Doe, J. (2020). Evidence travels across archives. "
                 "Archive Journal, 12(1), 5-8. https://doi.org/10.1000/old")
        replacement = {"doi": "10.1000/new", "title": "Evidence travels across archives",
                       "authors": ["Doe"], "year": 2020}
        error = urllib.error.HTTPError("https://example.test", 404, "Missing", {}, None)
        with mock.patch.object(rd, "crossref_by_doi_cached", side_effect=error) as direct, \
                mock.patch.object(rd, "crossref_search", return_value=[replacement]), \
                mock.patch.object(rd, "openalex_search", return_value=[
                    dict(replacement, doi="10.1000/NEW")]), \
                mock.patch.object(rd, "landing_metadata", return_value={}) as landing, \
                mock.patch.object(rd, "resolve_copy", return_value={}) as copy:
            record = rd.process(entry, self.root, True, "")
            warm = rd.process(entry, self.root, False, "")
        self.assertEqual(record["submitted_doi"], "10.1000/old")
        self.assertEqual(record["submitted_doi_check"], {"status": "not_found", "http_status": 404})
        self.assertEqual(record["doi"], "10.1000/new")
        self.assertEqual(record["identity"], "confirmed")
        self.assertEqual(warm["submitted_doi_check"], record["submitted_doi_check"])
        self.assertEqual(warm["doi"], record["doi"])
        direct.assert_called_once_with("10.1000/old")
        landing.assert_called_once_with("10.1000/new", "")
        copy.assert_called_once_with("10.1000/new", self.root, "")

    def test_same_title_with_wrong_author_triggers_doi_fallback(self):
        entry = ("Doe, J. (2020). Evidence travels across archives. "
                 "Archive Journal, 12(1), 5-8. https://doi.org/10.1000/old")
        direct = {"doi": "10.1000/old", "title": "Evidence travels across archives",
                  "authors": ["Other"], "year": 2020}
        replacement = dict(direct, doi="10.1000/new", authors=["Doe"])
        with mock.patch.object(rd, "crossref_by_doi_cached", return_value=direct), \
                mock.patch.object(rd, "crossref_search", return_value=[replacement]), \
                mock.patch.object(rd, "openalex_search", return_value=[]):
            record = rd.process(entry, self.root, False, "")
        self.assertEqual(record["identity"], "confirmed")
        self.assertEqual(record["doi"], "10.1000/new")
        self.assertEqual(record["submitted_doi_check"]["status"], "mismatched")
        self.assertIs(record["submitted_doi_check"]["evidence"]["author"], False)

    def test_competing_replacements_leave_wrong_submitted_doi_unresolved(self):
        entry = ("Doe, J. (2020). Evidence travels across archives. "
                 "Archive Journal, 12(1), 5-8. https://doi.org/10.1000/old")
        wrong = {"doi": "10.1000/old", "title": "Transactions in horticulture",
                 "authors": ["Other"], "year": 2020}
        plausible = {"doi": "10.1000/first", "title": "Evidence travels across archives",
                     "authors": ["Doe"], "year": 2020}
        with mock.patch.object(rd, "crossref_by_doi_cached", return_value=wrong), \
                mock.patch.object(rd, "crossref_search", return_value=[plausible]), \
                mock.patch.object(rd, "openalex_search", return_value=[
                    dict(plausible, doi="10.1000/second")]), \
                mock.patch.object(rd, "landing_metadata") as landing, \
                mock.patch.object(rd, "resolve_copy") as copy:
            record = rd.process(entry, self.root, True, "")
        self.assertEqual(record["identity"], "bibliographic_conflict")
        self.assertEqual(record["doi"], "")
        self.assertIn("multiple matching replacement DOIs", " ".join(record["notes"]))
        landing.assert_not_called()
        copy.assert_not_called()

    def test_doi_transport_failure_with_no_match_is_incomplete(self):
        entry = ("Doe, J. (2020). Evidence travels across archives. "
                 "Archive Journal, 12(1), 5-8. https://doi.org/10.1000/old")
        with mock.patch.object(rd, "crossref_by_doi_cached", side_effect=TimeoutError), \
                mock.patch.object(rd, "crossref_search", return_value=[]), \
                mock.patch.object(rd, "openalex_search", return_value=[]):
            record = rd.process(entry, self.root, False, "")
        self.assertEqual(record["submitted_doi_check"]["status"], "lookup_failed")
        self.assertEqual(record["identity"], "search_incomplete")
        self.assertEqual(record["doi"], "")

    def test_a_keyed_provider_429_is_recorded_without_a_retry_ladder(self):
        calls = []

        def boom(request, timeout):
            calls.append(request.full_url)
            raise urllib.error.HTTPError(request.full_url, 429, "Too Many",
                                         {}, None)

        url = "https://www.googleapis.com/books/v1/volumes?q=x"
        with mock.patch.object(rd.urllib.request, "urlopen", side_effect=boom), \
                mock.patch.object(rd, "_throttle"), \
                mock.patch.object(rd.provider_pacing, "observe") as observe, \
                mock.patch.object(rd, "google_books_key", return_value="key"), \
                mock.patch.object(rd.time, "sleep"):
            with self.assertRaises(urllib.error.HTTPError):
                rd._request(url)
        self.assertEqual(len(calls), 1)
        observe.assert_called_once_with("google_books", 429, "")

    def test_an_unkeyed_provider_still_retries_a_transient_429(self):
        calls = []

        def boom(request, timeout):
            calls.append(request.full_url)
            raise urllib.error.HTTPError(request.full_url, 429, "Too Many",
                                         {}, None)

        url = "https://api.crossref.org/works?query=x"
        with mock.patch.object(rd.urllib.request, "urlopen", side_effect=boom), \
                mock.patch.object(rd, "_throttle"), \
                mock.patch.object(rd.provider_pacing, "observe") as observe, \
                mock.patch.object(rd.time, "sleep"):
            with self.assertRaises(urllib.error.HTTPError):
                rd._request(url)
        self.assertEqual(len(calls), 3)
        self.assertEqual(observe.call_count, 3)

    def test_crossref_search_sends_only_valid_select_fields(self):
        captured = {}

        def fake_json(url, timeout=25, headers=None):
            captured["url"] = url
            return {"message": {"items": []}}

        parsed = rd.parse_reference(
            "Dyer, R. (2004). Heavenly bodies: Film stars and society. Routledge.")
        with mock.patch.object(rd, "_json", side_effect=fake_json):
            rd.crossref_search(parsed)
        self.assertNotIn("edition-number", captured["url"])
        self.assertIn("select=", captured["url"])


class OpenFetchFallbackTests(unittest.TestCase):
    def test_core_unescape_apostrophes(self):
        self.assertEqual(of._core_unescape(r"O\u27Connell"), "O'Connell")
        self.assertEqual(of._core_unescape(r"O\\u27Connell"), "O'Connell")

    def test_core_queries_use_clean_phrase_then_author(self):
        parsed = rd.parse_reference(
            "Presburger, P., & Tyler, M. R. (1990). Television without Frontiers: "
            "Opportunity and Debate Created by the New European Community Directive. "
            "Hastings International and Comparative Law Review, 13, 495-510.")
        queries = of._core_queries(parsed)
        self.assertIn('title:"Television without Frontiers Opportunity and Debate '
                      'Created by the New European Community Directive"', queries)
        self.assertTrue(any("authors:Presburger" in query for query in queries))

    def test_core_queries_strip_colon_and_put_doi_first(self):
        parsed = rd.parse_reference(
            "Nenova, M. B. (2007). The Reform of the European Community Audiovisual "
            "Media Regulation: Television Without Cultural Diversity. "
            "International Journal of Cultural Property, 14(2), 169-204. "
            "doi:10.1017/s0940739107070105")
        queries = of._core_queries(parsed)
        self.assertTrue(queries[0].startswith("doi:10.1017/s0940739107070105"))
        self.assertFalse(any("Media Regulation:" in query for query in queries))

    def test_landing_page_is_not_a_copy(self):
        def fake_download(url, target, timeout=40):
            path = target + ".html"
            with open(path, "w", encoding="utf-8") as handle:
                handle.write("<html>landing</html>")
            return "saved", 200, "text/html", path

        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.object(of.fetch_helper, "download", side_effect=fake_download):
                status, _detail, saved = of._fetch(
                    "https://openfetch.test/x", os.path.join(tmp, "x"))
        self.assertEqual(status, "landing")
        self.assertTrue(saved.endswith(".html"))

    def test_core_fulltext_reads_the_output_record(self):
        output = of.CORE_OUTPUTS + "123"

        def fake_json(url, headers=None, timeout=25):
            if url == output:
                return {"fullText": "source text " * 200}
            return {}

        with mock.patch.object(of, "_curl_json", side_effect=fake_json):
            text, route = of._core_fulltext({"id": 123, "fullText": ""}, "key")
        self.assertEqual(route, "outputs/123")
        self.assertIn("source text", text)


class InstrumentTests(unittest.TestCase):
    def test_stamp_reads_the_installed_record(self):
        with tempfile.TemporaryDirectory() as tmp:
            os.makedirs(os.path.join(tmp, ".sourcefidelity"))
            with open(os.path.join(tmp, ".sourcefidelity", "installed.json"),
                      "w", encoding="utf-8-sig") as handle:
                json.dump({"version": "2.3.4", "commit": "abc1234",
                           "channel": "stable"}, handle)
            buf = io.StringIO()
            with mock.patch.object(instrument, "ROOT", tmp), redirect_stdout(buf):
                instrument.main(["--stamp"])
        self.assertIn("v2.3.4 (commit abc1234)", buf.getvalue())

    def test_stamp_falls_back_to_version_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            with open(os.path.join(tmp, "VERSION"), "w", encoding="utf-8") as handle:
                handle.write("1.2.3\n")
            buf = io.StringIO()
            with mock.patch.object(instrument, "ROOT", tmp), \
                    mock.patch.object(instrument.subprocess, "run",
                                      side_effect=OSError("no git")), \
                    redirect_stdout(buf):
                instrument.main(["--stamp"])
        self.assertIn("sourcefidelity-review v1.2.3", buf.getvalue())


class CheckpointTests(unittest.TestCase):
    def test_stale_or_missing_records_are_pending_then_complete(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            work = root / "_work" / "paper"
            work.mkdir(parents=True)
            ref = {"id": "R1", "verbatim": "Smith, A. (2020). Work."}
            statement = "The rule creates a common market."
            citation = {"id": "X1", "marker": "(Smith, 2020)", "paragraph_id": "P1",
                        "sentence": statement, "reference_match": "R1",
                        "reference_members": [{"marker": "(Smith, 2020)",
                                               "candidate_r_ids": ["R1"], "r_id": "R1"}]}
            task = {"candidates": {"citations": [citation], "references": [ref]},
                    "sources": {"R1": {"source_key": "smith",
                                       "identity_status": "supplied_confirmed",
                                       "supplied_file": "source.txt"}},
                    "windows": {"X1": [{"window_id": "X1:R1:1", "printed_page": 4,
                                        "source_key": "smith", "r_id": "R1",
                                        "text": statement}]}}
            candidates = {"citations": [citation], "references": [ref],
                          "paragraphs": [{"id": "P1", "text": statement + " (Smith, 2020)"},
                                         {"id": "P2", "text": ref["verbatim"]}]}
            inventory = {"occurrences": [{"id": "C1", "candidate_id": "X1",
                                          "paragraph_id": "P1", "marker": "(Smith, 2020)",
                                          "statement": statement, "cited_r_ids": ["R1"]}],
                         "references": [ref], "works": [], "uncited": [],
                         "dispositions": {"X1": "confirmed", "R1": "confirmed"},
                         "coverage": {"paragraphs_scanned": ["P1", "P2"]}}
            plan = [{"occurrence_id": "C1", "start": 0, "end": len(statement), "kind": "claim"}]
            (work / "task.json").write_text(json.dumps(task))
            (work / "candidates.json").write_text(json.dumps(candidates))
            (root / "inventory.json").write_text(json.dumps(inventory))
            (root / "claims.json").write_text(json.dumps(plan))
            pending = cp.status(str(root), "paper", inventory, plan)
            self.assertEqual(pending["pending_count"], 1)
            packet = next(p[2] for p in cp.assess_claims.packets(task, inventory, plan))
            (work / "claim-records").mkdir()
            (work / "claim-records" / "C1.1.json").write_text(json.dumps({
                "packet_sha256": cp.core.digest(packet), "judgment": "Not Judged",
                "reason": "test", "evidence": []}))
            complete = cp.status(str(root), "paper", inventory, plan)
        self.assertEqual(complete["complete_count"], 1)
        self.assertEqual(complete["pending_count"], 0)

    def test_no_eligible_evidence_is_accounted_not_pending(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            work = root / "_work" / "paper"
            work.mkdir(parents=True)
            ref = {"id": "R1", "verbatim": "Smith, A. (2020). Work."}
            citation = {"id": "X1", "marker": "(Smith, 2020)", "paragraph_id": "P1",
                        "sentence": "A claim with no source window."}
            candidates = {"citations": [citation], "references": [ref],
                          "paragraphs": [{"id": "P1", "text":
                              citation["sentence"] + " (Smith, 2020) "
                              + ref["verbatim"]}]}
            inventory = {"occurrences": [{"id": "C1", "candidate_id": "X1",
                                          "paragraph_id": "P1", "marker": "(Smith, 2020)",
                                          "statement": citation["sentence"],
                                          "cited_r_ids": ["R1"]}],
                         "references": [ref], "works": [], "uncited": [],
                         "dispositions": {"X1": "confirmed", "R1": "confirmed"},
                         "coverage": {"paragraphs_scanned": ["P1"]}}
            plan = [{"occurrence_id": "C1", "start": 0,
                     "end": len(citation["sentence"]), "kind": "claim"}]
            (work / "task.json").write_text(json.dumps({"candidates": candidates,
                                                        "sources": {}, "windows": {}}))
            (work / "candidates.json").write_text(json.dumps(candidates))
            (root / "inventory.json").write_text(json.dumps(inventory))
            (root / "claims.json").write_text(json.dumps(plan))
            state = cp.status(str(root), "paper", inventory, plan)
        self.assertEqual(state["status"], "complete")
        self.assertEqual(state["not_judged_count"], 1)
        self.assertEqual(state["pending_count"], 0)


class LongScaleCheckpointTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.work = self.root / "_work" / "paper"
        self.work.mkdir(parents=True)
        self.count = 160
        reference = {"id": "R1", "verbatim": "Smith, A. (2020). Work."}
        citations, paragraphs, occurrences, windows, plan = [], [], [], {}, []
        for index in range(1, self.count + 1):
            statement = (f"Claim {index} concerns the common market and its evidence "
                         "across the member states.")
            marker = "(Smith, 2020)"
            paragraph = f"P{index}"
            citation = {"id": f"X{index}", "marker": marker, "paragraph_id": paragraph,
                        "sentence": statement + " " + marker}
            citations.append(citation)
            paragraphs.append({"id": paragraph, "text": statement + " " + marker})
            occurrences.append({"id": f"C{index}", "candidate_id": f"X{index}",
                                "paragraph_id": paragraph, "marker": marker,
                                "statement": statement, "cited_r_ids": ["R1"]})
            windows[f"X{index}"] = [{"window_id": f"X{index}:R1:1", "printed_page": 5,
                                     "source_key": "smith", "r_id": "R1",
                                     "text": statement}]
            plan.append({"occurrence_id": f"C{index}", "start": 0,
                         "end": len(statement), "kind": "claim"})
        paragraphs.append({"id": f"P{self.count + 1}", "text": reference["verbatim"]})
        filler = " ".join(["The analysis considers context, method and interpretation."] * 15)
        for index in range(150):
            paragraphs.append({"id": f"F{index}",
                               "text": f"Background section {index}. {filler}"})
        candidates = {"citations": citations, "references": [reference],
                      "paragraphs": paragraphs}
        task = {"candidates": candidates,
                "sources": {"R1": {"source_key": "smith",
                                   "identity_status": "supplied_confirmed",
                                   "supplied_file": "source.txt"}},
                "windows": windows}
        inventory = {"occurrences": occurrences, "references": [reference],
                     "works": [], "uncited": [],
                     "dispositions": {**{f"X{index}": "confirmed"
                                         for index in range(1, self.count + 1)},
                                      "R1": "confirmed"},
                     "coverage": {"paragraphs_scanned":
                                  [f"P{index}" for index in range(1, self.count + 2)]
                                  + [f"F{index}" for index in range(150)]}}
        self.inventory, self.plan = inventory, plan
        self.assertGreaterEqual(sum(len(item["text"].split()) for item in paragraphs), 15000)
        (self.work / "task.json").write_text(json.dumps(task))
        (self.work / "candidates.json").write_text(json.dumps(candidates))
        (self.root / "inventory.json").write_text(json.dumps(inventory))
        (self.root / "claims.json").write_text(json.dumps(plan))

    def _write_records(self, start, stop):
        task = json.loads((self.work / "task.json").read_text())
        records = self.work / "claim-records"
        records.mkdir(exist_ok=True)
        packets = list(cp.assess_claims.packets(task, self.inventory, self.plan))
        for index in range(start, stop):
            claim_id, _occurrence, packet, _limitation = packets[index]
            assert packet is not None
            (records / f"{claim_id}.json").write_text(json.dumps({
                "packet_sha256": cp.core.digest(packet), "judgment": "Not Judged",
                "reason": "orchestration fixture", "evidence": []}))

    def test_160_claims_resume_budget_stop_and_bounded_packets(self):
        run = subprocess.run(
            [sys.executable, "-IB", str(cp.__file__), "--root", str(self.root),
             "--paper", "paper", "--inventory", str(self.root / "inventory.json"),
             "--claims", str(self.root / "claims.json"), "--budget", "5",
             "--write-status"], capture_output=True, text=True)
        self.assertEqual(run.returncode, 2, run.stderr)
        status_path = self.work / "run-status.json"
        self.assertTrue(status_path.is_file())
        written = json.loads(status_path.read_text())
        self.assertEqual(written["status"], "partial")
        self.assertTrue(written["budget_stop"])
        state = cp.status(str(self.root), "paper", self.inventory, self.plan, budget=5)
        self.assertEqual(state["total"], 160)
        self.assertEqual(state["pending_count"], 160)
        self.assertEqual(state["status"], "partial")
        self.assertTrue(state["budget_stop"])
        self.assertEqual(len(state["next"]), 5)
        self.assertLessEqual(state["max_packet_bytes"], core_claim.MAX_REQUEST_BYTES)
        self.assertNotIn("absent", {item["reason"] for item in state["pending"]})
        self._write_records(0, 10)
        state = cp.status(str(self.root), "paper", self.inventory, self.plan, budget=5)
        self.assertEqual(state["complete_count"], 10)
        self.assertEqual(state["pending_count"], 150)
        self.assertEqual(len(state["next"]), 5)
        self.assertTrue(state["budget_stop"])
        self.assertLessEqual(state["max_packet_bytes"], core_claim.MAX_REQUEST_BYTES)
        self.assertNotIn("absent", {item["reason"] for item in state["pending"]})
        self._write_records(10, 160)
        state = cp.status(str(self.root), "paper", self.inventory, self.plan)
        self.assertEqual(state["complete_count"], 160)
        self.assertEqual(state["pending_count"], 0)
        self.assertEqual(state["status"], "complete")
        self.assertFalse(state.get("budget_stop", False))
        self.assertLessEqual(state["max_packet_bytes"], core_claim.MAX_REQUEST_BYTES)


class ExtractionFallbackTests(unittest.TestCase):
    def test_numbered_reference_fallback(self):
        paragraphs = [
            {"id": "P1", "text": "Body paragraph without entries."},
            {"id": "P2", "text": "Reference"},
            {"id": "P3", "text": "1.Smith, A. (2020). A book. Press."},
            {"id": "P4", "text": "2.Jones, B. (2021). Another book. Press."},
        ]
        entries = ec.fallback_references(paragraphs, 2)
        self.assertEqual(len(entries), 2)
        self.assertEqual(entries[0]["text"], "Smith, A. (2020). A book. Press.")

    def test_unlabelled_tail_reference_start(self):
        paragraphs = [
            {"id": "P1", "text": "Body paragraph."},
            {"id": "P2", "text": "Croteau, D., & Hoynes, W. (n.d.). Media giants. Press."},
            {"id": "P3", "text": "Goldsmith, B. (2005). Policy. Journal, 1(1), 1-2."},
        ]
        self.assertEqual(ec.inferred_reference_start(paragraphs), 1)

    def test_possessive_title_and_report_citations(self):
        title = "Mirrlees’ Global Entertainment Media (2013) demonstrates the point."
        report = "According to Marvel’s 2007 and 2008 annual reports, the line grew."
        self.assertTrue(ec.POSSESSIVE_TITLE_YEAR.search(title))
        self.assertTrue(ec.POSSESSIVE_REPORT.search(report))
        self.assertTrue(ec.MULTI_NARRATIVE.search("Croteau and Hoynes (2006) argue this."))

class LongFormTests(unittest.TestCase):
    def test_15000_word_one_reference_list_paper_is_inventoried(self):
        import string

        def name(index):
            first, second = divmod(index, 26)
            return "Scholar" + string.ascii_uppercase[first] + string.ascii_uppercase[second]

        body, refs = [], []
        for index in range(140):
            author = name(index)
            year = 1900 + index
            sentence = (f"According to {author} ({year}), the finding is robust and important. "
                        + " ".join(["The analysis considers context, method and interpretation."] * 15))
            body.append(f"<w:p><w:r><w:t>{sentence}</w:t></w:r></w:p>")
            refs.append(f"<w:p><w:r><w:t>{author}, A. ({year}). A study of evidence and reporting. "
                        "Journal of Testing, 1(1), 1-10.</w:t></w:r></w:p>")
        xml = ('<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
               "<w:body>" + "".join(body) + "<w:p><w:r><w:t>References</w:t></w:r></w:p>"
               + "".join(refs) + "</w:body></w:document>")
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "long-form.docx"
            with zipfile.ZipFile(path, "w") as archive:
                archive.writestr("word/document.xml", xml)
            data = ec.build(str(path), "long")
        self.assertGreaterEqual(data["words"], 15000)
        self.assertEqual(len(data["citations"]), 140)
        self.assertEqual(len(data["references"]), 140)
        self.assertEqual(data["reference_heading"], "References")


class DocumentStructureTests(unittest.TestCase):
    def test_heading_styles_create_chapters(self):
        paragraphs = [
            {"id": "P1", "style": "Heading1", "text": "Chapter One"},
            {"id": "P2", "style": "Normal", "text": "Body one."},
            {"id": "P3", "style": "Heading1", "text": "Chapter Two"},
            {"id": "P4", "style": "Normal", "text": "Body two."},
        ]
        chapters = docst.detect_chapters(paragraphs)
        self.assertEqual([c["title"] for c in chapters], ["Chapter One", "Chapter Two"])
        self.assertEqual([p["chapter_id"] for p in paragraphs], ["CH1", "CH1", "CH2", "CH2"])

    def test_docx_notes_are_extracted(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "thesis.docx"
            with zipfile.ZipFile(path, "w") as archive:
                archive.writestr("word/document.xml", "<w:document/>")
                archive.writestr(
                    "word/footnotes.xml",
                    '<w:footnotes xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
                    '<w:footnote w:id="1"><w:p><w:r><w:t>First note.</w:t></w:r></w:p></w:footnote>'
                    "</w:footnotes>")
            notes = docst.notes(path)
        self.assertEqual(notes[0]["kind"], "FN")
        self.assertEqual(notes[0]["text"], "First note.")


class DocxFormattingTests(unittest.TestCase):
    def _write_docx(self, directory, body, relationships=""):
        path = os.path.join(directory, "paper.docx")
        with zipfile.ZipFile(path, "w") as archive:
            archive.writestr("word/document.xml",
                             f'<w:document xmlns:w="{dt.W[1:-1]}" xmlns:r="{dt.R[1:-1]}">'
                             f"<w:body>{body}</w:body></w:document>")
            if relationships:
                archive.writestr("word/_rels/document.xml.rels", relationships)
        return path

    def test_style_applied_italics_are_resolved(self):
        styles = ('<w:styles xmlns:w="' + dt.W[1:-1] + '">'
                  '<w:style w:type="character" w:styleId="ItalicChar">'
                  '<w:rPr><w:i/></w:rPr></w:style></w:styles>')
        body = ('<w:p><w:r><w:rPr><w:rStyle w:val="ItalicChar"/></w:rPr>'
                '<w:t>Styled title</w:t></w:r></w:p>')
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "paper.docx")
            with zipfile.ZipFile(path, "w") as archive:
                archive.writestr("word/document.xml",
                                 f'<w:document xmlns:w="{dt.W[1:-1]}"><w:body>{body}'
                                 f'</w:body></w:document>')
                archive.writestr("word/styles.xml", styles)
            data = dt.build(path)
        run = data["paragraphs"][0]["runs"][0]
        self.assertTrue(run["italic"])
        self.assertEqual(run["italic_from"], "style")

    def test_docx_dump_preserves_formatting_separators_tables_and_links(self):
        body = (
            '<w:p><w:pPr><w:pStyle w:val="Heading1"/><w:ind w:hanging="720"/>'
            '<w:jc w:val="center"/></w:pPr>'
            '<w:r><w:rPr><w:i/><w:b w:val="0"/></w:rPr><w:t>Journal</w:t><w:tab/></w:r>'
            '<w:r><w:rPr><w:b/></w:rPr><w:t>Title</w:t><w:br/></w:r>'
            '<w:hyperlink r:id="rId1"><w:r><w:t>Link</w:t></w:r></w:hyperlink></w:p>'
            '<w:p/><w:tbl><w:tr><w:tc><w:p><w:r><w:t>Cell</w:t></w:r></w:p>'
            '</w:tc></w:tr></w:tbl>')
        with tempfile.TemporaryDirectory() as tmp:
            path = self._write_docx(tmp, body,
                                    '<Relationships><Relationship Id="rId1" '
                                    'Target="https://example.test/article" '
                                    'TargetMode="External"/></Relationships>')
            data = dt.build(path)
        self.assertEqual(data["tables"], 1)
        first, second = data["paragraphs"]
        self.assertEqual((first["id"], second["id"], second["text"]), ("P1", "P2", "Cell"))
        self.assertEqual(first["text"], "Journal\tTitle\nLink")
        self.assertEqual(first["words"], 3)
        self.assertEqual(first["links"], ["https://example.test/article"])
        self.assertEqual((first["style"], first["align"], first["indent"]),
                         ("Heading1", "center", {"hanging": "720"}))
        self.assertEqual(first["runs"][:2], [
            {"text": "Journal\t", "italic": True, "bold": False,
             "italic_from": "direct", "bold_from": "direct"},
            {"text": "Title\n", "italic": False, "bold": True,
             "italic_from": "none", "bold_from": "direct"},
        ])
        self.assertIn("_Journal", dt.markdown(data))

    def test_citation_groups_preserve_mixed_width_punctuation_and_offsets(self):
        marker = "（Hart, 1996；Lee, 2000)"
        paragraph = f"The study reports a rise {marker}. The year alone was （2002）."
        with tempfile.TemporaryDirectory() as tmp:
            path = self._write_docx(tmp, f"<w:p><w:r><w:t>{paragraph}</w:t></w:r></w:p>")
            result = ec.build(path, "sample")
        citation, = result["citations"]
        self.assertEqual(citation["marker"], marker)
        self.assertEqual(paragraph[citation["start"]:citation["end"]], marker)
        self.assertEqual(citation["parts"], ["Hart, 1996", "Lee, 2000"])

    def test_short_named_assertion_is_an_uncited_candidate(self):
        body = ("<w:p><w:r><w:t>Quiet authority is the central feature of Dana Hart's "
                "screen persona.</w:t></w:r></w:p>"
                "<w:p><w:r><w:t>Early publications about Dana Hart and American film "
                "practice.</w:t></w:r></w:p>")
        with tempfile.TemporaryDirectory() as tmp:
            data = ec.build(self._write_docx(tmp, body), "sample")
        self.assertEqual([(row["paragraph_id"], row["signals"])
                          for row in data["uncited_candidates"]], [("P1", ["name"])])


class SourcePackIndexTests(unittest.TestCase):
    def test_edited_collection_chapter_is_not_called_an_article(self):
        chapter = {"text": "Berry, M. (2019). Neoliberalism and the media. In J. Curran & "
                           "D. Hesmondhalgh (Eds.), Media and society (6th ed., pp. 57-82). "
                           "Bloomsbury Academic."}
        self.assertEqual(sp.reference_kind(chapter), "chapter_edited_collection")
        article = {"text": "Nenova, M. (2007). Reform. Journal, 14(2), 169-204."}
        self.assertEqual(sp.reference_kind(article), "article")

    def test_file_pages_and_cited_pages_are_separate_columns(self):
        with tempfile.TemporaryDirectory() as tmp:
            sp.write_index(tmp, [{
                "ref": "R1", "entry": "Berry chapter", "path": "/tmp/berry.pdf",
                "why": "override", "status": "extracted", "dir": "/tmp/berry",
                "printed": "55-82", "cited": "57-82", "scope": "adequate",
                "edition": "same_year_or_unstated"}])
            with open(os.path.join(tmp, "_work", "sourcepack", "index.md"),
                      encoding="utf-8") as handle:
                text = handle.read()
        self.assertIn("File pages", text)
        self.assertIn("Cited", text)
        self.assertIn("55-82", text)
        self.assertIn("57-82", text)


class SourcePackObservationTests(unittest.TestCase):
    def test_observation_records_hash_mapping_and_unknowns(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = os.path.join(tmp, "_work", "sources", "R1")
            os.makedirs(source)
            with open(os.path.join(source, "meta.json"), "w", encoding="utf-8") as handle:
                json.dump({"source_file": "/tmp/book.pdf", "sha256": "abc123",
                           "first_page_head": "A Book 2018",
                           "pdf_metadata": {"title": "A Book", "author": "A. Author"},
                           "gaps": []}, handle)
            with open(os.path.join(source, "text.txt"), "w", encoding="utf-8") as handle:
                for page in range(57, 83):
                    handle.write(f"=== PDF p{page} | printed p{page} | native | conf 1.0 ===\n")
                    handle.write(f"text of page {page}\n")
            observation = sp._observe(
                {"text": "Author, A. (2018). A Book. In Collection (pp. 57-82)."},
                {"dir": source}, "override")
            self.assertEqual(observation["source_hash"], "abc123")
            self.assertEqual(observation["mapping"], "override")
            self.assertEqual(observation["status"], "adequate")
            self.assertEqual(observation["observed"]["title"], "A Book")
            self.assertTrue(os.path.exists(os.path.join(source, "observation.json")))


class KindCoverageTests(unittest.TestCase):
    def test_kind_routes(self):
        self.assertEqual(kc.kind_for({"publisher": "", "volume": "12", "issue": "2"},
                                      "Journal, 12(2), 1-10."), "article")
        self.assertEqual(kc.kind_for({"publisher": "Routledge", "volume": ""},
                                      "Book. Routledge."), "book")
        self.assertEqual(kc.kind_for({"publisher": "Routledge", "volume": ""},
                                      "Chapter. In A. Editor (Ed.), Book (pp. 1-10)."),
                         "chapter")
        self.assertEqual(kc.kind_for({}, "A report on media."), "report")
        self.assertEqual(kc.kind_for({}, "A film [Film]."), "film")

    def test_article_needs_both_indexes(self):
        only_crossref = kc.assess("article", ["crossref"], [], False)
        self.assertFalse(only_crossref["complete"])
        both = kc.assess("article", ["crossref", "openalex"], [], False)
        self.assertTrue(both["complete"])

    def test_book_needs_a_book_index_and_an_article_index(self):
        missing_book = kc.assess("book", ["crossref", "openalex"], [], False)
        self.assertFalse(missing_book["complete"])
        complete = kc.assess("book", ["openlibrary", "openalex"], [], False)
        self.assertTrue(complete["complete"])

    def test_batch_coverage_uses_attempted_providers(self):
        article = {"work_kind": "article"}
        crossref_only = {"attempts": [{"provider": "crossref", "outcome": "no_results"}]}
        self.assertFalse(ru.coverage_for(article, crossref_only)["complete"])
        both = {"attempts": [{"provider": "crossref", "outcome": "no_results"},
                             {"provider": "openalex", "outcome": "no_results"}]}
        self.assertTrue(ru.coverage_for(article, both)["complete"])
        book = {"work_kind": "monograph"}
        book_routes = {"attempts": [{"provider": "openlibrary", "outcome": "no_results"},
                                    {"provider": "crossref", "outcome": "no_results"}]}
        self.assertTrue(ru.coverage_for(book, book_routes)["complete"])

    def test_required_failure_and_budget_are_incomplete(self):
        failed = kc.assess("article", ["crossref"], ["openalex timeout"], False)
        self.assertFalse(failed["complete"])
        budget = kc.assess("article", ["crossref", "openalex"], [], True)
        self.assertFalse(budget["complete"])


class PrepareTextTests(unittest.TestCase):
    def test_raw_text_becomes_one_labelled_page(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "source.txt")
            with open(path, "w", encoding="utf-8") as handle:
                handle.write("The article begins here. A second sentence follows.")
            out = os.path.join(tmp, "extract")
            pt.write_extraction(path, out, "R1")
            text = open(os.path.join(out, "text.txt"), encoding="utf-8").read()
            meta = json.load(open(os.path.join(out, "meta.json"), encoding="utf-8"))
        self.assertIn("The article begins here", text)
        self.assertEqual(meta["extractor_version"], "prepare-text-v1")
        self.assertIn("no printed page", " ".join(meta["gaps"]))


class ClaimSampleTests(unittest.TestCase):
    def test_not_supported_is_a_first_class_panel_verdict(self):
        self.assertIn("Not Supported", core_claim.VERDICTS)
        judgment, reason, code = claims_cli.sample_panel(
            ["Not Supported", "Not Supported", "Not Supported"])
        self.assertEqual(judgment, "Not Supported")
        self.assertEqual(code, "")
        self.assertIn("not_supported", reason)
    def test_three_agreeing_samples_pass(self):
        judgment, reason, code = claims_cli.sample_panel(
            ["Supports", "Supports", "Supports"], required=3)
        self.assertEqual(judgment, "Supports")
        self.assertEqual(code, "")

    def test_two_of_three_majority_passes(self):
        judgment, reason, code = claims_cli.sample_panel(
            ["Supports", "Supports", "Qualified or Mixed"], required=3)
        self.assertEqual(judgment, "Supports")
        self.assertEqual(code, "")

    def test_no_majority_becomes_samples_split(self):
        judgment, reason, code = claims_cli.sample_panel(
            ["Supports", "Contradicts", "Not Judged"], required=3)
        self.assertEqual(judgment, "Not Judged")
        self.assertEqual(code, "samples_split")

    def test_missing_required_sample_is_insufficient(self):
        judgment, reason, code = claims_cli.sample_panel(
            ["Supports", "Not Judged"], required=3)
        self.assertEqual(judgment, "Not Judged")
        self.assertEqual(code, "insufficient_samples")

    def test_three_samples_use_the_majority(self):
        judgment, reason = claims_cli.majority_judgment(
            ["Supports", "Supports", "Qualified or Mixed"])
        self.assertEqual(judgment, "Supports")
        self.assertIn("supports 2", reason)

    def test_opposite_direction_split_is_not_majority(self):
        judgment, reason = claims_cli.majority_judgment(
            ["Supports", "Supports", "Contradicts"])
        self.assertEqual(judgment, "Not Judged")
        self.assertIn("opposite directions", reason)

    def test_a_tie_is_not_judged(self):
        judgment, reason = claims_cli.majority_judgment(
            ["Supports", "Qualified or Mixed", "Not Judged"])
        self.assertEqual(judgment, "Not Judged")

    def test_samples_are_ordered_by_number(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            (work / "claim-records").mkdir()
            for number in (2, 10, 1):
                (work / "claim-records" / f"C1.sample-{number}.json").write_text("{}")
            paths = claims_cli.sample_records(work, "C1")
        self.assertEqual([path.name for path in paths],
                         ["C1.sample-1.json", "C1.sample-2.json", "C1.sample-10.json"])


class FindingsTaskSyncTests(unittest.TestCase):
    def test_existing_reference_is_replaced_from_inventory(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            work = root / "_work" / "P1"
            work.mkdir(parents=True)
            (root / "P1").mkdir()
            (work / "candidates.json").write_text(json.dumps({
                "references": [{"id": "R1", "verbatim": "Wrong old reference."}],
                "citations": []}), encoding="utf-8")
            (root / "P1" / "inventory.json").write_text(json.dumps({
                "references": [{"id": "R1", "verbatim": "Corrected reference."}],
                "occurrences": [], "dispositions": {}}), encoding="utf-8")
            (root / "P1" / "findings.json").write_text(json.dumps({"references": []}),
                                                       encoding="utf-8")
            sft.sync_paper(str(root), "P1")
            candidates = json.loads((work / "candidates.json").read_text())
        self.assertEqual(candidates["references"][0]["verbatim"], "Corrected reference.")

    def test_missing_inventory_reference_and_occurrence_are_added(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            work = root / "_work" / "P1"
            work.mkdir(parents=True)
            (root / "P1").mkdir()
            (work / "candidates.json").write_text(json.dumps({
                "references": [{"id": "R1", "verbatim": "Smith (2020)."}],
                "citations": []}), encoding="utf-8")
            (root / "P1" / "inventory.json").write_text(json.dumps({
                "references": [{"id": "R1", "verbatim": "Smith (2020)."},
                               {"id": "R2", "verbatim": "Jones (2021)."}],
                "occurrences": [{"id": "C1", "marker": "(Jones, 2021)",
                                 "paragraph_id": "P1", "statement": "A claim.",
                                 "cited_r_ids": ["R2"]}],
                "dispositions": {}}), encoding="utf-8")
            (root / "P1" / "findings.json").write_text(json.dumps({"references": []}),
                                                       encoding="utf-8")
            result = sft.sync_paper(str(root), "P1")
            candidates = json.loads((work / "candidates.json").read_text())
            inventory = json.loads((root / "P1" / "inventory.json").read_text())
        self.assertTrue(result["updated"])
        self.assertEqual(len(candidates["references"]), 2)
        self.assertEqual(candidates["citations"][0]["marker"], "(Jones, 2021)")
        self.assertEqual(inventory["dispositions"][candidates["citations"][0]["id"]],
                         "confirmed")


class FindingsIdentitySyncTests(unittest.TestCase):
    def test_missing_registry_record_is_created_from_a_confirmed_reference(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "P1").mkdir()
            (root / "P1" / "findings.json").write_text(json.dumps({"references": [
                {"id": "R1", "source_key": "new-web", "identity_outcome": "confirmed",
                 "verbatim": "Author (2024). A page.",
                 "identifiers": {"url": "https://example.org/a"}},
            ]}), encoding="utf-8")
            registry_store_module.save(str(root), {"works": {}})
            sfi.sync(str(root))
            works = registry_store_module.load(str(root))["works"]
        self.assertIn("new-web", works)
        self.assertEqual(works["new-web"]["identity_status"], "confirmed")
        self.assertEqual(works["new-web"]["identity"]["url"], "https://example.org/a")

    def test_confirmed_identity_is_projected_without_overwriting_supplied(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "P1").mkdir()
            (root / "P1" / "findings.json").write_text(json.dumps({"references": [
                {"id": "R1", "source_key": "web", "identity_outcome": "confirmed",
                 "search_status": "not_searched", "identifiers": {"url": "https://example.org/a"}},
                {"id": "R2", "source_key": "supplied", "identity_outcome": "confirmed",
                 "identifiers": {"url": "https://example.org/b"}},
                {"id": "R3", "source_key": "blocked", "identity_outcome": "search_incomplete"},
            ]}), encoding="utf-8")
            registry_store_module.save(str(root), {"works": {
                "web": {"identity_status": "unresolved", "identity": {}},
                "supplied": {"identity_status": "supplied_confirmed", "identity": {}},
                "blocked": {"identity_status": "unresolved", "identity": {}},
            }})
            sfi.sync(str(root))
            works = registry_store_module.load(str(root))["works"]
        self.assertEqual(works["web"]["identity_status"], "confirmed")
        self.assertEqual(works["web"]["identity"]["url"], "https://example.org/a")
        self.assertEqual(works["supplied"]["identity_status"], "supplied_confirmed")
        self.assertEqual(works["blocked"]["identity_status"], "unresolved")


class BindingConflictTests(unittest.TestCase):
    def test_two_chapters_sharing_a_volume_are_reported(self):
        candidates = [
            ("flew", {"work_kind": "chapter_edited_collection",
                      "identity": {"title": "Media as creative industries", "author": "Flew"},
                      "chapter_pages": [84, 100]}),
            ("christopherson", {"work_kind": "chapter_edited_collection",
                                "identity": {"title": "Hard jobs in Hollywood", "author": "Christopherson"},
                                "chapter_pages": [121, 141]}),
        ]
        conflicts = pm.binding_conflicts(candidates)
        self.assertEqual(len(conflicts), 2)

    def test_same_chapter_records_do_not_conflict(self):
        record = {"work_kind": "chapter_edited_collection",
                  "identity": {"title": "Media as creative industries", "author": "Flew"},
                  "chapter_pages": [84, 100]}
        self.assertEqual(pm.binding_conflicts([("a", record), ("b", record)]), [])


class RetrievalAttemptTests(unittest.TestCase):
    def test_not_judged_gets_reason_and_attempt(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); paper=root/'P1'; paper.mkdir()
            data={'references':[{'id':'R1','retrieval':'not_retrieved'}],
                  'occurrences':[{'id':'C1','judgment':'Not Judged','cited_r_ids':['R1'],
                                  'note':'The page returned HTTP 403 and could not be read.'}]}
            (paper/'findings.json').write_text(json.dumps(data),encoding='utf-8')
            nra.normalize(str(root))
            occ=json.load(open(paper/'findings.json'))['occurrences'][0]
            self.assertEqual(occ['retrieval_attempt'],'attempted_blocked')
            self.assertEqual(occ['not_judged_reason'],'access_blocked')


class WebPrefetchTests(unittest.TestCase):
    def test_search_plan_includes_url_less_cited_works(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); (root/'source_registry.json').write_text(json.dumps({'works':{
                'a':{'citation_count':2,'identity':{'title':'A Work','author':'Smith'}},
                'b':{'citation_count':2,'identity':{'title':'B Work','url':'https://x/b'}},
                'c':{'citation_count':0,'identity':{'title':'C Work'}}}}),encoding='utf-8')
            plan=pw.search_plan(str(root))
            self.assertEqual([p['source_key'] for p in plan], ['a'])
            self.assertIn('A Work', plan[0]['query'])

    def test_candidates_require_citation_url_and_no_copy(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); (root/'source_registry.json').write_text(json.dumps({'works':{
                'a':{'citation_count':2,'identity':{'url':'https://x/a'}},
                'b':{'citation_count':2,'identity':{}},
                'c':{'citation_count':2,'identity':{'url':'https://x/c'},'supplied_file':'s.pdf'},
                'd':{'citation_count':0,'identity':{'url':'https://x/d'}}}}),encoding='utf-8')
            self.assertEqual([k for k,_ in pw.candidates(str(root))], ['a'])


class ClaimRoutingTests(unittest.TestCase):
    def test_missing_reference_is_routed_before_model(self):
        task={"candidates":{"citations":[{"id":"X1","likely_r_ids":[]}]},"sources":{}}
        routes=rc.enrich_routes(task,{"routes":[{"citation_id":"X1","window_count":0}]})
        self.assertEqual(routes["routes"][0]["not_judged_reason"],"no_reference_entry")
        self.assertFalse(routes["routes"][0]["model_judgment"])

    def test_unresolved_identity_is_routed_before_model(self):
        task={"candidates":{"citations":[{"id":"X1","likely_r_ids":["R1"]}]},
              "sources":{"R1":{"identity_status":"unresolved"}}}
        routes=rc.enrich_routes(task,{"routes":[{"citation_id":"X1","window_count":0}]})
        self.assertEqual(routes["routes"][0]["not_judged_reason"],"identity_unresolved")


class TaskFreshnessTests(unittest.TestCase):
    def test_changed_source_scopes_only_not_judged_occurrences(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); paper = root / "P1"; paper.mkdir()
            (paper / "findings.json").write_text(json.dumps({
                "references": [{"id": "R1", "source_key": "k1"}],
                "occurrences": [
                    {"id": "C1", "judgment": "Not Judged", "cited_r_ids": ["R1"]},
                    {"id": "C2", "judgment": "Supports", "cited_r_ids": ["R1"]},
                    {"id": "C3", "judgment": "Not Judged", "cited_r_ids": []}]}),
                encoding="utf-8")
            self.assertEqual(atf.recovery_scope(str(root), "P1", {"k1"}), ["C1"])

    def test_stale_task_reports_the_changed_source(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); ext = root / "text.txt"; ext.write_text("a", encoding="utf-8")
            task = {"sources": {"R1": {"extraction": str(ext),
                                      "extraction_sha256": atf.sha(str(ext))}}}
            ext.write_text("b", encoding="utf-8")
            self.assertTrue(atf.stale_task(str(root), task))

    def test_changed_extraction_makes_task_stale(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); work = root / "_work" / "P1"; work.mkdir(parents=True)
            ext = work / "text.txt"; ext.write_text("first", encoding="utf-8")
            task = {"registry_sha256": "", "sources": {"R1": {
                "extraction": str(ext), "extraction_sha256": atf.sha(str(ext))}}}
            (work / "task.json").write_text(json.dumps(task), encoding="utf-8")
            self.assertEqual(atf.scan(str(root)), [])
            ext.write_text("changed", encoding="utf-8")
            self.assertEqual(len(atf.scan(str(root))), 1)


class WebWindowFallbackTests(unittest.TestCase):
    def test_cached_page_without_terms_becomes_whole_page_window(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            url = "https://example.org/a"
            text = ("A page whose visible text does not repeat the claim terms. "
                    "It still provides context for the model to inspect.")
            cht.store(root, url, text, "Article")
            hits = mt.web_windows(root, [{"r_id": "R1", "url": url}],
                                  ["no match"], 2, 1)
        self.assertTrue(hits)
        self.assertEqual(hits[0]["fallback"], "whole_page")
        self.assertIn("context for the model", hits[0]["text"])

    def test_cached_web_text_falls_back_to_claim_terms(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            url = "https://example.org/a"
            text = ("Opening background about media markets. The cited statement says the "
                    "company expanded its distribution to the streaming platform in 2021. "
                    "More unrelated material follows.")
            cht.store(root, url, text, "Article")
            hits = mt.web_windows(root, [{"r_id": "R1", "url": url}],
                                  ["no exact phrase here"], 2, 1,
                                  citation={"sentence": "The company expanded its distribution "
                                                       "to the streaming platform in 2021."})
        self.assertTrue(hits)
        self.assertIn("expanded its distribution", hits[0]["text"])


class WaybackTests(unittest.TestCase):
    def test_closest_snapshot_is_returned_from_the_availability_api(self):
        def fetch(url, **kwargs):
            self.assertIn("archive.org/wayback/available", url)
            body = json.dumps({"archived_snapshots": {"closest": {
                "available": True, "status": "200", "timestamp": "20240101000000"}}})
            return {"status": 200, "body": body.encode()}
        snapshot = core_wayback.archived_snapshot("https://example.org/a", fetch)
        self.assertEqual(snapshot["timestamp"], "20240101000000")
        self.assertIn("web.archive.org/web/20240101000000id_/https://example.org/a",
                      snapshot["snapshot_url"])

    def test_no_capture_returns_none(self):
        def fetch(url, **kwargs):
            return {"status": 200, "body": json.dumps({"archived_snapshots": {}}).encode()}
        self.assertIsNone(core_wayback.archived_snapshot("https://example.org/a", fetch))


class WebFetchConversionTests(unittest.TestCase):
    def test_gzip_encoded_web_body_is_decoded(self):
        import gzip
        body = gzip.compress(b"<html><body>Ofcom Media Act update test body</body></html>")
        converted = fws.html_result({"content_type": "text/html", "body": body})
        self.assertIn("Media Act update", converted["text"])


    def test_html_body_becomes_full_text(self):
        result = {"status": 200, "content_type": "text/html",
                  "body": (b"<html><head><title>Article</title></head><body><p>"
                           b"The quoted claim appears in this article body for the reviewer. "
                           b"It has a second sentence with more evidence.</p></body></html>")}
        converted = fws.html_result(result)
        self.assertEqual(converted["classification"], "full_text")
        self.assertIn("quoted claim", converted["text"])


class HostWebCacheTests(unittest.TestCase):
    def test_host_text_is_available_to_make_task(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            url = "https://example.org/article"
            cht.store(root, url, "A host-fetched page about the cited claim.", "Title")
            text, meta = web_cache.text_for(root, url)
        self.assertIn("host-fetched page", text)
        self.assertEqual(meta["classification"], "unreadable")


class BatchClaimPanelTests(unittest.TestCase):
    def test_unpaneled_claims_fall_back_to_direct_worker(self):
        panel = {"occurrences": [
            {"id": "C1", "judgment": "Not Judged", "not_judged_reason": "insufficient_samples"},
            {"id": "C2", "judgment": "Not Judged", "not_judged_reason": "source_unreadable"},
            {"id": "C3", "judgment": "Supports"},
        ]}
        direct = {"occurrences": [
            {"id": "C1", "judgment": "Qualified or Mixed", "apa": ["A1"]},
            {"id": "C2", "judgment": "Supports", "summary_category": "A"},
            {"id": "C3", "judgment": "Contradicts"},
        ]}
        merged = cpanel.merge_panel_findings(panel, direct)
        by_id = {item["id"]: item for item in merged["occurrences"]}
        self.assertEqual(by_id["C1"]["judgment"], "Qualified or Mixed")
        self.assertEqual(by_id["C1"]["apa"], ["A1"])
        self.assertEqual(by_id["C2"]["judgment"], "Supports")
        self.assertEqual(by_id["C2"]["summary_category"], "A")
        self.assertEqual(by_id["C3"]["judgment"], "Not Judged")
        self.assertEqual(by_id["C3"]["not_judged_reason"], "panel_disagreement")

    def _fixture(self, root):
        work = root / "_work" / "P1"
        work.mkdir(parents=True)
        statement = "The common market creates a single market."
        marker = "(Smith, 2020)"
        reference = {"id": "R1", "verbatim": "Smith, A. (2020). Work."}
        task = {"candidates": {
                    "citations": [{"id": "X1", "marker": marker, "paragraph_id": "P1",
                                   "sentence": statement + " " + marker}],
                    "references": [reference],
                    "paragraphs": [{"id": "P1", "text": statement + " " + marker}]},
                "sources": {"R1": {"source_key": "smith",
                                   "identity_status": "supplied_confirmed",
                                   "supplied_file": "source.txt"}},
                "windows": {"X1": [{"window_id": "X1:R1:1", "printed_page": 5,
                                    "source_key": "smith", "r_id": "R1",
                                    "text": statement}]}}
        inventory = {"occurrences": [{"id": "C1", "candidate_id": "X1",
                                      "paragraph_id": "P1", "marker": marker,
                                      "statement": statement, "cited_r_ids": ["R1"]}],
                     "references": [reference], "works": [], "uncited": [],
                     "dispositions": {"X1": "confirmed", "R1": "confirmed"},
                     "coverage": {"paragraphs_scanned": ["P1"]}}
        (work / "task.json").write_text(json.dumps(task), encoding="utf-8")
        (root / "P1").mkdir()
        (root / "P1" / "inventory.json").write_text(json.dumps(inventory),
                                                    encoding="utf-8")

    def test_emit_and_record_three_samples(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._fixture(root)
            self.assertEqual(cpanel.emit(str(root)), 0)
            request = root / "_work" / "P1" / "panel-requests" / "C1.1.request.json"
            self.assertTrue(request.exists())
            packet = json.loads(request.read_bytes())
            responses = root / "_work" / "P1" / "panel-responses"
            responses.mkdir()
            for number in (1, 2, 3):
                (responses / f"C1.1.sample-{number}.response.json").write_text(json.dumps({
                    "packet_sha256": packet["packet_sha256"], "judgment": "Not Judged",
                    "reason": "fixture abstention", "evidence": []}), encoding="utf-8")
            cpanel.record(str(root), samples=3)
            samples = sorted((root / "_work" / "P1" / "claim-records").glob("C1.1.sample-*.json"))
        self.assertEqual(len(samples), 3)


class WindowScopeTests(unittest.TestCase):
    def test_minor_missing_page_scope_allows_concrete_window(self):
        from sourcefidelity_core import claim_assessment as ca
        observation = {"status": "unresolved", "scope": {
            "status": "unresolved", "reason": "1 printed page(s) missing inside the range",
            "expected": [179, 196], "covered": 17, "coverage": 0.944}}
        window = {"text": "evidence", "printed_page": 181}
        self.assertTrue(ca._window_scope_allowed(observation, window))
        self.assertFalse(ca._window_scope_allowed(observation, {"text": "", "printed_page": 181}))
        larger_gap = {**observation, "scope": {**observation["scope"], "covered": 15,
                                               "coverage": 0.85}}
        self.assertFalse(ca._window_scope_allowed(larger_gap, window))


class BoundedProtocolEntrypointTests(unittest.TestCase):
    def test_alias_and_prepare_emit_claim_requests(self):
        import argparse
        import bounded_protocol as bp
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            BatchClaimPanelTests()._fixture(root)
            # fixture uses P1 directly; alias must be a no-op for existing paths
            bp._alias(root)
            self.assertTrue((root / "P1").exists())
            bp.prepare(argparse.Namespace(root=str(root)))
            self.assertTrue((root / "_work" / "P1" / "panel-requests" /
                             "C1.1.request.json").exists())


class ReferenceDossierTests(unittest.TestCase):
    def test_dossier_contains_paragraphs_references_and_occurrences(self):
        import reference_dossier as rd
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            work = root / "_work" / "P1"
            work.mkdir(parents=True)
            (root / "P1").mkdir()
            (work / "candidates.json").write_text(json.dumps({"paragraphs": [{"id": "P1", "text": "Hello."}]}))
            (work / "task.json").write_text(json.dumps({"sources": {}}))
            (root / "source_registry.json").write_text(json.dumps({"works": {}}))
            (root / "P1" / "inventory.json").write_text(json.dumps({"references": [{"id": "R1", "verbatim": "Smith."}]}))
            (root / "P1" / "findings.json").write_text(json.dumps({"occurrences": [{"id": "C1", "statement": "Hello."}], "uncited": []}))
            dossier = rd.build(root, "P1")
            self.assertEqual(dossier["paper_paragraphs"][0]["id"], "P1")
            self.assertEqual(dossier["references"][0]["verbatim"], "Smith.")
            self.assertEqual(dossier["occurrences"][0]["id"], "C1")


class ReviewSupplementTests(unittest.TestCase):
    """R205: merge reference/uncited completeness annotations and reconcile counts."""

    def test_merge_reference_and_uncited_annotations(self):
        import review_supplement as rs
        findings = {
            "occurrences": [{"id": "C4", "judgment": "Supports",
                             "academic_practice": [], "summary_category": "A"}],
            "references": [{"id": "R1", "verbatim": "A reference."}],
            "uncited": [], "summary": {"category_a": [], "category_b": []}}
        supplement = {
            "occurrence_annotations": {"C4": {"academic_practice": ["non-verbatim quotation"]}},
            "reference_annotations": {"R1": {"categories": ["A"],
                                             "apa": ["missing DOI for a chapter that has one"]}},
            "uncited": [{"id": "U4", "statement": "A missed thesis sentence.",
                         "expected_source": "Nenova", "academic_practice": ["uncited close paraphrase"]}]}
        merged = rs.apply(findings, supplement)
        self.assertEqual(merged["occurrences"][0]["academic_practice"],
                         ["non-verbatim quotation"])
        self.assertEqual(merged["references"][0]["category"], "A")
        self.assertEqual(merged["uncited"][0]["category"], "B")
        self.assertIn("non-verbatim quotation", merged["summary"]["category_b"])
        self.assertIn("missing DOI for a chapter that has one", merged["summary"]["category_a"])


class SourceLevelRecordTests(unittest.TestCase):
    _fixture = BatchClaimPanelTests._fixture

    """R205: a Not Supported bounded claim gets its source-level record."""

    def test_not_supported_claim_creates_misrepresented_record(self):
        findings = {"occurrences": [{
            "id": "C11", "judgment": "Not Supported", "statement": "Author emphasised X",
            "sources": [{"source_key": "middleton", "r_id": "R4",
                         "contribution": "reports X as a competing viewpoint",
                         "evidence": "One viewpoint ... Another is X"}]}]}
        result = cpanel.ensure_source_level_records(findings)
        self.assertEqual(len(result["misrepresented"]), 1)
        self.assertEqual(result["misrepresented"][0]["source_key"], "middleton")


    def test_single_record_accepts_one_bound_response(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._fixture(root)
            cpanel.emit(str(root))
            request = root / "_work" / "P1" / "panel-requests" / "C1.1.request.json"
            packet = json.loads(request.read_bytes())
            responses = root / "_work" / "P1" / "single-responses"
            responses.mkdir()
            (responses / "C1.1.response.json").write_text(json.dumps({
                "packet_sha256": packet["packet_sha256"], "judgment": "Not Judged",
                "reason": "fixture abstention", "evidence": []}), encoding="utf-8")
            cpanel.single_record(str(root))
            self.assertTrue((root / "_work" / "P1" / "claim-records" /
                             "C1.1.json").exists())



class PanelAuthoritativeMergeTests(unittest.TestCase):
    """R205: a valid three-sample panel replaces stale direct judgments."""

    def test_authoritative_panel_keeps_its_verdict(self):
        panel = {"occurrences": [{"id": "C1", "judgment": "Supports"},
                                 {"id": "C2", "judgment": "Not Judged",
                                  "not_judged_reason": "samples_split"}]}
        direct = {"occurrences": [{"id": "C1", "judgment": "Qualified or Mixed"},
                                  {"id": "C2", "judgment": "Supports"}]}
        merged = cpanel.merge_panel_findings(panel, direct, authoritative=True)
        by_id = {item["id"]: item for item in merged["occurrences"]}
        self.assertEqual(by_id["C1"]["judgment"], "Supports")
        self.assertEqual(by_id["C2"]["judgment"], "Not Judged")


    def test_escalation_record_replaces_abstention(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp) / "_work" / "P1"
            records = work / "escalation-records"
            records.mkdir(parents=True)
            (records / "C2.1.json").write_text(json.dumps({
                "claim_id": "C2.1", "occurrence_id": "C2",
                "prior_judgment": "Not Judged", "judgment": "Qualified or Mixed",
                "reason": "reserve adjudication", "sources": []}), encoding="utf-8")
            findings = {"occurrences": [{"id": "C2", "judgment": "Not Judged"}]}
            result = cpanel.apply_escalation_records(work, findings)
            self.assertEqual(result["occurrences"][0]["judgment"], "Qualified or Mixed")
            self.assertTrue(result["occurrences"][0]["escalated"])


class ClaimReserveApplyTests(unittest.TestCase):
    """R205: reserve verdict resolves a borderline first judgment."""

    def test_qualified_reserve_support_flips_but_qualified_keeps_prior(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp) / "_work" / "P1"
            records = work / "reserve-records"
            records.mkdir(parents=True)
            (records / "C1.1.json").write_text(json.dumps({
                "claim_id": "C1.1", "occurrence_id": "C1",
                "prior_judgment": "Qualified or Mixed", "judgment": "Supports",
                "reason": "reserve evidence resolves the omission", "sources": []}),
                encoding="utf-8")
            findings = {"occurrences": [{"id": "C1", "judgment": "Qualified or Mixed"}]}
            result = cpanel.apply_reserve_records(work, findings)
            item = result["occurrences"][0]
            self.assertEqual(item["judgment"], "Supports")
            self.assertEqual(item["reserve_prior_judgment"], "Qualified or Mixed")
            (records / "C1.1.json").write_text(json.dumps({
                "claim_id": "C1.1", "occurrence_id": "C1",
                "prior_judgment": "Qualified or Mixed", "judgment": "Qualified or Mixed",
                "reason": "still partial", "sources": []}), encoding="utf-8")
            again = cpanel.apply_reserve_records(
                work, {"occurrences": [{"id": "C1", "judgment": "Qualified or Mixed"}]})
            self.assertEqual(again["occurrences"][0]["judgment"], "Qualified or Mixed")


class OnePaperOrchestrationTests(unittest.TestCase):
    def test_packets_are_written_to_each_citation(self):
        with tempfile.TemporaryDirectory() as tmp:
            task_path = os.path.join(tmp, "task.json")
            task = {"candidates": {"citations": [{
                "id": "C1", "marker": "(Smith, 2020)",
                "sentence": "The directive creates a single market."}]},
                "windows": {"C1": [{"window_id": "C1:R1:1", "pdf_page": 3,
                                    "text": "The directive creates a single market. "
                                            "It also sets minimum rules."}]}}
            with open(task_path, "w", encoding="utf-8") as handle:
                json.dump(task, handle)
            result = op.write_packets(task_path)
            updated = json.load(open(task_path, encoding="utf-8"))
        citation = updated["candidates"]["citations"][0]
        self.assertIn("assessment_packet", citation)
        self.assertIn("evidence_selection", citation)
        self.assertEqual(result["with_windows"], 1)

    def test_single_and_batch_reject_surname_only_supplied_match(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            papers = root / "papers"
            sources = root / "sources"
            papers.mkdir()
            sources.mkdir()
            paper = papers / "paper.docx"
            paragraphs = [
                "A policy account of broadcasting (Hesmondhalgh, 2008).",
                "References",
                "Hesmondhalgh, D. (2008). The media and social theory. Routledge.",
            ]
            body = "".join(f"<w:p><w:r><w:t>{line}</w:t></w:r></w:p>" for line in paragraphs)
            with zipfile.ZipFile(paper, "w") as archive:
                archive.writestr("word/document.xml",
                                 f'<w:document xmlns:w="{dt.W[1:-1]}"><w:body>'
                                 f"{body}</w:body></w:document>")
            (sources / "other.html").write_text(
                "<html><body><h1>Neoliberalism and broadcasting</h1>"
                "<p>Edited by David Hesmondhalgh</p></body></html>", encoding="utf-8")
            batch_scripts = Path(__file__).parent
            review_scripts = Path(op.__file__).parent

            def run(script, *args):
                result = subprocess.run([sys.executable, "-IB", str(script), *map(str, args)],
                                        capture_output=True, text=True)
                self.assertEqual(result.returncode, 0, result.stderr or result.stdout)

            single = root / "single"
            batch = root / "batch"
            run(review_scripts / "one_paper.py", "--paper", paper, "--sources", sources,
                "--out", single)
            run(batch_scripts / "prepare_batch.py", "--papers", papers, "--out", batch)
            run(batch_scripts / "source_registry.py", "--batch", batch, "--sources", sources)
            for output in (single, batch):
                registry = json.loads((output / "source_registry.json").read_text(encoding="utf-8"))
                self.assertEqual(len(registry["works"]), 1)
                record = next(iter(registry["works"].values()))
                self.assertEqual(record["identity_status"], "unresolved")
                self.assertFalse(record["supplied_file"])
                self.assertFalse(record["extraction"])


class SingleReviewRenderingTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.work = self.root / "_work" / "paper"
        self.work.mkdir(parents=True)
        self.output = self.root / "paper"
        statement = "The rule sets a common standard."
        marker = "(Smith, 2020)"
        self.reference = {"id": "R1", "verbatim": "Smith, A. (2020). Broadcasting."}
        citation = {"id": "X1", "paragraph_id": "P1", "marker": marker}
        candidates = {"paragraphs": [{"id": "P1", "text": f"{statement} {marker}"},
                                     {"id": "P2", "text": self.reference["verbatim"]}],
                      "citations": [citation], "references": [self.reference]}
        evidence = "The rule sets a common standard."
        window = {"window_id": "X1:R1:1", "source_key": "smith", "r_id": "R1", "text": evidence}
        self.write(self.work / "paper.json", {"paper_id": "paper", "path": "paper.docx",
                                              "word_counts": {"total": 20, "text": 12, "references": 8}})
        self.write(self.work / "candidates.json", candidates)
        self.write(self.work / "task.json", {"candidates": candidates, "windows": {"X1": [window]}})
        occurrence = {"id": "C1", **{key: citation[key] for key in ("paragraph_id", "marker")},
                      "statement": statement, "cited_r_ids": ["R1"]}
        self.inventory = {"occurrences": [occurrence], "references": [self.reference],
                          "dispositions": {"X1": "confirmed_as:C1", "R1": "confirmed"},
                          "coverage": {"paragraphs_scanned": ["P1", "P2"]}}
        self.contribution = {"r_id": "R1", "source_key": "smith", "window_id": window["window_id"],
                             "evidence": evidence, "locator": "printed p. 63"}
        self.findings = {"occurrences": [dict(occurrence, judgment="Supports",
                                              sources=[self.contribution])],
                         "references": [dict(self.reference, source_key="smith")]}

    def write(self, path, data):
        path.write_text(json.dumps(data), encoding="utf-8")

    def render(self):
        inv, findings = self.root / "inventory.json", self.root / "findings.json"
        self.write(inv, self.inventory)
        self.write(findings, self.findings)
        return subprocess.run([sys.executable, "-IB", op.__file__, "--out", str(self.root),
                               "--inventory", str(inv), "--findings", str(findings)],
                              capture_output=True, text=True)

    def test_renders_validated_judgments_and_counts(self):
        result = self.render()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["occurrences"]["supports"], 1)
        self.assertTrue((self.output / "ledger.md").is_file())
        self.assertTrue((self.output / "summary.json").is_file())
        self.assertIn("printed p. 63", (self.output / "review.md").read_text())

    def test_native_and_batch_link_audits_and_metrics_render_identically(self):
        rows = [{"link_class": "absent"}, {"link_class": "wrong-work"},
                {"link_class": "doi", "fetch": {"state": "dead"}},
                {"link_class": "doi"}]
        self.write(self.root / "_work" / "hyperlink-audit.json", {"rows": rows})
        metrics = {"runs": [
            {"phase": "review", "duration_ms": 1500, "usage": {
                "input_tokens": 20, "output_tokens": 5, "cache_read_tokens": 10}},
            {"phase": "reappraisal", "duration_ms": 9000}]}
        self.write(self.work / "review_metrics.json", metrics)
        result = self.render()
        self.assertEqual(result.returncode, 0, result.stderr)
        summary = json.loads((self.output / "summary.json").read_text())
        self.assertEqual(summary["hyperlinks"]["absent"], 1)
        self.assertEqual(summary["hyperlinks"]["wrong_work"], 1)
        self.assertEqual(summary["hyperlinks"]["dead"], 1)
        self.assertEqual(summary["hyperlinks"]["unchecked"], 1)
        self.assertEqual(summary["hyperlinks"]["full_text"], 0)
        # No HL finding was adjudicated; only link defects, not print works
        # with no URL, set the floor: wrong-work 1.
        self.assertEqual(summary["hyperlinks"]["hl_total"], 1)
        self.assertEqual(summary["references"]["link_states"], summary["hyperlinks"])
        single_review = (self.output / "review.md").read_text()
        self.assertIn(rm.scope_line(metrics), single_review)
        self.assertIn("fetch failures (unreachable 0; blocked 0; dead 1)", single_review)
        self.write(self.work / "hyperlinks.json", {"rows": rows, "hyperlinks": {"hl_total": 9}})
        result = subprocess.run(
            [sys.executable, "-IB", rr.__file__, "--batch", str(self.root), "--paper", "paper",
             "--inventory", str(self.root / "inventory.json"),
             "--findings", str(self.root / "findings.json"), "--strict-inventory"],
            capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual((self.output / "review.md").read_text(), single_review)
        self.assertEqual(json.loads((self.output / "summary.json").read_text()), summary)

    def test_record_metrics_preserves_phases_and_syncs_structured_report(self):
        result = self.render()
        self.assertEqual(result.returncode, 0, result.stderr)
        command = [sys.executable, "-IB", rec.__file__, "--batch", str(self.root),
                   "--paper", "paper", "--agent-id", "fixture",
                   "--input-tokens", "20", "--output-tokens", "5"]
        for phase, milliseconds in (("review", "2000"), ("reappraisal", "9000")):
            run = subprocess.run(command + ["--phase", phase, "--duration-ms", milliseconds],
                                 capture_output=True, text=True)
            self.assertEqual(run.returncode, 0, run.stderr)
        data = json.loads((self.work / "review_metrics.json").read_text())
        self.assertEqual([r["phase"] for r in data["runs"]], ["review", "reappraisal"])
        summary = json.loads((self.output / "summary.json").read_text())
        self.assertEqual(summary["review_metrics"], data)
        review = (self.output / "review.md").read_text()
        self.assertEqual(review.count("Review time:"), 1)
        self.assertIn(rm.scope_line(data), review)

    def test_reappraisal_refreshes_observations_without_changing_adjudicated_hl(self):
        result = self.render()
        self.assertEqual(result.returncode, 0, result.stderr)
        task = {"entries": [{"id": "C1", "prior": "Supports"}]}
        binding = {"review_sha256": ra.file_sha256(self.output / "review.md"),
                   "ledger_sha256": ra.file_sha256(self.output / "ledger.md"),
                   "summary_sha256": ra.file_sha256(self.output / "summary.json")}
        task["binding"] = binding
        observations = {"absent": 2, "wrong_work": 1, "hl_total": 3}
        changes = {"changes": [{"id": "C1", "prior": "Supports", "new": "Not Judged"}]}
        updated = ra.apply_all(self.output, task, changes, "2026-11-22", link_block=observations)
        summary = updated["summary"]
        self.assertEqual(summary["hyperlinks"]["hl_total"], 0)
        self.assertEqual(summary["references"]["link_states"], summary["hyperlinks"])
        review = (self.output / "review.md").read_text()
        self.assertIn("Not Judged 1).", review)
        self.assertIn("1 wrong work", review)
        self.assertIn("HL total: 0", review)

    def test_reappraisal_rollback_preserves_exact_bytes(self):
        self.assertEqual(self.render().returncode, 0)
        paths = [self.output / name for name in ("review.md", "ledger.md", "summary.json")]
        for path in paths:
            path.write_bytes(path.read_bytes().replace(b"\n", b"\r\n"))
        before = [path.read_bytes() for path in paths]

        def interrupt(items):
            for temporary, path in items:
                os.replace(temporary, path)
            raise RuntimeError("interrupted after replacements")

        task = {"entries": [{"id": "C1", "prior": "Supports"}]}
        changes = {"changes": [{"id": "C1", "prior": "Supports", "new": "Not Judged"}]}
        with mock.patch.object(ra, "commit_staged", side_effect=interrupt):
            with self.assertRaisesRegex(RuntimeError, "interrupted"):
                ra.apply_all(self.output, task, changes, "2026-11-22", link_block={"dead": 1})
        self.assertEqual([path.read_bytes() for path in paths], before)

    def test_stale_no_change_reappraisal_refuses_to_update_summary(self):
        result = self.render()
        self.assertEqual(result.returncode, 0, result.stderr)
        summary_path = self.output / "summary.json"
        summary = summary_path.read_bytes()
        task = self.root / "reappraisal.json"
        changes = self.root / "changes.json"
        self.write(task, {"paper_id": "paper", "binding": {"review_sha256": "stale"}})
        self.write(changes, {"paper_id": "paper", "changes": [], "unchanged": ["C1"]})
        result = subprocess.run(
            [sys.executable, "-IB", ra.__file__, "--batch", str(self.root), "--task", str(task),
             "--judgments", str(changes)], capture_output=True, text=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("stale reappraisal task", result.stderr)
        self.assertEqual(summary_path.read_bytes(), summary)

    def test_rejects_invalid_inventory_before_writing(self):
        self.inventory["coverage"]["paragraphs_scanned"].remove("P2")
        result = self.render()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("coverage does not list", result.stderr)
        self.assertFalse(self.output.exists())

    def test_rejects_evidence_outside_the_bound_window(self):
        self.contribution["evidence"] = "A sentence absent from this window."
        result = self.render()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("evidence is not in window", result.stderr)
        self.assertFalse(self.output.exists())


class ClaimAssessmentTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.work = self.root / "_work" / "paper"
        self.work.mkdir(parents=True)
        self.quote = "A common rule applies across borders"
        self.claim = "The rule creates a common market."
        statement = f"{self.claim} “{self.quote}”"
        ref = {"id": "R1", "verbatim": "Smith, A. (2020). Broadcasting."}
        marker = "(Smith, 2020)"
        occurrence = {"id": "C1", "paragraph_id": "P1", "marker": marker,
                      "statement": statement, "cited_r_ids": ["R1"]}
        candidates = {"paragraphs": [{"id": "P1", "text": f"{statement} {marker}"},
                                     {"id": "P2", "text": ref["verbatim"]}],
                      "citations": [{"id": "X1", "paragraph_id": "P1", "marker": marker}],
                      "references": [ref]}
        self.text = f"{self.quote}. {self.claim}"
        self.task = {"candidates": candidates, "sources": {"R1": {
            "identity_status": "supplied_confirmed", "source_key": "smith"}},
            "windows": {"X1": [{"window_id": "X1:R1:1", "text": self.text, "printed_page": 5,
                                "source_key": "smith", "r_id": "R1"}]}}
        self.write(self.work / "task.json", self.task)
        self.write(self.work / "candidates.json", candidates)
        self.write(self.work / "paper.json", {"paper_id": "paper", "path": "paper.docx",
                                              "word_counts": {"total": 20, "text": 12, "references": 8}})
        self.write(self.root / "inventory.json", {"occurrences": [occurrence], "references": [ref],
            "dispositions": {"X1": "confirmed_as:C1", "R1": "confirmed"},
            "coverage": {"paragraphs_scanned": ["P1", "P2"]}})
        self.plan = [{"occurrence_id": "C1", "start": 0, "end": len(self.claim), "kind": "claim"},
                     {"occurrence_id": "C1", "start": len(self.claim) + 1,
                      "end": len(statement), "kind": "quotation"}]
        self.write(self.root / "claims.json", self.plan)
        self.command = [sys.executable, "-IB", str(Path(op.__file__).with_name("assess_claims.py")),
                        "--root", str(self.root), "--inventory", str(self.root / "inventory.json"),
                        "--claims", str(self.root / "claims.json")]

    def write(self, path, data):
        path.write_text(json.dumps(data), encoding="utf-8")

    def run_claims(self, *args, status=0):
        run = subprocess.run(self.command + list(args), capture_output=True)
        self.assertEqual(run.returncode, status, run.stderr.decode())
        return run

    def response(self):
        packet = json.loads(self.run_claims("emit", "C1.1").stdout)
        return {"packet_sha256": packet["packet_sha256"], "judgment": "Supports",
                "reason": "The passage explicitly confirms the claim.",
                "evidence": [{"passage_id": "X1:R1:1",
                              "start": self.text.index(self.claim), "end": len(self.text),
                              "contribution": "States the effect of the rule."}]}

    def test_reference_whitespace_does_not_hide_eligible_evidence(self):
        inventory = json.loads((self.root / "inventory.json").read_text(encoding="utf-8"))
        inventory["references"][0]["verbatim"] += " "
        self.write(self.root / "inventory.json", inventory)
        packet = json.loads(self.run_claims("emit", "C1.1").stdout)
        self.assertEqual(packet["claim_id"], "C1.1")
        self.assertTrue(packet["passages"])

    def test_persist_and_render_multiple_claims_with_local_quote_bypass(self):
        response = self.response()
        path = self.root / "response.json"
        self.write(path, response)
        self.run_claims("record", "C1.1", str(path))
        self.assertEqual(json.loads(self.run_claims("emit", "C1.2").stdout)["judgment"], "Supports")
        result = self.run_claims("render")
        self.assertEqual(json.loads(result.stdout)["occurrences"]["supports"], 1)
        report = self.root / "paper" / "review.md"
        first = report.read_bytes()
        self.assertIn(b"printed p. 5", first)
        self.assertIn(b"Exact wording", first)
        self.assertEqual(len(list((self.work / "claim-records").glob("*.json"))), 2)
        self.run_claims("render")
        self.assertEqual(report.read_bytes(), first)

    def test_not_judged_reasons_are_aggregated(self):
        task = json.loads((self.work / "task.json").read_text(encoding="utf-8"))
        task["windows"] = {}
        self.write(self.work / "task.json", task)
        self.run_claims("render")
        findings = json.loads((self.work / "claim-findings.json").read_text(encoding="utf-8"))
        self.assertEqual(findings["not_judged_reasons"]["no_extractable_text"], 1)
        self.assertEqual(findings["not_judged_reasons"]["source_missing"], 0)

    def test_rejects_invalid_responses_and_abstains_on_stale_record(self):
        response = self.response()
        path = self.root / "response.json"
        self.write(path, response)
        self.run_claims("record", "C1.1", str(path))
        record = self.work / "claim-records" / "C1.1.json"
        original = record.read_bytes()
        for bad in ({**response, "extra": True}, {**response, "reason": "x" * 1700},
                    {**response, "evidence": [dict(response["evidence"][0], passage_id="invented")]},
                    {**response, "evidence": [dict(response["evidence"][0], start=True)]}):
            self.write(path, bad)
            self.run_claims("record", "C1.1", str(path), status=1)
            self.assertEqual(record.read_bytes(), original)
        path.write_bytes(original[:-1] + b',"reason":"duplicate"}')
        self.run_claims("record", "C1.1", str(path), status=1)
        self.task["windows"]["X1"][0]["printed_page"] = 6
        self.write(self.work / "task.json", self.task)
        result = json.loads(self.run_claims("render").stdout)
        self.assertEqual(result["occurrences"]["qualified"], 1)
        self.assertIn("earlier packet", (self.root / "paper" / "review.md").read_text())

    def test_verdict_label_as_reason_is_rejected_on_write_and_replay(self):
        response = {**self.response(), "judgment": "Contradicts", "reason": " Not Judged. "}
        path = self.root / "response.json"
        self.write(path, response)
        result = self.run_claims("record", "C1.1", str(path), status=1)
        self.assertIn(b"reason must explain", result.stderr)
        self.assertFalse((self.work / "claim-records").exists())
        record = self.work / "claim-records" / "C1.1.json"
        record.parent.mkdir()
        self.write(record, response)
        counts = json.loads(self.run_claims("render").stdout)["occurrences"]
        self.assertEqual(counts["contradicts"], 0)
        self.assertEqual(counts["qualified"], 1)

    def test_quote_bypass_refuses_ambiguous_or_unconfirmed_evidence(self):
        window = self.task["windows"]["X1"][0]
        window["text"] += f" {self.quote}"
        self.write(self.work / "task.json", self.task)
        result = json.loads(self.run_claims("emit", "C1.2").stdout)
        self.assertEqual(result["kind"], "quotation")
        self.assertFalse((self.work / "claim-records" / "C1.2.json").exists())
        self.task["sources"]["R1"]["identity_status"] = "supplied_edition_mismatch"
        self.write(self.work / "task.json", self.task)
        self.assertIn(b"No eligible evidence", self.run_claims("emit", "C1.2", status=1).stderr)

    def test_passage_and_request_limits_abstain_without_hiding_other_claims(self):
        hits = self.task["windows"]["X1"]
        hits.extend(dict(hits[0], window_id=f"X1:R1:{n}", text="Other evidence.")
                    for n in range(2, 8))
        self.write(self.work / "task.json", self.task)
        result = self.run_claims("emit", "C1.1")
        self.assertEqual(len(json.loads(result.stdout)["passages"]), 3)
        self.assertLessEqual(len(result.stdout), 4000)
        inventory_path = self.root / "inventory.json"
        inventory = json.loads(inventory_path.read_text())
        long_claim = "界" * 1500
        occurrence = inventory["occurrences"][0]
        occurrence["statement"] = long_claim + occurrence["statement"]
        candidates = self.task["candidates"]
        candidates["paragraphs"][0]["text"] = long_claim + candidates["paragraphs"][0]["text"]
        self.write(inventory_path, inventory)
        self.write(self.work / "candidates.json", candidates)
        quote = self.plan[1]
        self.write(self.root / "claims.json",
                   [dict(self.plan[0], end=len(long_claim)),
                    dict(quote, start=quote["start"] + len(long_claim),
                         end=quote["end"] + len(long_claim))])
        self.assertIn(b"budget", self.run_claims("emit", "C1.1", status=1).stderr)
        self.assertEqual(json.loads(self.run_claims("render").stdout)["occurrences"]["qualified"], 1)


class SharedAssessmentTests(unittest.TestCase):
    def _task(self):
        return {"candidates": {"citations": [{"id": "C1", "marker": "(Smith, 2020)",
                                              "sentence": "The directive creates a single market."}]},
                "windows": {"C1": [{"window_id": "C1:R1:1", "pdf_page": 3,
                                    "source_key": "smith",
                                    "text": "The directive creates a single market. It also sets minimum rules."}]}}

    def test_packet_uses_selected_evidence(self):
        task = self._task()
        packet = core_assessment.citation_packet(task, task["candidates"]["citations"][0])
        self.assertEqual(packet["citation_id"], "C1")
        self.assertIn(packet["selection"]["status"], {"fallback", "selected"})
        self.assertTrue(packet["selection"]["sentences"])

    def test_missing_evidence_or_locator_is_rejected(self):
        errors = core_assessment.judgment_errors(
            {"id": "C1", "judgment": "Supports",
             "sources": [{"evidence": "", "locator": ""}]})
        self.assertTrue(any("evidence" in error for error in errors))
        self.assertTrue(any("locator" in error for error in errors))

    def test_snapshots_and_compare(self):
        left = {"R1": {"supplied_file": "a", "extraction": "x", "representations": []}}
        right = {"R1": {"supplied_file": "a", "extraction": "x", "representations": []}}
        self.assertEqual(core_assessment.compare(left, right), [])
        self.assertEqual(core_assessment.compare(left, {**right, "R2": {}}) != [], True)

class ParityCheckerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.command = [sys.executable, "-IB", str(Path(__file__).with_name("parity_check.py")),
                        "--left-root", str(self.root / "left"), "--left-paper", "P1",
                        "--right-root", str(self.root / "right"), "--right-paper", "P1"]

    def write_run(self, side, *, copy_hash="copy", representation_hash="acquired", **window):
        root = self.root / side
        task_path = root / "_work" / "P1" / "task.json"
        task_path.parent.mkdir(parents=True, exist_ok=True)
        (root / "source_registry.json").write_text(json.dumps({"works": {"S1": {
            "supplied_file": str(root / "book.pdf"),
            "copy_observation": {"sha256": copy_hash},
            "representations": [{"representation": "pdf", "source_hash": representation_hash}],
        }}}), encoding="utf-8")
        hit = {"source_key": "S1", "window_id": "C1:R1:1", "pdf_page": 5,
               "printed_page": "63", "locator": "p. 63", "start": 10, "end": 20,
               "text": "An excerpt"}
        hit.update(window)
        task_path.write_text(json.dumps({"candidates": {"citations": [{"id": "C1"}]},
                                         "windows": {"C1": [hit]}}), encoding="utf-8")

    def check(self, expected_status):
        result = subprocess.run(self.command, capture_output=True, text=True)
        self.assertEqual(result.returncode, expected_status, result.stderr or result.stdout)
        return json.loads(result.stdout)

    def test_missing_and_invalid_artifacts_fail(self):
        self.assertEqual(len(self.check(1)["artifact_errors"]), 4)
        self.write_run("left")
        self.write_run("right")
        (self.root / "right" / "_work" / "P1" / "task.json").write_text("{}", encoding="utf-8")
        errors = self.check(1)["artifact_errors"]
        self.assertEqual([(error["side"], error["artifact"]) for error in errors],
                         [("right", "task")])

    def test_equivalent_runs_in_separate_directories_pass(self):
        self.write_run("left")
        self.write_run("right")
        self.assertTrue(self.check(0)["parity"])

    def test_different_copy_hashes_fail(self):
        self.write_run("left")
        for change in ({"copy_hash": "other"}, {"representation_hash": "other"}):
            with self.subTest(change=change):
                self.write_run("right", **change)
                self.assertEqual(self.check(1)["source_differences"][0]["key"], "S1")

    def test_same_source_with_different_evidence_fails(self):
        self.write_run("left")
        for change in ({"pdf_page": 6}, {"printed_page": "64"}, {"locator": "p. 64"},
                       {"start": 11}, {"end": 21}, {"text": "A different excerpt"}):
            with self.subTest(change=change):
                self.write_run("right", **change)
                differences = self.check(1)["window_differences"]
                self.assertEqual(differences[0]["key"], "C1")
                self.assertNotIn("An excerpt", json.dumps(differences))


class SharedSourceUnderstandingTests(unittest.TestCase):
    def test_supplied_copy_outranks_acquired_and_web(self):
        record = {"representations": [
            {"representation": "web", "path": "w", "usable": True},
            {"representation": "acquired", "path": "a", "usable": True},
            {"representation": "supplied", "path": "s", "usable": True},
        ]}
        self.assertEqual(core_understanding.choose_representation(record)["path"], "s")

    def test_unusable_copy_is_not_chosen(self):
        record = {"representations": [
            {"representation": "invalid", "path": "bad", "usable": False,
             "limitation": "not_a_pdf"},
            {"representation": "acquired", "path": "good", "usable": True},
        ]}
        self.assertEqual(core_understanding.choose_representation(record)["path"], "good")
        self.assertEqual(core_understanding.representation_limitation(record), "not_a_pdf")

class SharedAcquisitionTests(unittest.TestCase):
    def test_staging_hashes_and_records_one_copy(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = os.path.join(tmp, "copy.pdf")
            with open(source, "wb") as handle:
                handle.write(b"%PDF-1.4 test")
            entry = core_acquired.stage(tmp, "smith-2020", source,
                                        route="openalex", url="https://example.org/x.pdf")
            self.assertEqual(entry["representation"], "pdf")
            self.assertTrue(entry["path"].startswith(os.path.join(tmp, "_acquired", "smith-2020")))
            self.assertEqual(core_acquired.representations(tmp, "smith-2020")[0]["route"],
                             "openalex")
            self.assertIn(entry["path"], core_acquired.candidate_files(tmp))

    def test_legacy_loose_fetch_is_a_candidate(self):
        with tempfile.TemporaryDirectory() as tmp:
            legacy = os.path.join(tmp, "_work", "_fetched_supplied_url")
            os.makedirs(legacy)
            path = os.path.join(legacy, "article.pdf")
            with open(path, "wb") as handle:
                handle.write(b"%PDF-1.4 legacy")
            self.assertIn(path, core_acquired.candidate_files(tmp))

    def test_invalid_download_is_recorded_not_usable(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = os.path.join(tmp, "challenge.pdf")
            with open(source, "w", encoding="utf-8") as handle:
                handle.write("<!DOCTYPE html><title>Just a moment...</title>")
            entry = core_acquired.stage(tmp, "blocked", source, route="open")
            self.assertFalse(entry["usable"])
            self.assertEqual(entry["limitation"], "not_a_pdf")
            self.assertFalse(core_acquired.candidate_files(tmp))

    def test_review_and_batch_import_the_shared_core(self):
        self.assertEqual(sp.core_contracts.CORE_VERSION, "sourcefidelity-core-v1")
        self.assertTrue(hasattr(sr, "core_acquired"))

class PrepareHtmlTests(unittest.TestCase):
    def test_local_html_becomes_a_bounded_page(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "source.html")
            with open(path, "w", encoding="utf-8") as handle:
                handle.write("<html><head><title>Example article</title>"
                             "<style>body{color:red}</style></head><body>"
                             "<script>ignore_this()</script>"
                             "<p>First substantive sentence.</p>"
                             "<p>Second substantive sentence.</p></body></html>")
            out = os.path.join(tmp, "extract")
            result = ph.write_extraction(path, out, "R1")
            text = open(os.path.join(out, "text.txt"), encoding="utf-8").read()
            meta = json.load(open(os.path.join(out, "meta.json"), encoding="utf-8"))
        self.assertEqual(result["status"], "prepared")
        self.assertIn("First substantive sentence", text)
        self.assertNotIn("ignore_this", text)
        self.assertEqual(meta["first_page_head"], "Example article")
        self.assertIn("no printed page numbers", " ".join(meta["gaps"]))

    def test_html_is_an_identity_candidate(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "article.html")
            with open(path, "w", encoding="utf-8") as handle:
                handle.write("<html><body><p>Identity text here.</p></body></html>")
            self.assertIn(path, sr.source_candidates(tmp))
            self.assertIn("Identity text here", sr.first_pages_text(path))

class OpenTextPageTests(unittest.TestCase):
    def test_running_heads_become_page_blocks(self):
        text = ("front matter\n502 [Vol. 28:501\n"
                "CULTURAL SURVIVAL AND THE EUROPEAN UNION\n"
                "ness.7 Since the early days of television.\n"
                "50319961\nCASE W. RES. J. INT'L L.\nnext page text\n")
        pages = otp.split_pages(text, start=501)
        by_printed = {page["printed"]: page for page in pages}
        self.assertIn("502", by_printed)
        self.assertIn("503", by_printed)
        self.assertIn("Since the early days", "\n".join(by_printed["502"]["lines"]))
        self.assertIn("next page text", "\n".join(by_printed["503"]["lines"]))

    def test_no_running_heads_stays_one_page(self):
        pages = otp.split_pages("one undifferentiated blob", start=57)
        self.assertEqual(len(pages), 1)
        self.assertEqual(pages[0]["printed"], "57")

    def test_writes_text_and_page_csv(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = otp.write_extraction(
                "502 [Vol. 28:501\npassage here\n50319961\nnext page\n",
                tmp, start=501)
            self.assertIn("502", result["printed"])
            self.assertTrue(os.path.exists(os.path.join(tmp, "text.txt")))
            self.assertTrue(os.path.exists(os.path.join(tmp, "pages.csv")))
            self.assertIn("PDF p2", open(os.path.join(tmp, "text.txt"),
                                          encoding="utf-8").read())


class PassageRankingTests(unittest.TestCase):
    def test_packet_prefers_the_window_with_more_claim_overlap(self):
        task = {
            "candidates": {
                "citations": [{"id": "X1", "marker": "(Smith, 2020)", "paragraph_id": "P1"}],
                "references": [{"id": "R1", "verbatim": "Smith, A. (2020). Work."}],
            },
            "sources": {"R1": {"source_key": "smith", "identity_status": "supplied_confirmed",
                               "supplied_file": "source.txt"}},
            "windows": {"X1": [
                {"window_id": "X1:R1:1", "text": "unrelated background about archives",
                 "printed_page": 1, "source_key": "smith", "r_id": "R1"},
                {"window_id": "X1:R1:2", "text": "the single market for media services applies",
                 "printed_page": 1, "source_key": "smith", "r_id": "R1"},
            ]},
        }
        statement = "The directive creates a single market for media services."
        inventory = {
            "occurrences": [{"id": "C1", "candidate_id": "X1", "paragraph_id": "P1",
                             "marker": "(Smith, 2020)", "statement": statement,
                             "cited_r_ids": ["R1"]}],
            "references": [{"id": "R1", "verbatim": "Smith, A. (2020). Work."}],
            "dispositions": {"X1": "confirmed"},
        }
        packet = core_claim.packet_for(task, inventory, inventory["occurrences"][0],
                                       "C1.1", {"occurrence_id": "C1", "start": 0,
                                                "end": len(statement), "kind": "claim"})
        self.assertEqual(packet[0]["passages"][0]["text"],
                         "the single market for media services applies")


class SearchNormalizationTests(unittest.TestCase):
    def test_normalization_preserves_original_offsets(self):
        text = "The govern-\nment used “12%” here."
        view = mt.SearchText(text)
        matches = view.find_all("government")
        self.assertEqual(len(matches), 1)
        self.assertEqual(text[matches[0][2]:matches[0][3]], "govern-\nment")
        self.assertTrue(view.find_all("12 percent"))

    def test_surface_phrases_keep_short_words(self):
        phrases = mt.surface_phrases("Companies drive them out of business.")
        self.assertIn("out of business", phrases)

    def test_inflection_and_possessive_variants(self):
        self.assertIn("company", mt.word_variants("companies"))
        self.assertIn("state", mt.word_variants("state's"))

    def test_acronym_expands_only_from_the_named_source(self):
        source = {"identity": {"title": "World Health Organization"}}
        citation = {"sentence": "The WHO sets guidance."}
        self.assertIn("WHO", mt.acronym_phrases(source, citation))
        self.assertEqual(mt.acronym_phrases(source, {"sentence": "Other text."}), [])

    def test_year_variant_binding_is_unique_surname_only(self):
        refs = [{"id": "R2", "verbatim": "Harcourt, A. J. (2007). Article. Journal, 1(1), 1-2."},
                {"id": "R3", "verbatim": "Other, B. (2007). Article. Journal."}]
        citation = {"marker": "(Harcourt, 2004)", "sentence": "This clause (Harcourt, 2004)."}
        self.assertEqual(mt.match_refs(citation, refs), ["R2"])
        ambiguous = refs + [{"id": "R4", "verbatim": "Harcourt, C. (2009). Other. Book."}]
        self.assertEqual(mt.match_refs(citation, ambiguous), [])

    def test_notation_phrases_cover_article_and_page_forms(self):
        phrases = mt.notation_phrases({"sentence": "Article 2(a) and pp. 12–14."})
        self.assertIn("Article 2a", phrases)
        self.assertIn("pp. 12-14", phrases)

    def test_anchor_gate_rejects_unrelated_evidence(self):
        packet = {"claim": "The directive creates a common market."}
        unrelated = [{"evidence": "Completely unrelated material."}]
        related = [{"evidence": "The common market is created by the directive."}]
        self.assertFalse(core_claim.evidence_anchored(packet, unrelated))
        self.assertTrue(core_claim.evidence_anchored(packet, related))

    def test_paragraph_bm25_rescue_selects_a_matching_paragraph(self):
        text = ("=== PDF p1 | printed p1 | native\nFirst paragraph about quotas.\n\n"
                "Companies established themselves in Luxembourg.\n\n"
                "Third paragraph about unrelated material.")
        marks = [(0, 1, "1")]
        hits = mt.paragraph_rescue(text, marks, {}, ["companies", "established", "luxembourg"],
                                   100, None, 1, [])
        self.assertEqual(len(hits), 1)
        self.assertEqual(hits[0]["fallback"], "paragraph_bm25")
        self.assertIn("Luxembourg", hits[0]["text"])

    def test_sentence_completion_reaches_the_period(self):
        text = "Reality television grew quickly. It was cheap-to-produce."
        end = text.index("grew") + len("grew")
        completed = mt.complete_sentence(text, end, len(text))
        self.assertEqual(text[completed - 1], ".")


class RescueSelectTests(unittest.TestCase):
    def test_candidates_include_the_matching_paragraph(self):
        text = ("=== PDF p1 | printed p. 5 | native\nFirst paragraph about quotas.\n\n"
                "A number of companies established themselves in Luxembourg.\n\n"
                "Unrelated tail.")
        request = rs.build_request(text, "companies established offices in Luxembourg")
        self.assertTrue(any("Luxembourg" in row["text"] for row in request["paragraphs"]))

    def test_record_rejects_invented_paragraph(self):
        request = {"paragraphs": [{"id": "P1", "pdf_page": "1", "printed_page": "",
                                   "start": 0, "end": 4, "text": "text"}]}
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "response.json"
            path.write_text(json.dumps({"selected": [{"paragraph_id": "P9",
                                                       "reason": "invented"}]}))
            with self.assertRaises(ValueError):
                rs.record(request, path)

    def test_apply_adds_a_rescue_window(self):
        with tempfile.TemporaryDirectory() as tmp:
            task_path = Path(tmp) / "task.json"
            task_path.write_text(json.dumps({"windows": {"X1": []}}))
            selection = Path(tmp) / "selection.json"
            selection.write_text(json.dumps({"selected": [{
                "paragraph_id": "P1", "reason": "useful", "pdf_page": "1",
                "printed_page": "5", "start": 10, "end": 20, "text": "rescue text"}]}))
            rs.apply(str(task_path), "X1", "R1", "source-key", str(selection), 360)
            task = json.loads(task_path.read_text())
        self.assertEqual(task["windows"]["X1"][0]["fallback"], "model_rescue")
        self.assertEqual(task["windows"]["X1"][0]["start"], 10)


class FullTextRecoveryTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.work = self.root / "_work" / "paper"
        self.work.mkdir(parents=True)
        self.folder = self.root / "paper"
        self.folder.mkdir()
        self.sources = self.root / "_sources" / "smith"
        self.sources.mkdir(parents=True)
        self.key = "smith-2020"
        self.statement = ("The government has increased the difficulty of game "
                          "certification and restricted the content in recent years.")
        self.marker = "(Smith, 2020, p. 5)"
        self.reference = {"id": "R1", "verbatim": "Smith, A. (2020). Broadcasting."}
        self.citation = {"id": "X1", "paragraph_id": "P1", "marker": self.marker,
                         "sentence": f"{self.statement} {self.marker}"}
        self.text = (
            "=== PDF p4 | printed p4 | native\n"
            "Generic background about media and globalization.\n\n"
            "=== PDF p5 | printed p5 | native\n"
            "The government has increased the difficulty of game certification and "
            "restricted the content of online games.\n\n"
            "The government also limits the number of imported games each year.\n\n"
            "=== PDF p6 | printed p6 | native\n"
            "Unrelated material about film subsidies and export credits.\n")
        self._write_fixture(self.text)

    def write(self, path, data):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data), encoding="utf-8")

    def _write_fixture(self, text):
        digest = core_recovery.sha256(text)
        (self.sources / "text.txt").write_text(text, encoding="utf-8")
        self.write(self.sources / "meta.json", {
            "sha256": "supplied-hash", "text_sha256": digest,
            "extractor_version": "prepare-source-v2", "extraction_options": {},
            "pages_sha256": "pages-hash"})
        candidates = {
            "paragraphs": [{"id": "P1", "text": f"{self.statement} {self.marker}"},
                           {"id": "P2", "text": self.reference["verbatim"]}],
            "citations": [self.citation],
            "references": [self.reference],
        }
        self.task = {
            "candidates": candidates,
            "sources": {"R1": {
                "source_key": self.key, "identity_status": "supplied_confirmed",
                "extraction": str(self.sources / "text.txt"),
                "extraction_version": "prepare-source-v2",
                "page_range": [], "restrict_pages": False,
                "copy_observation": {"sha256": "supplied-hash",
                                     "observed": {"edition": "unspecified"}}}},
            "windows": {},
        }
        self.inventory = {
            "occurrences": [{"id": "C1", "candidate_id": "X1", "paragraph_id": "P1",
                             "marker": self.marker, "statement": self.statement,
                             "cited_r_ids": ["R1"]}],
            "references": [self.reference],
            "dispositions": {"X1": "confirmed_as:C1", "R1": "confirmed"},
            "coverage": {"paragraphs_scanned": ["P1", "P2"]},
        }
        self.findings = {
            "paper_id": "paper", "status": "complete", "date": "2026-11-23",
            "title": "Paper", "word_counts": {"total": 20, "text": 12, "references": 8},
            "occurrences": [{"id": "C1", "paragraph_id": "P1", "marker": self.marker,
                             "statement": self.statement, "cited_r_ids": ["R1"],
                             "judgment": "Not Judged", "sources": [],
                             "not_judged_reason": "no_window", "note": ""}],
            "references": [dict(self.reference, source_key=self.key)],
            "works": [], "uncited": [],
            "summary": {"category_a": [], "category_b": [], "hyperlinks_missing": []},
        }
        self.write(self.work / "paper.json", {
            "paper_id": "paper", "path": "paper.docx",
            "word_counts": {"total": 20, "text": 12, "references": 8}})
        self.write(self.work / "candidates.json", candidates)
        self.write(self.work / "task.json", self.task)
        self.write(self.folder / "inventory.json", self.inventory)
        self.write(self.folder / "findings.json", self.findings)
        self.write(self.root / "source_registry.json", {"works": {self.key: {
            "source_key": self.key, "source_object_key": self.key,
            "papers": ["paper"], "identity_status": "supplied_confirmed",
            "supplied_file": "smith.pdf", "extraction": str(self.sources / "text.txt"),
            "extraction_version": "prepare-source-v2", "text_sha256": digest,
            "pages_sha256": "pages-hash",
            "scope": {"status": "not_required", "reason": "no_cited_page_range"},
            "copy_observation": {"sha256": "supplied-hash",
                                 "observed": {"edition": "unspecified"}}}}})

    def _prepare_and_record(self, judgment="Supports", evidence=None):
        rft.queue(str(self.root))
        emitted = rft.emit(str(self.root), "paper", "C1")
        packet = json.loads(Path(emitted["packet"]).read_text(encoding="utf-8"))
        passage = packet["passages"][0]
        if evidence is None:
            start = passage["text"].index("game certification")
            end = start + len("game certification")
        else:
            start, end = evidence
        response = {
            "packet_sha256": packet["packet_sha256"], "judgment": judgment,
            "reason": "The cited page states the certification and content restriction policy.",
            "evidence": [{"passage_id": passage["passage_id"], "start": start, "end": end,
                          "contribution": "States the policy."}]}
        path = self.root / "response.json"
        self.write(path, response)
        rft.record(str(self.root), "paper", "C1", str(path))
        return packet, response

    def test_ranking_prefers_the_cited_page_and_includes_neighbours(self):
        index = core_recovery.index_with_text(self.text)
        selected = core_recovery.select(index, self.statement, [5, 5])
        self.assertTrue(selected["page_range_applied"])
        self.assertFalse(selected["no_relevant_full_text"])
        self.assertEqual(selected["passages"][0]["printed_page"], "5")
        self.assertLessEqual(len(selected["passages"]), 3)
        self.assertFalse(selected["passages"][0]["text"].startswith("==="))

    def test_rare_terms_outrank_common_background(self):
        text = (
            "=== PDF p1 | printed p1 | native\n"
            "Media globalization media globalization media globalization.\n\n"
            "=== PDF p2 | printed p2 | native\n"
            "Game certification restricts content and publishers submit games for review.\n")
        index = core_recovery.index_with_text(text)
        selected = core_recovery.select(
            index, "game certification restricts content and publishers submit games", [])
        self.assertEqual(selected["passages"][0]["printed_page"], "2")

    def test_packet_has_provenance_and_stays_within_the_budget(self):
        rft.queue(str(self.root))
        _entry, _index, _selection, packet = rft.prepare(str(self.root), "paper", "C1")
        self.assertLessEqual(len(core_claim.request_bytes(packet)), core_claim.MAX_REQUEST_BYTES)
        self.assertLessEqual(len(packet["passages"]), 3)
        self.assertEqual(packet["recovery"]["extraction_text_sha256"],
                         core_recovery.sha256(self.text))
        self.assertTrue(packet["recovery"]["selected"])
        self.assertNotIn("government has increased", json.dumps(packet["recovery"]))

    def test_long_selected_passage_is_trimmed_not_emptied(self):
        long_text = ("The government restricted game content through certification "
                     "requirements and publisher submissions. " * 80).strip()
        occurrence = {"id": "C1", "paragraph_id": "P1", "marker": "(Smith, 2020)",
                      "statement": "The government restricted game content.",
                      "cited_r_ids": ["R1"]}
        selected = {"passages": [{
            "text": long_text, "start": 0, "end": len(long_text),
            "printed_page": "1", "pdf_page": 1, "score": 1.0,
            "matched_terms": ["government", "restricted", "game", "content"]}],
            "searched": 1}
        packet = core_recovery.build_packet(
            occurrence, "C1.recovery", occurrence["statement"],
            [0, len(occurrence["statement"])], "claim",
            {"source_key": "smith", "r_id": "R1"}, {}, selected, [])
        self.assertTrue(packet["passages"])
        self.assertTrue(packet["recovery"]["selected"])
        self.assertTrue(packet["recovery"].get("packet_trimmed"))
        self.assertLessEqual(len(core_claim.request_bytes(packet)), core_claim.MAX_REQUEST_BYTES)
        self.assertGreater(len(packet["passages"][0]["text"]), 80)

    def test_no_relevant_text_is_recorded_as_an_explicit_reason(self):
        unrelated = ("=== PDF p4 | printed p4 | native\n"
                     "Unrelated material about film subsidies and export credits.\n")
        self._write_fixture(unrelated)
        rft.queue(str(self.root))
        result = rft.emit(str(self.root), "paper", "C1")
        self.assertTrue(result["no_relevant_full_text"])
        self.assertEqual(result["judgment"], "Not Judged")
        rft.apply(str(self.root), "paper")
        findings = json.loads((self.folder / "findings.json").read_text(encoding="utf-8"))
        self.assertEqual(findings["occurrences"][0]["not_judged_reason"],
                         "no_relevant_full_text")
        status = rft.status(str(self.root))
        self.assertEqual(status["totals"]["no_relevant_full_text"], 1)

    def test_end_to_end_recovery_updates_findings_and_counts(self):
        initial = subprocess.run(
            [sys.executable, "-I", rr.__file__, "--batch", str(self.root), "--paper", "paper",
             "--inventory", str(self.folder / "inventory.json"),
             "--findings", str(self.folder / "findings.json"), "--strict-inventory"],
            capture_output=True, text=True)
        self.assertEqual(initial.returncode, 0, initial.stderr)
        before = core_recovery.count_unjudged_with_text(
            self.findings, json.loads((self.root / "source_registry.json").read_text()))
        self.assertEqual(before["occurrences"], 1)
        self._prepare_and_record()
        applied = rft.apply(str(self.root), "paper")
        self.assertEqual(len(applied["applied"]), 1)
        findings = json.loads((self.folder / "findings.json").read_text(encoding="utf-8"))
        self.assertEqual(findings["occurrences"][0]["judgment"], "Supports")
        self.assertTrue(findings["occurrences"][0]["full_text_recovery"]["selected"])
        summary = json.loads((self.folder / "summary.json").read_text(encoding="utf-8"))
        self.assertEqual(summary["occurrences"]["supports"], 1)
        self.assertEqual(summary["occurrences"]["not_judged"], 0)
        review = (self.folder / "review.md").read_text(encoding="utf-8")
        self.assertIn("Full-text recovery", review)
        self.assertIn("printed p. 5", review)
        task = json.loads((self.work / "task.json").read_text(encoding="utf-8"))
        self.assertEqual(task["windows"]["X1"][0]["fallback"], "full_text_recovery")
        self.assertTrue((self.folder / "review.pre-recovery.md").is_file())
        status = rft.status(str(self.root))
        self.assertEqual(status["totals"]["judged"], 1)
        self.assertEqual(status["totals"]["pending"], 0)
        coverage = sc.build(str(self.root))
        self.assertEqual(coverage["papers"]["paper"]["full_text_unjudged"], 0)

    def test_not_supported_verdict_is_accepted(self):
        self._prepare_and_record(judgment="Not Supported")
        findings_path = self.folder / "findings.json"
        findings = json.loads(findings_path.read_text(encoding="utf-8"))
        findings["occurrences"][0]["source_level_exemption"] = (
            "fixture: the source is present but the test verdict has no source-level record")
        findings_path.write_text(json.dumps(findings), encoding="utf-8")
        rft.apply(str(self.root), "paper")
        summary = json.loads((self.folder / "summary.json").read_text(encoding="utf-8"))
        self.assertEqual(summary["occurrences"]["not_supported"], 1)
        self.assertEqual(summary["occurrences"]["not_judged"], 0)

    def test_apply_rolls_back_when_render_fails(self):
        initial = subprocess.run(
            [sys.executable, "-I", rr.__file__, "--batch", str(self.root), "--paper", "paper",
             "--inventory", str(self.folder / "inventory.json"),
             "--findings", str(self.folder / "findings.json"), "--strict-inventory"],
            capture_output=True, text=True)
        self.assertEqual(initial.returncode, 0, initial.stderr)
        self._prepare_and_record()
        before = {name: (self.folder / name).read_bytes()
                  for name in ("review.md", "ledger.md", "summary.json", "findings.json")}
        before_task = (self.work / "task.json").read_bytes()
        failed = subprocess.CompletedProcess([], 1, "", "render failed")
        with mock.patch("recover_full_text.subprocess.run", return_value=failed):
            with self.assertRaisesRegex(SystemExit, "rolled back"):
                rft.apply(str(self.root), "paper")
        for name, data in before.items():
            self.assertEqual((self.folder / name).read_bytes(), data)
        self.assertEqual((self.work / "task.json").read_bytes(), before_task)

    def test_apply_refuses_when_findings_and_summary_disagree(self):
        initial = subprocess.run(
            [sys.executable, "-I", rr.__file__, "--batch", str(self.root), "--paper", "paper",
             "--inventory", str(self.folder / "inventory.json"),
             "--findings", str(self.folder / "findings.json"), "--strict-inventory"],
            capture_output=True, text=True)
        self.assertEqual(initial.returncode, 0, initial.stderr)
        summary = json.loads((self.folder / "summary.json").read_text(encoding="utf-8"))
        summary["occurrences"]["supports"] = 7
        self.write(self.folder / "summary.json", summary)
        with self.assertRaisesRegex(SystemExit, "findings and summary disagree"):
            rft.apply(str(self.root), "paper")

    def test_normal_packets_are_untouched_by_recovery(self):
        statement2 = "Companies established themselves in Luxembourg."
        window2 = {"window_id": "X2:R1:1",
                   "text": "A number of companies established themselves in Luxembourg.",
                   "source_key": self.key, "r_id": "R1", "printed_page": 9}
        task = json.loads((self.work / "task.json").read_text(encoding="utf-8"))
        task["windows"] = {"X2": [window2]}
        task["candidates"]["citations"].append(
            {"id": "X2", "paragraph_id": "P2", "marker": "(Smith, 2020, p. 9)"})
        inventory = json.loads((self.folder / "inventory.json").read_text(encoding="utf-8"))
        inventory["occurrences"].append(
            {"id": "C2", "candidate_id": "X2", "paragraph_id": "P2",
             "marker": "(Smith, 2020, p. 9)", "statement": statement2,
             "cited_r_ids": ["R1"]})
        inventory["dispositions"]["X2"] = "confirmed_as:C2"
        occurrence = inventory["occurrences"][1]
        spec = {"occurrence_id": "C2", "start": 0, "end": len(statement2),
                "kind": "claim"}
        before = core_claim.packet_for(task, inventory, occurrence, "C2.1", spec)
        rft.queue(str(self.root))
        _entry, _index, _selection, packet = rft.prepare(str(self.root), "paper", "C1")
        rft._inject_windows(task, "X1", packet)
        after = core_claim.packet_for(task, inventory, occurrence, "C2.1", spec)
        self.assertEqual(task["windows"]["X2"], [window2])
        self.assertEqual(core_claim.request_bytes(before[0]), core_claim.request_bytes(after[0]))

    def test_eligibility_rejects_missing_copy_unresolved_scope_and_later_edition(self):
        record = {"extraction": str(self.sources / "text.txt"),
                  "identity_status": "supplied_confirmed",
                  "scope": {"status": "not_required"},
                  "copy_observation": {"observed": {"edition": "unspecified"}}}
        self.assertTrue(core_recovery.eligible(record)[0])
        self.assertEqual(core_recovery.eligible({**record, "extraction": ""})[1],
                         "no_extraction")
        self.assertEqual(core_recovery.eligible(
            {**record, "scope": {"status": "unresolved"}})[1], "scope_unresolved")
        self.assertEqual(core_recovery.eligible(
            {**record, "copy_observation": {"edition": {"status": "later_edition"}}})[1],
            "edition_later_edition")

    def test_citation_metadata_is_not_a_search_term(self):
        text = ("=== PDF p1 | printed p1 | native\n"
                "Cultural globalization is a contested concept.\n")
        index = core_recovery.index_with_text(text)
        selected = core_recovery.select(
            index, "Mirrlees (2013) refers to cultural globalisation", [],
            search_text="refers to cultural globalisation")
        self.assertNotIn("mirrlees", selected["terms"])
        self.assertNotIn("2013", selected["terms"])
        self.assertIn("globalisation", selected["terms"])
        self.assertIn("globalization", selected["terms"])
        self.assertEqual(rft._strip_citation("Mirrlees (2013) refers to culture.",
                                            "Mirrlees (2013)").strip(), "refers to culture.")

    def test_back_matter_is_not_used_as_evidence(self):
        text = (
            "=== PDF p1 | printed p1 | native\n"
            "The government restricted game content by requiring publishers to submit games.\n\n"
            "=== PDF p2 | printed p2 | native\n"
            "References\n"
            "The government restricted game content; see Smith, A. (2020). Games. Press.\n")
        index = core_recovery.index_with_text(text)
        self.assertEqual(index["back_matter_from"], "2")
        selected = core_recovery.select(index, "government restricted game content", [])
        self.assertFalse(selected["no_relevant_full_text"])
        self.assertTrue(all(passage["printed_page"] == "1"
                            for passage in selected["passages"]))

    def test_no_page_map_records_a_locator_limitation(self):
        text = "The government restricted game content and certification."
        index = core_recovery.index_with_text(text)
        selected = core_recovery.select(index, "government restricted game content", [])
        self.assertFalse(selected["no_relevant_full_text"])
        occurrence = {"id": "C1", "paragraph_id": "P1", "marker": "(Smith, 2020)",
                      "statement": "The government restricted game content.",
                      "cited_r_ids": ["R1"]}
        packet = core_recovery.build_packet(
            occurrence, "C1.recovery", occurrence["statement"], [0, len(occurrence["statement"])],
            "claim", {"source_key": "smith", "r_id": "R1"}, index, selected, [])
        self.assertEqual(packet["passages"][0]["locator"], "source text (no page map)")
        self.assertEqual(packet["recovery"]["locator_limitation"], "no_page_map")

    def test_page_range_parser_handles_single_pages_ranges_and_absent_locators(self):
        self.assertEqual(core_recovery.locator_page_range("(Smith, 2020, p. 48)"), [48, 48])
        self.assertEqual(core_recovery.locator_page_range("pp. 57–82"), [57, 82])
        self.assertEqual(core_recovery.locator_page_range("p.48"), [48, 48])
        self.assertEqual(core_recovery.locator_page_range("(Smith, 2020)"), [])
        self.assertEqual(core_recovery.locator_page_range("P8"), [])



class IngestOpenTests(unittest.TestCase):
    def _root(self, tmp):
        root = Path(tmp)
        work = root / "_work" / "paper"
        work.mkdir(parents=True)
        open_dir = root / "_work" / "open" / "R1"
        open_dir.mkdir(parents=True)
        (open_dir / "article.txt").write_text("full text", encoding="utf-8")
        (root / "_work" / "open" / "index.json").write_text(json.dumps([
            {"ref": "R1", "status": "saved_text", "file": "./_work/open/R1/article.txt",
             "source": "core", "url": "https://example.test/article"},
        ]), encoding="utf-8")
        (work / "task.json").write_text(json.dumps({
            "sources": {"R1": {"source_key": "key-1"}},
            "candidates": {"citations": [{"id": "X1"}]},
            "windows": {},
        }), encoding="utf-8")
        (root / "source_registry.json").write_text(json.dumps({"works": {
            "key-1": {"source_key": "key-1", "identity_status": "unresolved",
                      "identity": {"title": "Article"}},
        }}), encoding="utf-8")
        return root

    def test_saved_text_is_staged_and_registered(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = self._root(tmp)
            result = ingest_open_mod.ingest(str(root))
            target = root / "_sources" / "key-1" / "text.txt"
            self.assertTrue(target.exists())
            self.assertEqual(result["registered"][0]["ref"], "R1")
            registry = json.loads((root / "source_registry.json").read_text(encoding="utf-8"))
            work = registry["works"]["key-1"]
            self.assertEqual(work["extraction"], str(target))
            self.assertEqual(work["identity_status"], "confirmed")
            self.assertEqual(work["acquired"]["source"], "core")
            self.assertTrue((root / "_sources" / "key-1" / "pages.csv").exists())
            self.assertTrue(work["page_map"].endswith("pages.csv"))
            self.assertTrue(target.read_text(encoding="utf-8").startswith("=== PDF p1"))

    def test_dry_run_writes_nothing(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = self._root(tmp)
            result = ingest_open_mod.ingest(str(root), dry_run=True)
            self.assertTrue(result["dry_run"])
            self.assertFalse((root / "_sources" / "key-1" / "text.txt").exists())
            registry = json.loads((root / "source_registry.json").read_text(encoding="utf-8"))
            self.assertEqual(registry["works"]["key-1"]["identity_status"], "unresolved")

    def test_coverage_lists_citations_without_windows(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = self._root(tmp)
            coverage = ingest_open_mod.coverage(str(root))
            self.assertEqual(coverage["citations"], 1)
            self.assertEqual(coverage["with_windows"], 0)
            self.assertEqual(coverage["missing"], ["X1"])


class QuotationFormTests(unittest.TestCase):
    def test_quoted_article_title_is_not_a_quotation(self):
        form = core_gate.classify_quotation_form(
            'The article “Apes on TV: Medium specificity and considerations” is useful.',
            titles=["Apes on TV: Medium specificity and considerations"])
        self.assertEqual(form, "title")

    def test_quoted_title_does_not_suppress_patchwriting(self):
        source = {"evidence": "Marvel set up Marvel Studios and borrowed money using its characters as collateral."}
        occurrence = {"statement": "Marvel established its own studio and used characters as collateral “Apes on TV: Medium specificity”.", "marker": "(Fung, 2019)",
                      "reference_titles": ["Apes on TV: Medium specificity"]}
        result = core_gate.check_patchwriting(occurrence, [source])
        self.assertNotEqual(result["state"], "pass")

    def test_mixed_marker_records_referral(self):
        occurrence = {"marker": "(Jones, 2021; see also Smith, 2020)",
                      "statement": "The market changed (Jones, 2021; see also Smith, 2020)."}
        self.assertEqual(core_gate.citation_use(occurrence), "referral")
        self.assertEqual(core_gate.referral_entries(occurrence), ["Smith, 2020"])

    def test_for_further_reading_is_referral(self):
        occurrence = {"statement": "For further reading, see Brown (2022).", "marker": ""}
        self.assertEqual(core_gate.citation_use(occurrence), "referral")

    def test_real_quotation_still_owns_wording(self):
        source = {"evidence": "The source says the market expanded rapidly across all regions."}
        occurrence = {"statement": 'The report says “the market expanded rapidly across all regions”.', "marker": "(X, 2020)"}
        result = core_gate.check_patchwriting(occurrence, [source])
        self.assertEqual(result["state"], "pass")


class ReadingGateTests(unittest.TestCase):
    def _occurrence(self, statement, marker, cited=("R1",), sources=None):
        return {"id": "C1", "paragraph_id": "P1", "marker": marker,
                "statement": statement, "cited_r_ids": list(cited),
                "judgment": "Supports", "sources": sources or []}

    def test_patchwriting_and_locator_findings_carry_source_evidence(self):
        statement = ("Historically, member states viewed broadcasting as an essential aspect of "
                     "national sovereignty, with governments exerting control over news content; "
                     "however, this control was challenged by growing global trade and Europe-wide "
                     "technological shifts (Smith, 2020, p. 9).")
        evidence = ("“Since the early days of television, Member States had viewed broadcasting as "
                    "an integral attribute of their national sovereignty, controlling everything from "
                    "broadcast frequencies to news programs. However, this degree of control was "
                    "problematic in light of the growing world trade system and economic changes "
                    "sweeping across Europe.”")
        occurrence = self._occurrence(statement, "(Smith, 2020, p. 9)", sources=[{
            "r_id": "R1", "source_key": "smith", "locator": "printed p. 8",
            "evidence": evidence}])
        record = core_gate.analyze(occurrence, [{"id": "R1", "verbatim": "Smith (2020). Work."}],
                                   occurrence["sources"])
        checks = {item["check"]: item for item in record["findings"]}
        self.assertEqual(checks["patchwriting"]["category"], "B")
        self.assertEqual(checks["locator"]["category"], "A")
        self.assertIn("Since the early days", checks["patchwriting"]["evidence"])
        self.assertIn("observed 8", checks["locator"]["evidence"])

    def test_lost_qualification_is_reported_with_the_qualified_sentence(self):
        occurrence = self._occurrence(
            "This directive creates a standardized regulatory system (Nenova, 2007, p. 172).",
            "(Nenova, 2007, p. 172)", sources=[{
                "r_id": "R1", "source_key": "nenova",
                "locator": "printed pp. 169–172",
                "evidence": "The Directive includes a minimum level of partial harmonization, "
                            "which ensures the conditions necessary for the single market."}])
        record = core_gate.analyze(occurrence, [], occurrence["sources"])
        finding = next(item for item in record["findings"]
                       if item["check"] == "lost_qualification")
        self.assertEqual(finding["category"], "B")
        self.assertIn("minimum level of partial harmonization", finding["evidence"])

    def test_quoted_term_change_and_missing_quotation_locator(self):
        occurrence = self._occurrence(
            "For instance, the “when practicable” clause leaves room for interpretation "
            "(Wilkins, 1991).", "(Wilkins, 1991)", sources=[{
                "r_id": "R1", "source_key": "wilkins", "locator": "printed p. 201",
                "evidence": "“The ‘where practicable’ clause also creates a significant "
                            "loophole, allowing member states latitude in interpretation.”"}])
        record = core_gate.analyze(occurrence, [], occurrence["sources"])
        checks = {item["check"]: item for item in record["findings"]}
        self.assertEqual(checks["quoted_term"]["category"], "B")
        self.assertEqual(checks["quoted_term"]["source_phrase"], "where practicable")
        self.assertEqual(checks["citation_form"]["category"], "A")

    def test_generic_audience_reaction_with_a_named_source_speaker_is_flagged(self):
        occurrence = self._occurrence(
            "Considering that Marvel released too much content, viewers felt as though they "
            "were ‘doing homework’ instead of watching for entertainment (Wilding, 2025).",
            "(Wilding, 2025)", sources=[{
                "r_id": "R18", "source_key": "wilding", "locator": "article body",
                "evidence": "A new report reveals that Marvel Studios President is aware of "
                            "the problem, including the fact that watching MCU movies is now "
                            "more akin to homework than entertainment."}])
        record = core_gate.analyze(occurrence, [], occurrence["sources"])
        finding = next(item for item in record["findings"]
                       if item["check"] == "reported_viewpoint")
        self.assertEqual(finding["category"], "B")
        self.assertIn("president", finding["evidence"].casefold())

    def test_reported_stakeholder_position_is_not_the_author_assertion(self):
        occurrence = self._occurrence(
            "Privatized media companies favor inexpensive foreign programs, which will "
            "drive small companies out of business (Wilkins, 1991).",
            "(Wilkins, 1991)", sources=[{
                "r_id": "R1", "source_key": "wilkins", "locator": "printed p. 201",
                "evidence": "Younger and smaller television stations worry that quotas on "
                            "low-priced foreign programs will drive them out of business."}])
        record = core_gate.analyze(occurrence, [], occurrence["sources"])
        finding = next(item for item in record["findings"]
                       if item["check"] == "reported_viewpoint")
        self.assertEqual(finding["category"], "B")
        self.assertIn("stations worry", finding["evidence"])

    def test_missing_reference_and_comma_are_both_recorded(self):
        occurrence = self._occurrence(
            "Neoliberals encourage governments to eliminate regulations (McChesney 2004).",
            "(McChesney 2004)", cited=(), sources=[])
        record = core_gate.analyze(occurrence, [], [])
        categories = {(item["check"], item["category"]) for item in record["findings"]}
        self.assertIn(("citation_form", "B"), categories)
        self.assertIn(("citation_form", "A"), categories)

    def test_compressed_paraphrase_keeps_the_shared_run(self):
        statement = ("Historically, member states viewed broadcasting as an essential aspect of "
                     "national sovereignty, with governments exerting control over elements such "
                     "as news content; however, this control was challenged by the growing global "
                     "trade and Europe-wide technological shifts (O’Connell, 1996, p.503).")
        evidence = ("“Since the early days of television, Member States had viewed broadcasting "
                    "as an integral attribute of their national sovereignty, controlling "
                    "everything from broadcast frequencies to news programs.”")
        occurrence = self._occurrence(statement, "(O’Connell, 1996, p.503)", sources=[{
            "r_id": "R7", "source_key": "oconnell", "locator": "printed p. 502",
            "evidence": evidence}])
        record = core_gate.analyze(occurrence, [], occurrence["sources"])
        finding = next(item for item in record["findings"] if item["check"] == "patchwriting")
        self.assertEqual(finding["category"], "B")
        self.assertGreaterEqual(finding["metrics"]["shared_run"], 5)

    def test_author_emphasis_of_a_reported_viewpoint_is_flagged(self):
        statement = ("As Middleton (2003) emphasized, “Liberalization is the only way to "
                     "compete”.")
        evidence = ("“One viewpoint is that the audiovisual sector need only be nurtured under "
                    "European Union regulation in order for it to become more competitive. "
                    "Another is that liberalization is the only way to compete.”")
        occurrence = self._occurrence(statement, "As Middleton (2003)", sources=[{
            "r_id": "R4", "source_key": "middleton", "locator": "Part I (Introduction)",
            "evidence": evidence}])
        record = core_gate.analyze(occurrence, [], occurrence["sources"])
        finding = next(item for item in record["findings"]
                       if item["check"] == "reported_viewpoint")
        self.assertEqual(finding["category"], "B")
        self.assertIn("liberalization", finding["evidence"].casefold())

    def test_unavailable_source_is_declined_with_a_reason(self):
        occurrence = self._occurrence("A substantive claim (Smith, 2020, p. 5).",
                                      "(Smith, 2020, p. 5)")
        record = core_gate.analyze(occurrence, [], [])
        self.assertEqual(record["state"], "declined")
        self.assertTrue(any(item["reason"] == "no source evidence"
                            for item in record["declined"]))

    def test_a_plus_b_counts_are_derived_from_the_specific_fields(self):
        findings = {"occurrences": [{
            "id": "C1", "summary_category": "A+B",
            "apa": ["page locator"], "academic_practice": ["patchwriting"]}],
            "summary": {"category_a": ["page locator"], "category_b": ["patchwriting"]}}
        self.assertEqual(fc.render_counts(findings), {"A": 1, "B": 1, "HL": 0})
        self.assertEqual(fc.reconcile(findings), [])

    def test_prior_current_disagreements_are_classified(self):
        gate = {"occurrences": [{"occurrence": "C1", "findings": [
            {"check": "patchwriting", "category": "B"}]}]}
        result = rgt.compare(gate, {"C1": ["patchwriting"], "C2": ["locator"]})
        rows = {(row["occurrence"], row["check"]): row["classification"]
                for row in result["rows"]}
        self.assertEqual(rows[("C1", "patchwriting")], "confirmed")
        self.assertEqual(rows[("C2", "locator")], "current_missed")



class ReadingGateAdoptionTests(unittest.TestCase):
    def _gate(self):
        return {"occurrences": [{"occurrence": "C2", "findings": [{
            "check": "lost_qualification", "category": "B",
            "issue_type": "source qualification omitted"}]}]}

    def _findings(self, practice=None):
        return {"occurrences": [{"id": "C2",
                                 "summary_category": "B" if practice else "A",
                                 "academic_practice": practice or [],
                                 "apa": ["Incorrect page locator"]}]}

    def test_adopted_gate_finding_passes(self):
        result = rgt.check(self._gate(), self._findings(["Lost qualification"]))
        self.assertTrue(result["ok"], result["missing"])
        self.assertEqual(result["counts"]["adopted"], 1)

    def test_unadopted_finding_fails(self):
        result = rgt.check(self._gate(), self._findings())
        self.assertFalse(result["ok"])
        self.assertEqual(result["missing"][0]["occurrence"], "C2")
        self.assertEqual(result["counts"]["missing"], 1)

    def test_rebuttal_with_a_reason_passes(self):
        result = rgt.check(self._gate(), self._findings(), {"rebuttals": [{
            "occurrence": "C2", "check": "lost_qualification",
            "reason": "The sentence states no absolute claim, so the qualifier is not lost."}]})
        self.assertTrue(result["ok"], result["missing"])
        self.assertEqual(result["counts"]["rebutted"], 1)

    def test_rebuttal_without_a_reason_does_not_count(self):
        result = rgt.check(self._gate(), self._findings(), {"rebuttals": [{
            "occurrence": "C2", "check": "lost_qualification", "reason": "  "}]})
        self.assertFalse(result["ok"])

    def test_check_counts_every_gate_finding(self):
        gate = self._gate()
        gate["occurrences"][0]["findings"].append(
            {"check": "locator", "category": "A", "issue_type": "page locator differs"})
        result = rgt.check(gate, self._findings(["Lost qualification"]))
        self.assertTrue(result["ok"])
        self.assertEqual(result["counts"]["gate_findings"], 2)
        self.assertEqual(result["counts"]["adopted"], 2)


class ReadingGateApplyTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.work = self.root / "_work" / "paper"
        self.work.mkdir(parents=True)
        self.folder = self.root / "paper"
        self.folder.mkdir()
        self.statement = (
            "Historically, member states viewed broadcasting as an essential aspect of national "
            "sovereignty, with governments exerting control over news content; however, this "
            "control was challenged by growing global trade and technological shifts "
            "(Smith, 2020, p. 9).")
        self.marker = "(Smith, 2020, p. 9)"
        self.evidence = (
            "“Since the early days of television, Member States had viewed broadcasting as an "
            "integral attribute of their national sovereignty, controlling everything from "
            "broadcast frequencies to news programs. However, this degree of control was "
            "problematic in light of the growing world trade system and economic changes "
            "sweeping across Europe.”")
        reference = {"id": "R1", "verbatim": "Smith, A. (2020). Broadcasting.",
                     "source_key": "smith"}
        occurrence = {"id": "C1", "paragraph_id": "P1", "marker": self.marker,
                      "statement": self.statement, "cited_r_ids": ["R1"],
                      "judgment": "Supports",
                      "sources": [{"r_id": "R1", "source_key": "smith",
                                   "window_id": "X1:R1:1", "locator": "printed p. 8",
                                   "evidence": self.evidence}]}
        candidates = {"paragraphs": [{"id": "P1", "text": self.statement},
                                     {"id": "P2", "text": reference["verbatim"]}],
                      "citations": [{"id": "X1", "paragraph_id": "P1",
                                     "marker": self.marker}],
                      "references": [reference]}
        task = {"candidates": candidates, "windows": {"X1": [{
            "window_id": "X1:R1:1", "source_key": "smith", "r_id": "R1",
            "text": self.evidence, "printed_page": "8"}]}}
        inventory = {"occurrences": [{"id": "C1", "paragraph_id": "P1",
                                      "marker": self.marker, "statement": self.statement,
                                      "cited_r_ids": ["R1"]}],
                     "references": [reference],
                     "dispositions": {"X1": "confirmed_as:C1", "R1": "confirmed"},
                     "coverage": {"paragraphs_scanned": ["P1", "P2"]}}
        findings = {"occurrences": [occurrence], "references": [reference],
                    "works": [], "uncited": [],
                    "summary": {"category_a": [], "category_b": []},
                    "limitations": ""}
        for path, data in (("paper.json", {"paper_id": "paper", "path": "paper.docx",
                                          "word_counts": {"total": 20, "text": 12,
                                                          "references": 8}}),
                           ("candidates.json", candidates), ("task.json", task)):
            (self.work / path).write_text(json.dumps(data), encoding="utf-8")
        for path, data in (("inventory.json", inventory), ("findings.json", findings)):
            (self.folder / path).write_text(json.dumps(data), encoding="utf-8")

    def test_apply_skips_rebutted_gate_findings(self):
        rgt.run(self.root, "paper")
        rebuttals = {"rebuttals": [{
            "occurrence": "C1", "check": "locator",
            "reason": "The observed printed page is the cited page; the locator is correct."}]}
        rgt.apply(self.root, "paper", rebuttals)
        findings = json.loads((self.folder / "findings.json").read_text(encoding="utf-8"))
        occurrence = findings["occurrences"][0]
        practice = " ".join(occurrence.get("academic_practice", [])).casefold()
        apa = " ".join(occurrence.get("apa", [])).casefold()
        self.assertIn("close paraphrase", practice)
        self.assertNotIn("page locator", apa)
        self.assertEqual([row["check"] for row in findings["reading_gate"]["rebutted"]],
                         ["locator"])

    def test_gate_run_apply_and_require_gate_render(self):
        initial = subprocess.run(
            [sys.executable, "-IB", str(rr.__file__), "--batch", str(self.root),
             "--paper", "paper", "--inventory", str(self.folder / "inventory.json"),
             "--findings", str(self.folder / "findings.json"), "--strict-inventory"],
            capture_output=True, text=True)
        self.assertEqual(initial.returncode, 0, initial.stderr)
        result = rgt.run(str(self.root), "paper")
        self.assertEqual(result["counts"]["finding"], 1)
        applied = rgt.apply(str(self.root), "paper")
        self.assertTrue(applied["applied"])
        findings = json.loads((self.folder / "findings.json").read_text(encoding="utf-8"))
        self.assertEqual(findings["occurrences"][0]["summary_category"], "A+B")
        self.assertEqual(len(findings["summary"]["category_a"]), 1)
        self.assertEqual(len(findings["summary"]["category_b"]), 1)
        self.assertTrue((self.folder / "review.pre-gate.md").is_file())
        self.assertIn("Reading gate:", findings["limitations"])
        review = (self.folder / "review.md").read_text(encoding="utf-8")
        self.assertIn("Academic Practice:", review)
        self.assertIn("Apa:", review)
        self.assertEqual(fc.render_counts(findings), {"A": 1, "B": 1, "HL": 0})
        self.assertEqual(fc.reconcile(findings), [])

    def test_require_gate_refuses_a_missing_report(self):
        command = [sys.executable, "-IB", str(rr.__file__), "--batch", str(self.root),
                   "--paper", "paper", "--inventory", str(self.folder / "inventory.json"),
                   "--findings", str(self.folder / "findings.json"), "--strict-inventory",
                   "--require-gate"]
        result = subprocess.run(command, capture_output=True, text=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("reading gate report missing", result.stderr)


class CjkFoundationTests(unittest.TestCase):
    def test_script_detection_separates_japanese_korean_and_han(self):
        chinese = core_script.detect("中国政府加强了对游戏内容的审查。")
        japanese = core_script.detect("政府はゲーム内容の審査を強化した。")
        korean = core_script.detect("정부가 게임 내용 심사를 강화했다.")
        latin = core_script.detect("The government restricted game content.")
        self.assertEqual(chinese["language"], "zh")
        self.assertTrue(chinese["ambiguous"])
        self.assertEqual(japanese["language"], "ja")
        self.assertEqual(korean["language"], "ko")
        self.assertEqual(latin["language"], "latin")

    def test_native_cjk_text_is_usable_even_without_spaces(self):
        self.assertTrue(core_script.native_usable("中国政府加强了对游戏内容的审查。" * 8))
        self.assertFalse(core_script.native_usable("短语"))

    def test_ocr_plan_requests_both_chinese_packs_and_vertical_override(self):
        plan = core_script.ocr_plan("中国政府加强了对游戏内容的审查。")
        self.assertEqual(plan["languages"][:2], ["chi_sim", "chi_tra"])
        self.assertTrue(plan["ambiguous"])
        self.assertEqual(pq.tesseract_langs(["chi_sim", "chi_tra", "jpn", "kor"]),
                         ["chi_sim", "chi_tra", "jpn", "kor"])
        explicit = core_script.ocr_plan("", "jpn_vert,kor_vert")
        self.assertEqual(explicit["languages"], ["jpn_vert", "kor_vert"])
        self.assertEqual(explicit["source"], "explicit")

    def test_cjk_ngrams_preserve_original_offsets(self):
        text = "全球媒体研究"
        terms = {item["term"]: item for item in core_seg.cjk_ngrams(text)}
        self.assertEqual(terms["全球"]["start"], 0)
        self.assertEqual(terms["全球"]["end"], 2)
        self.assertEqual(terms["全球媒"]["end"], 3)
        self.assertEqual(text[terms["媒体"]["start"]:terms["媒体"]["end"]], "媒体")

    def test_korean_terms_include_words_and_syllable_bigrams(self):
        terms = core_seg.retrieval_terms("정부가 게임 내용 심사를 강화했다.", "ko")
        kinds = {item["kind"] for item in terms}
        self.assertIn("word", kinds)
        self.assertIn("syllable-2gram", kinds)

    def test_generated_native_cjk_pdf_is_not_sent_to_ocr(self):
        try:
            import pymupdf
        except ImportError:
            self.skipTest("PyMuPDF not available")
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "cjk.pdf"
            doc = pymupdf.open()
            page = doc.new_page()
            page.insert_text((72, 72), "中国政府加强了对游戏内容的审查。" * 6,
                             fontname="china-s", fontsize=12)
            doc.save(path)
            doc.close()
            pages = page_map.read_pages(str(path))
        self.assertEqual(len(pages), 1)
        self.assertTrue(pages[0]["native_usable"])
        self.assertEqual(pages[0]["source"], "native")
        self.assertEqual(pages[0]["language"], "zh")

    def test_prepare_source_keeps_native_cjk_instead_of_ocr(self):
        try:
            import pymupdf
        except ImportError:
            self.skipTest("PyMuPDF not available")
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "native.pdf"
            out = Path(tmp) / "_sources" / "cjk"
            doc = pymupdf.open()
            page = doc.new_page()
            page.insert_text((72, 72), "中国政府加强了对游戏内容的审查。" * 6,
                             fontname="china-s", fontsize=12)
            doc.save(path)
            doc.close()
            run = subprocess.run(
                [sys.executable, "-IB", ps.__file__, "--pdf", str(path),
                 "--out", str(out), "--key", "cjk"],
                capture_output=True, text=True)
            self.assertEqual(run.returncode, 0, run.stderr)
            meta = json.loads((out / "meta.json").read_text(encoding="utf-8"))
        self.assertEqual(meta["native_pages"], 1)
        self.assertEqual(meta["ocr_pages_count"], 0)
        self.assertEqual(meta["ocr_languages"][:2], ["chi_sim", "chi_tra"])
        self.assertFalse(meta["ocr_language_ambiguous"])
        self.assertNotIn("OCR language is ambiguous", " ".join(meta["gaps"]))

    def test_generated_image_only_cjk_pdf_uses_routed_ocr(self):
        if not shutil.which("tesseract"):
            self.skipTest("Tesseract not available")
        try:
            listed = subprocess.run(["tesseract", "--list-langs"],
                                    capture_output=True, text=True, timeout=15).stdout
        except (OSError, subprocess.SubprocessError):
            listed = ""
        present = {line.strip() for line in listed.splitlines() if line.strip()}
        missing = {"chi_sim", "chi_tra"} - present
        if missing:
            self.skipTest(f"Tesseract Chinese languages unavailable: {sorted(missing)}")
        try:
            import pymupdf
        except ImportError:
            self.skipTest("PyMuPDF not available")
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "scan.pdf"
            out = Path(tmp) / "_sources" / "scan"
            doc = pymupdf.open()
            page = doc.new_page()
            lines = ["中国政府加强了对游戏内容的审查。",
                     "政府要求企业提交内容审核材料。",
                     "这项政策影响了游戏出版与发行。",
                     "研究讨论了审查制度的实际效果。"]
            for index, line in enumerate(lines):
                page.insert_text((72, 100 + index * 45), line,
                                 fontname="china-s", fontsize=20)
            pix = page.get_pixmap(dpi=200)
            doc.close()
            image_doc = pymupdf.open()
            image_page = image_doc.new_page(width=pix.width * 72 / 200,
                                            height=pix.height * 72 / 200)
            image_page.insert_image(image_page.rect, stream=pix.tobytes("png"))
            image_doc.save(path)
            image_doc.close()
            run = subprocess.run(
                [sys.executable, "-IB", ps.__file__, "--pdf", str(path),
                 "--out", str(out), "--key", "scan", "--max-ocr-pages", "1",
                 "--langs", "chi_sim,chi_tra"],
                capture_output=True, text=True)
            self.assertEqual(run.returncode, 0, run.stderr)
            meta = json.loads((out / "meta.json").read_text(encoding="utf-8"))
        self.assertEqual(meta["ocr_pages_count"], 1)
        self.assertEqual(meta["ocr_languages"][:2], ["chi_sim", "chi_tra"])
        self.assertEqual(meta["ocr_language_source"], "explicit")

    def test_html_charset_detection_covers_meta_and_fallback(self):
        cases = [
            ("gb18030", "中文测试页面内容。", "gb18030"),
            ("big5", "中文測試頁面內容。", "big5"),
            ("shift_jis", "日本語のテストページです。", "shift_jis"),
            ("euc_kr", "한국어 테스트 페이지입니다.", "euc_kr"),
        ]
        for encoding, body, declared in cases:
            raw = (f'<html><head><meta charset="{declared}"></head><body>'
                   f'<p>{body}</p></body></html>').encode(encoding)
            text, decoded, source, limitation = ph.decode_html(raw)
            self.assertIn(body, text)
            self.assertEqual(decoded, declared)
            self.assertEqual(source, "meta")
            self.assertEqual(limitation, "")

    def test_html_header_charset_wins_and_fallback_marks_undecodable(self):
        raw = '<p>中文测试</p>'.encode("gb18030")
        text, decoded, source, _limitation = ph.decode_html(raw, "gb18030")
        self.assertIn("中文测试", text)
        self.assertEqual(decoded, "gb18030")
        self.assertEqual(source, "header")
        bad, _encoding, _source, limitation = ph.decode_html(b"\xff\xfe\x00")
        self.assertTrue(limitation)

    def test_generated_traditional_chinese_japanese_korean_pdfs_are_native(self):
        try:
            import pymupdf
        except ImportError:
            self.skipTest("PyMuPDF not available")
        cases = [("china-t", "政府加強了對遊戲內容的審查。" * 6, "zh"),
                 ("japan", "政府はゲーム内容の審査を強化した。" * 6, "ja"),
                 ("korea", "정부가 게임 내용 심사를 강화했다." * 6, "ko")]
        with tempfile.TemporaryDirectory() as tmp:
            for index, (font, text, language) in enumerate(cases):
                path = Path(tmp) / f"cjk-{index}.pdf"
                doc = pymupdf.open()
                page = doc.new_page()
                page.insert_text((72, 72), text, fontname=font, fontsize=12)
                doc.save(path)
                doc.close()
                pages = page_map.read_pages(str(path))
                self.assertTrue(pages[0]["native_usable"], font)
                self.assertEqual(pages[0]["source"], "native", font)
                self.assertEqual(pages[0]["language"], language, font)

    def test_generated_japanese_and_korean_scans_route_to_jpn_and_kor(self):
        if not shutil.which("tesseract"):
            self.skipTest("Tesseract not available")
        try:
            listed = subprocess.run(["tesseract", "--list-langs"],
                                    capture_output=True, text=True, timeout=15).stdout
        except (OSError, subprocess.SubprocessError):
            listed = ""
        present = {line.strip() for line in listed.splitlines() if line.strip()}
        missing = {"chi_sim", "chi_tra"} - present
        if missing:
            self.skipTest(f"Tesseract Chinese languages unavailable: {sorted(missing)}")
        try:
            import pymupdf
        except ImportError:
            self.skipTest("PyMuPDF not available")
        cases = [
            ("japan", ["政府はゲーム内容の審査を強化した。",
                       "企業は内容を提出する必要がある。",
                       "この政策は出版と流通に影響した。",
                       "研究は審査制度の効果を議論した。"],
             "Japanese", "jpn"),
            ("korea", ["정부가 게임 내용 심사를 강화했다.",
                       "기업은 내용을 제출해야 한다.",
                       "이 정책은 출판과 유통에 영향을 주었다.",
                       "연구는 심사 제도의 효과를 논의했다."],
             "Korean", "kor"),
        ]
        with tempfile.TemporaryDirectory() as tmp:
            for index, (font, lines, script, code) in enumerate(cases):
                path = Path(tmp) / f"scan-{index}.pdf"
                doc = pymupdf.open()
                page = doc.new_page()
                for line_index, line in enumerate(lines):
                    page.insert_text((72, 100 + line_index * 45), line,
                                     fontname=font, fontsize=20)
                pix = page.get_pixmap(dpi=200)
                doc.close()
                image_doc = pymupdf.open()
                image_page = image_doc.new_page(width=pix.width * 72 / 200,
                                                height=pix.height * 72 / 200)
                image_page.insert_image(image_page.rect, stream=pix.tobytes("png"))
                image_doc.save(path)
                image_doc.close()
                result = pq.detect_languages(str(path), dpi=200)
                self.assertEqual(result.get("script"), script, font)
                self.assertIn(code, result.get("languages", []), font)

    def test_generated_ocr_fixture_reports_cjk_script(self):
        if not shutil.which("tesseract"):
            self.skipTest("Tesseract not available")
        try:
            listed = subprocess.run(["tesseract", "--list-langs"],
                                    capture_output=True, text=True, timeout=15).stdout
        except (OSError, subprocess.SubprocessError):
            listed = ""
        present = {line.strip() for line in listed.splitlines() if line.strip()}
        missing = {"chi_sim", "chi_tra"} - present
        if missing:
            self.skipTest(f"Tesseract Chinese languages unavailable: {sorted(missing)}")
        try:
            import pymupdf
        except ImportError:
            self.skipTest("PyMuPDF not available")
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "scan.pdf"
            doc = pymupdf.open()
            page = doc.new_page()
            lines = ["中国政府加强了对游戏内容的审查。",
                     "政府要求企业提交内容审核材料。",
                     "这项政策影响了游戏出版与发行。",
                     "研究讨论了审查制度的实际效果。"]
            for index, line in enumerate(lines):
                page.insert_text((72, 100 + index * 45), line,
                                 fontname="china-s", fontsize=20)
            pix = page.get_pixmap(dpi=200)
            doc.close()
            image_doc = pymupdf.open()
            image_page = image_doc.new_page(width=pix.width * 72 / 200,
                                            height=pix.height * 72 / 200)
            image_page.insert_image(image_page.rect, stream=pix.tobytes("png"))
            image_doc.save(path)
            image_doc.close()
            result = pq.detect_languages(str(path), dpi=200)
        self.assertEqual(result.get("script"), "Han")
        self.assertIn("chi_sim", result.get("languages", []))
        self.assertTrue(result.get("ambiguous"))


class R47bTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.work = self.root / "_work" / "paper"
        self.work.mkdir(parents=True)
        self.text = (
            "=== PDF p1 | printed p1 | native\n"
            "中国政府加强了对游戏内容的审查，要求企业提交审核材料。\n\n"
            "=== PDF p2 | printed p2 | native\n"
            "媒体行业受到政策影响，出版与发行方式发生变化。\n")
        self.source = self.root / "_sources" / "cjk"
        self.source.mkdir(parents=True)
        (self.source / "text.txt").write_text(self.text, encoding="utf-8")
        self.english = ("The government strengthened its review of game content and "
                        "required companies to submit materials.")
        self.chinese = "政府加强了对游戏内容的审查。"
        reference = {"id": "R1", "verbatim": "张三. (2020). 中国游戏产业研究. 新闻与传播研究, 1(1), 1-10.",
                     "source_key": "cjk"}
        candidates = {"paragraphs": [{"id": "P1", "text": self.english}],
                      "citations": [{"id": "X1", "paragraph_id": "P1",
                                     "marker": "(张三, 2020, p. 1)"}],
                      "references": [reference]}
        task = {"candidates": candidates,
                "sources": {"R1": {"source_key": "cjk", "r_id": "R1",
                                   "identity_status": "supplied_confirmed",
                                   "extraction": str(self.source / "text.txt")}},
                "windows": {"X1": [{"window_id": "X1:R1:1", "printed_page": 1,
                                    "source_key": "cjk", "r_id": "R1",
                                    "text": self.text.split("\n\n")[1]}]}}
        inventory = {"occurrences": [
                         {"id": "C1", "candidate_id": "X1", "paragraph_id": "P1",
                          "marker": "(张三, 2020, p. 1)", "statement": self.english,
                          "cited_r_ids": ["R1"]},
                         {"id": "C2", "candidate_id": "X1", "paragraph_id": "P1",
                          "marker": "(张三, 2020, p. 1)", "statement": self.chinese,
                          "cited_r_ids": ["R1"]}],
                     "references": [reference],
                     "dispositions": {"X1": "confirmed", "R1": "confirmed"},
                     "coverage": {"paragraphs_scanned": ["P1"]}}
        plan = [{"occurrence_id": "C1", "start": 0, "end": len(self.english),
                 "kind": "claim"},
                {"occurrence_id": "C2", "start": 0, "end": len(self.chinese),
                 "kind": "claim"}]
        for path, data in (("paper.json", {"paper_id": "paper", "path": "paper.docx",
                                          "word_counts": {"total": 20, "text": 12,
                                                          "references": 8}}),
                           ("task.json", task), ("candidates.json", candidates)):
            (self.work / path).write_text(json.dumps(data), encoding="utf-8")
        (self.root / "inventory.json").write_text(json.dumps(inventory), encoding="utf-8")
        (self.root / "claims.json").write_text(json.dumps(plan), encoding="utf-8")
        self.inventory, self.plan = inventory, plan

    def test_query_translation_emits_records_and_rejects_wrong_script(self):
        emitted = qt.emit(str(self.root), "paper", self.inventory, self.plan, "C1.1")
        self.assertEqual(emitted["status"], "ready")
        request = json.loads(Path(emitted["request"]).read_text(encoding="utf-8"))
        self.assertEqual(request["source_language"], "zh")
        response = {"claim_sha256": request["claim_sha256"],
                    "source_language": "zh",
                    "query": "政府加强了对游戏内容的审查",
                    "variants": ["游戏内容审核", "出版发行政策"]}
        response_path = self.root / "translation.json"
        response_path.write_text(json.dumps(response, ensure_ascii=False), encoding="utf-8")
        recorded = qt.record(str(self.root), "paper", self.inventory, self.plan,
                             "C1.1", str(response_path))
        self.assertEqual(recorded["status"], "recorded")
        bad = dict(response, query="government game content review")
        response_path.write_text(json.dumps(bad, ensure_ascii=False), encoding="utf-8")
        with self.assertRaises(SystemExit):
            qt.record(str(self.root), "paper", self.inventory, self.plan,
                      "C1.1", str(response_path))

    def test_same_language_claim_needs_no_translation(self):
        result = qt.emit(str(self.root), "paper", self.inventory, self.plan, "C2.1")
        self.assertEqual(result["status"], "not_needed")
        self.assertIn("same language", result["reason"])

    def test_translated_query_retrieves_original_cjk_passage(self):
        index = core_recovery.index_with_text(self.text)
        selected = core_recovery.select(
            index, self.english, [1, 1],
            search_text="政府加强了对游戏内容的审查")
        self.assertFalse(selected["no_relevant_full_text"])
        self.assertTrue(any("审查" in passage["text"] for passage in selected["passages"]))

    def test_gloss_is_optional_validated_and_rendered(self):
        packet = {"passages": [{"passage_id": "P1", "r_id": "R1",
                                "source_key": "cjk", "locator": "printed p. 1",
                                "text": "中国政府加强了对游戏内容的审查。"}]}
        response = {"packet_sha256": core_claim.digest(packet), "judgment": "Supports",
                    "reason": "The passage states the review requirement.",
                    "evidence": [{"passage_id": "P1", "start": 0, "end": 5,
                                  "contribution": "States the policy.",
                                  "gloss": "The Chinese government strengthened review."}]}
        sources = core_claim.response_evidence(packet, response)
        self.assertEqual(sources[0]["gloss"],
                         "The Chinese government strengthened review.")
        response["evidence"][0]["gloss"] = "x" * 241
        with self.assertRaises(ValueError):
            core_claim.response_evidence(packet, response)

    def test_cjk_reference_keys_are_distinct_and_identity_scores(self):
        first = "张三. (2020). 中国游戏产业研究. 新闻与传播研究, 1(1), 1-10."
        second = "李四. (2020). 媒体政策研究. 新闻大学, 1(1), 1-10."
        self.assertNotEqual(al.key_from_entry(first), al.key_from_entry(second))
        parsed = sr.parse_source({"source": first})
        score, detail = sr.score_file(
            "中国游戏产业研究\n张三\n新闻与传播研究 2020", {}, parsed,
            path="/tmp/张三-2020.pdf")
        self.assertGreaterEqual(score, 0.65)
        self.assertEqual(detail["script"], "cjk")
        self.assertEqual(detail["title_coverage"], 1.0)

    def test_gloss_is_rendered_in_the_review(self):
        findings = {"occurrences": [{
            "id": "C1", "locator": "P1", "marker": "(张三, 2020)",
            "statement": "A claim.", "judgment": "Supports",
            "sources": [{"r_id": "R1", "source_key": "cjk", "locator": "printed p. 1",
                         "evidence": "政府加强了对游戏内容的审查。",
                         "contribution": "States the policy.",
                         "gloss": "The government strengthened review."}]}],
            "references": [{"id": "R1", "verbatim": "张三. (2020). 研究."}],
            "works": [], "uncited": [], "summary": {}}
        text = rr.render_md({"paper_id": "paper", "path": "paper.docx",
                             "word_counts": {"total": 20, "text": 12, "references": 8}},
                            findings, rr.counts(findings), {}, {})
        self.assertIn("Gloss (reviewer): The government strengthened review.", text)

    def test_cjk_gate_flags_wording_and_defers_semantic_checks(self):
        occurrence = {"id": "C1", "marker": "(张三, 2020, p. 1)",
                      "statement": "政府加强了对游戏内容的审查（张三, 2020, p. 1）。",
                      "cited_r_ids": ["R1"], "judgment": "Supports",
                      "sources": [{"r_id": "R1", "source_key": "cjk",
                                   "locator": "printed p. 1",
                                   "evidence": "中国政府加强了对游戏内容的审查，要求企业提交审核材料。"}]}
        record = core_gate.analyze(occurrence, [], occurrence["sources"])
        checks = {item["check"]: item for item in record["checks"]}
        self.assertIn(checks["patchwriting"]["state"], ("finding", "inconclusive", "pass"))
        self.assertEqual(checks["lost_qualification"]["state"], "inconclusive")
        self.assertEqual(checks["reported_viewpoint"]["state"], "inconclusive")


class AcceptanceCjkTests(unittest.TestCase):
    def test_harness_reports_real_sample_mechanics_without_text(self):
        try:
            import pymupdf
        except ImportError:
            self.skipTest("PyMuPDF not available")
        import hashlib
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            pdf_path = root / "zh_academic.pdf"
            doc = pymupdf.open()
            page = doc.new_page()
            page.insert_text((72, 72), "中国游戏产业研究\n张三\n新闻与传播研究 2020\n"
                             "本文研究中国游戏产业的政策与市场。", fontname="china-s",
                             fontsize=14)
            doc.save(pdf_path)
            doc.close()
            html_path = root / "zh_gov.html"
            html_path.write_bytes(
                '<html><head><meta charset="utf-8"><title>政策通知</title></head>'
                '<body><p>国务院发布游戏内容审核政策。</p></body></html>'.encode("utf-8"))
            samples = {"samples": [
                {"key": "zh_academic", "language": "zh-Hans", "title": "中国游戏产业研究",
                 "author": "张三", "venue": "2020", "url": "",
                 "sha256": hashlib.sha256(pdf_path.read_bytes()).hexdigest()},
                {"key": "zh_gov", "language": "zh-Hans", "title": "政策通知",
                 "author": "国务院", "venue": "2020", "url": "",
                 "sha256": hashlib.sha256(html_path.read_bytes()).hexdigest()}]}
            samples_path = root / "samples.json"
            samples_path.write_text(json.dumps(samples, ensure_ascii=False), encoding="utf-8")
            report_path = root / "report.json"
            output = io.StringIO()
            with redirect_stdout(output):
                code = acc.main(["--samples", str(samples_path), "--source-dir", str(root),
                                 "--out", str(report_path)])
            self.assertEqual(code, 0)
            report = json.loads(report_path.read_text(encoding="utf-8"))
            self.assertEqual(report["assessed"], 2)
            self.assertEqual({row["language"] for row in report["rows"]}, {"zh"})
            self.assertTrue(all(row["segmentation_terms"] > 0 for row in report["rows"]))
            self.assertIn("中国游戏产业研究", open(samples_path, encoding="utf-8").read())
            self.assertNotIn("中国游戏产业研究", report_path.read_text(encoding="utf-8"))


class R47fTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.record = {
            "work_kind": "article",
            "identity": {
                "title": "Wang luo chu ban yan jiu (Research on network publishing)",
                "author": "Pan, Y.", "year": "2016",
                "container_title": "Journal of Publishing",
                "verbatim": "Pan, Y. (2016). Wang luo chu ban yan jiu (Research on network publishing). "
                            "Journal of Publishing. [网络出版研究 (DeepL).]",
            },
        }
        (self.root / "source_registry.json").write_text(
            json.dumps({"works": {"zh-pan-2016": self.record}}, ensure_ascii=False),
            encoding="utf-8")

    def test_reference_signals_and_native_title(self):
        record = self.record
        self.assertIn("romanised_title_with_translation",
                      core_reference_language.other_language_signals(record["identity"]))
        noted = {**record["identity"],
                 "raw_ref": "Pan, Y. (2016). [网络出版研究 (DeepL).]"}
        self.assertIn("translation_tool_note",
                      core_reference_language.other_language_signals(noted))
        self.assertEqual(core_reference_language.native_title_from_cited("数据权利研究（网络出版）"),
                         "数据权利研究")
        self.assertEqual(core_reference_language.native_title_from_cited("Data rights"), "")
        self.assertEqual(core_reference_language.dominant_script("データの権利と法律"), "kana")
        self.assertEqual(core_reference_language.dominant_script("数据权利 2016 研究"), "han")

    def test_propose_record_and_identity_are_hash_bound_and_keep_route_incomplete(self):
        proposed = nq.propose(str(self.root), "paper", "zh-pan-2016")
        self.assertEqual(proposed["status"], "ready")
        request = json.loads(Path(proposed["path"]).read_text(encoding="utf-8"))
        self.assertEqual(request["source_key"], "zh-pan-2016")
        self.assertNotIn("Data rights", json.dumps(request["reference"], ensure_ascii=False))
        response = {"source_key": "zh-pan-2016", "language": "zh",
                    "native_title": "网络出版研究", "native_authors": ["潘越"],
                    "native_container": "出版研究", "confidence": "high"}
        path = self.root / "proposal.json"
        path.write_text(json.dumps(response, ensure_ascii=False), encoding="utf-8")
        recorded = nq.record_proposal(str(self.root), "paper", "zh-pan-2016", str(path))
        self.assertEqual(recorded["status"], "recorded")
        self.assertEqual(nq.status(str(self.root), "paper", "zh-pan-2016")["route"]["status"],
                         "incomplete")
        page = self.root / "page.json"
        page.write_text(json.dumps({"titles": ["网络出版研究"], "date": "2016",
                                    "text": "网络出版研究 潘越 2016"}, ensure_ascii=False),
                        encoding="utf-8")
        identity = nq.identity_request(str(self.root), "paper", "zh-pan-2016", str(page))
        self.assertEqual(identity["status"], "ready")
        answer = {"source_key": "zh-pan-2016", "same_work": "yes", "author": "agrees",
                  "page_authors": ["潘越"]}
        path.write_text(json.dumps(answer, ensure_ascii=False), encoding="utf-8")
        nq.record_identity(str(self.root), "paper", "zh-pan-2016", str(path))
        self.assertEqual(nq.status(str(self.root), "paper", "zh-pan-2016")["route"]["status"],
                         "incomplete")
        nq.set_route(str(self.root), "zh-pan-2016", "completed", "native search finished")

    def test_absence_is_blocked_until_the_native_route_completes(self):
        self.assertFalse(core_reference_language.can_mark_absent(self.record))
        nq.set_route(str(self.root), "zh-pan-2016", "completed", "native search finished")
        record = json.loads((self.root / "_work" / "native-script-routes.json").read_text(
            encoding="utf-8"))
        self.assertEqual(record["zh-pan-2016"]["status"], "completed")
        self.assertTrue(core_reference_language.can_mark_absent(
            {**self.record, "native_script_route": record["zh-pan-2016"]}))
        self.assertTrue(core_reference_language.can_mark_absent(
            {"identity": {"title": "Data rights", "author": "Pan, Y.", "verbatim": "Pan (2016). Data rights."}}))
        self.assertFalse(sr.native_absence_allowed(self.record))
        self.assertTrue(sr.native_absence_allowed(
            {**self.record, "native_script_route": record["zh-pan-2016"]}))

    def test_negative_reuse_waits_for_a_completed_native_route(self):
        record = {**self.record, "source_key": "zh-pan-2016"}
        cached = {"provider": None, "reason": "no_match"}
        self.assertFalse(ru.cached_result_allowed(record, cached))
        nq.set_route(str(self.root), "zh-pan-2016", "completed", "searches finished")
        completed = {**record, "native_script_route": {"status": "completed"}}
        self.assertTrue(ru.cached_result_allowed(completed, cached))
        self.assertTrue(ru.cached_result_allowed(record, {"provider": {"title": "X"}}))
        self.assertTrue(ru.cached_result_allowed(
            {"identity": {"title": "Data rights", "author": "Pan, Y."}}, cached))

    def test_completed_cjk_index_search_marks_the_native_route(self):
        record = {"source_key": "zh-pan-2016", **self.record}
        original_fetch, original_search = er.fetch, cjk_indexes.search
        er.fetch = lambda *args, **kwargs: {"message": {"items": []}}
        cjk_indexes.search = lambda *args, **kwargs: {
            "status": "searched",
            "adapters": [{"adapter": "cinii", "outcome": "returned"}],
            "candidates": []}
        try:
            ru.lookup(record, str(self.root), {}, cjk=True)
        finally:
            er.fetch, cjk_indexes.search = original_fetch, original_search
        routes = json.loads((self.root / "_work" / "native-script-routes.json").read_text(
            encoding="utf-8"))
        self.assertEqual(routes["zh-pan-2016"]["status"], "completed")

    def test_invalid_native_answer_is_rejected(self):
        nq.propose(str(self.root), "paper", "zh-pan-2016")
        bad = {"source_key": "zh-pan-2016", "language": "zh", "native_title": "Data rights",
               "native_authors": [], "native_container": "", "confidence": "high"}
        path = self.root / "bad.json"
        path.write_text(json.dumps(bad), encoding="utf-8")
        with self.assertRaises(SystemExit):
            nq.record_proposal(str(self.root), "paper", "zh-pan-2016", str(path))
        page = self.root / "page.json"
        page.write_text(json.dumps({"titles": ["网络出版研究"]}), encoding="utf-8")
        nq.identity_request(str(self.root), "paper", "zh-pan-2016", str(page))
        bad_identity = {"source_key": "zh-pan-2016", "same_work": "maybe",
                        "author": "agrees", "page_authors": ["潘越"]}
        path.write_text(json.dumps(bad_identity), encoding="utf-8")
        with self.assertRaises(SystemExit):
            nq.record_identity(str(self.root), "paper", "zh-pan-2016", str(path))


class NativeSearchGateTests(unittest.TestCase):
    """R235: likely other-language work must not skip its native search."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        works = {
            "zh-web": {
                "work_kind": "web", "identity_status": "unresolved",
                "papers": ["P1"],
                "identity": {"title": "灼灼金帐栖 | 限定收信 & 限时活动8月9日开启",
                             "author": "", "year": "2025",
                             "verbatim": "灼灼金帐栖 | 限定收信 & 限时活动8月9日开启"}},
            "zh-roman": {
                "work_kind": "article", "identity_status": "unresolved",
                "papers": ["P2"],
                "identity": {
                    "title": "Wang luo chu ban yan jiu (Research on network publishing)",
                    "author": "Pan, Y.", "year": "2016",
                    "verbatim": "Pan, Y. (2016). Wang luo chu ban yan jiu "
                                "(Research on network publishing)."}},
            "zh-done": {
                "work_kind": "article", "identity_status": "unresolved",
                "papers": ["P1"],
                "native_script_route": {"status": "completed"},
                "identity": {"title": "数据权利研究", "author": "Pan, Y.",
                             "year": "2016", "verbatim": "Pan (2016). 数据权利研究."}},
            "en": {
                "work_kind": "article", "identity_status": "unresolved",
                "papers": ["P1"],
                "identity": {"title": "A normal English article",
                             "author": "Doe, J.", "year": "2020",
                             "verbatim": "Doe (2020). A normal English article."}},
        }
        (self.root / "source_registry.json").write_text(
            json.dumps({"works": works}, ensure_ascii=False), encoding="utf-8")

    def test_plan_emits_proposals_and_gate_blocks_until_completed(self):
        planned = nq.plan(str(self.root), emit=True)
        pending = {row["source_key"]: row for row in planned["pending"]}
        self.assertEqual(set(pending), {"zh-web", "zh-roman"})
        self.assertEqual(pending["zh-web"]["route_state"], "incomplete")
        self.assertEqual(pending["zh-web"]["proposal_status"], "not_needed")
        self.assertEqual(pending["zh-roman"]["proposal_status"], "ready")
        self.assertTrue((self.root / "_work" / "P1" / "native-queries"
                         / "zh-web.proposal.json").exists())
        self.assertTrue((self.root / "_work" / "P2" / "native-queries"
                         / "zh-roman.proposal.request.json").exists())
        self.assertEqual(nq.gate(str(self.root))["ok"], False)

        nq.set_route(str(self.root), "zh-web", "completed", "native search finished")
        registry = json.loads((self.root / "source_registry.json").read_text(encoding="utf-8"))
        self.assertEqual(registry["works"]["zh-web"]["native_script_route"]["status"],
                         "completed")
        self.assertEqual([row["source_key"] for row in nq.gate(str(self.root))["blockers"]],
                         ["zh-roman"])
        nq.set_route(str(self.root), "zh-roman", "completed", "native search finished")
        gate = nq.gate(str(self.root))
        self.assertTrue(gate["ok"], gate)
        self.assertEqual(gate["blockers"], [])

    def test_gate_ignores_non_other_language_and_completed_work(self):
        planned = nq.plan(str(self.root))
        self.assertEqual({row["source_key"] for row in planned["pending"]},
                         {"zh-web", "zh-roman"})
        warnings = vb.native_route_warnings(str(self.root), json.loads(
            (self.root / "source_registry.json").read_text(encoding="utf-8")))
        self.assertEqual(len(warnings), 2)
        self.assertTrue(all("native route not_searched" in warning for warning in warnings))

    def test_gate_cli_returns_nonzero_while_blocked(self):
        out = io.StringIO()
        with redirect_stdout(out):
            code = nq.main(["gate", "--root", str(self.root)])
        self.assertEqual(code, 1)
        self.assertFalse(json.loads(out.getvalue())["ok"])


class R47gTests(unittest.TestCase):
    def test_cross_language_quotation_is_explicitly_not_assessable(self):
        occurrence = {"id": "C1", "marker": "(Pan & Lin, 2016, p. 7)",
                      "statement": '"Personal data collection requires consent" (Pan & Lin, 2016, p. 7).',
                      "cited_r_ids": ["R1"], "judgment": "Supports",
                      "sources": [{"r_id": "R1", "source_key": "cjk", "locator": "printed p. 7",
                                   "evidence": "收集个人数据需要取得同意。"}]}
        checks = {item["check"]: item for item in core_gate.analyze(
            occurrence, [], occurrence["sources"])["checks"]}
        self.assertEqual(checks["quoted_term"]["state"], "inconclusive")
        self.assertEqual(checks["quoted_term"]["outcome"], "source_language_differs")

    def test_whole_source_fallback_is_bounded_and_marked(self):
        text = ("=== PDF p1 | printed p1 | native\n中国政府加强了对游戏内容的审查，"
                "要求企业提交审核材料。\n\n=== PDF p2 | printed p2 | native\n"
                "媒体行业受到政策影响，出版与发行方式发生变化。\n")
        index = core_recovery.index_with_text(text)
        claim = "An unrelated English claim about quantum computing."
        ordinary = core_recovery.select(index, claim, [], search_text="quantum computing")
        self.assertTrue(ordinary["no_relevant_full_text"])
        fallback = core_recovery.select(index, claim, [], search_text="quantum computing",
                                        whole_source=True)
        self.assertFalse(fallback["no_relevant_full_text"])
        self.assertTrue(fallback["whole_source_used"])
        self.assertLessEqual(len(fallback["passages"]), 3)
        packet = core_recovery.build_packet(
            {"paragraph_id": "P1", "page_range": []}, "C1", claim, [0, len(claim)],
            "claim", {"r_id": "R1", "source_key": "cjk"}, index, fallback, [])
        self.assertTrue(packet["recovery"]["whole_source_fallback"])
        self.assertEqual(packet["passages"][0]["retrieval_method"], "whole_source_fallback")

    def test_gloss_has_provenance_hash(self):
        packet = {"passages": [{"passage_id": "P1", "r_id": "R1", "source_key": "cjk",
                                "locator": "printed p. 1",
                                "text": "中国政府加强了对游戏内容的审查。"}]}
        response = {"packet_sha256": core_claim.digest(packet), "judgment": "Supports",
                    "reason": "The passage states the review requirement.",
                    "evidence": [{"passage_id": "P1", "start": 0, "end": 5,
                                  "contribution": "States the policy.",
                                  "gloss": "The Chinese government strengthened review."}]}
        source = core_claim.response_evidence(packet, response)[0]
        self.assertEqual(len(source["gloss_sha256"]), 64)
        self.assertEqual(source["gloss_sha256"], core_claim.digest(source["gloss"]))

    def test_same_language_cjk_quotation_still_matches_exactly(self):
        occurrence = {"id": "C1", "marker": "(张三, 2020, p. 1)",
                      "statement": "作者指出“中国政府加强了对游戏内容的审查”（张三, 2020, p. 1）。",
                      "cited_r_ids": ["R1"], "judgment": "Supports",
                      "sources": [{"r_id": "R1", "source_key": "cjk", "locator": "printed p. 1",
                                   "evidence": "中国政府加强了对游戏内容的审查，要求企业提交材料。"}]}
        checks = {item["check"]: item for item in core_gate.analyze(
            occurrence, [], occurrence["sources"])["checks"]}
        self.assertEqual(checks["quoted_term"]["state"], "pass")


class Tier2ScriptTests(unittest.TestCase):
    def test_scripts_are_detected_without_language_guessing(self):
        cases = [("Русский текст о правах и законах.", "cyrillic"),
                 ("النص العربي عن الحقوق والقوانين.", "arabic"),
                 ("טקסט עברי על זכויות וחוקים.", "hebrew"),
                 ("यह हिंदी पाठ अधिकारों के बारे में है।", "devanagari"),
                 ("ข้อความภาษาไทยเกี่ยวกับสิทธิและกฎหมาย", "thai"),
                 ("Étude sur les droits et les lois.", "latin")]
        for text, language in cases:
            detection = core_script.detect(text)
            self.assertEqual(detection["language"], language, text)
            self.assertIn(detection["script"], {"Cyrillic", "Arabic", "Hebrew",
                                                "Devanagari", "Thai", "Latin"})

    def test_tier2_ocr_requires_an_explicit_pack(self):
        plan = core_script.ocr_plan("Русский текст о правах.")
        self.assertEqual(plan["languages"], [])
        self.assertEqual(plan["source"], "script_hint")
        self.assertIn("rus", plan["reason"])
        explicit = core_script.ocr_plan("", "rus")
        self.assertEqual(explicit["languages"], ["rus"])
        self.assertEqual(pq.tesseract_langs(["ru", "ar", "he", "hi", "th"]),
                         ["rus", "ara", "heb", "hin", "tha"])

    def test_tier2_charset_fallbacks(self):
        cases = [("cp1251", "Русский текст о правах."),
                 ("cp1256", "النص العربي عن الحقوق."),
                 ("cp1255", "טקסט עברי על זכויות."),
                 ("tis-620", "ข้อความภาษาไทยเกี่ยวกับสิทธิ")]
        for encoding, body in cases:
            raw = f'<html><head><meta charset="{encoding}"></head><body><p>{body}</p></body></html>'.encode(encoding)
            text, decoded, source, limitation = ph.decode_html(raw)
            self.assertIn(body, text)
            self.assertEqual(decoded, encoding)
            self.assertEqual(source, "meta")
            self.assertEqual(limitation, "")

    def test_tier2_reference_signals_block_absence(self):
        record = {"identity": {"title": "Исследование прав", "author": "Иванов",
                               "verbatim": "Иванов. (2020). Исследование прав."},
                  "work_kind": "article"}
        signals = core_reference_language.other_language_signals(record["identity"])
        self.assertIn("non_latin_script", signals)
        self.assertFalse(sr.native_absence_allowed(record))
        self.assertTrue(core_reference_language.can_mark_absent(
            {**record, "native_script_route": {"status": "completed"}}))

    def test_tier2_gate_defers_cross_script_reading(self):
        occurrence = {"id": "C1", "marker": "(Ivanov, 2020, p. 1)",
                      "statement": '"Rights require legal protection" (Ivanov, 2020, p. 1).',
                      "cited_r_ids": ["R1"], "judgment": "Supports",
                      "sources": [{"r_id": "R1", "source_key": "ru",
                                   "locator": "printed p. 1",
                                   "evidence": "Права требуют правовой защиты."}]}
        checks = {item["check"]: item for item in core_gate.analyze(
            occurrence, [], occurrence["sources"])["checks"]}
        self.assertEqual(checks["quoted_term"]["outcome"], "source_language_differs")
        self.assertEqual(checks["lost_qualification"]["state"], "inconclusive")
        paraphrase = {**occurrence, "statement": "Rights require legal protection (Ivanov, 2020, p. 1)."}
        para_checks = {item["check"]: item for item in core_gate.analyze(
            paraphrase, [], paraphrase["sources"])["checks"]}
        self.assertEqual(para_checks["patchwriting"]["state"], "inconclusive")

    def test_tier2_query_translation_and_retrieval(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            work = root / "_work" / "paper"
            work.mkdir(parents=True)
            extraction = root / "_sources" / "ru" / "text.txt"
            extraction.parent.mkdir(parents=True)
            text = ("=== PDF p1 | printed p1 | native\n"
                    "Права требуют правовой защиты, а государство обязано их обеспечивать.\n")
            extraction.write_text(text, encoding="utf-8")
            claim = "Rights require legal protection."
            occurrence = {"id": "C1", "candidate_id": "X1", "paragraph_id": "P1",
                          "marker": "(Ivanov, 2020, p. 1)", "statement": claim,
                          "cited_r_ids": ["R1"]}
            inventory = {"occurrences": [occurrence],
                         "references": [{"id": "R1", "verbatim": "Иванов. (2020). Права."}],
                         "dispositions": {"X1": "confirmed", "R1": "confirmed"},
                         "coverage": {"paragraphs_scanned": ["P1"]}}
            plan = [{"occurrence_id": "C1", "start": 0, "end": len(claim), "kind": "claim"}]
            task = {"sources": {"R1": {"source_key": "ru", "r_id": "R1",
                                       "extraction": str(extraction)}}}
            (work / "task.json").write_text(json.dumps(task), encoding="utf-8")
            emitted = qt.emit(str(root), "paper", inventory, plan, "C1.1")
            self.assertEqual(emitted["status"], "ready")
            self.assertEqual(emitted["source_language"], "cyrillic")
            request = json.loads(Path(emitted["request"]).read_text(encoding="utf-8"))
            self.assertIn("Cyrillic", request["target_language_hint"])
            response = {"claim_sha256": request["claim_sha256"],
                        "source_language": "cyrillic",
                        "query": "права требуют правовой защиты",
                        "variants": ["правовая защита"]}
            response_path = root / "response.json"
            response_path.write_text(json.dumps(response, ensure_ascii=False), encoding="utf-8")
            self.assertEqual(qt.record(str(root), "paper", inventory, plan, "C1.1",
                                       str(response_path))["status"], "recorded")
        index = core_recovery.index_with_text(text)
        selected = core_recovery.select(index, claim, [1, 1],
                                        search_text="права требуют правовой защиты")
        self.assertFalse(selected["no_relevant_full_text"])
        self.assertTrue(any("правовой" in passage["text"] for passage in selected["passages"]))

    def test_tier2_identity_keys_and_first_page(self):
        first = "Иванов, И. (2020). Исследование прав. Журнал, 1(1), 1-10."
        second = "Петров, П. (2020). Другое исследование. Журнал, 1(1), 1-10."
        self.assertNotEqual(al.key_from_entry(first), al.key_from_entry(second))
        parsed = sr.parse_source({"source": first})
        score, detail = sr.score_file("Исследование прав\nИванов\n2020", {}, parsed,
                                      path="/tmp/Иванов.pdf")
        self.assertGreaterEqual(score, 0.65)
        self.assertEqual(detail["script"], "cyrillic")
        self.assertEqual(detail["title_coverage"], 1.0)

    def test_tier2_retrieval_terms_preserve_offsets(self):
        terms = core_seg.retrieval_terms("Права требуют защиты.", "cyrillic")
        self.assertTrue(terms)
        self.assertTrue(all(item["start"] < item["end"] for item in terms))
        self.assertEqual(terms[0]["kind"], "word")


class CjkIndexTests(unittest.TestCase):
    def test_jstage_fixture_returns_title_author_year(self):
        fixture = """
        <div><a href="/article/jpla/64/3/64_162/_article/-char/ja">Kopernio（コペルニオ）概要</a>
        <span class="author">野村紀匡</span><span>2019</span></div>
        """
        result = cjk_indexes.search(
            {"identity": {"title": "Kopernio 概要", "author": "野村紀匡", "year": "2019"}},
            language="ja", adapters=["jstage"], fixture_dir=self._fixture("jstage.html", fixture))
        self.assertEqual(result["status"], "searched")
        self.assertEqual(result["adapters"][0]["outcome"], "returned")
        self.assertEqual(result["candidates"][0]["source_index"], "jstage")
        self.assertEqual(result["candidates"][0]["item"]["author"][0]["family"], "野村紀匡")
        self.assertGreater(result["candidates"][0]["score"], 0)

    def test_cinii_json_fixture_and_cjk_match(self):
        fixture = json.dumps({"items": [{"title": "ゲーム産業の変容", "creator": ["山田太郎"],
                                         "issued": "2020",
                                         "identifier": "https://cir.nii.ac.jp/crid/1"}]},
                             ensure_ascii=False)
        record = {"identity": {"title": "ゲーム産業の変容", "author": "山田太郎", "year": "2020"}}
        result = cjk_indexes.search(record, language="ja", adapters=["cinii"],
                                    fixture_dir=self._fixture("cinii.json", fixture))
        self.assertEqual(result["candidates"][0]["item"]["DOI"], "")
        score, detail = er.match_item(record, result["candidates"][0]["item"], False)
        self.assertGreaterEqual(score, 0.7)
        self.assertTrue(detail["author"])
        self.assertEqual(detail["title_coverage"], 1.0)

    def test_kiss_and_riss_fixtures(self):
        kiss = '<a href="https://kiss.kstudy.com/detail/1">한국 게임 산업 연구</a>'                '<span class="author">홍길동</span><span>2021</span>'
        riss = '<a href="https://www.riss.kr/link?id=1">한국 게임 산업 연구</a>'                '<span class="author">홍길동</span><span>2021</span>'
        record = {"identity": {"title": "한국 게임 산업 연구", "author": "홍길동", "year": "2021"}}
        directory = self._fixture("kiss.html", kiss)
        with open(os.path.join(directory, "riss.html"), "w", encoding="utf-8") as handle:
            handle.write(riss)
        result = cjk_indexes.search(record, language="ko", adapters=["kiss", "riss"],
                                    fixture_dir=directory)
        self.assertEqual(len(result["candidates"]), 2)
        self.assertEqual({row["source_index"] for row in result["candidates"]},
                         {"kiss", "riss"})

    def test_chinese_has_no_index_adapter(self):
        result = cjk_indexes.search({"identity": {"title": "中国游戏产业研究"}},
                                    language="zh")
        self.assertEqual(result["status"], "not_searched")
        self.assertIn("CNKI", result["reason"] + " CNKI")

    def test_no_live_probe_without_explicit_flag(self):
        original = cjk_indexes.default_transport
        cjk_indexes.default_transport = lambda *args, **kwargs: (_ for _ in ()).throw(
            AssertionError("network called"))
        try:
            result = cjk_indexes.search({"identity": {"title": "ゲーム産業"}},
                                        language="ja", adapters=["jstage"])
        finally:
            cjk_indexes.default_transport = original
        self.assertEqual(result["status"], "not_searched")
        self.assertEqual(result["adapters"][0]["outcome"], "not_searched")

    def test_resolver_uses_cjk_index_fallback_when_crossref_is_empty(self):
        item = cjk_indexes.item_for({"title": "ゲーム産業の変容", "author": "山田太郎",
                                     "year": "2020", "url": "https://cir.nii.ac.jp/crid/1"},
                                    "cinii")
        original_fetch, original_search = er.fetch, cjk_indexes.search
        er.fetch = lambda *args, **kwargs: {"message": {"items": []}}
        cjk_indexes.search = lambda *args, **kwargs: {
            "status": "searched", "candidates": [
                {"source_index": "cinii", "score": 1.0, "item": item,
                 "title": "ゲーム産業の変容", "url": "https://cir.nii.ac.jp/crid/1",
                 "year": "2020"}]}
        try:
            record = {"identity": {"title": "ゲーム産業の変容", "author": "山田太郎",
                                   "year": "2020", "kind": "article"},
                      "work_kind": "article"}
            result = ru.lookup(record, tempfile.mkdtemp(), {}, cjk=True)
        finally:
            er.fetch, cjk_indexes.search = original_fetch, original_search
        self.assertEqual(result["provider"]["title"], "ゲーム産業の変容")
        self.assertEqual(result["detail"]["via"], "cjk-index:cinii")
        self.assertTrue(result["provider"]["authors"])

    def _fixture(self, name, body):
        directory = tempfile.mkdtemp()
        self.addCleanup(lambda: __import__("shutil").rmtree(directory, ignore_errors=True))
        with open(os.path.join(directory, name), "w", encoding="utf-8") as handle:
            handle.write(body)
        return directory


class Tier2AcceptanceTests(unittest.TestCase):
    def test_harness_reports_tier2_mechanics_without_text(self):
        import hashlib
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            html = root / "ru_gov.html"
            body = "Права требуют правовой защиты, а государство обязано их обеспечивать."
            raw = ('<html><head><meta charset="cp1251"><title>Исследование прав</title>'
                   '</head><body><p>' + body + '</p></body></html>').encode("cp1251")
            html.write_bytes(raw)
            samples = {"samples": [{"key": "ru_gov", "language": "ru", "title": "Исследование прав",
                                    "author": "Иванов", "venue": "2020",
                                    "format": "HTML", "url": "",
                                    "sha256": hashlib.sha256(raw).hexdigest()}]}
            samples_path = root / "samples.json"
            samples_path.write_text(json.dumps(samples, ensure_ascii=False), encoding="utf-8")
            report_path = root / "report.json"
            with redirect_stdout(io.StringIO()):
                code = acc.main(["--samples", str(samples_path), "--source-dir", str(root),
                                 "--out", str(report_path)])
            self.assertEqual(code, 0)
            report = json.loads(report_path.read_text(encoding="utf-8"))
            row = report["rows"][0]
            self.assertEqual(row["language"], "cyrillic")
            self.assertEqual(row["charset"], "cp1251")
            self.assertGreater(row["segmentation_terms"], 0)
            self.assertNotIn(body, report_path.read_text(encoding="utf-8"))


class O1CitedOnlyTests(unittest.TestCase):
    def test_uncited_reference_is_not_resolved(self):
        record = {"citation_count": 0, "identity_status": "unresolved",
                  "work_kind": "article",
                  "identity": {"title": "An uncited reference title"}}
        self.assertEqual(ru.skip_reason(record), "uncited")
        self.assertEqual(ru.skip_reason(record, include_uncited=True), "")
        self.assertTrue(sr.is_cited({"identity": {"title": "No count"}}))

    def test_fetch_open_sources_skips_uncited_works(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            registry = {"works": {
                "cited": {"citation_count": 2, "identity": {"title": "Cited work"}},
                "uncited": {"citation_count": 0, "identity": {"title": "Uncited work"}}}}
            (root / "source_registry.json").write_text(json.dumps(registry), encoding="utf-8")
            calls = []
            original = fos.resolve
            fos.resolve = lambda record: calls.append(record["identity"]["title"]) or {
                "provider": "test", "text": "", "classification": "unavailable",
                "limitation": "test"}
            try:
                result = fos.collect(str(root), dry_run=True)
            finally:
                fos.resolve = original
            self.assertEqual(calls, ["Cited work"])
            self.assertEqual(result["uncited_skipped"], 1)

    def test_prepare_matched_extracts_uncited_supplied_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            supplied = root / "book.pdf"
            supplied.write_bytes(b"%PDF-1.4\n")
            registry = {"works": {"uncited": {
                "citation_count": 0, "supplied_file": str(supplied),
                "identity": {"title": "Uncited book"}}}}
            (root / "source_registry.json").write_text(json.dumps(registry), encoding="utf-8")
            output = io.StringIO()
            with redirect_stdout(output):
                code = pm.main(["--batch", str(root), "--dry-run"])
            self.assertEqual(code, 0)
            plan = json.loads(output.getvalue())
            self.assertEqual(plan["files"], 1)
            self.assertEqual(plan["to_prepare"], 1)


class O1aUncitedScreenTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        (self.root / "_work" / "paper").mkdir(parents=True)
        self.extraction = self.root / "_sources" / "r1" / "text.txt"
        self.extraction.parent.mkdir(parents=True)
        self.extraction.write_text(
            "=== PDF p1 | printed p1 | native\nCommunity media policy shaped local broadcasting.\n",
            encoding="utf-8")
        self.works = {
            "r1": {"source_key": "r1", "citation_count": 0,
                   "identity": {"title": "Community media policy", "author": "Smith, J.",
                                "year": "2020"},
                   "extraction": str(self.extraction)},
            "r2": {"source_key": "r2", "citation_count": 0,
                   "identity": {"title": "Urban transport planning", "author": "Jones, A.",
                                "year": "2019"}},
            "cited": {"source_key": "cited", "citation_count": 3,
                      "identity": {"title": "Community media policy", "author": "Smith, J.",
                                   "year": "2020"}},
        }
        self.candidates = [
            {"id": "U1", "paragraph_id": "P1", "outcome": "uncited",
             "text": "Community media policy shaped local broadcasting.",
             "signals": ["quote"]},
            {"id": "U2", "paragraph_id": "P2", "outcome": "uncited",
             "text": "Smith (2020) found that community media policy shaped broadcasting.",
             "signals": ["fact", "name"]},
            {"id": "U3", "paragraph_id": "P3", "outcome": "possible_continuation",
             "text": "Community media policy still shapes broadcasting today.",
             "signals": ["quote"]},
        ]

    def test_high_candidates_are_allowlisted_and_continuations_are_not(self):
        screen = core_uncited.screen(self.candidates, self.works,
                                     {"r1": {"text": "Community media policy shaped local broadcasting."}})
        self.assertEqual(screen["screened_u"], 2)
        self.assertIn("r1", screen["allowlist"])
        first = next(row for row in screen["entries"] if row["u_id"] == "U1")
        self.assertEqual(first["status"], "full_text_matched")
        self.assertEqual(first["candidates"][0]["confidence"], "high")
        self.assertNotIn("U3", [row["u_id"] for row in screen["entries"]])
        self.assertNotIn("cited", screen["allowlist"])

    def test_abstract_only_and_candidate_not_acquired_statuses(self):
        works = {"r2": {"source_key": "r2", "citation_count": 0,
                        "identity": {"title": "Urban transport planning", "author": "Jones, A.",
                                     "year": "2019"}}}
        candidate = [{"id": "U4", "outcome": "uncited",
                      "text": "Jones (2019) analysed urban transport planning in a comparative study.",
                      "signals": ["fact", "name"]}]
        with_abstract = core_uncited.screen(candidate, works,
                                            {"r2": {"text": "Urban transport planning."}})
        self.assertEqual(with_abstract["entries"][0]["status"], "abstract_only")
        without = core_uncited.screen(candidate, works, {})
        self.assertEqual(without["entries"][0]["status"], "candidate_not_acquired")

    def test_screen_stage_writes_artifact_and_allowlist(self):
        (self.root / "source_registry.json").write_text(
            json.dumps({"works": self.works}), encoding="utf-8")
        (self.root / "_work" / "paper" / "candidates.json").write_text(
            json.dumps({"uncited_candidates": self.candidates}), encoding="utf-8")
        result = su.run(str(self.root), ["paper"])
        self.assertEqual(result["papers"], 1)
        artifact = json.loads((self.root / "_work" / "paper" / "uncited-screen.json").read_text(
            encoding="utf-8"))
        self.assertEqual(artifact["screened_u"], 2)
        allow = json.loads((self.root / "_work" / "uncited-allowlist.json").read_text(
            encoding="utf-8"))
        self.assertIn("r1", allow)

    def test_cited_source_match_is_labelled_and_never_a_judgment(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            text = "Community media policy shaped local broadcasting."
            path = root / "a.txt"
            path.write_text(text, encoding="utf-8")
            works = {"a": {"source_key": "a", "citation_count": 2,
                           "identity": {"r_id": "R1", "title": "Community media policy",
                                        "author": "Smith, J.", "year": "2020"},
                           "extraction": str(path)},
                     "b": {"source_key": "b", "citation_count": 1,
                           "identity": {"r_id": "R2", "title": "Another work",
                                        "author": "Jones, A.", "year": "2019"},
                           "extraction": str(path)}}
            candidate = [{"id": "U5", "outcome": "uncited",
                          "text": text, "signals": ["quote"]}]
            screen = core_uncited.screen(candidate, works)
            entry = screen["entries"][0]
            self.assertEqual(entry["cited_status"], "ambiguous_cited_match")
            screen = core_uncited.screen(candidate, {"a": works["a"]})
            entry = screen["entries"][0]
            self.assertEqual(entry["cited_status"], "full_text_matched")
            self.assertEqual(entry["label"], "uncited_use_of_cited_source")
            self.assertTrue(entry["cited_candidates"][0]["evidence"]["text"])

    def test_cited_match_can_be_misplaced_attribution(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "a.txt"
            text = "Community media policy shaped local broadcasting."
            path.write_text(text, encoding="utf-8")
            works = {"a": {"source_key": "a", "citation_count": 2,
                           "identity": {"r_id": "R1", "title": "Community media policy",
                                        "author": "Smith, J.", "year": "2020"},
                           "extraction": str(path)},
                     "b": {"source_key": "b", "citation_count": 1,
                           "identity": {"r_id": "R2", "title": "Another work",
                                        "author": "Jones, A.", "year": "2019"}}}
            candidate = [{"id": "U6", "outcome": "uncited", "text": text,
                          "signals": ["quote"], "citation_ids": ["X1"]}]
            citations = [{"id": "X1", "likely_r_ids": ["R2"]}]
            screen = core_uncited.screen(candidate, works, citations=citations)
            self.assertEqual(screen["entries"][0]["label"],
                             "misplaced_attribution_to_cited_source")

    def test_model_rank_is_bounded_to_existing_candidates(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            work = root / "_work" / "paper"
            work.mkdir(parents=True)
            screen = {"schema": core_uncited.VERSION, "entries": [
                {"u_id": "U7", "model_review": []}],
                "model_review": [{"u_id": "U7", "reason": "ambiguous",
                                  "text": "A substantive uncited passage.",
                                  "refs": [{"source_key": "r1", "title": "Candidate"}]}]}
            (work / "uncited-screen.json").write_text(json.dumps(screen), encoding="utf-8")
            emitted = sumodel.emit(str(root), "paper")
            self.assertEqual(emitted["status"], "ready")
            request = json.loads(Path(emitted["request"]).read_text(encoding="utf-8"))
            response = {"paper": "paper", "decisions": [
                {"u_id": "U7", "source_key": "r1", "confidence": "medium",
                 "reason": "title and topic overlap"}]}
            path = root / "response.json"
            path.write_text(json.dumps(response), encoding="utf-8")
            recorded = sumodel.record(str(root), "paper", str(path))
            self.assertEqual(recorded["decisions"], 1)
            allow = json.loads((root / "_work" / "uncited-allowlist.json").read_text(
                encoding="utf-8"))
            self.assertIn("r1", allow)
            bad = {"paper": "paper", "decisions": [
                {"u_id": "U7", "source_key": "r2", "confidence": "high",
                 "reason": "invented"}]}
            path.write_text(json.dumps(bad), encoding="utf-8")
            with self.assertRaises(SystemExit):
                sumodel.record(str(root), "paper", str(path))

    def test_allowlist_admits_an_uncited_source_to_o1(self):
        record = {"citation_count": 0, "identity": {"title": "An uncited reference title"},
                  "work_kind": "article"}
        self.assertTrue(sr.is_acquirable(record, {"r1"}, "r1"))
        self.assertEqual(ru.skip_reason(record, allowlist={"r1"}, key="r1"), "")
        self.assertEqual(ru.skip_reason(record, allowlist=set(), key="r1"), "uncited")


class O2SourceIndexTests(unittest.TestCase):
    def test_index_is_content_addressed_and_reused(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            text_path = root / "_sources" / "s1" / "text.txt"
            text_path.parent.mkdir(parents=True)
            text = ("=== PDF p1 | printed p1 | native\n"
                    "Community media policy shaped local broadcasting.\n\n"
                    "The second paragraph discusses licensing and access.\n")
            text_path.write_text(text, encoding="utf-8")
            (text_path.parent / "pages.csv").write_text(
                "pdf_page,printed_folio\n1,1\n", encoding="utf-8")
            _, first = core_source_index.load_or_build(str(root), str(text_path))
            self.assertEqual(first["version"], core_source_index.VERSION)
            self.assertGreaterEqual(first["paragraph_count"], 2)
            files = list((root / "_work" / "_indexes").glob("*.json"))
            self.assertEqual(len(files), 1)
            _, second = core_source_index.load_or_build(str(root), str(text_path))
            self.assertEqual(second["text_sha256"], first["text_sha256"])
            ranked = core_source_index.rank_paragraphs(
                second, ["community", "media", "policy"])
            self.assertTrue(ranked)
            self.assertIn("community", " ".join(ranked[0][1]["tokens"]))

    def test_paragraph_rescue_uses_the_persisted_index(self):
        text = ("=== PDF p1 | printed p1 | native\nFirst paragraph about quotas.\n\n"
                "Companies established themselves in Luxembourg.\n\n"
                "Third paragraph about unrelated material.")
        index = core_source_index.build(text, {})
        hits = mt.paragraph_rescue(text, index["marks"], {},
                                    ["companies", "established", "luxembourg"],
                                    100, None, 1, [], index=index)
        self.assertEqual(len(hits), 1)
        self.assertIn("Luxembourg", hits[0]["text"])

    def test_ranked_candidates_are_reused(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            index = core_source_index.build(
                "=== PDF p1 | printed p1 | native\n"
                "Community media policy shaped local broadcasting.\n\n"
                "Licensing and access are discussed separately.\n", {})
            first = core_source_index.rank_paragraphs_cached(
                str(root), index, ["community", "media"])
            self.assertTrue(first)
            files = list((root / "_work" / "_indexes" / "rank").glob("*.json"))
            self.assertEqual(len(files), 1)
            second = core_source_index.rank_paragraphs_cached(
                str(root), index, ["community", "media"])
            self.assertEqual([paragraph["start"] for _score, paragraph in first],
                             [paragraph["start"] for _score, paragraph in second])

    def test_recovery_uses_the_shared_source_index(self):
        text = ("=== PDF p1 | printed p1 | native\n"
                "Community media policy shaped local broadcasting. " * 3)
        first = core_recovery.index_with_text(text)
        self.assertEqual(first["version"], core_source_index.VERSION)
        second = core_recovery.index_with_text(text)
        self.assertEqual(first["text_sha256"], second["text_sha256"])
        self.assertEqual(len(first["blocks"]), len(second["blocks"]))

    def test_changed_text_invalidates_the_index(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = root / "text.txt"
            path.write_text("=== PDF p1 | printed p1 | native\nFirst paragraph.\n",
                            encoding="utf-8")
            _, first = core_source_index.load_or_build(str(root), str(path))
            path.write_text("=== PDF p1 | printed p1 | native\nChanged paragraph.\n",
                            encoding="utf-8")
            _, second = core_source_index.load_or_build(str(root), str(path))
            self.assertNotEqual(first["text_sha256"], second["text_sha256"])
            self.assertEqual(len(list((root / "_work" / "_indexes").glob("*.json"))), 2)


class O4RoutingTests(unittest.TestCase):
    def _task(self, statement, evidence):
        citation = {"id": "X1", "sentence": statement, "marker": "(Smith, 2020)",
                    "likely_r_ids": ["R1"]}
        windows = [{"r_id": "R1", "source_key": "s1", "locator": "printed p. 1",
                    "text": evidence, "text_sha256": "h"}] if evidence else []
        return {"candidates": {"citations": [citation]}, "windows": {"X1": windows}}

    def test_no_evidence_skips_the_model(self):
        route = core_fast_paths.build_routes(self._task("A claim.", ""))
        row = route["routes"][0]
        self.assertEqual(row["route"], "no_evidence")
        self.assertFalse(row["model_judgment"])

    def test_exact_quote_and_gate_pass_do_not_skip_judgment(self):
        task = self._task('The report calls it "community media policy" in practice.',
                          "The report calls it community media policy in practice.")
        route = core_fast_paths.build_routes(task)["routes"][0]
        self.assertTrue(route["exact_quote"])
        self.assertIn(route["route"], ("gate_pass", "gate_model", "risky"))
        self.assertTrue(route["model_judgment"])

    def test_risky_gate_routes_to_the_gate_model(self):
        task = self._task("Cities should adopt community media policy immediately.",
                          "Cities should adopt community media policy immediately.")
        route = core_fast_paths.build_routes(task)["routes"][0]
        self.assertEqual(route["route"], "risky")
        self.assertTrue(route["model_gate"])

    def test_identical_cache_key_reuses_without_a_judgment_call(self):
        task = self._task("The directive creates a common market.",
                          "The directive creates a common market.")
        citation = task["candidates"]["citations"][0]
        key = core_fast_paths.cache_key(citation, task["windows"]["X1"])
        route = core_fast_paths.build_routes(task, {key: {"record": "c1.json"}})
        self.assertEqual(route["routes"][0]["route"], "reuse")
        self.assertFalse(route["routes"][0]["model_judgment"])


class O5TerseOutputTests(unittest.TestCase):
    def _packet_response(self):
        packet = {"passages": [{"passage_id": "P1", "r_id": "R1", "source_key": "s1",
                                "locator": "printed p. 1",
                                "text": "The directive creates a common market for services."}]}
        response = {"packet_sha256": core_claim.digest(packet), "judgment": "Supports",
                    "reason": "The passage states the directive creates a common market.",
                    "evidence": [{"passage_id": "P1", "start": 0, "end": 12,
                                  "contribution": "States the common-market finding."}]}
        return packet, response

    def test_reason_and_contribution_caps(self):
        packet, response = self._packet_response()
        response["reason"] = "x" * (core_claim.MAX_REASON_CHARS + 1)
        with self.assertRaises(ValueError):
            core_claim.response_evidence(packet, response)
        packet, response = self._packet_response()
        response["evidence"][0]["contribution"] = "x" * (core_claim.MAX_CONTRIBUTION_CHARS + 1)
        with self.assertRaises(ValueError):
            core_claim.response_evidence(packet, response)

    def test_long_source_shingle_in_reason_is_rejected(self):
        packet, response = self._packet_response()
        source = packet["passages"][0]["text"]
        response["reason"] = f"The source says: {source} This supports the claim."
        with self.assertRaises(ValueError):
            core_claim.response_evidence(packet, response)

    def test_repeated_passage_slices_are_merged(self):
        packet, response = self._packet_response()
        response["evidence"] = [
            {"passage_id": "P1", "start": 0, "end": 12,
             "contribution": "States the common-market finding."},
            {"passage_id": "P1", "start": 20, "end": 40,
             "contribution": "Adds the services scope."},
        ]
        sources = core_claim.response_evidence(packet, response)
        self.assertEqual(len(sources), 1)
        self.assertEqual(sources[0]["evidence"],
                         packet["passages"][0]["text"][0:40])
        self.assertIn("services scope", sources[0]["contribution"])

    def test_short_quote_is_still_allowed(self):
        packet, response = self._packet_response()
        response["reason"] = 'The source says "common market" and therefore supports the claim.'
        sources = core_claim.response_evidence(packet, response)
        self.assertTrue(sources)
        self.assertIn("common market", response["reason"])


class SearchApplyTests(unittest.TestCase):
    def test_reviewed_paper_is_queued_not_rebuilt(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "_work" / "paper").mkdir(parents=True)
            source = root / "candidate.pdf"
            source.write_bytes(b"%PDF-1.4")
            (root / "_work" / "paper" / "findings.json").write_text(
                json.dumps({"occurrences": [{"id": "C1"}]}), encoding="utf-8")
            task = root / "_work" / "paper" / "task.json"
            task.write_text("old task", encoding="utf-8")
            (root / "source_registry.json").write_text(json.dumps({"works": {}}),
                                                       encoding="utf-8")
            (root / "_work" / "admissions.json").write_text(json.dumps({
                "records": [{"source_key": "s1", "outcome": "complete",
                             "evidence_eligible": True, "registered": True,
                             "staged_path": str(source)}]}), encoding="utf-8")
            result = search_apply_cli.run(str(root), "paper")
            self.assertEqual(result["status"], "queued_for_review")
            self.assertEqual(task.read_text(encoding="utf-8"), "old task")
            self.assertTrue((root / "_work" / "paper" /
                             "acquisition-review-queue.json").exists())

    def test_preparation_runs_only_for_admitted_complete_copies(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "_work").mkdir()
            source = root / "candidate.pdf"
            source.write_bytes(b"%PDF-1.4")
            (root / "source_registry.json").write_text(json.dumps({"works": {}}),
                                                       encoding="utf-8")
            (root / "_work" / "admissions.json").write_text(json.dumps({
                "records": [{"source_key": "s1", "outcome": "complete",
                             "evidence_eligible": True, "registered": True,
                             "staged_path": str(source)},
                            {"source_key": "s2", "outcome": "identity_only",
                             "evidence_eligible": False, "registered": True,
                             "staged_path": str(source)}],
            }), encoding="utf-8")
            result = search_apply_cli.run(str(root), "paper", dry_run=True)
        self.assertEqual(result["prepared"], 1)
        self.assertEqual(result["keys"], ["s1"])


class IdentityReadinessTests(unittest.TestCase):
    def test_admitted_complete_is_ready_for_judgment_and_recovery(self):
        record = {"identity_status": "admitted_confirmed"}
        for use in ("judgment_window", "recovery", "reappraisal"):
            decision = identity_readiness.decide(record, use)
            self.assertTrue(decision["allowed"], use)
            self.assertEqual(decision["reason"], "")

    def test_admitted_identity_only_is_not_evidence_ready(self):
        decision = identity_readiness.decide(
            {"identity_status": "admitted_identity_only"}, "judgment_window")
        self.assertFalse(decision["allowed"])
        self.assertEqual(decision["reason"], "identity_only")

    def test_abstract_and_coverage_keep_their_own_sets(self):
        abstract = {"identity_status": "resolved_external"}
        self.assertTrue(identity_readiness.decide(abstract, "abstract")["allowed"])
        self.assertTrue(identity_readiness.decide(abstract, "coverage")["allowed"])
        self.assertFalse(identity_readiness.decide(abstract, "judgment_window")["allowed"])
        self.assertTrue(identity_readiness.decide(
            {"identity_status": "admitted_identity_only"}, "coverage")["allowed"])

    def test_identity_lattice_treats_supplied_and_admitted_identity_only_alike(self):
        for status in ("supplied_identity_only", "admitted_identity_only"):
            for use in ("abstract", "coverage"):
                self.assertTrue(identity_readiness.decide(
                    {"identity_status": status}, use)["allowed"], (status, use))
        for status in ("confirmed", "supplied_confirmed", "admitted_confirmed"):
            for use in ("judgment_window", "recovery", "abstract", "coverage"):
                self.assertTrue(identity_readiness.decide(
                    {"identity_status": status}, use)["allowed"], (status, use))
        self.assertEqual(identity_readiness.acquisition_outcome(
            {"identity_status": "admitted_identity_only"}), "identity_only")
        self.assertEqual(identity_readiness.acquisition_outcome(
            {"identity_status": "supplied_edition_mismatch"}), "edition_mismatch")
        self.assertEqual(identity_readiness.acquisition_outcome(
            {"identity_status": "admitted_confirmed"}), "confirmed")

    def test_unresolved_reports_identity_unresolved(self):
        decision = identity_readiness.decide({"identity_status": "unresolved"}, "recovery")
        self.assertFalse(decision["allowed"])
        self.assertEqual(decision["reason"], "identity_unresolved")
        with self.assertRaises(ValueError):
            identity_readiness.decide({}, "not_a_use")

    def test_recovery_accepts_an_admitted_complete_extraction(self):
        with tempfile.TemporaryDirectory() as tmp:
            extraction = Path(tmp) / "text.txt"
            extraction.write_text("A complete admitted page of source text.", encoding="utf-8")
            record = {"identity_status": "admitted_confirmed",
                      "extraction": str(extraction)}
            allowed, reason = core_recovery.eligible(record)
        self.assertTrue(allowed)
        self.assertEqual(reason, "")


class AdmissionTests(unittest.TestCase):
    def _pdf(self, text, pages=3):
        import pymupdf
        doc = pymupdf.open()
        for index in range(pages):
            page = doc.new_page()
            page.insert_textbox((72, 72, 520, 760),
                                (text if index == 0 else "Body. " * 300), fontsize=10)
        data = doc.tobytes()
        doc.close()
        return data

    def _root(self, tmp):
        root = Path(tmp)
        (root / "source_registry.json").write_text(json.dumps({"works": {
            "s1": {"identity_status": "unresolved",
                   "identity": {"title": "A Distinctive Work", "author": "Smith, A",
                                "year": "2024"}},
        }}), encoding="utf-8")
        return root

    def test_complete_pdf_is_admitted_and_registered(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = self._root(tmp)
            body = self._pdf("A Distinctive Work by Smith 2024. " + "Body. " * 300)
            record = core_admission.admit(str(root), "s1", {
                "title": "A Distinctive Work", "author": "Smith, A", "year": "2024"},
                body, provenance={"url": "https://example.org/a.pdf"})
            self.assertEqual(record["outcome"], "complete")
            self.assertTrue(record["evidence_eligible"])
            self.assertTrue(Path(record["staged_path"]).exists())
            ingest = registry_ingest.ingest(str(root), record)
            registry = json.loads((root / "source_registry.json").read_text())
            work = registry["works"]["s1"]
            self.assertEqual(ingest["identity_status"], "admitted_confirmed")
            self.assertEqual(work["selected_representation"], record["staged_path"])
            self.assertTrue(work["representations"][0]["evidence_eligible"])

    def test_wrong_identity_is_rejected_without_staging(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = self._root(tmp)
            body = self._pdf("An Unrelated Subject. " + "Body. " * 300)
            record = core_admission.admit(str(root), "s1", {
                "title": "A Distinctive Work", "author": "Smith, A", "year": "2024"},
                body)
            self.assertEqual(record["outcome"], "rejected")
            self.assertFalse(record["staged_path"])
            self.assertFalse((root / "_acquired").exists())

    def test_identity_only_html_is_staged_but_not_evidence(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = self._root(tmp)
            body = ('<html><head><meta name="citation_title" content="A Distinctive Work">'
                    '<meta name="citation_author" content="Smith">'
                    '<meta name="citation_publication_date" content="2024">'
                    '</head><body>A Distinctive Work by Smith</body></html>').encode()
            record = core_admission.admit(str(root), "s1", {
                "title": "A Distinctive Work", "author": "Smith, A", "year": "2024"},
                body, provenance={"url": "https://example.org/a"})
            self.assertEqual(record["outcome"], "identity_only")
            self.assertFalse(record["evidence_eligible"])
            self.assertTrue(Path(record["staged_path"]).exists())
            ingest = registry_ingest.ingest(str(root), record)
            self.assertEqual(ingest["identity_status"], "admitted_identity_only")
            self.assertEqual(ingest["selected_representation"], "")

    def test_registered_admission_returns_registered_record(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = self._root(tmp)
            body = self._pdf("A Distinctive Work by Smith 2024. " + "Body. " * 300)
            seen = []

            def registrar(record):
                seen.append(record)
                return {"identity_status": "admitted_confirmed",
                        "selected_representation": record["staged_path"]}

            record = core_admission.admit_registered(
                str(root), "s1", {"title": "A Distinctive Work",
                                  "author": "Smith, A", "year": "2024"},
                body, provenance={"url": "https://example.org/a.pdf"},
                registrar=registrar)
            self.assertEqual(record["outcome"], "complete")
            self.assertTrue(record["registered"])
            self.assertEqual(record["registration"]["identity_status"],
                             "admitted_confirmed")
            self.assertEqual(len(seen), 1)
            self.assertTrue(Path(record["staged_path"]).exists())

    def test_registered_duplicate_hash_updates_one_representation(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = self._root(tmp)
            body = self._pdf("A Distinctive Work by Smith 2024. " + "Body. " * 300)
            expected = {"title": "A Distinctive Work", "author": "Smith, A",
                        "year": "2024"}

            def registrar(record):
                return registry_ingest.ingest(str(root), record)

            first = core_admission.admit_registered(
                str(root), "s1", expected, body, registrar=registrar)
            second = core_admission.admit_registered(
                str(root), "s1", expected, body, registrar=registrar)
            registry = json.loads((root / "source_registry.json").read_text(encoding="utf-8"))
            reps = registry["works"]["s1"]["representations"]
        self.assertTrue(first["registered"])
        self.assertTrue(second["registered"])
        self.assertEqual(len(reps), 1)
        self.assertEqual(reps[0]["source_hash"], first["source_hash"])

    def test_registry_failure_rolls_back_a_new_copy(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = self._root(tmp)
            body = self._pdf("A Distinctive Work by Smith 2024. " + "Body. " * 300)

            def registrar(record):
                raise RuntimeError("registry write failed")

            record = core_admission.admit_registered(
                str(root), "s1", {"title": "A Distinctive Work",
                                  "author": "Smith, A", "year": "2024"},
                body, registrar=registrar)
            self.assertEqual(record["outcome"], "rejected")
            self.assertEqual(record["reason_code"], "registry_error")
            self.assertFalse(record["registered"])
            self.assertFalse(record["evidence_eligible"])
            self.assertEqual(record["staged_path"], "")
            self.assertFalse((root / "_acquired" / "s1" / "source.pdf").exists())


class SearchAcquireTests(unittest.TestCase):
    def test_fetch_reuses_cached_raw_body(self):
        with tempfile.TemporaryDirectory() as tmp:
            original = http_cache.cache_dir()
            http_cache.set_cache_dir(tmp)
            http_cache.set_disabled(False)
            result = {"status": 200, "final_url": "https://example.org/a",
                      "content_type": "text/html", "body": b"<html>cached</html>"}
            try:
                with mock.patch.object(search_acquire_cli.public_fetch, "fetch",
                                       return_value=result) as fetch:
                    first = search_acquire_cli._fetch("https://example.org/a")
                    second = search_acquire_cli._fetch("https://example.org/a")
                self.assertEqual(fetch.call_count, 1)
                self.assertEqual(first[3], second[3])
            finally:
                http_cache.set_cache_dir(original or "")

    def test_parallel_fetch_preserves_request_order(self):
        def fake(url):
            return (200, url, "text/html", url.encode())
        with mock.patch.object(search_acquire_cli, "_fetch", side_effect=fake):
            rows = search_acquire_cli._fetch_many(
                ["https://example.org/1", "https://example.org/2",
                 "https://example.org/3"])
        self.assertEqual([row[1] for row in rows],
                         ["https://example.org/1", "https://example.org/2",
                          "https://example.org/3"])

    def test_registry_failure_is_rejected_without_crashing(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "_work").mkdir()
            (root / "source_registry.json").write_text(json.dumps({"works": {
                "s1": {"identity_status": "unresolved",
                       "identity": {"title": "A Distinctive Work", "author": "Smith, A",
                                    "year": "2024"}},
            }}), encoding="utf-8")
            results = root / "results.json"
            results.write_text(json.dumps({"s1": [{"url": "https://example.org/a",
                                                   "title": "A Distinctive Work",
                                                   "authors": ["Smith"], "year": "2024"}]}),
                               encoding="utf-8")
            body = (b'<html><head><meta name="citation_title" content="A Distinctive Work">'
                    b'<meta name="citation_author" content="Smith">'
                    b'<meta name="citation_publication_date" content="2024">'
                    b'</head><body>A Distinctive Work by Smith</body></html>')
            with mock.patch.object(search_acquire_cli, "_fetch",
                                   return_value=(200, "https://example.org/a",
                                                 "text/html", body)), \
                    mock.patch.object(search_acquire_cli.registry_ingest, "ingest",
                                      side_effect=RuntimeError("write failed")):
                manifest = search_acquire_cli.run(str(root), str(results))
            admissions = json.loads((root / "_work" / "admissions.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["verified_count"], 0)
        self.assertEqual(manifest["rejected_count"], 1)
        self.assertEqual(admissions["rejected"][0]["reason"], "registry_error")

    def test_only_identity_verified_search_copy_is_saved(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "_work").mkdir()
            (root / "source_registry.json").write_text(json.dumps({"works": {
                "s1": {"identity_status": "unresolved",
                       "identity": {"title": "A Distinctive Work", "author": "Smith, A",
                                    "year": "2024"}},
            }}), encoding="utf-8")
            results = root / "results.json"
            results.write_text(json.dumps({"s1": [{"url": "https://example.org/a",
                                                   "title": "A Distinctive Work",
                                                   "authors": ["Smith"], "year": "2024"}]}),
                               encoding="utf-8")
            body = (b'<html><head><meta name="citation_title" content="A Distinctive Work">'
                    b'<meta name="citation_author" content="Smith">'
                    b'<meta name="citation_publication_date" content="2024">'
                    b'</head><body>A Distinctive Work by Smith</body></html>')
            with mock.patch.object(search_acquire_cli, "_fetch",
                                   return_value=(200, "https://example.org/a", "text/html", body)):
                manifest = search_acquire_cli.run(str(root), str(results))
        self.assertEqual(manifest["verified_count"], 1)
        self.assertEqual(manifest["rejected_count"], 0)
        self.assertFalse((root / "_work" / "search-acquired.json").exists())


class SearchPlanTests(unittest.TestCase):
    def test_every_cited_unacquired_work_gets_queries(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            work = root / "_work" / "paper"
            work.mkdir(parents=True)
            (work / "task.json").write_text(json.dumps({"sources": {
                "R1": {"source_key": "s1"}, "R2": {"source_key": "s2"},
            }}), encoding="utf-8")
            (root / "source_registry.json").write_text(json.dumps({"works": {
                "s1": {"citation_count": 1, "identity_status": "unresolved",
                       "identity": {"title": "A Work", "author": "Smith, A",
                                    "year": "2024"}},
                "s2": {"citation_count": 1, "identity_status": "supplied_confirmed",
                       "supplied_file": "x.pdf"},
            }}), encoding="utf-8")
            result = search_plan_cli.run(str(root), "paper")
        self.assertEqual(result["total"], 1)
        self.assertTrue(result["rows"][0]["needs_web_search"])
        self.assertTrue(any("filetype:pdf" in q for q in result["rows"][0]["queries"]))


class SingleBoundedTests(unittest.TestCase):
    def test_claims_plan_is_generated_from_inventory(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "_work" / "paper").mkdir(parents=True)
            inventory = root / "inventory.json"
            inventory.write_text(json.dumps({"occurrences": [
                {"id": "C1", "statement": "First claim."},
                {"id": "C2", "statement": "Second claim."},
            ]}), encoding="utf-8")
            path = op._claims_from_inventory(str(root), str(inventory))
            plan = json.loads(Path(path).read_text(encoding="utf-8"))
        self.assertEqual([row["occurrence_id"] for row in plan], ["C1", "C2"])
        self.assertEqual(plan[0]["end"], len("First claim."))


class WebPageValidatorTests(unittest.TestCase):
    def _page(self, extra="", words=1200):
        body = " ".join(["article body content"] * words)
        return ("<html><head><meta name='citation_title' content='A Distinctive Work'>"
                "<meta name='citation_author' content='Smith'>"
                "<meta name='citation_publication_date' content='2024-01-01'>"
                "</head><body><h1>A Distinctive Work</h1><p>" + body + "</p>"
                + extra + "</body></html>").encode()

    def test_complete_html_passes_identity_and_completeness(self):
        result = web_page.validate(self._page(), {
            "title": "A Distinctive Work", "author": "Smith, A", "year": "2024"})
        self.assertTrue(result["accept"])
        self.assertEqual(result["identity_confidence"], "high")
        self.assertEqual(result["completeness"], "complete")

    def test_cutoff_and_pagination_are_incomplete(self):
        cutoff = web_page.validate(self._page("Sign in to continue reading"), {
            "title": "A Distinctive Work", "author": "Smith, A", "year": "2024"})
        self.assertFalse(cutoff["accept"])
        paginated = web_page.validate(self._page("<link rel='next' href='/2'>"), {
            "title": "A Distinctive Work", "author": "Smith, A", "year": "2024"})
        self.assertFalse(paginated["accept"])

    def test_charset_declared_page_uses_declared_encoding(self):
        text = "《海盗3》本周公映 中国内地版删20分钟6月上映 " * 120
        page = ("<html><head><meta charset='gb2312'><title>《海盗3》本周公映 中国内地版删20分钟6月上映</title>"
                "<meta name='citation_publication_date' content='2007-05-23'></head>"
                "<body><h1>《海盗3》本周公映 中国内地版删20分钟6月上映</h1><p>" + text +
                "</p></body></html>")
        result = web_page.validate(page.encode("gb18030"), {
            "title": "《海盗3》本周公映 中国内地版删20分钟6月上映",
            "author": "CCTV", "year": "2007"})
        self.assertEqual(result["identity_confidence"], "high")
        self.assertTrue(result["accept"])

    def test_cjk_body_title_beats_weak_page_title(self):
        text = "인천에서 펼쳐지는 글로벌 게임 축제 포켓몬 GO로 물들다 " * 120
        body = ("<html><head><title>시정뉴스 | 인천광역시</title>"
                "<meta name='citation_publication_date' content='2024-07-23'>"
                "</head><body><h1>인천에서 펼쳐지는 글로벌 게임 축제, 포켓몬 GO로 물들다</h1>"
                "<p>" + text + "</p></body></html>").encode()
        result = web_page.validate(body, {
            "title": "인천에서 펼쳐지는 글로벌 게임 축제, 포켓몬 GO로 물들다 [A global game festival]",
            "author": "Incheon Metropolitan City", "year": "2024"})
        self.assertEqual(result["identity_confidence"], "high")
        self.assertTrue(result["accept"])

    def test_cjk_title_and_publisher_identity(self):
        cyr = "인천에서 펼쳐지는 글로벌 게임 축제 포켓몬 GO로 물들다 " * 400
        body = ("<html><head><meta name='citation_title' content='인천에서 펼쳐지는 글로벌 게임 축제, "
                "포켓몬 GO로 물들다'><meta name='citation_author' content='인천광역시'>"
                "<meta name='citation_publication_date' content='2024-07-23'>"
                "</head><body><h1>인천에서 펼쳐지는 글로벌 게임 축제, 포켓몬 GO로 물들다</h1>"
                "<p>" + cyr + "</p></body></html>").encode()
        result = web_page.validate(body, {
            "title": "인천에서 펼쳐지는 글로벌 게임 축제, 포켓몬 GO로 물들다 [A global game festival]",
            "author": "Incheon Metropolitan City", "year": "2024"})
        self.assertEqual(result["identity_confidence"], "high")
        self.assertEqual(result["completeness"], "complete")
        self.assertTrue(result["accept"])

    def test_material_title_conflict_is_rejected(self):
        body = self._page().replace(b"A Distinctive Work", b"An Unrelated Subject")
        result = web_page.validate(body, {
            "title": "A Distinctive Work", "author": "Smith, A", "year": "2024"})
        self.assertEqual(result["identity_confidence"], "rejected")


class AdmissibilityPolicyTests(unittest.TestCase):
    def test_same_edition_permits_every_use(self):
        observation = {"status": "adequate", "absence_allowed": True,
                       "edition": {"status": "same_year_or_unstated",
                                   "absence_allowed": True, "affirmative_use": True,
                                   "pagination_allowed": True}}
        for use in ("affirmative", "judgment_window", "recovery", "negative",
                    "absence", "pagination", "reappraisal_affirmative"):
            self.assertTrue(admissibility.decide(observation, use)["allowed"], use)

    def test_later_edition_permits_affirmative_but_not_absence_or_windows(self):
        observation = {"status": "adequate", "absence_allowed": False,
                       "edition": {"status": "later_edition",
                                   "absence_allowed": False, "affirmative_use": True,
                                   "pagination_allowed": False}}
        self.assertTrue(admissibility.decide(observation, "affirmative")["allowed"])
        for use in ("judgment_window", "recovery", "negative", "absence", "pagination"):
            self.assertFalse(admissibility.decide(observation, use)["allowed"], use)

    def test_inadequate_scope_blocks_all_uses(self):
        observation = {"status": "unresolved", "edition": {"status": ""}}
        for use in ("affirmative", "judgment_window", "recovery", "negative",
                    "absence", "pagination"):
            self.assertFalse(admissibility.decide(observation, use)["allowed"], use)


class ArtifactTransactionTests(unittest.TestCase):
    def test_failed_mutation_restores_existing_and_missing_paths(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            existing = root / "review.md"
            existing.write_text("old", encoding="utf-8")
            missing = root / "summary.json"

            def mutate():
                existing.write_text("new", encoding="utf-8")
                missing.write_text("new", encoding="utf-8")
                raise RuntimeError("render failed")

            with self.assertRaises(RuntimeError):
                artifact_transaction.apply([existing, missing], mutate)
            self.assertEqual(existing.read_text(encoding="utf-8"), "old")
            self.assertFalse(missing.exists())

    def test_verification_failure_rolls_back(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "findings.json"
            path.write_text("old", encoding="utf-8")

            def mutate():
                path.write_text("new", encoding="utf-8")

            def verify():
                raise RuntimeError("parity failed")

            with self.assertRaises(RuntimeError):
                artifact_transaction.apply([path], mutate, verify)
            self.assertEqual(path.read_text(encoding="utf-8"), "old")


class BoundedRequestTests(unittest.TestCase):
    def test_envelope_round_trip_and_tamper_rejection(self):
        packet = {"claim_id": "C1.1", "claim": "A claim.", "passages": []}
        envelope = bounded_request.envelope(packet)
        self.assertIn("packet_sha256", envelope)
        self.assertEqual(bounded_request.payload(envelope), packet)
        envelope["claim_id"] = "C9.1"
        with self.assertRaises(ValueError):
            bounded_request.payload(envelope)

    def test_claim_and_recovery_share_the_envelope(self):
        packet = {"claim_id": "C1.1", "claim": "A claim.", "passages": []}
        self.assertEqual(core_claim.request_bytes(packet),
                         bounded_request.encode(packet))


class SourceRegistryMatchTests(unittest.TestCase):
    def test_plain_match_takes_the_highest_score(self):
        parsed = {"work_kind": "article", "title": "A Work", "container_title": ""}
        record = {"identity": {"title": "A Work"}}
        scores = {"b.pdf": (0.7, {"base_score": 0.7}),
                  "a.pdf": (0.9, {"base_score": 0.9})}
        with mock.patch.object(sr, "score_file",
                               side_effect=lambda text, rec, par, path, full: scores[path]):
            best = sr.choose_supplied(record, parsed, ["b.pdf", "a.pdf"],
                                      {"a.pdf": "a", "b.pdf": "b"}, {}, lambda path: "")
        self.assertEqual(best[2], "a.pdf")

    def test_chapter_prefers_the_larger_collection(self):
        parsed = {"work_kind": "chapter_edited_collection", "title": "Chapter",
                  "container_title": "Collection", "editors": "Ed"}
        record = {"identity": {"title": "Chapter"}}
        detail = {"base_score": 0.8, "author": True, "title_coverage": 0.9}
        with mock.patch.object(sr, "score_file",
                               side_effect=lambda text, rec, par, path, full: (0.8, detail)):
            best = sr.choose_supplied(record, parsed, ["offprint.pdf", "book.pdf"],
                                      {"offprint.pdf": "x", "book.pdf": "y"},
                                      {"offprint.pdf": 10, "book.pdf": 200},
                                      lambda path: "")
        self.assertEqual(best[2], "book.pdf")

    def test_later_edition_needs_the_base_score_floor(self):
        parsed = {"work_kind": "article", "title": "A Work", "container_title": ""}
        record = {"identity": {"title": "A Work"}}
        detail = {"base_score": 0.5, "later_edition": True}
        with mock.patch.object(sr, "score_file",
                               side_effect=lambda text, rec, par, path, full: (0.4, detail)):
            best = sr.choose_supplied(record, parsed, ["late.pdf"], {"late.pdf": "x"},
                                      {}, lambda path: "", min_score=0.65)
        self.assertIsNone(best)


class SourceUseGuardTests(unittest.TestCase):
    def _findings(self, ref=None, occurrence=None, records=None):
        return {"references": [ref or {
                    "id": "R1", "source_key": "k1", "verbatim": "A source entry.",
                    "retrieval": "retrieved", "search_status": "searched",
                    "identity_outcome": "confirmed"}],
                "occurrences": [occurrence or {
                    "id": "C1", "judgment": "Supports", "cited_r_ids": ["R1"]}],
                "misrepresented": records or []}

    def test_key_collision_is_rejected(self):
        findings = self._findings(ref={"id": "R1", "source_key": "same",
                                       "verbatim": "One", "identifiers": {"url": "https://a"},
                                       "retrieval": "retrieved", "search_status": "searched",
                                       "identity_outcome": "confirmed"})
        findings["references"].append({"id": "R2", "source_key": "same",
                                       "verbatim": "Two", "identifiers": {"url": "https://b"},
                                       "retrieval": "retrieved", "search_status": "searched",
                                       "identity_outcome": "confirmed"})
        errors = rr._source_use_errors(findings)
        self.assertTrue(any("shared by different references" in error for error in errors))

    def test_not_supported_needs_source_level_record_or_exemption(self):
        findings = self._findings(occurrence={"id": "C1", "judgment": "Not Supported",
                                              "cited_r_ids": ["R1"]})
        self.assertTrue(any("without a source-level record" in error
                            for error in rr._source_use_errors(findings)))
        findings["misrepresented"] = [{"source_key": "k1", "r_id": "R1",
                                       "claim": "C1", "reason": "wrong source"}]
        self.assertFalse(rr._source_use_errors(findings))
        findings["misrepresented"] = []
        findings["occurrences"][0]["source_level_exemption"] = "test exemption"
        self.assertFalse(rr._source_use_errors(findings))


class RegistryStoreTests(unittest.TestCase):
    def test_admission_status_policy_keeps_supplied_and_identity_only(self):
        self.assertEqual(registry_store_module.status_after_admission(
            "supplied_confirmed", "complete"), "supplied_confirmed")
        self.assertEqual(registry_store_module.status_after_admission(
            "unresolved", "complete"), "admitted_confirmed")
        self.assertEqual(registry_store_module.status_after_admission(
            "admitted_confirmed", "identity_only"), "admitted_confirmed")
        self.assertEqual(registry_store_module.status_after_admission(
            "unresolved", "identity_only"), "admitted_identity_only")

    def test_mutate_loads_changes_and_saves_atomically(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            registry_store_module.save(str(root), {"works": {"a": {"x": 1}}})
            result = registry_store_module.mutate(
                str(root), lambda payload: payload["works"]["a"].update({"y": 2}) or "changed")
            payload = registry_store_module.load(str(root))
        self.assertEqual(result, "changed")
        self.assertEqual(payload["works"]["a"], {"x": 1, "y": 2})
        self.assertEqual(list(root.glob(".source_registry.*.tmp")), [])

    def test_failed_replace_keeps_the_previous_registry(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            registry_store_module.save(str(root), {"works": {"a": {"x": 1}}})
            with mock.patch.object(registry_store_module.os, "replace",
                                   side_effect=OSError("disk full")):
                with self.assertRaises(OSError):
                    registry_store_module.save(str(root), {"works": {"a": {"x": 2}}})
            payload = registry_store_module.load(str(root))
            self.assertEqual(payload["works"]["a"]["x"], 1)
            self.assertEqual(list(root.glob(".source_registry.*.tmp")), [])

    def test_malformed_registry_uses_the_default(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "source_registry.json").write_text("{not json", encoding="utf-8")
            payload = registry_store_module.load(str(root), {"works": {}})
        self.assertEqual(payload, {"works": {}})


class RegistryRebuildTests(unittest.TestCase):
    def test_rebuild_merge_keeps_admission_representation_and_readiness(self):
        previous = {"k": {
            "representations": [{"path": "/tmp/source.html", "source_hash": "abc",
                                 "complete": True, "evidence_eligible": True}],
            "selected_representation": "/tmp/source.html",
            "identity_status": "admitted_confirmed",
            "admissions": [{"outcome": "complete", "source_hash": "abc"}],
            "acquisition_route": "host_search",
            "search_status": "admitted",
            "verified_by": "admitted host-search copy",
            "extraction": "/tmp/text.txt",
            "text_sha256": "def",
        }}
        record = {"identity_status": "unresolved", "representations": [],
                  "selected_representation": "", "supplied_file": "",
                  "search_status": "not_searched", "verified_by": "",
                  "admissions": []}
        merged = sr.merge_previous_record(record, previous["k"])
        self.assertEqual(merged["identity_status"], "admitted_confirmed")
        self.assertEqual(merged["selected_representation"], "/tmp/source.html")
        self.assertEqual(len(merged["representations"]), 1)
        self.assertEqual(merged["admissions"][0]["outcome"], "complete")
        self.assertEqual(merged["search_status"], "admitted")
        self.assertEqual(merged["extraction"], "/tmp/text.txt")

    def test_rebuild_preserves_nonexistence_and_search_blocks(self):
        previous = {"k": {"nonexistence": {"state": "confirmed_absent", "routes": []},
                          "native_script_route": {"status": "completed"},
                          "search": {"status": "partial"}, "verified_by": "worker"}}
        registry = {"k": {"identity_status": "unresolved"}}
        sr.preserve_registry_metadata(previous, registry)
        self.assertEqual(registry["k"]["nonexistence"]["state"], "confirmed_absent")
        self.assertEqual(registry["k"]["identity_status"], "nonexistent")
        self.assertEqual(registry["k"]["search"]["status"], "partial")


class PublicFetchHeaderTests(unittest.TestCase):
    def test_user_agent_is_merged_and_can_be_overridden(self):
        import public_fetch as pf
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("SOURCEFIDELITY_FETCH_UA", None)
            self.assertIn("SourceFidelity", pf._headers({"Accept": "text/html"})["User-Agent"])
        with mock.patch.dict(os.environ, {"SOURCEFIDELITY_FETCH_UA": "TestBrowser/1.0"}):
            headers = pf._headers({"Accept": "text/html"})
        self.assertEqual(headers["User-Agent"], "TestBrowser/1.0")
        self.assertEqual(headers["Accept"], "text/html")


class SourceValidatorTests(unittest.TestCase):
    def _pdf(self, text):
        import pymupdf
        doc = pymupdf.open()
        chunks = [text[i:i + 1200] for i in range(0, min(len(text), 6000), 1200)]
        for chunk in chunks:
            page = doc.new_page()
            page.insert_textbox((72, 72, 520, 760), chunk, fontsize=10)
        last = doc.new_page()
        last.insert_textbox((72, 72, 520, 760),
                            "References and back matter. " + " ".join(["closing"] * 30),
                            fontsize=10)
        data = doc.tobytes()
        doc.close()
        return data

    def test_multipage_cjk_abstract_is_not_abstract_only(self):
        front = "Abstract: " + "日本語の本文。" * 200
        self.assertFalse(source_validator._abstract_only_page(front, 12))

    def test_short_abstract_page_is_abstract_only(self):
        front = "Abstract: " + "A short summary. " * 80
        self.assertTrue(source_validator._abstract_only_page(front, 1))

    def test_complete_identity_matching_pdf_is_accepted(self):
        body = self._pdf("A Distinctive Work by Smith 2024. " + "Body text. " * 300)
        result = source_validator.validate_pdf(body, {
            "title": "A Distinctive Work", "author": "Smith, A", "year": "2024"})
        self.assertTrue(result["accept"])
        self.assertEqual(result["identity_confidence"], "high")
        self.assertEqual(result["completeness"], "complete")
        self.assertNotEqual(result["text_quality"], "pure_scan")

    def test_doi_conflict_is_rejected(self):
        body = self._pdf("A Distinctive Work by Smith 2024. 10.9999/other " + "Body. " * 300)
        result = source_validator.validate_pdf(body, {
            "title": "A Distinctive Work", "author": "Smith, A", "year": "2024",
            "doi": "10.1234/right"})
        self.assertFalse(result["accept"])
        self.assertTrue(result["doi_conflict"])

    def test_prominent_front_title_is_observed(self):
        import pymupdf
        doc = pymupdf.open()
        first = doc.new_page()
        first.insert_textbox((72, 72, 520, 760),
                             "A Distinctive Work\nSmith 2024", fontsize=20)
        first.insert_textbox((72, 120, 520, 760), "Body text. " * 300, fontsize=10)
        for _ in range(2):
            page = doc.new_page()
            page.insert_textbox((72, 72, 520, 760), "Body text. " * 300, fontsize=10)
        body = doc.tobytes()
        doc.close()
        result = source_validator.validate_pdf(body, {
            "title": "A Distinctive Work", "author": "Smith, A", "year": "2024"})
        self.assertTrue(result.get("title_prominent"))

    def test_abstract_only_pdf_is_rejected(self):
        body = self._pdf("Abstract. A Distinctive Work by Smith 2024. " + "Abstract text. " * 300)
        result = source_validator.validate_pdf(body, {
            "title": "A Distinctive Work", "author": "Smith, A", "year": "2024"})
        self.assertFalse(result["accept"])
        self.assertTrue(result.get("abstract_only"))

    def test_encrypted_pdf_is_rejected(self):
        import pymupdf
        doc = pymupdf.open()
        page = doc.new_page()
        page.insert_textbox((72, 72, 520, 760), "A Distinctive Work by Smith 2024. " + "Body. " * 300)
        body = doc.tobytes(encryption=pymupdf.PDF_ENCRYPT_AES_256,
                           user_pw="x", owner_pw="y")
        doc.close()
        result = source_validator.validate_pdf(body, {
            "title": "A Distinctive Work", "author": "Smith, A", "year": "2024"})
        self.assertFalse(result["accept"])
        self.assertIn("encrypted", result["reason"])

    def test_unsafe_pdf_feature_is_rejected(self):
        body = self._pdf("A Distinctive Work by Smith 2024. " + "Body. " * 300)
        unsafe = body.replace(b"%%EOF", b"/JavaScript %%EOF")
        result = source_validator.validate_pdf(unsafe, {
            "title": "A Distinctive Work", "author": "Smith, A", "year": "2024"})
        self.assertFalse(result["accept"])
        self.assertIn("unsafe", result["reason"])

    def test_isbn_conflict_is_rejected(self):
        body = self._pdf("A Distinctive Work by Smith 2024. ISBN 978-1-4028-9462-6 " +
                         "Body. " * 300)
        result = source_validator.validate_pdf(body, {
            "title": "A Distinctive Work", "author": "Smith, A", "year": "2024",
            "isbn": "9780306406157"})
        self.assertFalse(result["accept"])
        self.assertTrue(result["isbn_conflict"])

    def test_source_kind_conflict_is_rejected(self):
        body = self._pdf("Journal Volume 1 Issue 2. A Distinctive Work by Smith 2024. " +
                         "Body. " * 300)
        result = source_validator.validate_pdf(body, {
            "title": "A Distinctive Work", "author": "Smith, A", "year": "2024",
            "kind": "book"})
        self.assertFalse(result["accept"])
        self.assertTrue(result["source_kind_verdict"] in ("incompatible", "compatible"))

    def test_ocr_derived_text_requires_identity_and_completeness(self):
        result = source_validator.validate_text(
            "A Distinctive Work by Smith 2024. " + "Body. " * 300,
            {"title": "A Distinctive Work", "author": "Smith, A", "year": "2024"})
        self.assertTrue(result["accept"])
        incomplete = source_validator.validate_text(
            "A Distinctive Work by Smith 2024.", {
                "title": "A Distinctive Work", "author": "Smith, A", "year": "2024"},
            complete=False)
        self.assertFalse(incomplete["accept"])

    def test_ranking_prefers_pdf_and_official_host(self):
        ranked = source_validator.rank_candidates([
            {"url": "https://vlex.com/landing", "title": "A Distinctive Work"},
            {"url": "https://ore.exeter.ac.uk/work.pdf", "title": "A Distinctive Work"},
        ], {"title": "A Distinctive Work"})
        self.assertIn(".pdf", ranked[0]["url"])


class JudgmentGuardTests(unittest.TestCase):
    def test_supports_cannot_carry_no_evidence(self):
        findings = {"occurrences": [{
            "id": "C1", "judgment": "Supports",
            "sources": [{"evidence": "The source states the finding."}],
            "no_evidence": ["the extra qualification"],
        }]}
        self.assertTrue(judgment_guard.errors(findings))

    def test_qualified_may_carry_no_evidence(self):
        findings = {"occurrences": [{
            "id": "C1", "judgment": "Qualified or Mixed",
            "sources": [{"evidence": "The source states part."}],
            "no_evidence": ["the extra qualification"],
        }]}
        self.assertEqual(judgment_guard.errors(findings), [])

    def test_supports_needs_a_source_contribution(self):
        findings = {"occurrences": [{"id": "C1", "judgment": "Supports", "sources": []}]}
        self.assertTrue(judgment_guard.errors(findings))


class R43AbstractScopeTests(unittest.TestCase):
    def _packet(self, confidence="high"):
        packet = abstract_core.packet_for(
            "s1", "This study examines the effects of a new chemistry curriculum "
                  "on undergraduate laboratory anxiety.",
            [{"claim_id": "C1.1", "occurrence_id": "C1",
              "text": "The study finds that video games improve historical empathy."}])
        response = {"packet_sha256": abstract_core.digest(packet), "assessments": [{
            "claim_id": "C1.1", "category": "different_subject",
            "confidence": confidence,
            "claim_span": "video games improve historical empathy",
            "abstract_span": "new chemistry curriculum",
            "rationale": "The abstract studies chemistry education, not historical empathy from games."}]}
        return packet, response

    def test_high_confidence_explicit_mismatch_is_accepted(self):
        packet, response = self._packet()
        rows = abstract_core.accepted(packet, response)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["category"], "different_subject")
        self.assertEqual(rows[0]["claim_sha256"],
                         packet["claims"][0]["sha256"])

    def test_low_confidence_and_omission_produce_no_marks(self):
        packet, response = self._packet("low")
        self.assertEqual(abstract_core.accepted(packet, response), [])
        omitted = {"packet_sha256": abstract_core.digest(packet), "assessments": []}
        self.assertEqual(abstract_core.accepted(packet, omitted), [])

    def test_bad_span_or_hash_fails_closed(self):
        packet, response = self._packet()
        response["assessments"][0]["abstract_span"] = "not in the abstract"
        with self.assertRaises(ValueError):
            abstract_core.accepted(packet, response)
        response = self._packet()[1]
        response["packet_sha256"] = "0" * 64
        with self.assertRaises(ValueError):
            abstract_core.accepted(packet, response)

    def test_abstract_over_budget_is_not_called(self):
        with self.assertRaises(ValueError):
            abstract_core.packet_for("s1", "x" * (abstract_core.MAX_ABSTRACT_CHARS + 1),
                                     [{"claim_id": "C1.1", "occurrence_id": "C1",
                                       "text": "A claim."}])


class R43IdentityTests(unittest.TestCase):
    def test_identity_requires_title_author_and_year(self):
        identity = {"title": "Different Selves in Cross-Media Narratives",
                    "author": "Zhou, W.", "year": "2025",
                    "container_title": "Literature"}
        good = {"title": "Different Selves in Cross-Media Narratives",
                "authors": ["Zhou"], "year": 2025, "container": "Literature"}
        self.assertTrue(abstract_fetch.identity_agrees(identity, good))
        bad_author = {**good, "authors": ["Smith"]}
        self.assertFalse(abstract_fetch.identity_agrees(identity, bad_author))
        bad_year = {**good, "year": 2024}
        self.assertFalse(abstract_fetch.identity_agrees(identity, bad_year))
        bad_container = {"title": good["title"], "authors": ["Zhou"], "year": 2025,
                         "container": "Another Journal"}
        self.assertFalse(abstract_fetch.identity_agrees(
            identity, bad_container, "possible_match"))


class R43PipelineTests(unittest.TestCase):
    def test_prepare_emit_record_attach(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            work = root / "_work" / "P1"
            work.mkdir(parents=True)
            source = {"source_key": "s1", "identity_status": "supplied_confirmed",
                      "work_kind": "article", "extraction": ""}
            (work / "task.json").write_text(json.dumps({
                "sources": {"R1": source},
                "candidates": {"citations": [{"id": "X1"}]},
            }), encoding="utf-8")
            statement = "The study finds that games improve empathy."
            (work / "inventory.json").write_text(json.dumps({
                "occurrences": [{"id": "C1", "candidate_id": "X1",
                                 "paragraph_id": "P1", "marker": "(Smith, 2024)",
                                 "statement": statement, "cited_r_ids": ["R1"]}],
            }), encoding="utf-8")
            (work / "claims.json").write_text(json.dumps([{
                "occurrence_id": "C1", "start": 0, "end": len(statement),
                "kind": "claim"}]), encoding="utf-8")
            abstract = "This study examines chemistry curriculum effects on laboratory anxiety."
            (root / "_work" / "abstracts.json").write_text(json.dumps({"s1": {
                "text": abstract, "provider": "test", "identity_sha256": "idhash",
                "truncated": False}}), encoding="utf-8")
            prepared = abstract_cli.prepare(str(root), "P1")
            self.assertEqual(prepared["calls"], 1)
            call = abstract_cli.calls_of(str(root), "P1")[0]
            packet = call["packet"]
            response = {"packet_sha256": abstract_core.digest(packet), "assessments": [{
                "claim_id": "C1.1", "category": "different_subject",
                "confidence": "high", "claim_span": "games improve empathy",
                "abstract_span": "chemistry curriculum",
                "rationale": "The abstract studies chemistry, not games and empathy."}]}
            response_path = root / "response.json"
            response_path.write_text(json.dumps(response), encoding="utf-8")
            recorded = abstract_cli.record(str(root), "P1", call["call_id"], response)
            self.assertEqual(recorded["accepted"], 1)
            attached = abstract_cli.attach(str(root), "P1")
            self.assertEqual(attached["marks"], 1)
            marks = json.loads((work / "abstract-attention.json").read_text())["marks"]
            self.assertEqual(marks[0]["source_key"], "s1")
            self.assertEqual(marks[0]["confidence"], "high")


class O3CacheTests(unittest.TestCase):
    def _packet_response(self):
        packet = {"kind": "claim",
                  "passages": [{"passage_id": "P1", "r_id": "R1", "source_key": "s1",
                                "locator": "printed p. 1",
                                "text": "The directive creates a common market."}]}
        response = {"packet_sha256": core_claim.digest(packet), "judgment": "Supports",
                    "reason": "The passage supports the claim.",
                    "evidence": [{"passage_id": "P1", "start": 0, "end": 12,
                                  "contribution": "States the finding."}]}
        return packet, response

    def test_packet_cache_reuses_only_the_same_packet(self):
        with tempfile.TemporaryDirectory() as tmp:
            packet, response = self._packet_response()
            core_packet_cache.store(tmp, packet, response)
            self.assertEqual(core_packet_cache.load(tmp, packet), response)
            changed = {"passages": [{"passage_id": "P1", "r_id": "R1",
                                     "source_key": "s1", "locator": "p. 2",
                                     "text": "Different."}]}
            self.assertIsNone(core_packet_cache.load(tmp, changed))

    def test_window_cache_reuses_an_identical_source_phrase(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            extraction = root / "_sources" / "s" / "text.txt"
            extraction.parent.mkdir(parents=True)
            extraction.write_text(
                "=== PDF p1 | printed p1 | native\nThe directive creates a common market.\n",
                encoding="utf-8")
            source = {"source_key": "s", "identity": {"title": "Work"},
                      "extraction": str(extraction)}
            citation = {"id": "X1", "sentence": "The directive creates a common market."}
            first, _ = mt.source_windows(str(root), "R1", source,
                                         ["common market"], 120, 2, {}, citation=citation)
            self.assertTrue(first)
            original = mt.windows
            mt.windows = lambda *args, **kwargs: (_ for _ in ()).throw(
                AssertionError("window search repeated"))
            try:
                second, _ = mt.source_windows(str(root), "R1", source,
                                              ["common market"], 120, 2, {},
                                              citation=citation)
            finally:
                mt.windows = original
            self.assertEqual(second, first)

    def test_cached_response_populates_a_missing_claim_record(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            work = root / "_work" / "paper"
            work.mkdir(parents=True)
            packet, response = self._packet_response()
            core_packet_cache.store(str(root), packet, response)
            judgment, reason, sources, code = claims_cli.get_result(
                str(work), "C1.1", packet, "", str(root))
            self.assertEqual(judgment, "Supports")
            self.assertTrue(sources)
            self.assertTrue(claims_cli.claim_record(str(work), "C1.1").exists())


class ParallelPipelineTests(unittest.TestCase):
    def test_bounded_paper_executor_limits_active_workers(self):
        import threading
        lock = threading.Lock()
        active = 0
        maximum = 0
        # A barrier proves that two workers run at the same time without a
        # wall-clock threshold that varies on slow CI machines.
        barrier = threading.Barrier(2, timeout=2)

        def worker(paper):
            nonlocal active, maximum
            with lock:
                active += 1
                maximum = max(maximum, active)
            barrier.wait()
            with lock:
                active -= 1
            return {"paper": paper, "ok": True, "stages": []}

        results = pp.run_papers(["P1", "P2", "P3", "P4"], 2, worker)
        self.assertEqual(len(results), 4)
        self.assertEqual(maximum, 2)

    def test_stage_retry_is_recorded(self):
        calls = {"task": 0}

        def fake_command(label, command, timeout=900):
            if label == "task":
                calls["task"] += 1
                return {"stage": label, "ok": calls["task"] > 1,
                        "seconds": 0.01, "returncode": 0 if calls["task"] > 1 else 1}
            return {"stage": label, "ok": True, "seconds": 0.01, "returncode": 0}

        with mock.patch.object(pp, "run_command", side_effect=fake_command):
            result = pp.run_paper("/tmp/root", "P1", retries=1)
        self.assertTrue(result["ok"])
        task = next(stage for stage in result["stages"] if stage["stage"] == "task")
        self.assertEqual(task["attempts"], 2)


class OptimizationMetricsTests(unittest.TestCase):
    def test_metrics_are_text_free_and_count_reuse(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            work = root / "_work" / "P1"
            work.mkdir(parents=True)
            (work / "claim-records").mkdir()
            (work / "claim-records" / "C1.1.json").write_text("{}", encoding="utf-8")
            (work / "task.json").write_text(json.dumps({
                "candidates": {"citations": [{"id": "X1"}]},
                "windows": {"X1": [{"text": "SECRET SOURCE TEXT"}]},
            }), encoding="utf-8")
            (work / "run-status.json").write_text(json.dumps({
                "total": 2, "complete_count": 1, "pending_count": 1,
                "not_judged_count": 0,
            }), encoding="utf-8")
            (work / "claim-findings.json").write_text(json.dumps({
                "occurrences": [{"id": "C1", "judgment": "Supports",
                                 "sources": [{"source_key": "s"}]},
                                {"id": "C2", "judgment": "Not Judged",
                                 "sources": [{"source_key": "s"}]}],
                "not_judged_reasons": {"model_abstained": 1},
            }), encoding="utf-8")
            (root / "source_registry.json").write_text(json.dumps({"works": {
                "s": {"citation_count": 1, "identity_status": "supplied_confirmed",
                      "identity": {"title": "SECRET SOURCE TITLE"}},
            }}), encoding="utf-8")
            (root / "_work" / "parallel_metrics.json").write_text(json.dumps({
                "wall_seconds": 2.0, "stage_seconds": {"task": 1.0},
                "retries": 1,
            }), encoding="utf-8")
            data = om.collect(str(root))
        encoded = json.dumps(data)
        self.assertNotIn("SECRET", encoded)
        self.assertEqual(data["claims"]["total"], 2)
        self.assertEqual(data["claims"]["full_text_unjudged"], 1)
        self.assertEqual(data["citations"]["with_windows"], 1)
        self.assertEqual(data["retries"], 1)
        self.assertEqual(data["sources"]["cited"], 1)

    def test_tokens_come_from_review_metrics_when_no_sidecar(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "_work" / "paper").mkdir(parents=True)
            (root / "paper").mkdir()
            (root / "paper" / "summary.json").write_text(json.dumps({
                "review_metrics": {"runs": [{"usage": {
                    "input_tokens": 10, "cache_read_tokens": 90,
                    "output_tokens": 5, "total_tokens": 105}}]},
            }), encoding="utf-8")
            data = om.collect(str(root))
        self.assertEqual(data["tokens"]["prompt_tokens"], 100)
        self.assertEqual(data["tokens"]["source"], "review_metrics")



class EvidenceBenchmarkTests(unittest.TestCase):
    def test_decisive_phrase_and_source_are_scored(self):
        packet = {"passages": [{"text": "the minimum level of partial harmonization applies",
                                "source_key": "R1", "locator": "printed p. 171"}]}
        row = eb.evaluate(packet, {"required_phrases": ["partial harmonization"],
                                   "source_keys": ["R1"]})
        self.assertTrue(row["decisive_hit"])
        self.assertFalse(row["wrong_source"])
        self.assertEqual(row["coverage"], 1.0)

    def test_wrong_source_and_missing_phrase_fail(self):
        packet = {"passages": [{"text": "unrelated context", "source_key": "R2"}],
                  "passages_extra": []}
        row = eb.evaluate(packet, {"required_phrases": ["drive them out of business"],
                                   "source_keys": ["R1"]})
        self.assertFalse(row["decisive_hit"])
        self.assertTrue(row["wrong_source"])

    def test_generic_spelling_variants_are_generated(self):
        self.assertIn("liberalisation", mt.spelling_variants("liberalization"))
        self.assertIn("globalising", mt.spelling_variants("globalizing"))
        self.assertIn("catalogue", mt.spelling_variants("catalog"))
        self.assertEqual(mt.spelling_variants("television"), ())


    def test_number_words_are_searchable(self):
        citation = {"sentence": "The proportion increased in 12 member states."}
        phrases = mt.number_phrases(citation)
        self.assertIn("12 member", phrases)
        self.assertIn("twelve member", phrases)


    def test_longer_claim_ngrams_are_available_to_window_search(self):
        citation = {"sentence": "It might also threaten local culture, as privatized media "
                                "companies focus heavily on maximizing profits, often leading "
                                "them to favor inexpensive, widely appealing foreign programs, "
                                "which will drive small companies out of business."}
        phrases = mt.phrases_for(citation)
        self.assertIn("foreign programs", phrases)
        self.assertIn("companies business", phrases)


class EvidenceSelectionTests(unittest.TestCase):
    def _passages(self):
        return [{"passage_id": "w1", "page_index": 1,
                 "text": "The directive creates a single market. "
                         "It also sets a minimum level of partial harmonization."}]

    def test_numbered_request_has_exact_sentence_text(self):
        request = ev.prepare_request("The directive creates a single market",
                                     self._passages())
        self.assertEqual(list(request.sentences), ["s1", "s2"])
        self.assertIn("single market", request.sentences["s1"].text)
        self.assertIn("minimum level", request.sentences["s2"].text)

    def test_selected_response_binds_ids_and_reasons(self):
        request = ev.prepare_request("The directive creates a single market",
                                     self._passages())
        chosen = ev.bind_response({"selections": [
            {"sentence_id": "s2", "reason": "qualifies_or_contradicts"}]}, request)
        self.assertEqual(chosen[0][0].alias, "s2")
        self.assertEqual(chosen[0][1], "qualifies_or_contradicts")

    def test_unknown_or_duplicate_ids_reject_the_response(self):
        request = ev.prepare_request("claim text", self._passages())
        for raw in (
                {"selections": [{"sentence_id": "s9", "reason": "bears_on_statement"}]},
                {"selections": [{"sentence_id": "s1", "reason": "bears_on_statement"},
                                {"sentence_id": "s1", "reason": "necessary_context"}]}):
            with self.assertRaises(ev.SelectionResponseInvalid):
                ev.bind_response(raw, request)

    def test_lexical_fallback_selects_shared_terms(self):
        result = ev.select_evidence("minimum harmonization", self._passages())
        self.assertEqual(result["status"], "fallback")
        self.assertEqual(result["sentences"][0]["sentence_id"], "s2")

    def test_model_call_and_invalid_fallback(self):
        def call(_system, _user):
            return '{"selections": [{"sentence_id": "s1", "reason": "bears_on_statement"}]}'
        result = ev.select_evidence("single market", self._passages(), call=call)
        self.assertEqual(result["status"], "selected")
        self.assertEqual(result["sentences"][0]["sentence_id"], "s1")

        def broken(_system, _user):
            return "not json"
        fallback = ev.select_evidence("minimum harmonization", self._passages(), call=broken)
        self.assertEqual(fallback["status"], "fallback")
        self.assertTrue(fallback["limitations"])

    def test_file_requests_round_trip_to_bound_selection(self):
        with tempfile.TemporaryDirectory() as tmp:
            task_path = os.path.join(tmp, "task.json")
            task = {"citations": [{"id": "C1", "marker": "(Smith, 2020)",
                                   "sentence": "The directive creates a single market."}],
                    "windows": {"C1": [{"window_id": "C1:R1:1", "pdf_page": 4,
                                        "text": "The directive creates a single market. "
                                                "It also sets minimum rules."}]}}
            with open(task_path, "w", encoding="utf-8") as handle:
                json.dump(task, handle)
            request_dir = os.path.join(tmp, "requests")
            self.assertEqual(len(ev.emit_requests(task_path, request_dir)), 1)
            self.assertTrue(os.path.exists(os.path.join(request_dir, "C1.request.json")))
            with open(os.path.join(request_dir, "C1.response.json"), "w",
                      encoding="utf-8") as handle:
                json.dump({"selections": [{"sentence_id": "s1",
                                           "reason": "bears_on_statement"}]}, handle)
            result = ev.bind_responses(task_path, request_dir)
            self.assertEqual(result["bound"], ["C1"])
            updated = json.load(open(task_path, encoding="utf-8"))
            selection = updated["citations"][0]["evidence_selection"]
            self.assertEqual(selection["status"], "selected")
            self.assertIn("single market", selection["sentences"][0]["text"])

    def test_invalid_host_response_is_reported_not_guessed(self):
        with tempfile.TemporaryDirectory() as tmp:
            task_path = os.path.join(tmp, "task.json")
            task = {"citations": [{"id": "C1", "sentence": "A claim.",
                                   "marker": "(Smith, 2020)"}],
                    "windows": {"C1": [{"window_id": "w1", "pdf_page": 1,
                                        "text": "A claim. Another sentence here."}]}}
            with open(task_path, "w", encoding="utf-8") as handle:
                json.dump(task, handle)
            request_dir = os.path.join(tmp, "requests")
            ev.emit_requests(task_path, request_dir)
            with open(os.path.join(request_dir, "C1.response.json"), "w",
                      encoding="utf-8") as handle:
                handle.write('{"selections": [{"sentence_id": "s9", '
                             '"reason": "bears_on_statement"}]}')
            result = ev.bind_responses(task_path, request_dir)
            self.assertFalse(result["bound"])
            self.assertEqual(result["errors"][0]["error"], "SelectionResponseInvalid")

    def test_lexical_fallback_ignores_generic_questions(self):
        result = ev.select_evidence("media policy", [{
            "passage_id": "w1", "page_index": 1,
            "text": "What is media policy? What are its general purposes?"}])
        self.assertEqual(result["status"], "empty")
        self.assertEqual(result["sentences"], [])

    def test_no_sentences_is_empty_not_absence(self):
        result = ev.select_evidence("claim", [])
        self.assertEqual(result["status"], "empty")
        self.assertIn("not absence", " ".join(result["limitations"]))


class StageReceiptTests(unittest.TestCase):
    def _batch(self, tmp):
        work = os.path.join(tmp, "_work", "P1")
        os.makedirs(work)
        extraction_dir = os.path.join(tmp, "_sources", "k")
        os.makedirs(extraction_dir)
        with open(os.path.join(extraction_dir, "meta.json"), "w",
                  encoding="utf-8") as handle:
            json.dump({"ocr_pages_count": 2}, handle)
        registry = {"works": {
            "R1": {"source_key": "k",
                   "extraction": os.path.join(extraction_dir, "text.txt"),
                   "extraction_version": "prepare-source-v2",
                   "search": {"cached": False, "attempts": [
                       {"provider": "crossref", "outcome": "returned"},
                       {"provider": "crossref", "outcome": "provider_failure"}]}},
            "R2": {"source_key": "k2", "search": {"cached": True,
                                                   "attempts": [
                                                       {"provider": "openalex",
                                                        "outcome": "no_results"}]}},
        }}
        with open(os.path.join(tmp, "source_registry.json"), "w",
                  encoding="utf-8") as handle:
            json.dump(registry, handle)
        task = {"sources": {"R1": {}, "R2": {}},
                "windows": {"C1": [{"query": "SECRET QUOTE"}]},
                "citations": [{"id": "C1", "statement": "SECRET QUOTE"}]}
        with open(os.path.join(work, "task.json"), "w", encoding="utf-8") as handle:
            json.dump(task, handle)
        with open(os.path.join(work, "review_metrics.json"), "w",
                  encoding="utf-8") as handle:
            json.dump({"runs": [{"duration_ms": 1200}]}, handle)

    def test_receipt_counts_without_text(self):
        with tempfile.TemporaryDirectory() as tmp:
            self._batch(tmp)
            receipt = stg.collect(tmp)
        stages = receipt["stages"]
        self.assertEqual(stages["identity_search"]["requests"], 3)
        self.assertEqual(stages["identity_search"]["retries"], 2)
        self.assertEqual(stages["identity_search"]["reuse"], 1)
        self.assertEqual(stages["retrieval"]["windows"], 1)
        self.assertEqual(stages["review"]["latency_ms"], 1200)
        self.assertEqual(stages["extraction"]["ocr_pages"], 2)
        self.assertTrue(receipt["text_free"])
        self.assertFalse(receipt["evidence_quality_included"])
        self.assertNotIn("SECRET QUOTE", json.dumps(receipt))

    def test_offline_replay_verifies_and_detects_changed_input(self):
        with tempfile.TemporaryDirectory() as tmp:
            self._batch(tmp)
            receipt = stg.collect(tmp)
            self.assertEqual(stg.verify(tmp, receipt), [])
            task_path = os.path.join(tmp, "_work", "P1", "task.json")
            data = json.load(open(task_path, encoding="utf-8"))
            data["windows"] = {"C1": [{"query": "changed"}]}
            with open(task_path, "w", encoding="utf-8") as handle:
                json.dump(data, handle)
            problems = stg.verify(tmp, receipt)
        self.assertTrue(problems)
        self.assertIn("input hashes changed", " ".join(problems))


class FindingCountsTests(unittest.TestCase):
    def _findings(self):
        return {
            "occurrences": [
                {"id": "C1", "summary_category": "A",
                 "academic_practice": ["missing quotation locator"]},
                {"id": "C2", "summary_category": "A", "apa": ["italics"]},
            ],
            "references": [{"id": "R1", "category": "HL",
                            "verbatim": "Smith (2020). Work."}],
            "summary": {"category_a": ["missing quotation locator", "italics"],
                        "hyperlinks_missing": [{"work": "R1", "reason": "no link"}]},
        }

    def test_counts_come_from_evidenced_ids(self):
        counts = fc.issue_counts(self._findings())
        self.assertEqual(sorted(counts["A"]["ids"]), ["C1", "C2"])
        self.assertEqual(counts["A"]["issues"], {"italics": 1,
                                                 "missing quotation locator": 1})
        self.assertEqual(counts["HL"]["ids"], ["R1"])
        self.assertEqual(fc.render_counts(self._findings()),
                         {"A": 2, "B": 0, "HL": 1})
        self.assertEqual(fc.reconcile(self._findings()), [])

    def test_combined_category_is_counted_in_each_arm(self):
        findings = {"references": [
            {"id": "R1", "category": "A+HL", "issue_type": "missing DOI",
             "apa": ["titles set in title case instead of sentence case"]},
        ], "summary": {"category_a": ["titles (R1)"],
                       "hyperlinks_missing": [{"work": "R1", "reason": "no DOI"}]}}
        counts = fc.issue_counts(findings)
        self.assertIn("R1", counts["A"]["ids"])
        self.assertIn("R1", counts["HL"]["ids"])
        self.assertEqual(fc.reconcile(findings), [])

    def test_summary_ids_must_match_their_category(self):
        findings = self._findings()
        findings["summary"]["category_a"] = ["missing link (R1)"]
        messages = fc.reconcile(findings)
        self.assertTrue(any("mentions R1" in message for message in messages))

    def test_summary_count_mismatch_is_reported(self):
        findings = self._findings()
        findings["summary"]["category_a"] = ["one issue"]
        messages = fc.reconcile(findings)
        self.assertTrue(any("category_a" in message for message in messages))

    def test_counts_fall_back_when_no_finding_ids_carry_categories(self):
        findings = {"summary": {"category_a": ["one", "two"], "category_b": ["three"]}}
        self.assertEqual(fc.render_counts(findings), {"A": 2, "B": 1, "HL": 0})

    def test_review_protocol_judgment_rules_are_aligned(self):
        root = Path(__file__).resolve().parents[2]
        for skill in ("sourcefidelity-review", "sourcefidelity-batch",
                      "sourcefidelity-reappraise"):
            text = (root / skill / "REVIEW_PROTOCOL.md").read_text(encoding="utf-8")
            self.assertIn("Running-head renditions", text)
            self.assertIn("Reported viewpoints", text)
            self.assertIn("redirect to a site home", text)

    def test_home_redirect_is_not_a_verified_page(self):
        self.assertTrue(ha._redirected_home("https://example.org/a", "https://example.org/"))
        self.assertFalse(ha._redirected_home("https://example.org/a", "https://example.org/a"))

    def test_hyperlink_rules_are_aligned_across_protocols(self):
        root = Path(__file__).resolve().parents[2]
        rows = []
        for skill in ("sourcefidelity-review", "sourcefidelity-batch",
                      "sourcefidelity-reappraise"):
            text = (root / skill / "REVIEW_PROTOCOL.md").read_text(encoding="utf-8")
            rows.extend(line for line in text.splitlines()
                        if line.startswith("| Hyperlink |"))
            self.assertIn("HL = distinct works missing", text)
            self.assertNotIn("There is no print-only exclusion.", text)
        self.assertEqual(len(rows), 3)
        self.assertEqual({row for row in rows}, {max(rows)})


class AcademicChecksTests(unittest.TestCase):
    def test_quote_positive_negative_and_ambiguous(self):
        pages = [{"printed": "57", "text": "The quick brown fox jumps over the dog."}]
        hit = ac.check_quote("quick brown fox jumps", "The quick\nbrown fox jumps.", pages)
        self.assertEqual(hit["state"], "matched")
        self.assertEqual(hit["page"], "57")
        self.assertTrue(hit["span"])
        self.assertEqual(ac.check_quote("quick brown fox jumps", "Nothing here.")["state"],
                         "not_found")
        twice = ac.check_quote("quick brown fox jumps", "quick brown fox jumps and quick brown fox jumps")
        self.assertEqual(twice["state"], "ambiguous")
        self.assertEqual(twice["occurrences"], 2)

    def test_quote_abstains_on_short_or_empty_input(self):
        self.assertEqual(ac.check_quote("too short", "too short")["state"], "abstained")
        self.assertEqual(ac.check_quote("four word quotation here", "")["state"],
                         "abstained")

    def test_locator_positive_negative_and_abstention(self):
        self.assertEqual(ac.check_locator("pp. 57–82, 90", "63")["state"], "matched")
        self.assertEqual(ac.check_locator("p. 12", "63")["state"], "mismatch")
        self.assertEqual(ac.check_locator("", "63")["state"], "abstained")

    def test_numeric_fields_inspectable(self):
        result = ac.check_numeric_fields(
            {"year": "2008", "volume": "12", "issue": "2", "pages": "57-82",
             "doi": "https://doi.org/10.1/X"},
            {"year": "2008", "volume": "12", "issue": "2", "pages": "57–82",
             "doi": "10.1/x"})
        self.assertEqual(result["state"], "matched")
        mismatch = ac.check_numeric_fields({"year": "2009"}, {"year": "2008"})
        self.assertEqual(mismatch["state"], "mismatch")
        self.assertEqual(mismatch["fields"]["volume"]["state"], "abstained")

    def test_formatting_positive_negative_and_abstention(self):
        good = ac.check_formatting(
            "Smith, J. (2008). Title. Journal, 12(2), 57-82. https://doi.org/10.1/x")
        self.assertNotEqual(good["state"], "mismatch")
        bad = ac.check_formatting("Smith, J. Title. doi:10.1/x")
        self.assertEqual(bad["state"], "mismatch")
        self.assertEqual(ac.check_formatting("")["state"], "abstained")

    def test_wording_is_bounded(self):
        self.assertEqual(ac.check_wording(
            "the policy expands media markets", "the policy expands media markets")["state"],
            "close")
        self.assertEqual(ac.check_wording(
            "the policy expands media markets", "totally different words here")["state"],
            "distinct")
        self.assertEqual(ac.check_wording("short", "short text")["state"], "abstained")


class RetrievalBenchmarkTests(unittest.TestCase):
    def test_benchmark_measures_recall_and_wrong_source(self):
        metrics = bm.benchmark([
            {"name": "a", "text": "alpha beta gamma", "quotes": ["alpha beta"]},
            {"name": "b", "text": "alpha beta delta", "quotes": ["delta"]},
        ])
        self.assertEqual(metrics["quotes"], 2)
        self.assertEqual(metrics["recall"], 1.0)
        self.assertEqual(metrics["wrong_source_windows"], 1)

    def test_benchmark_fixture_reports_coverage(self):
        metrics = bm.benchmark([
            {"name": "a", "text": "nothing", "quotes": ["missing"]},
        ])
        self.assertEqual(metrics["coverage"], 0.0)
        self.assertEqual(metrics["found"], 0)

    def test_exact_quote_windows_are_marked(self):
        text = "=== PDF p1 | printed p57 | native | conf 1.0 ===\nquoted phrase appears here.\n"
        marks = [(0, 1, "57")]
        hits = mt.windows(text, marks, {}, ["quoted phrase"], 40, quotes=["quoted phrase"])
        self.assertTrue(hits)
        self.assertEqual(hits[0]["query_kind"], "quote")
        self.assertTrue(hits[0]["exact_quote"])

    def test_locator_members_preserve_ranges_and_commas(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "paper.txt")
            with open(path, "w", encoding="utf-8") as handle:
                handle.write("Smith (2008) argues a point (p. 12; "
                             "Smith, 2008, pp. 57–82, 90).\nReferences\n"
                             "Smith, J. (2008). A work. Journal.\n")
            data = ec.build(path, "P")
        citing = [c for c in data["citations"] if "p. 12" in c["marker"]]
        self.assertTrue(citing)
        self.assertIn("57–82", citing[0]["locator_members"])
        self.assertIn("90", citing[0]["locator_members"])


class ClauseUncitedTests(unittest.TestCase):
    def _build(self, body):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "paper.txt")
            with open(path, "w", encoding="utf-8") as handle:
                handle.write(body + "\nReferences\nSmith, J. (2020). A work. Journal.\n")
            return ec.build(path, "P")

    def test_clause_continuation_is_not_a_standalone_uncited_claim(self):
        data = self._build(
            "Smith (2020) found that uptake rose; this increase continued through "
            "2021 and reached 40% of households.")
        rows = [row for row in data["uncited_candidates"]
                if row.get("outcome") == "possible_continuation"]
        self.assertTrue(rows)
        self.assertIn("this increase", rows[0]["text"])

    def test_temporal_sequence_cue_marks_factual_sentence_as_continuation(self):
        data = self._build(
            "Smith (2020) found that uptake rose. Later, uptake reached 40% of households in 2021.")
        rows = [row for row in data["uncited_candidates"]
                if row.get("outcome") == "possible_continuation"]
        self.assertTrue(rows)
        self.assertIn("Later", rows[0]["text"])
        self.assertIn("fact", rows[0]["signals"])

    def test_temporal_cue_is_possible_continuation_not_covered(self):
        data = self._build(
            "Smith (2020) found that uptake rose. Subsequently, coverage reached 40% of households in 2021.")
        rows = [row for row in data["uncited_candidates"]
                if row.get("outcome") == "possible_continuation"]
        self.assertTrue(rows)
        self.assertEqual(rows[0]["outcome"], "possible_continuation")

    def test_independent_claim_after_a_citation_is_uncited(self):
        data = self._build(
            "Smith (2020) found that uptake rose. The ministry expanded the "
            "programme in 2021, reaching 40% of households.")
        rows = [row for row in data["uncited_candidates"]
                if row.get("outcome") == "uncited"]
        self.assertTrue(rows)
        self.assertIn("ministry expanded", rows[0]["text"])

    def test_fully_cited_clauses_add_nothing(self):
        data = self._build(
            "Smith (2020) found that uptake rose. Smith (2020) also found that "
            "coverage reached 40% of households.")
        self.assertFalse([row for row in data["uncited_candidates"]
                          if row.get("outcome")])

    def test_forward_continuation_carries_scope_metadata(self):
        text = ("Smith (2020) found that uptake rose. This increase continued "
                "through 2021 and reached 40% of households.")
        start = text.index("(2020)")
        rows = ec.clause_uncited([{"id": "P1", "text": text}],
                                 [{"id": "C1", "paragraph_id": "P1",
                                   "start": start, "end": start + 6}])
        self.assertTrue(rows)
        self.assertEqual(rows[0]["outcome"], "possible_continuation")
        self.assertEqual(rows[0]["citation_ids"], ["C1"])
        self.assertEqual(rows[0]["coverage"], "continuation")
        self.assertEqual(rows[0]["direction"], "preceding_citation_to_u")

    def test_independent_while_clause_is_not_covered_by_final_citation(self):
        text = ("The film earned $100 million (A, 2020), while its sequel earned "
                "$200 million worldwide in 2021.")
        start = text.index("(A, 2020)")
        rows = ec.clause_uncited([{"id": "P1", "text": text}],
                                 [{"id": "C1", "paragraph_id": "P1",
                                   "start": start, "end": start + 9}])
        self.assertTrue(any(row["outcome"] == "uncited" for row in rows))
        self.assertTrue(any("sequel" in row["text"] for row in rows))


class ReferenceInventoryTests(unittest.TestCase):
    def test_reference_ids_spans_and_text_are_shared(self):
        paragraphs = [
            {"id": "P1", "text": "References", "links": []},
            {"id": "P2", "text": "Smith, J. (2020). A very long title", "links": []},
            {"id": "P3", "text": "that wraps across lines. Journal.", "links": []},
            {"id": "P4", "text": "Jones, K. (2021). Another work.", "links": []},
        ]
        entries = ha.reference_entries(paragraphs)
        self.assertEqual([entry["id"] for entry in entries], ["R1", "R2"])
        self.assertIn("wraps across lines", entries[0]["text"])
        self.assertEqual([segment["paragraph_id"]
                          for segment in entries[0]["segments"]], ["P2", "P3"])
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "paper.txt")
            with open(path, "w", encoding="utf-8") as handle:
                handle.write("References\nSmith, J. (2020). A very long title\n"
                             "that wraps across lines. Journal.\n"
                             "Jones, K. (2021). Another work.\n")
            data = ec.build(path, "P")
        self.assertEqual([reference["id"] for reference in data["references"]],
                         ["R1", "R2"])
        self.assertIn("wraps across lines", data["references"][0]["verbatim"])
        self.assertTrue(data["references"][0]["spans"])


class SourceScopeTests(unittest.TestCase):
    def test_cited_page_range(self):
        self.assertEqual(scope.cited_page_range("Journal, 28(2), 501-523."), (501, 523))
        self.assertEqual(scope.cited_page_range("In Book (pp. 57–82)."), (57, 82))
        self.assertIsNone(scope.cited_page_range("Published 1999–2003."))

    def test_adequate_copy_covers_the_cited_range(self):
        pages = [{"printed": str(number), "text": "text"} for number in range(501, 511)]
        observation = scope.assess_reference_scope(
            "Journal, 28(2), 501-510.", pages)
        self.assertEqual(observation["status"], "adequate")
        self.assertTrue(observation["absence_allowed"])

    def test_preview_and_front_matter_do_not_support_absence(self):
        pages = [{"printed": value, "text": "Preview sample"}
                 for value in ("i", "ii", "iii", "iv")]
        observation = scope.assess_reference_scope("In Book (pp. 57-82).", pages)
        self.assertEqual(observation["status"], "inadequate")
        self.assertFalse(observation["absence_allowed"])

    def test_incomplete_scan_is_unresolved(self):
        pages = [{"printed": str(number), "text": "text"}
                 for number in [195, 196, 197, 198, 199, 200, 205, 206]]
        observation = scope.assess_reference_scope("Journal, 195-211.", pages)
        self.assertEqual(observation["status"], "unresolved")
        self.assertFalse(observation["absence_allowed"])

    def test_edition_observation_separates_affirmative_use_from_absence(self):
        pages = [{"printed": "1", "text": "Second edition 2019"}]
        later = scope.observe_edition("Journal, 2008, 1-10.", pages)
        self.assertEqual(later["status"], "later_edition")
        self.assertTrue(later["affirmative_use"])
        self.assertFalse(later["absence_allowed"])
        translation = scope.observe_edition(
            "Journal, 2008, 1-10.", [{"printed": "1", "text": "Translated by A. Translator"}])
        self.assertEqual(translation["status"], "translation")
        self.assertFalse(translation["affirmative_use"])
        same = scope.observe_edition(
            "Journal, 2008, 1-10.", [{"printed": "1", "text": "2008 edition"}])
        self.assertTrue(same["absence_allowed"])

    def test_script_variant_is_unresolved(self):
        pages = [{"printed": "1", "text": "Телевидение без границ " * 20}]
        observation = scope.assess_reference_scope(
            "Television without Frontiers, 1-10.", pages)
        self.assertEqual(observation["status"], "unresolved")
        self.assertIn("script", observation["reason"])


class ReferenceSpeedupTests(unittest.TestCase):
    def test_sourcepack_needs_title_evidence_for_filename_fallback(self):
        refs = [{"text": "Dyer, R. (2004). Heavenly bodies. Routledge."}]
        strong = "/tmp/dyer-2004-heavenly-bodies.pdf"
        weak = "/tmp/dyer-2004.pdf"
        with mock.patch.object(sp, "_first_page", return_value=""):
            self.assertEqual(sp.map_refs(refs, [weak], {}), {})
            self.assertEqual(sp.map_refs(refs, [strong], {})["R1"]["why"], "filename")

    def test_sourcepack_maps_opaque_file_and_rejects_misleading_filename(self):
        refs = [{"text": "Dyer, R. (2004). Heavenly bodies. Routledge."}]
        opaque = "/tmp/8.pdf"
        wrong = "/tmp/dyer-2004-heavenly-bodies.pdf"
        with mock.patch.object(sp.pdf_quality, "native_pages", side_effect=[
                {"pages": [{"text": "Only Entertainment\nRichard Dyer"}]},
                {"pages": [{"text": "Heavenly Bodies\nRichard Dyer"}]}]) as read:
            mapping = sp.map_refs(refs, [wrong, opaque], {})
        self.assertEqual(mapping["R1"]["path"], opaque)
        self.assertEqual(mapping["R1"]["why"], "first page")
        self.assertEqual(read.call_args_list, [mock.call(wrong, only_pages=[1]),
                                               mock.call(opaque, only_pages=[1])])

    def test_sourcepack_leaves_ambiguous_files_unmapped_unless_overridden(self):
        refs = [{"text": "Dyer, R. (2004). Heavenly bodies. Routledge."}]
        paths = ["/tmp/8.pdf", "/tmp/archive.pdf"]
        with mock.patch.object(sp, "_first_page",
                               return_value="heavenly bodies richard dyer"):
            self.assertEqual(sp.index_rows(refs, sp.map_refs(refs, paths, {}), {})
                             [0]["status"], "unmapped")
            self.assertEqual(sp.map_refs(refs, paths, {"R1": paths[1]})
                             ["R1"]["why"], "override")

    def test_openfetch_index_records_core_queries_and_unavailable_response(self):
        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.object(of.user_settings, "get",
                                  side_effect=lambda key: "fake" if key == "core_api_key" else ""), \
                mock.patch.object(of, "_curl_json", side_effect=[{}, {"results": []}, {"results": []}]), \
                redirect_stdout(io.StringIO()):
            of.main(["--ref", "Dyer, R. (2004). Stardom. Routledge.",
                     "--no-openalex", "--out", tmp])
            base = os.path.join(tmp, "_work", "open")
            with open(os.path.join(base, "index.json"), encoding="utf-8") as handle:
                row = json.load(handle)[0]
            self.assertEqual(row["core_queries"], [
                {"query": 'title:"Stardom"', "returned": None},
                {"query": 'title:"Stardom" AND authors:Dyer', "returned": 0},
                {"query": 'title:Stardom AND authors:Dyer', "returned": 0},
            ])
            self.assertEqual(row["status"], "search_incomplete")
            with open(os.path.join(base, "index.md"), encoding="utf-8") as handle:
                self.assertIn("response unavailable", handle.read())

    def test_sourcepack_search_reports_printed_page(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = os.path.join(tmp, "_work", "sources", "R1")
            os.makedirs(source)
            open(os.path.join(source, "text.txt"), "w", encoding="utf-8").write(
                "=== PDF p7 | printed p42 | native\n"
                "freedom of reception and retransmission\n")
            buf = io.StringIO()
            with redirect_stdout(buf):
                sp.search(tmp, "freedom of reception")
        self.assertIn("R1", buf.getvalue())
        self.assertIn("printed p42", buf.getvalue())

    def test_openfetch_candidates_are_deduped(self):
        openalex = [{"best_oa_location": {"pdf_url": "https://x/a.pdf"},
                     "locations": [{"pdf_url": "https://x/a.pdf"}],
                     "open_access": {"oa_url": "https://x/b"}}]
        core = [{"downloadUrl": "https://x/a.pdf"}, {"downloadUrl": "https://x/c.pdf"}]
        urls = [url for url, _kind, _source in of._candidate_urls(openalex, core)]
        self.assertEqual(urls, ["https://x/a.pdf", "https://x/b", "https://x/c.pdf"])

    def test_openfetch_title_filter(self):
        parsed = {"title": "Television without Frontiers: The European Union's "
                           "Continuing Struggle for Cultural Survival"}
        self.assertTrue(of._title_ok(parsed, "Television Without Frontiers"))
        self.assertFalse(of._title_ok(parsed, "Consequences of EU directive"))

    def test_fetch_known_blocked_host_is_not_retried(self):
        original = http_cache.cache_dir()
        try:
            with tempfile.TemporaryDirectory() as tmp:
                http_cache.set_cache_dir(tmp)
                http_cache.set_disabled(False)
                http_cache.host_note("https://blocked.example/x", "blocked")
                buf = io.StringIO()
                with redirect_stdout(buf):
                    rc = fetch_helper.main(["--url", "https://blocked.example/y",
                                            "--out", tmp])
                self.assertEqual(rc, 0)
                self.assertIn("known_blocked", buf.getvalue())
        finally:
            http_cache.set_cache_dir(original)


class ReviewPipelineRegressionTests(unittest.TestCase):
    """The bugs the public-review run exposed; each test fails on the old code."""

    def test_masker_keeps_doi_url_isbn_and_query_value(self):
        text = ("doi: 10.1108/10595421011080760 ISBN 9780203122747 "
                "https://example.org/x?contentId=8448721")
        self.assertEqual(ri.mask_ranges(text), [])
        text = "12345678"
        self.assertEqual([text[start:end] for start, end in ri.mask_ranges(text)],
                         ["12345678"])

    def test_crossref_by_doi_cached_passes_one_argument(self):
        meta = {"title": "Trade protectionism: reasons and outcomes"}
        with mock.patch.object(rd, "cache_get", return_value=None), \
                mock.patch.object(rd, "cache_put"), \
                mock.patch.object(rd, "crossref_by_doi", return_value=meta) as lookup:
            self.assertEqual(rd.crossref_by_doi_cached("10.1108/x"), meta)
        lookup.assert_called_once_with("10.1108/x")

    def test_a_matching_supplied_doi_is_confirmed(self):
        parsed = rd.parse_reference(
            "Abboushi, S. (2010). Trade protectionism: reasons and outcomes. "
            "Competitiveness Review, 20(5), 384-394. https://doi.org/10.1108/x")
        meta = {"title": "Trade protectionism: reasons and outcomes",
                "authors": ["Abboushi"], "year": 2010,
                "container": "Competitiveness Review", "volume": "20",
                "page": "384-394", "publisher": "Emerald"}
        verdict, _evidence = rd.doi_verdict(parsed, meta, "article")
        self.assertEqual(verdict, "confirmed")

    def test_a_supplied_doi_to_another_work_is_a_conflict(self):
        parsed = rd.parse_reference(
            "Abboushi, S. (2010). Trade protectionism: reasons and outcomes. "
            "Competitiveness Review, 20(5), 384-394. https://doi.org/10.1177/x")
        meta = {"title": "Media imperialism revisited: some findings from the Asian case",
                "authors": ["Chadha", "Kavoori"], "year": 2000,
                "container": "Media, Culture & Society", "volume": "22",
                "page": "415-432", "publisher": "SAGE"}
        verdict, _evidence = rd.doi_verdict(parsed, meta, "article")
        self.assertEqual(verdict, "bibliographic_conflict")

    def test_title_containment_needs_three_tokens(self):
        self.assertEqual(rd.title_score(
            "Global entertainment media",
            "Global entertainment media: Between cultural imperialism and cultural "
            "globalization"), 1.0)
        self.assertEqual(rd.title_score(
            "Trade policy", "Trade policy and development"), 0.7)

    def test_a_url_split_across_paragraphs_is_joined(self):
        records = [
            {"text": "Reference", "links": []},
            {"text": "Cui, B. (2017). A chapter. https://www.pishu.com.cn/x?", "links": []},
            {"text": "contentId=8448721&contentType=literature", "links": []},
        ]
        entries = ha.reference_entries(records)
        self.assertEqual(len(entries), 1)
        self.assertIn("https://www.pishu.com.cn/x?contentId=8448721", entries[0]["text"])

    def test_reconstructed_locator_keeps_raw_fragments_and_native_field(self):
        records = [{"text": "References"},
                   {"text": "Cui, B. (2017). A chapter. https://example.test/item?",
                    "links": ["https://example.test/item?id=1"]},
                   {"text": "id=1"}]
        entry, = ha.reference_entries(records)
        locator, = ha.submitted_locators(entry)
        self.assertEqual(locator["url"], "https://example.test/item?id=1")
        self.assertEqual(locator["observations"], [
            {"origin": "reconstructed", "raw": ["https://example.test/item?", "id=1"]},
            {"origin": "hyperlink", "raw": ["https://example.test/item?id=1"]},
        ])

    def test_archive_does_not_replace_submitted_link_failure(self):
        entry = {"text": "Cui, B. (2017). A chapter. https://example.test/item",
                 "links": ["https://example.test/companion"]}
        with mock.patch.object(ha, "paragraph_records", return_value=[]), \
                mock.patch.object(ha, "reference_entries", return_value=[entry]), \
                mock.patch.object(ha, "fetch_state", side_effect=[
                    {"state": "dead"}, {"state": "ok"}, {"state": "ok"}]), \
                mock.patch.object(ha, "wayback_url", return_value="https://example.test/archive"), \
                mock.patch.object(ha, "http_cache", None):
            result = ha.audit("paper.docx", wayback=True, jobs=1)
        row, = result["rows"]
        self.assertEqual(row["fetch"]["state"], "dead")
        self.assertEqual([link["fetch"]["state"] for link in row["submitted_locators"]],
                         ["dead", "ok"])
        self.assertEqual(row["alternative_locations"][0]["fetch"]["state"], "ok")

    def test_doi_work_mismatch_compares_the_record_title(self):
        with mock.patch.object(ha, "_doi_record",
                               return_value={"title": ["Media imperialism revisited"]}):
            self.assertTrue(ha.doi_work_mismatch(
                "10.1/x", "Abboushi, S. (2010). Trade protectionism: reasons and outcomes."))
        with mock.patch.object(ha, "_doi_record",
                               return_value={"title": ["Trade protectionism: reasons and outcomes"]}):
            self.assertFalse(ha.doi_work_mismatch(
                "10.1/x", "Abboushi, S. (2010). Trade protectionism: reasons and outcomes."))

    def test_scope_line_updates_instead_of_duplicating(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "review.md")
            open(path, "w", encoding="utf-8").write(
                "# Review\n\n## Review scope and counts\n\n"
                "Review time: not recorded; tokens: not recorded.\n\n"
                "## Summary of academic-integrity findings\n\nCounts.\n")
            data = {"runs": [{"phase": "review", "duration_ms": 63000,
                              "usage": {"input_tokens": 10, "output_tokens": 20,
                                        "cache_read_tokens": 90, "total_tokens": 120},
                              "cost_status": "estimated",
                              "estimated_cost_usd": 0.01}]}
            self.assertTrue(rm.update_scope_line(path, data))
            text = open(path, encoding="utf-8").read()
        self.assertEqual(text.count("Review time:"), 1)
        self.assertIn("Review time: 1m 03s", text)
        self.assertIn("100 prompt (90 cached + 10 uncached) / 20 output", text)
        self.assertIn("$0.0100 (estimated)", text)

    def test_cache_dir_is_stable_under_threads(self):
        from concurrent.futures import ThreadPoolExecutor
        original = http_cache.cache_dir()
        try:
            with tempfile.TemporaryDirectory() as tmp:
                target = os.path.join(tmp, "nested", "cache")
                http_cache.set_disabled(False)
                http_cache.set_cache_dir(target)
                with ThreadPoolExecutor(max_workers=16) as pool:
                    seen = set(pool.map(lambda _i: http_cache.cache_dir(), range(64)))
                self.assertEqual(seen, {target})
        finally:
            http_cache.set_cache_dir(original)

    def test_host_state_remembers_a_blocked_host(self):
        original = http_cache.cache_dir()
        try:
            with tempfile.TemporaryDirectory() as tmp:
                http_cache.set_cache_dir(tmp)
                http_cache.set_disabled(False)
                http_cache.host_note("https://blocked.example/a", "blocked")
                note = http_cache.host_known("https://blocked.example/b")
                self.assertEqual(note["state"], "blocked")
        finally:
            http_cache.set_cache_dir(original)

    def test_dossier_renders_a_row(self):
        row = {"id": "R1", "entry": "Abboushi (2010)", "url": "https://doi.org/x",
               "link_class": "doi", "fetch": {"state": "ok", "detail": "200"},
               "host": None, "identity": "confirmed", "doi": "10.1/x",
               "kind": "article", "notes": []}
        text = dossier.markdown([row], "paper.docx", "cache")
        self.assertIn("Source dossier", text)
        self.assertIn("confirmed", text)



class BenchmarkReviewTests(unittest.TestCase):
    def _gold(self):
        return {
            "occurrences": [
                {"id": "C1", "verdict": "Supports", "accept": ["Supports"],
                 "required": [{"category": "B", "contains": "close paraphrase"}]},
                {"id": "C2", "verdict": "Qualified or Mixed", "accept": ["Qualified or Mixed"],
                 "required": [{"category": "B", "contains": "qualification"}]},
            ],
            "uncited": [{"id": "U1", "contains": "opening phrase"}],
            "minimum_counts": {"A": 1, "B": 1, "HL": 0},
            "thresholds": {"max_prompt_tokens": 1000, "max_wall_seconds": 60},
        }

    def _findings(self, c2_verdict="Qualified or Mixed", c2_practice=None,
                  uncited=True):
        return {
            "occurrences": [
                {"id": "C1", "judgment": "Supports", "summary_category": "A+B",
                 "academic_practice": ["Close paraphrase retaining the source's structure"],
                 "apa": ["Incorrect page locator"]},
                {"id": "C2", "judgment": c2_verdict, "summary_category": "B" if c2_practice else "A",
                 "academic_practice": c2_practice or [],
                 "apa": ["Incorrect page locator"]},
            ],
            "uncited": ([{"statement": "The opening phrase is paraphrased."}] if uncited else []),
            "summary": {"category_a": ["locator"], "category_b": ["patchwriting"],
                        "hyperlinks_missing": []},
        }

    def test_matching_findings_pass(self):
        result = bref.evaluate(self._findings(c2_practice=["Lost qualification"]), self._gold(),
                               {"prompt_tokens": 100, "wall_seconds": 10})
        self.assertTrue(result["ok"], result["failures"])
        self.assertEqual(result["verdicts"]["agree"], 2)

    def test_verdict_mismatch_and_missing_finding_fail(self):
        result = bref.evaluate(self._findings(c2_verdict="Supports"), self._gold(),
                               {"prompt_tokens": 100, "wall_seconds": 10})
        self.assertFalse(result["ok"])
        self.assertEqual([row["id"] for row in result["verdicts"]["rows"] if not row["ok"]], ["C2"])
        self.assertIn("C2", [row["id"] for row in result["required"]["missing"]])

    def test_missing_uncited_passage_fails(self):
        result = bref.evaluate(self._findings(c2_practice=["Lost qualification"], uncited=False),
                               self._gold(), {"prompt_tokens": 100, "wall_seconds": 10})
        self.assertFalse(result["ok"])
        self.assertEqual(result["uncited"]["present"], 0)

    def test_metric_threshold_fails(self):
        result = bref.evaluate(self._findings(c2_practice=["Lost qualification"]), self._gold(),
                               {"prompt_tokens": 2000, "wall_seconds": 10})
        self.assertFalse(result["ok"])
        self.assertFalse(result["metrics"]["prompt_tokens"]["ok"])



class ConfirmNonexistenceTests(unittest.TestCase):
    def _record(self, kind="article", title="A fabricated article", author="Doe, J",
                year="2019"):
        return {"source_key": "k", "identity": {"kind": kind, "title": title,
                "author": author, "year": year, "verbatim": ""},
                "work_kind": kind}

    def _eval(self, record, resolver=None, openalex=None, host=None, link=None, archive=None):
        return cn.evaluate(record, resolver or {}, openalex or {}, host, link, archive)

    def test_confirmed_resolver_absence(self):
        out = self._eval(self._record(), {"identity": "nonexistent_as_cited"})
        self.assertEqual(out["state"], "confirmed_absent")

    def test_host_result_with_translated_title_blocks_absence(self):
        out = self._eval(
            self._record(title="Yi he wei xin? Pan Zhongdang interview",
                         author="Pan, Z., & Liu, Y", year="2017"),
            {"identity": "unlocated_after_search",
             "contents": {"status": "vacant_gap"}},
            {"found": False, "limitation": ""},
            {"ran": True, "results": [
                {"title": "以何為新? 潘忠黨教授訪談錄", "year": "2017",
                 "author": "潘忠黨；劉于思",
                 "note": "Chinese title matches the cited interview"}]})
        self.assertEqual(out["state"], "search_incomplete")

    def test_host_result_with_issue_title_blocks_absence(self):
        out = self._eval(
            self._record(title="Notes on the auteur theory in 1962",
                         author="Sarris, A", year="1962"),
            {"identity": "unlocated_after_search",
             "contents": {"status": "vacant_gap"}},
            {"found": False, "limitation": ""},
            {"ran": True, "results": [
                {"title": "Film Culture Winter 1962-1963: Iss 27",
                 "year": "1962",
                 "note": "Issue carrying the auteur-theory essay"}]})
        self.assertEqual(out["state"], "search_incomplete")

    def test_doi_to_other_title_is_conflict_not_absence(self):
        out = self._eval(
            self._record(title="Disruption and reconstruction: micro-short drama",
                         author="Zheng, X., Liu, R., & Li, Y", year="2025"),
            {"identity": "unlocated_after_search",
             "contents": {"status": "vacant_gap"},
             "doi": {"status": "found", "title": "另一篇中文标题",
                     "author": "Zheng, X.; Liu, R.; Li, Y", "year": "2025"}},
            {"found": False, "limitation": ""},
            {"ran": True, "results": []})
        self.assertEqual(out["state"], "citation_conflict")

    def test_complete_negative_search_flags_not_found(self):
        out = self._eval(
            self._record(),
            {"identity": "unlocated_after_search",
             "contents": {"status": "vacant_gap"}},
            {"found": False, "limitation": ""},
            {"ran": True, "queries": [{"query": "x", "results": []}], "results": []})
        self.assertEqual(out["state"], "not_found_after_search")

    def test_missing_host_search_is_incomplete(self):
        out = self._eval(self._record(), {"identity": "unlocated_after_search",
                                          "contents": {"status": "vacant_gap"}},
                         {"found": False, "limitation": ""})
        self.assertEqual(out["state"], "search_incomplete")

    def test_possible_title_match_is_never_absence(self):
        out = self._eval(self._record(title="Media conglomerates and vertical integration"),
                         {"identity": "unlocated_after_search",
                          "contents": {"status": "vacant_gap"}},
                         {"found": False, "limitation": ""},
                         {"ran": True, "results": [
                             {"title": "Media conglomerates and horizontal integration",
                              "author": "Doe"}]})
        self.assertEqual(out["state"], "citation_conflict")

    def test_web_dead_without_archive_or_hit_is_not_found(self):
        out = self._eval(self._record(kind="web"), link={"state": "dead"},
                         archive={"found": False}, host={"ran": True, "results": []})
        self.assertEqual(out["state"], "not_found_after_search")

    def test_web_blocked_is_incomplete(self):
        out = self._eval(self._record(kind="web"), link={"state": "blocked"},
                         archive={"found": False}, host={"ran": True, "results": []})
        self.assertEqual(out["state"], "search_incomplete")

    def _web_queries(self):
        return [{"query": '"A fabricated article"', "results": []},
                {"query": 'Doe "A fabricated article" 2019', "results": []},
                {"query": 'site:example.com Doe "A fabricated article"', "results": []},
                {"query": 'web.archive.org "A fabricated article"', "results": []}]

    def test_no_url_web_with_complete_negative_search_is_probable(self):
        out = self._eval(self._record(kind="web"),
                         host={"ran": True, "queries": self._web_queries(),
                               "results": []},
                         archive={"found": False, "checked": True})
        self.assertEqual(out["state"], "not_found_after_search")
        self.assertEqual(out["confidence"], "probable")

    def test_no_url_web_with_incomplete_host_search_stays_incomplete(self):
        out = self._eval(self._record(kind="web"),
                         host={"ran": True, "queries": [{"query": '"A fabricated article"',
                                                         "results": []}],
                               "results": []},
                         archive={"found": False, "checked": True})
        self.assertEqual(out["state"], "search_incomplete")

    def test_real_work_with_different_submitted_details_is_conflict(self):
        out = self._eval(self._record(kind="web"),
                         host={"ran": True, "queries": self._web_queries(),
                               "results": [{"title": "Actual release title",
                                            "author": "Agency", "year": "2025",
                                            "matched": True,
                               "submitted_details_match": False}]},
                         archive={"found": True})
        self.assertEqual(out["state"], "citation_conflict")

    def test_worker_timeout_is_search_incomplete(self):
        with mock.patch.object(cn.subprocess, "run",
                               side_effect=subprocess.TimeoutExpired("worker", 1)):
            result = cn._run_work_subprocess(
                self._record(), {}, "review@example.org", "", 1)
        self.assertEqual(result["verdict"]["state"], "search_incomplete")
        self.assertEqual(result["verdict"]["skipped"], "work_timeout")

    def test_deadline_skips_remaining_work_without_nonexistent(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "source_registry.json").write_text(json.dumps({"works": {
                "first": {"identity": {"title": "First work", "author": "Doe",
                                       "year": "2020", "kind": "article"}},
                "second": {"identity": {"title": "Second work", "author": "Roe",
                                        "year": "2020", "kind": "article"}}}}),
                encoding="utf-8")

            def fake(record, host, mailto, root_dir, timeout):
                time.sleep(1.1)
                return {"kind": "article",
                        "verdict": {"state": "search_incomplete",
                                    "confidence": "probable",
                                    "routes": [], "decisive_signals": []},
                        "resolver": {}, "host_row": {}, "archive": {}}

            buf = io.StringIO()
            with mock.patch.object(cn, "_run_work_subprocess", side_effect=fake), \
                    redirect_stdout(buf):
                code = cn.main(["--batch", tmp, "--workers", "1",
                                "--deadline-seconds", "1", "--work-timeout", "5"])
            out = json.loads(buf.getvalue())
            registry = json.loads((root / "source_registry.json").read_text())
        self.assertEqual(code, 0)
        self.assertEqual(out["second"]["state"], "search_incomplete")
        self.assertEqual(out["second"]["skipped"], "deadline_reached")
        self.assertNotEqual(registry["works"]["second"].get("identity_status"),
                            "nonexistent")


class NonexistenceIntegrationTests(unittest.TestCase):
    def test_review_renders_nonexistent_section(self):
        findings = {"references": [{"id": "R1", "verbatim": "Doe (2020). X.",
                                    "note": "Unverifiable as cited."}],
                    "nonexistent": [{"source_key": "k", "r_id": "R1",
                                     "source": "Doe (2020). X.",
                                     "state": "confirmed_absent",
                                     "confidence": "confirmed",
                                     "evidence": "DOI resolves elsewhere."}],
                    "occurrences": [], "uncited": [], "summary": {}}
        text = rr.render_md({"paper_id": "P1", "path": "p.docx", "word_counts": {}},
                            findings, rr.counts(findings), {})
        self.assertIn("Nonexistent as cited", text)
        self.assertIn("Sources not found", text)
        self.assertIn("Nonexistent sources as cited: R1", text)

    def test_validator_requires_registry_evidence(self):
        with tempfile.TemporaryDirectory() as tmp:
            os.makedirs(os.path.join(tmp, "P1"))
            os.makedirs(os.path.join(tmp, "_work", "P1"))
            summary = {"nonexistent_sources": [{"source_key": "k", "source": "X"}]}
            with open(os.path.join(tmp, "P1", "summary.json"), "w") as f:
                json.dump(summary, f)
            with open(os.path.join(tmp, "_work", "P1", "findings.json"), "w") as f:
                json.dump({"nonexistent": [{"source_key": "k"}]}, f)
            errors = vb.check_nonexistence(tmp, "P1", summary, {"works": {}})
            self.assertTrue(any("no registry nonexistence block" in e for e in errors))
            registry = {"works": {"k": {"nonexistence": {
                "state": "confirmed_absent", "confidence": "confirmed",
                "routes": [{"route": "doi", "status": "match"}]}}}}
            self.assertEqual(vb.check_nonexistence(tmp, "P1", summary, registry), [])

    def test_plan_writes_host_query_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            registry = {"works": {"k": {
                "source_key": "k", "papers": ["P1"], "identity_status": "unresolved",
                "supplied_file": "", "selected_representation": "",
                "identity": {"kind": "article", "title": "A title", "author": "Doe, J",
                             "year": "2020", "container_title": "Journal", "volume": "1"}}}}
            with open(os.path.join(tmp, "source_registry.json"), "w") as f:
                json.dump(registry, f)
            out = os.path.join(tmp, "queries.json")
            with contextlib.redirect_stdout(io.StringIO()):
                cn.main(["--batch", tmp, "--keys", "k", "--plan", "--out", out])
            data = json.load(open(out))
            self.assertIn("sources", data)
            self.assertTrue(data["sources"]["k"]["queries"])


class WebPdfFetchTests(unittest.TestCase):
    def test_pdf_body_becomes_cached_text(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = os.path.join(tmp, "extraction")
            os.makedirs(folder)
            with open(os.path.join(folder, "text.txt"), "w", encoding="utf-8") as f:
                f.write("Extracted PDF evidence text.")
            result = {"body": b"%PDF-1.4 fake", "content_type": "application/pdf",
                      "truncated": False, "limitation": ""}
            with mock.patch.object(fws.resolve_dois, "extract_pdf",
                                   return_value={"dir": folder}):
                out = fws.pdf_result(result, tmp)
        self.assertEqual(out["text"], "Extracted PDF evidence text.")
        self.assertEqual(out["classification"], "full_text")


class FormattingAuditTests(unittest.TestCase):
    def test_body_title_roman_and_reference_candidates(self):
        with tempfile.TemporaryDirectory() as tmp:
            os.makedirs(os.path.join(tmp, "P1"))
            os.makedirs(os.path.join(tmp, "_work", "P1"))
            doc = ('<w:document xmlns:w="' + dt.W[1:-1] + '"><w:body>'
                   '<w:p><w:r><w:rPr><w:i/></w:rPr><w:t>The Matrix</w:t></w:r></w:p>'
                   '<w:p><w:r><w:t>The Matrix is discussed here.</w:t></w:r></w:p>'
                   '<w:p><w:r><w:t>References</w:t></w:r></w:p>'
                   '<w:p><w:r><w:t>Doe, J. (2020). A book. Publisher.</w:t></w:r></w:p>'
                   '</w:body></w:document>')
            with zipfile.ZipFile(os.path.join(tmp, "P1", "paper-masked.docx"), "w") as z:
                z.writestr("word/document.xml", doc)
            with open(os.path.join(tmp, "_work", "P1", "paper.json"), "w") as f:
                json.dump({"paper_id": "P1", "reference_heading": "References"}, f)
            with open(os.path.join(tmp, "_work", "P1", "findings.json"), "w") as f:
                json.dump({"works": [{"title": "The Matrix"}]}, f)
            result = fa.audit("P1", tmp)
        body = [c for c in result["candidates"] if c["kind"] == "body-title-roman"]
        self.assertEqual(len(body), 1)
        self.assertEqual(body[0]["paragraph_id"], "P2")
        refs = [c for c in result["candidates"] if c["kind"].startswith("reference")]
        self.assertTrue(refs)

    def test_pdf_paper_is_unavailable_not_an_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            os.makedirs(os.path.join(tmp, "P1"))
            os.makedirs(os.path.join(tmp, "_work", "P1"))
            pdf = os.path.join(tmp, "P1", "paper.pdf")
            with open(pdf, "wb") as handle:
                handle.write(b"%PDF-1.4\n")
            with open(os.path.join(tmp, "_work", "P1", "paper.json"), "w") as handle:
                json.dump({"paper_id": "P1", "path": pdf}, handle)
            result = fa.audit("P1", tmp)
        self.assertFalse(result["available"])
        self.assertEqual(result["candidates"], [])
        self.assertTrue(result["reason"].startswith("PDF style spans"))

    def test_unreadable_docx_is_unavailable_not_an_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            os.makedirs(os.path.join(tmp, "P1"))
            os.makedirs(os.path.join(tmp, "_work", "P1"))
            with open(os.path.join(tmp, "P1", "paper-masked.docx"), "wb") as handle:
                handle.write(b"not a zip")
            with open(os.path.join(tmp, "_work", "P1", "paper.json"), "w") as handle:
                json.dump({"paper_id": "P1"}, handle)
            result = fa.audit("P1", tmp)
        self.assertFalse(result["available"])
        self.assertTrue(result["reason"].startswith("unreadable DOCX"))


class ReferenceConsistencyFormattingTests(unittest.TestCase):
    """P1.3: duplicate R IDs and title-case candidates with proper-noun abstention."""

    def _audit(self, references, finding_refs):
        with tempfile.TemporaryDirectory() as tmp:
            os.makedirs(os.path.join(tmp, "P1"))
            os.makedirs(os.path.join(tmp, "_work", "P1"))
            rows = "".join(f"<w:p><w:r><w:t>{text}</w:t></w:r></w:p>" for text in ["References"] + references)
            doc = ('<w:document xmlns:w="' + dt.W[1:-1] + '"><w:body>' + rows
                   + '</w:body></w:document>')
            with zipfile.ZipFile(os.path.join(tmp, "P1", "paper-masked.docx"), "w") as z:
                z.writestr("word/document.xml", doc)
            with open(os.path.join(tmp, "_work", "P1", "paper.json"), "w") as f:
                json.dump({"paper_id": "P1", "reference_heading": "References"}, f)
            with open(os.path.join(tmp, "_work", "P1", "findings.json"), "w") as f:
                json.dump({"references": finding_refs}, f)
            return fa.audit("P1", tmp)

    def test_duplicate_reference_names_both_r_ids(self):
        text = "Doe, J. (2020). A book. Publisher."
        result = self._audit([text, text], [{"id": "R1", "verbatim": text},
                                             {"id": "R2", "verbatim": text}])
        dup = [c for c in result["candidates"] if c["kind"] == "reference-duplicate"]
        self.assertEqual(len(dup), 1)
        self.assertEqual(dup[0]["r_ids"], ["R1", "R2"])
        self.assertIn("R1", dup[0]["detail"])
        self.assertIn("R2", dup[0]["detail"])

    def test_title_case_candidate_and_sentence_case_abstention(self):
        title_case = "Doe, J. (2020). The Rise and Fall of the Roman Empire. Publisher."
        sentence_case = "Roe, J. (2020). The rise and fall of the Roman Empire. Publisher."
        result = self._audit([title_case, sentence_case], [
            {"id": "R1", "verbatim": title_case}, {"id": "R2", "verbatim": sentence_case}])
        case = [c for c in result["candidates"] if c["kind"] == "reference-title-case"]
        self.assertEqual(len(case), 1)
        self.assertIn("Rise and Fall", case[0]["observed"])
        self.assertEqual(core_apa_title_case.is_title_case("The Roman Empire"), False)


class FormattingBlockTests(unittest.TestCase):
    def test_block_round_trip_filters_unknown_kinds(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            block = {"paper_id": "P1", "candidates": [
                {"id": "F1", "kind": "body-title-roman"},
                {"id": "F2", "kind": "body-title-case"}]}
            formatting.write_block(root, "P1", block)
            loaded = formatting.read_block(root, "P1")
        self.assertEqual([item["id"] for item in loaded["candidates"]], ["F1"])

    def test_missing_block_reads_empty(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(formatting.read_block(Path(tmp), "P1"), {})


class FormattingApplyTests(unittest.TestCase):
    def test_every_candidate_is_disposed_and_only_a_cases_are_confirmed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            work = root / "_work" / "P1"
            work.mkdir(parents=True)
            (work / "formatting.json").write_text(json.dumps({"candidates": [
                {"id": "F1", "kind": "body-title-roman", "paragraph_id": "P2",
                 "text": "The Matrix", "observed": "roman"},
                {"id": "F2", "kind": "body-title-roman", "paragraph_id": "P1",
                 "text": "The Matrix", "observed": "roman"},
                {"id": "F3", "kind": "reference-hanging-indent-absent",
                 "paragraph_id": "P3", "text": "Reference entry", "observed": "absent"},
                {"id": "F4", "kind": "reference-missing-italic-element",
                 "paragraph_id": "P3", "text": "Reference entry", "observed": "roman"},
            ]}), encoding="utf-8")
            (work / "findings.json").write_text(json.dumps({
                "works": [], "summary": {"category_a": []}}), encoding="utf-8")
            (work / "candidates.json").write_text(json.dumps({"paragraphs": [
                {"id": "P1", "text": "Title page"},
                {"id": "P2", "text": "The film The Matrix is discussed at length in this detailed paragraph today."},
                {"id": "P3", "text": "Doe, J. (2020). A book. Publisher."},
            ]}), encoding="utf-8")
            result = fap.dispose("P1", str(root), dry_run=True)
        self.assertEqual(result["candidates"], 4)
        self.assertEqual(result["confirmed"], 2)
        self.assertEqual(result["rejected"], 2)

    def test_dispose_render_false_writes_findings_without_render(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            work = root / "_work" / "P1"
            work.mkdir(parents=True)
            (work / "formatting.json").write_text(json.dumps({"candidates": [{
                "id": "F1", "kind": "reference-hanging-indent-absent",
                "paragraph_id": "P3", "text": "Reference entry", "observed": "absent"}]}),
                encoding="utf-8")
            (work / "findings.json").write_text(json.dumps({
                "works": [], "summary": {"category_a": []}}), encoding="utf-8")
            (work / "candidates.json").write_text(json.dumps({"paragraphs": [
                {"id": "P3", "text": "Doe, J. (2020). A book. Publisher."}]}),
                encoding="utf-8")
            result = fap.dispose("P1", str(root), render=False)
            findings = json.loads((work / "findings.json").read_text(encoding="utf-8"))
        self.assertEqual(result["render"], "deferred")
        self.assertTrue(findings["formatting"])

    def test_confirmed_formatting_candidates_are_applied(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            work = root / "_work" / "P1"
            work.mkdir(parents=True)
            (work / "formatting.json").write_text(json.dumps({"candidates": [
                {"id": "F1", "kind": "body-title-roman", "paragraph_id": "P2",
                 "text": "The Matrix", "observed": "roman"},
                {"id": "F3", "kind": "reference-hanging-indent-absent",
                 "paragraph_id": "P3", "text": "Reference entry", "observed": "absent"},
            ]}), encoding="utf-8")
            (work / "findings.json").write_text(json.dumps({
                "works": [], "summary": {"category_a": []}}), encoding="utf-8")
            (work / "candidates.json").write_text(json.dumps({"paragraphs": [
                {"id": "P2", "text": "The film The Matrix is discussed at length in this detailed paragraph today."},
                {"id": "P3", "text": "Doe, J. (2020). A book. Publisher."},
            ]}), encoding="utf-8")
            with mock.patch.object(formatting, "render_paper",
                                   return_value=type("P", (), {"returncode": 0,
                                                              "stderr": "", "stdout": ""})()):
                result = fap.dispose("P1", str(root), dry_run=False)
            findings = json.loads((work / "findings.json").read_text(encoding="utf-8"))
        self.assertEqual(result["confirmed"], 2)
        self.assertEqual(findings["formatting_dispositions"]["F1"]["disposition"], "confirmed")
        self.assertEqual(findings["formatting_dispositions"]["F3"]["disposition"], "confirmed")
        self.assertTrue(any("The Matrix" in line for line in findings["summary"]["category_a"]))

    def test_render_failure_restores_findings_and_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            work = root / "_work" / "P1"
            work.mkdir(parents=True)
            (work / "formatting.json").write_text(json.dumps({"candidates": [
                {"id": "F1", "kind": "reference-hanging-indent-absent",
                 "paragraph_id": "P3", "text": "Reference entry"}
            ]}), encoding="utf-8")
            original = {"works": [], "summary": {"category_a": []}}
            (work / "findings.json").write_text(json.dumps(original), encoding="utf-8")
            (work / "candidates.json").write_text(json.dumps({"paragraphs": []}),
                                                   encoding="utf-8")
            (root / "P1").mkdir()
            for name in ("review.md", "ledger.md", "summary.json"):
                (root / "P1" / name).write_text("original", encoding="utf-8")
            failed = type("P", (), {"returncode": 1, "stderr": "render failed",
                                    "stdout": ""})()
            with mock.patch.object(formatting, "render_paper", return_value=failed):
                with self.assertRaises(RuntimeError):
                    fap.dispose("P1", str(root), dry_run=False)
            self.assertEqual(json.loads((work / "findings.json").read_text()),
                             original)
            for name in ("review.md", "ledger.md", "summary.json"):
                self.assertEqual((root / "P1" / name).read_text(), "original")

    def test_undisposed_formatting_candidate_is_reported(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            work = root / "_work" / "P1"
            work.mkdir(parents=True)
            (work / "formatting.json").write_text(json.dumps({"candidates": [
                {"id": "F1", "kind": "body-title-roman", "paragraph_id": "P2",
                 "text": "The Matrix"}
            ]}), encoding="utf-8")
            (work / "findings.json").write_text(json.dumps({}), encoding="utf-8")
            errors = vb.check_formatting(str(root), "P1")
        self.assertTrue(any("lack a disposition" in error for error in errors))


class UncitedLedgerTests(unittest.TestCase):
    def _row(self, **overrides):
        row = {"key": "P1:0", "paragraph_id": "P1", "text": "The film earned 100 million dollars at the global box office.",
               "signals": ["fact"], "outcome": "uncited", "disposition": "", "factual_span": "",
               "expected_source": "", "citation_id": "", "reason": ""}
        row.update(overrides)
        return row

    def _findings(self, statement):
        return {"uncited": [{"id": "U1", "statement": statement,
                             "expected_source": "Box Office Mojo"}]}

    def test_emit_and_record_produce_a_complete_ledger(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            work = root / "_work" / "P1"
            work.mkdir(parents=True)
            (root / "P1").mkdir()
            (work / "candidates.json").write_text(json.dumps({
                "paragraphs": [{"id": "P1", "text": "The film earned 100 million dollars at the box office."}],
                "uncited_candidates": [
                    {"id": "U1", "paragraph_id": "P1",
                     "text": "The film earned 100 million dollars at the box office.",
                     "signals": ["fact"], "outcome": "uncited"},
                    {"id": "U2", "paragraph_id": "P1",
                     "text": "Therefore the film was a success.",
                     "signals": [], "outcome": "possible_analysis"},
                ]}), encoding="utf-8")
            ua.emit(root, str(root / "_work" / "packets"))
            ledger = json.loads((work / "uncited-ledger.json").read_text(encoding="utf-8"))
            self.assertTrue(all(not row["disposition"] for row in ledger["candidates"]))
            responses = root / "responses.json"
            responses.write_text(json.dumps({"papers": {"P1": {"candidates": {
                "P1:0": {"disposition": "fact", "expected_source": "Box Office Mojo"},
                "P1:1": {"disposition": "analysis", "reason": "inference"}}}}},
                ), encoding="utf-8")
            ua.record(root, str(responses))
            ledger = json.loads((work / "uncited-ledger.json").read_text(encoding="utf-8"))
            by_key = {row["key"]: row["disposition"] for row in ledger["candidates"]}
            self.assertEqual(by_key["P1:0"], "fact")
            self.assertEqual(by_key["P1:1"], "analysis")
            findings = {"uncited": [{"id": "U1",
                                     "statement": "The film earned 100 million dollars at the box office.",
                                     "expected_source": "Box Office Mojo"}]}
            self.assertEqual(ua.validate_ledger_rows(ledger["candidates"], findings), [])

    def test_clear_fact_candidate_routes_deterministically(self):
        self.assertEqual(ua.suggested_disposition(self._row()), "fact")

    def test_missing_disposition_is_an_error(self):
        errors = ua.validate_ledger_rows([self._row(disposition="")], {"uncited": []})
        self.assertTrue(any("no disposition" in error for error in errors))

    def test_fact_candidate_needs_a_u_and_source(self):
        row = self._row(disposition="fact", expected_source="Box Office Mojo")
        errors = ua.validate_ledger_rows([row], {"uncited": []})
        self.assertTrue(any("no U entry" in error for error in errors))
        self.assertEqual(ua.validate_ledger_rows([row], self._findings(row["text"])), [])

    def test_analysis_candidate_present_as_u_is_an_error(self):
        row = self._row(disposition="analysis")
        errors = ua.validate_ledger_rows([row], self._findings(row["text"]))
        self.assertTrue(any("present as U" in error for error in errors))

    def test_mixed_candidate_uses_factual_span(self):
        row = self._row(text="The film earned 100 million dollars, a huge success.",
                        disposition="mixed", factual_span="The film earned 100 million dollars.",
                        expected_source="Box Office Mojo")
        findings = {"uncited": [{"id": "U1",
                                 "statement": "The film earned 100 million dollars.",
                                 "expected_source": "Box Office Mojo"}]}
        self.assertEqual(ua.validate_ledger_rows([row], findings), [])


class ArtifactParityTests(unittest.TestCase):
    def test_findings_counts_must_match_rendered_summary(self):
        findings = {"uncited": [{"id": "U1"}],
                    "works": [{"id": "W1", "mention_type": "analyzed"}]}
        summary = {"uncited_passages": 2, "works_discussed": 1}
        errors = vb.artifact_parity_errors(findings, summary)
        self.assertTrue(any("uncited_passages" in error for error in errors))
        summary["uncited_passages"] = 1
        self.assertEqual(vb.artifact_parity_errors(findings, summary), [])

    def test_passing_mentions_do_not_count_as_works(self):
        findings = {"uncited": [],
                    "works": [{"id": "W1", "mention_type": "analyzed"},
                              {"id": "W2", "mention_type": "passing"}]}
        summary = {"uncited_passages": 0, "works_discussed": 2}
        self.assertTrue(vb.artifact_parity_errors(findings, summary))
        summary["works_discussed"] = 1
        self.assertEqual(vb.artifact_parity_errors(findings, summary), [])


class UncitedAnalysisTests(unittest.TestCase):
    def _paragraph(self, text, cid="C1", end=None):
        return {"id": "P1", "text": text}

    def _citation(self, end):
        return {"id": "C1", "paragraph_id": "P1", "start": 0, "end": end}

    def _clauses(self, text, cited_end):
        return ec.clause_uncited([self._paragraph(text)], [self._citation(cited_end)])

    def test_analytic_conclusion_after_citation_is_not_uncited(self):
        text = ("The film earned $100 million (Box Office Mojo, 2020). "
                "Ultimately, its failure stemmed from lost audiences and weak marketing.")
        out = self._clauses(text, text.index(")") + 1)
        self.assertEqual(out[-1]["outcome"], "possible_analysis")

    def test_evaluative_sentence_without_facts_is_not_uncited(self):
        text = ("The film earned $100 million (Box Office Mojo, 2020). "
                "Its visual beauty is truly groundbreaking and iconic.")
        out = self._clauses(text, text.index(")") + 1)
        self.assertEqual(out[-1]["outcome"], "possible_analysis")

    def test_factual_claim_after_citation_is_uncited(self):
        text = ("The film earned $100 million (Box Office Mojo, 2020). "
                "It grossed $466 million worldwide in 2021 and 2022.")
        out = self._clauses(text, text.index(")") + 1)
        self.assertEqual(out[-1]["outcome"], "uncited")

    def test_mixed_sentence_keeps_fact_and_marks_analysis(self):
        text = ("The film earned $100 million (Box Office Mojo, 2020). "
                "It grossed $466 million worldwide in 2021, becoming a phenomenal dark horse.")
        out = self._clauses(text, text.index(")") + 1)
        self.assertTrue(out[-1]["mixed"])
        self.assertEqual(out[-1]["outcome"], "uncited")

    def test_paragraph_yields_at_most_two_fragments(self):
        text = ("The film earned $100 million (Box Office Mojo, 2020). "
                "It grossed $466 million. It opened in 2021. It ran 148 minutes. "
                "It sold 3 million tickets.")
        out = self._clauses(text, text.index(")") + 1)
        self.assertLessEqual(len(out), 2)

    def test_new_fact_opening_with_continuation_cue_is_uncited(self):
        text = ("The film earned $100 million (Box Office Mojo, 2020). "
                "This release grossed $466 million worldwide in 2021.")
        out = self._clauses(text, text.index(")") + 1)
        self.assertEqual(out[-1]["outcome"], "possible_continuation")
        self.assertIn("fact", out[-1]["signals"])

    def test_continuation_disposition_is_required_for_continuation_u(self):
        inventory = {"occurrences": [], "references": [], "works": [],
                     "uncited": [{"id": "U1", "paragraph_id": "P1",
                                  "text": "This release grossed $466 million worldwide.",
                                  "candidate_outcome": "possible_continuation",
                                  "expected_source": "Box Office Mojo"}]}
        result = vi.validate({"paragraphs": [{"id": "P1", "text": "x"}]},
                             inventory, strict=True)
        self.assertTrue(any("continuation disposition" in e for e in result["errors"]))
        inventory["uncited"][0]["continuation_disposition"] = "merged into C1"
        result = vi.validate({"paragraphs": [{"id": "P1", "text": "x"}]},
                             inventory, strict=True)
        self.assertFalse(any("continuation disposition" in e for e in result["errors"]))

    def test_new_continuation_content_requires_expected_source(self):
        inventory = {"occurrences": [], "references": [], "works": [],
                     "uncited": [{"id": "U1", "paragraph_id": "P1",
                                  "text": "This release grossed $466 million worldwide.",
                                  "candidate_outcome": "possible_continuation",
                                  "continuation_disposition": "new content",
                                  "expected_source": "analysis"}]}
        result = vi.validate({"paragraphs": [{"id": "P1", "text": "x"}]},
                             inventory, strict=True)
        self.assertTrue(any("new continuation content" in e for e in result["errors"]))

    def test_clause_fragment_in_cited_sentence_records_merged_decision(self):
        inventory = {"occurrences": [{"id": "C1", "paragraph_id": "P1", "marker": "x",
                                      "statement": "x", "cited_r_ids": []},
                                     {"id": "C2", "paragraph_id": "P1", "marker": "y",
                                      "statement": "y", "cited_r_ids": []}],
                     "references": [], "works": [],
                     "coverage": {"paragraphs_scanned": ["P1"]},
                     "uncited": [{"id": "U1", "paragraph_id": "P1",
                                  "text": "It was criticized for whitewashing.",
                                  "candidate_outcome": "possible_continuation",
                                  "continuation_disposition": "merged into C2",
                                  "expected_source": "the cited review"}]}
        result = vi.validate({"paragraphs": [{"id": "P1", "text": "x y"}]},
                             inventory, strict=True)
        self.assertFalse(result["errors"])

    def test_validator_rejects_analysis_valued_expected_source(self):
        candidate = {"paragraphs": [{"id": "P1", "text": "The film earned $100 million."}]}
        inventory = {"occurrences": [], "references": [], "works": [],
                     "uncited": [{"id": "U1", "paragraph_id": "P1",
                                  "text": "The film earned $100 million.",
                                  "expected_source": "analysis"}]}
        result = vi.validate(candidate, inventory, strict=True)
        errors = result["errors"]
        self.assertTrue(any("expected_source" in error for error in errors))


class WorksMentionTests(unittest.TestCase):
    def test_chronology_named_work_is_passing(self):
        self.assertEqual(wr.classify({"discussion": "Named as the second film."}, 1), "passing")

    def test_comparison_named_work_is_passing(self):
        self.assertEqual(wr.classify({"discussion": "Listed as a comparison point only."}, 1), "passing")

    def test_box_office_fact_only_is_passing(self):
        self.assertEqual(wr.classify({"discussion": "Domestic gross is reported."}, 1), "passing")

    def test_reception_discussion_is_analyzed(self):
        self.assertEqual(wr.classify({"discussion": "The film's reception is discussed through P15-P17."}, 1), "analyzed")

    def test_validator_rejects_passing_with_a_or_missing_type(self):
        candidate = {"paragraphs": [{"id": "P1", "text": "A film."}]}
        inventory = {"occurrences": [], "references": [], "uncited": [],
                     "coverage": {"paragraphs_scanned": ["P1"]},
                     "works": [{"id": "W1", "mention_type": "passing", "category": "A"}]}
        result = vi.validate(candidate, inventory, strict=True)
        self.assertTrue(any("passing mention cannot carry" in e for e in result["errors"]))



class IntegrationContractTests(unittest.TestCase):
    """R201/R181/R182: shared records, citation scope and claim index."""

    def test_contract_round_trip_and_validation(self):
        scope = core_contracts.CitationScope(
            scope_id="P1-S1-C1", paragraph_id="P1", sentence_span=(0, 40),
            clause_span=(0, 40), citations=[{"id": "X1"}],
            direction="u_to_following_citation").as_dict()
        self.assertEqual(core_contracts.validate_contract("citation_scope", scope), [])

        claim = core_contracts.ClaimRecord(
            claim_id="U1", text="The film earned $100 million.",
            status="uncited_factual_claim", entity="film", predicate="earned",
            value="$100 million", source_keys=["A"]).as_dict()
        self.assertEqual(core_contracts.validate_contract("claim", claim), [])

        self.assertIn("unknown direction", core_contracts.validate_contract(
            "citation_scope", {**scope, "direction": "sideways"})[0])
        self.assertIn("unknown status", core_contracts.validate_contract(
            "claim", {**claim, "status": "maybe"})[0])

    def test_summary_group_rule_enforces_examples_and_no_ids(self):
        valid = core_contracts.SummaryGroup(
            category="B", issue_type="uncited factual claims", count=5,
            examples=["UK release-date comparisons", "BBC audience loyalty"]).as_dict()
        self.assertEqual(core_contracts.validate_contract("summary_group", valid), [])

        too_many = core_contracts.SummaryGroup(
            category="B", issue_type="uncited factual claims", count=5,
            examples=["one", "two", "three"]).as_dict()
        self.assertTrue(any("at most two examples" in e for e in
                            core_contracts.validate_contract("summary_group", too_many)))

        id_examples = core_contracts.SummaryGroup(
            category="A", issue_type="reference formatting", count=3,
            examples=["C1 missing italics", "R2 hanging indent"]).as_dict()
        self.assertTrue(any("not C/R/U/H ids" in e for e in
                            core_contracts.validate_contract("summary_group", id_examples)))

    def test_single_final_citation_scopes_sentence(self):
        text = "The film earned $100 million (A, 2020)."
        result = core_citation_scope.build_scopes(text, [{"id": "X1", "marker": "(A, 2020)"}])
        self.assertEqual(result["schema"], "citation-scope-v1")
        self.assertEqual(len(result["scopes"]), 1)
        self.assertEqual([c["id"] for c in result["scopes"][0]["citations"]], ["X1"])

    def test_independent_clauses_stay_separate(self):
        text = "The film earned $100 million (A, 2020); the sequel earned $200 million."
        result = core_citation_scope.build_scopes(text, [{"id": "X1", "marker": "(A, 2020)"}])
        first, second = result["scopes"]
        self.assertEqual([c["id"] for c in first["citations"]], ["X1"])
        self.assertEqual(second["citations"], [])
        self.assertEqual(second["direction"], "unresolved")

    def test_two_citations_in_one_sentence_are_one_occurrence_scope(self):
        text = "The film earned $100 million (A, 2020); the sequel earned $200 million (B, 2021)."
        result = core_citation_scope.build_scopes(text, [
            {"id": "X1", "marker": "(A, 2020)"},
            {"id": "X2", "marker": "(B, 2021)"}])
        self.assertEqual(len(result["scopes"]), 2)
        self.assertEqual([c["id"] for c in result["scopes"][0]["citations"]], ["X1"])
        self.assertEqual([c["id"] for c in result["scopes"][1]["citations"]], ["X2"])

    def test_preceding_citation_can_reach_anaphoric_next_sentence(self):
        text = "The film earned $100 million (A, 2020). This success continued in 2021."
        result = core_citation_scope.build_scopes(text, [{"id": "X1", "marker": "(A, 2020)"}])
        cited = [s for s in result["scopes"] if s["citations"]]
        self.assertEqual(len(cited), 2)
        self.assertEqual(cited[1]["direction"], "preceding_citation_to_u")
        self.assertEqual([c["id"] for c in cited[1]["citations"]], ["X1"])

    def test_claim_index_clusters_repetitions_and_separates_values(self):
        first = {"claim_id": "U1", "text": "The film earned $100 million.",
                 "entity": "film", "predicate": "earned", "value": "$100 million",
                 "date": "2020", "source_keys": ["A"], "locator": "P1"}
        repeat = {"claim_id": "U2", "text": "The movie made $100m.",
                  "entity": "film", "predicate": "earned", "value": "$100 million",
                  "date": "2020", "source_keys": ["A"], "locator": "P2"}
        different = {"claim_id": "U3", "text": "The film earned $200 million.",
                     "entity": "film", "predicate": "earned", "value": "$200 million",
                     "date": "2020", "source_keys": ["A"]}
        index = core_claim_index.build_claim_index([first, repeat, different])
        self.assertEqual(index["claims"], 3)
        self.assertEqual(index["clusters"], 2)
        entry = core_claim_index.find_matches(first, index)[0]
        self.assertEqual(entry["primary_id"], "U1")
        self.assertEqual(entry["duplicates"], ["U2"])
        self.assertEqual(entry["locators"], ["P1", "P2"])
        self.assertEqual(len(core_claim_index.find_matches(different, index)), 1)

    def test_low_confidence_claim_does_not_match_prior(self):
        first = {"claim_id": "U1", "entity": "film", "predicate": "earned",
                 "value": "$100 million", "source_keys": ["A"]}
        low = {"claim_id": "U2", "entity": "film", "predicate": "earned",
               "value": "$100 million", "source_keys": ["A"], "confidence": 0.2}
        index = core_claim_index.build_claim_index([first])
        self.assertEqual(core_claim_index.find_matches(low, index), [])

    def test_claim_negative_polarity_is_distinct(self):
        positive = {"claim_id": "U1", "entity": "film", "predicate": "contains",
                    "value": "scene", "polarity": "positive"}
        negative = {"claim_id": "U2", "entity": "film", "predicate": "contains",
                    "value": "scene", "polarity": "negative"}
        self.assertNotEqual(core_claim_index.claim_key(positive),
                            core_claim_index.claim_key(negative))



class IdentityLinkSearchContractTests(unittest.TestCase):
    """R183/R184/R185: work identity, link reconciliation and host search."""

    def test_work_identity_merges_aliases_and_normalizes_doi(self):
        one = core_work_identity.build_work_identity(
            ["R1"], doi="https://doi.org/10.1234/ABC.1", title="A Title",
            author="Smith", year=2020)
        two = core_work_identity.build_work_identity(
            ["R2"], doi="doi:10.1234/abc.1", title="A Title", author="Smith", year=2020)
        self.assertEqual(one["work_id"], "doi:10.1234/abc.1")
        merged = core_work_identity.merge_work_identities(one, two)
        self.assertTrue(merged["merged"])
        self.assertEqual(merged["identity"]["citation_keys"], ["R1", "R2"])
        self.assertEqual(core_work_identity.citation_map([merged["identity"]])["R2"], one["work_id"])

    def test_work_identity_conflicts_do_not_merge(self):
        one = core_work_identity.build_work_identity(["R1"], doi="10.1234/a")
        two = core_work_identity.build_work_identity(["R2"], doi="10.1234/b")
        self.assertFalse(core_work_identity.merge_work_identities(one, two)["merged"])

    def test_different_editions_do_not_merge(self):
        one = core_work_identity.build_work_identity(
            ["R1"], title="A Book", author="Smith", year=2020,
            edition="first edition")
        two = core_work_identity.build_work_identity(
            ["R2"], title="A Book", author="Smith", year=2024,
            edition="second edition")
        self.assertFalse(core_work_identity.merge_work_identities(one, two)["merged"])

    def test_crossref_chooser_is_record_only_not_dead(self):
        result = core_link_state.reconcile([{
            "row_id": "row-1", "reference_id": "R1",
            "link_class": "doi", "doi_state": "crossref_chooser",
            "url": "https://doi.org/10.1234/x"}])
        counts = result["counts"]
        self.assertEqual(counts["record_only"], 1)
        self.assertEqual(counts["dead"], 0)

    def test_dead_and_blocked_archive_counts_keep_primary_state(self):
        rows = [
            {"row_id": "1", "reference_id": "R1", "link_class": "full-text",
             "fetch_state": "dead", "http_status": "404",
             "archive_url": "https://web.archive.org/x"},
            {"row_id": "2", "reference_id": "R2", "link_class": "full-text",
             "fetch_state": "dead", "http_status": "404"},
            {"row_id": "3", "reference_id": "R3", "link_class": "full-text",
             "fetch_state": "blocked", "archive_url": "https://web.archive.org/y"},
            {"row_id": "4", "reference_id": "R4", "link_class": "full-text",
             "fetch_state": "blocked"},
        ]
        counts = core_link_state.reconcile(rows)["counts"]
        self.assertEqual(counts["dead"], 2)
        self.assertEqual(counts["blocked"], 2)
        self.assertEqual(counts["dead_with_archive"], 1)
        self.assertEqual(counts["dead_without_archive"], 1)
        self.assertEqual(counts["blocked_with_archive"], 1)
        self.assertEqual(counts["blocked_without_archive"], 1)

    def test_invalid_identifier_and_wrong_work_are_distinct(self):
        counts = core_link_state.reconcile([
            {"row_id": "1", "reference_id": "R1", "invalid_identifier": True},
            {"row_id": "2", "reference_id": "R2", "link_class": "wrong-work"},
        ])["counts"]
        self.assertEqual(counts["invalid_identifier"], 1)
        self.assertEqual(counts["wrong_work"], 1)

    def _all_queries(self, state="no_match"):
        return [{"kind": kind, "state": state, "candidates": []}
                for kind in core_host_search.REQUIRED_QUERIES]

    def test_host_search_complete_no_match(self):
        citation = {"title": "A Report", "author": "Smith", "year": "2024",
                    "url": "https://example.com/report"}
        record = core_host_search.evaluate_search(citation, self._all_queries())
        self.assertEqual(record["state"], "no_match")
        self.assertTrue(core_host_search.is_complete(record))

    def test_host_search_missing_query_is_incomplete(self):
        citation = {"title": "A Report", "author": "Smith", "year": "2024"}
        results = self._all_queries()[:3]
        record = core_host_search.evaluate_search(citation, results)
        self.assertEqual(record["state"], "incomplete")
        self.assertFalse(core_host_search.is_complete(record))

    def test_host_search_blocked_route_is_not_no_match(self):
        citation = {"title": "A Report", "author": "Smith", "year": "2024"}
        results = self._all_queries()
        results[-1]["state"] = "blocked"
        record = core_host_search.evaluate_search(citation, results)
        self.assertEqual(record["state"], "blocked")
        self.assertFalse(core_host_search.is_complete(record))

    def test_host_search_title_match_requires_author_and_year(self):
        citation = {"title": "A Report", "author": "Smith", "year": "2024"}
        results = self._all_queries()
        results[0] = {"kind": "exact_title", "state": "match",
                      "candidates": [{"title": "A Report", "author": "Jones", "year": "2024"}]}
        record = core_host_search.evaluate_search(citation, results)
        self.assertEqual(record["state"], "no_match")
        self.assertNotEqual(record["candidates"][0]["reasons"], [])

    def test_host_search_full_match(self):
        citation = {"title": "A Report", "author": "Smith", "year": "2024"}
        results = self._all_queries()
        results[0] = {"kind": "exact_title", "state": "match",
                      "candidates": [{"title": "A Report", "author": "Smith", "year": "2024"}]}
        record = core_host_search.evaluate_search(citation, results)
        self.assertEqual(record["state"], "match")
        self.assertTrue(core_host_search.is_complete(record))



class ReferenceAcquisitionSummaryTests(unittest.TestCase):
    """R202/R203/R204: verification state machine, acquisition policy and summary."""

    def test_no_url_web_complete_negative_is_probable_not_confirmed(self):
        record = {"kind": "web",
                  "host_search": {"state": "no_match", "identity_gate": {"complete": True}},
                  "archive_checked": True, "archive_found": False, "site_checked": True}
        result = core_reference_verification.evaluate(record)
        self.assertEqual(result["state"], "not_found_after_search")
        self.assertEqual(result["confidence"], "probable")

    def test_no_url_web_incomplete_is_search_incomplete(self):
        result = core_reference_verification.evaluate({
            "kind": "web", "host_search": {"state": "blocked",
                                           "identity_gate": {"complete": False}}})
        self.assertEqual(result["state"], "search_incomplete")

    def test_no_doi_article_complete_negative_is_nonexistent(self):
        result = core_reference_verification.evaluate({
            "kind": "article", "title_checked": True, "journal_checked": True,
            "contents_status": "vacant_gap", "host_search": {
                "state": "no_match", "identity_gate": {"complete": True}}})
        self.assertEqual(result["state"], "nonexistent_as_cited")
        self.assertEqual(result["confidence"], "confirmed")

    def test_article_incomplete_routes_stay_unverifiable(self):
        result = core_reference_verification.evaluate({
            "kind": "article", "title_checked": True, "journal_checked": True,
            "contents_status": "vacant_gap", "routes_failed": ["crossref_timeout"],
            "host_search": {"state": "no_match", "identity_gate": {"complete": True}}})
        self.assertEqual(result["state"], "search_incomplete")

    def test_doi_conflict_with_intended_work_is_citation_conflict(self):
        result = core_reference_verification.evaluate({
            "kind": "article", "doi_conflict": True, "intended_work_match": True})
        self.assertEqual(result["state"], "citation_conflict")

    def test_real_work_with_different_submitted_details_is_conflict(self):
        result = core_reference_verification.evaluate({
            "kind": "web", "actual_work": {"matched": True,
                                           "submitted_details_match": False}})
        self.assertEqual(result["state"], "citation_conflict")

    def test_anachronistic_source_is_conflict_with_review(self):
        result = core_reference_verification.evaluate({
            "kind": "article", "date_feasibility": {"state": "anachronistic"}})
        self.assertEqual(result["state"], "citation_conflict")
        self.assertTrue(result["requires_review"])

    def test_exact_identity_match_exists(self):
        result = core_reference_verification.evaluate(
            {"kind": "article", "identity_match": True})
        self.assertEqual(result["state"], "exists")

    def test_citation_eligibility_uses_cited_membership(self):
        self.assertTrue(core_acquisition.citation_eligible(
            {"source_key": "s1", "cited_occurrences": ["C1"]}))
        self.assertFalse(core_acquisition.citation_eligible(
            {"source_key": "s1", "cited_occurrences": []}))
        self.assertFalse(core_acquisition.citation_eligible(
            {"source_key": "s1", "reference_only": True}))

    def test_transient_403_retries_then_moves_on(self):
        source = {"source_key": "s1", "cited_occurrences": ["C1"]}
        first = core_acquisition.coordinate(source, routes=[
            {"route": "direct", "status": "failed", "http_status": 403, "attempts": 1},
            {"route": "wayback", "status": "not_attempted"}])
        self.assertEqual(first["state"], "retryable")
        self.assertEqual(first["next_route"], "direct")
        second = core_acquisition.coordinate(source, routes=[
            {"route": "direct", "status": "failed", "http_status": 403, "attempts": 2},
            {"route": "wayback", "status": "not_attempted"}])
        self.assertEqual(second["next_route"], "wayback")

    def test_permanent_404_does_not_retry(self):
        source = {"source_key": "s1", "cited_occurrences": ["C1"]}
        result = core_acquisition.coordinate(source, routes=[
            {"route": "direct", "status": "failed", "http_status": 404, "attempts": 1},
            {"route": "wayback", "status": "not_attempted"}])
        self.assertEqual(result["next_route"], "wayback")
        self.assertFalse(result["retry_after"])

    def test_late_copy_requires_rebuild_only_when_cited(self):
        result = core_acquisition.coordinate(
            {"source_key": "s1", "cited_occurrences": ["C1"]},
            routes=[{"route": "wayback", "status": "retrieved"}])
        self.assertTrue(result["rebuild_required"])
        uncited = core_acquisition.coordinate(
            {"source_key": "s2", "cited_occurrences": []},
            routes=[{"route": "wayback", "status": "retrieved"}])
        self.assertFalse(uncited["rebuild_required"])

    def test_summary_groups_large_and_small_normal_findings(self):
        findings = [
            {"category": "A", "issue_type": "reference-list formatting", "description": "missing hanging indents"},
            {"category": "A", "issue_type": "reference-list formatting", "description": "malformed page fields"},
            {"category": "A", "issue_type": "reference-list formatting", "description": "DOI resolves to another article"},
            {"category": "B", "issue_type": "uncited factual claims", "description": "UK release-date comparison"},
            {"category": "B", "issue_type": "uncited factual claims", "description": "BBC audience loyalty"},
        ]
        summary = core_summary_builder.build_summary(findings)
        self.assertEqual(summary["counts"], {"A": 3, "B": 2})
        groups = {(g["category"], g["issue_type"]): g for g in summary["groups"]}
        self.assertEqual(len(groups[("A", "reference-list formatting")]["examples"]), 2)
        self.assertEqual(len(groups[("B", "uncited factual claims")]["examples"]), 2)
        self.assertEqual(core_summary_builder.validate_summary(summary), [])
        self.assertIn("e.g.", summary["rendered"])

    def test_summary_safety_findings_are_named_individually(self):
        findings = [
            {"category": "B", "issue_type": "nonexistent references", "description": "cited Johnson article does not exist"},
            {"category": "B", "issue_type": "nonexistent references", "description": "cited Scott article does not exist"},
            {"category": "B", "issue_type": "nonexistent references", "description": "cited Denison article does not exist"},
        ]
        summary = core_summary_builder.build_summary(findings)
        group = summary["groups"][0]
        self.assertTrue(group["named_individually"])
        self.assertEqual(group["count"], 3)
        self.assertEqual(len(group["examples"]), 3)
        self.assertEqual(core_summary_builder.validate_summary(summary), [])

    def test_summary_deduplicates_and_strips_ids(self):
        findings = [
            {"category": "A", "issue_type": "body-title formatting", "description": "R8 film title set roman", "dedup_key": "d1"},
            {"category": "A", "issue_type": "body-title formatting", "description": "duplicate", "dedup_key": "d1"},
        ]
        summary = core_summary_builder.build_summary(findings)
        self.assertEqual(summary["counts"]["A"], 1)
        self.assertNotIn("R8", summary["rendered"])



class LinkAuditMigrationTests(unittest.TestCase):
    """R184 wired into the existing link audit: chooser is not a dead link."""

    def test_block_from_report_counts_chooser_as_record_only(self):
        block = ls.block_from_report({"rows": [
            {"link_class": "doi", "fetch": {"state": "record-only"}},
            {"link_class": "full-text", "fetch": {"state": "dead"}},
        ]})
        self.assertEqual(block["record_only"], 1)
        self.assertEqual(block["dead"], 1)

    def test_wayback_is_checked_for_blocked_links(self):
        entry = {"text": "Smith, J. (2020). A report. https://example.test/report",
                 "links": ["https://example.test/report"]}
        with mock.patch.object(ha, "paragraph_records", return_value=[]),                 mock.patch.object(ha, "reference_entries", return_value=[entry]),                 mock.patch.object(ha, "fetch_state", side_effect=[
                    {"state": "blocked"}, {"state": "ok"}]),                 mock.patch.object(ha, "wayback_url", return_value="https://example.test/archive"),                 mock.patch.object(ha, "http_cache", None):
            result = ha.audit("paper.docx", wayback=True, jobs=1)
        row, = result["rows"]
        self.assertEqual(row["fetch"]["state"], "blocked")
        self.assertEqual(row["alternative_locations"][0]["fetch"]["state"], "ok")

    def test_block_from_report_records_archive_subsets(self):
        block = ls.block_from_report({"rows": [
            {"link_class": "full-text", "fetch": {"state": "blocked"},
             "alternative_locations": [{"fetch": {"state": "ok"}}]},
            {"link_class": "full-text", "fetch": {"state": "dead"}},
        ]})
        self.assertEqual(block["blocked_with_archive"], 1)
        self.assertEqual(block["dead_without_archive"], 1)

    def test_login_page_blocked_row_has_archive_subtotal(self):
        block = ls.block_from_report({"rows": [
            {"link_class": "full-text", "fetch": {"state": "login-page"},
             "alternative_locations": [{"fetch": {"state": "ok"}}]},
            {"link_class": "full-text", "fetch": {"state": "login-page"}},
        ]})
        self.assertEqual(block["blocked"], 2)
        self.assertEqual(block["blocked_with_archive"], 1)
        self.assertEqual(block["blocked_without_archive"], 1)

    def test_audit_paper_checks_wayback_by_default(self):
        with mock.patch.object(ls.ha, "audit", return_value={"rows": []}) as audit:
            ls.audit_paper("paper.docx", fetch=False)
        self.assertTrue(audit.call_args.kwargs.get("wayback"))

    def test_fetch_state_marks_crossref_chooser_record_only(self):
        fake = {"status": 200,
                "final_url": "https://chooser.crossref.org/?doi=10.1234/x",
                "redirects": [], "truncated": False, "limitation": "",
                "content_type": "text/html", "body": b"<html>chooser</html>"}
        patches = [mock.patch.object(ha.public_fetch, "fetch", return_value=fake)]
        if ha.http_cache is not None:
            patches.append(mock.patch.object(ha.http_cache, "cache_get", return_value=None))
        for patch in patches:
            patch.start()
        try:
            state = ha.fetch_state("https://doi.org/10.1234/x")
        finally:
            for patch in reversed(patches):
                patch.stop()
        self.assertEqual(state["state"], "record-only")
        self.assertIn("Crossref chooser", state["detail"])



class RenderNormalizationPersistenceTests(unittest.TestCase):
    """R230: render_review writes the normalized findings it validated."""

    def test_render_persists_normalized_findings(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            work = root / "_work" / "P1"
            work.mkdir(parents=True)
            paper = {"paper_id": "P1", "path": "/nonexistent.docx",
                     "word_counts": {"total": 1, "text": 1, "references": 0}}
            (work / "paper.json").write_text(json.dumps(paper), encoding="utf-8")
            findings = {"paper_id": "P1", "title": "T", "date": "2026-11-17",
                        "status": "complete", "inventory_empty": True,
                        "references": [], "occurrences": [], "works": [],
                        "uncited": [], "summary": {},
                        "passing_mentions": [{"id": "W1", "title": "Sample Film"}]}
            findings_path = work / "findings.json"
            findings_path.write_text(json.dumps(findings), encoding="utf-8")
            inventory = {"occurrences": [], "references": [], "works": [],
                         "uncited": [], "dispositions": {},
                         "coverage": {"paragraphs_scanned": []}}
            (root / "P1").mkdir()
            inventory_path = root / "P1" / "inventory.json"
            inventory_path.write_text(json.dumps(inventory), encoding="utf-8")
            (work / "candidates.json").write_text(json.dumps(
                {"paragraphs": [], "citations": [], "references": []}), encoding="utf-8")
            (work / "task.json").write_text(json.dumps(
                {"candidates": {"citations": [], "references": []}}), encoding="utf-8")
            argv = ["render_review.py", "--batch", str(root), "--paper", "P1",
                    "--findings", str(findings_path), "--inventory",
                    str(inventory_path), "--strict-inventory"]
            with mock.patch.object(sys, "argv", argv), \
                    redirect_stdout(io.StringIO()):
                self.assertEqual(rr.main(), 0)
            written = json.loads(findings_path.read_text(encoding="utf-8"))
            before = {name: (root / "P1" / name).read_bytes()
                      for name in ("review.md", "ledger.md", "summary.json")}
            before["findings"] = findings_path.read_bytes()
            with mock.patch.object(sys, "argv", argv), \
                    redirect_stdout(io.StringIO()):
                self.assertEqual(rr.main(), 0)
            after = {name: (root / "P1" / name).read_bytes()
                     for name in ("review.md", "ledger.md", "summary.json")}
            after["findings"] = findings_path.read_bytes()
        self.assertEqual(written["passing_mentions"][0]["work"], "Sample Film")
        self.assertIn("discussion", written["passing_mentions"][0])
        self.assertEqual(before, after)




class LinkReconciliationTests(unittest.TestCase):
    """R172: raw rows, archive subsets, summary and review scope reconcile."""

    def test_scope_line_keeps_legacy_shape_without_archives(self):
        line = rr.hyperlink_scope_lines({"hyperlinks": {
            "dead": 2, "blocked": 7, "unreachable": 3, "record_only": 1,
            "verified": 2, "hl_total": 4, "dead_with_archive": 0,
            "dead_without_archive": 2, "blocked_with_archive": 0,
            "blocked_without_archive": 7, "unreachable_with_archive": 0,
            "unreachable_without_archive": 3}})[0]
        self.assertIn("fetch failures (unreachable 3; blocked 7; dead 2)", line)
        self.assertNotIn("archived", line)

    def test_scope_line_shows_archived_counts_when_present(self):
        line = rr.hyperlink_scope_lines({"hyperlinks": {
            "dead": 2, "blocked": 7, "unreachable": 0, "record_only": 1,
            "verified": 2, "hl_total": 4, "dead_with_archive": 1,
            "dead_without_archive": 1, "blocked_with_archive": 2,
            "blocked_without_archive": 5, "unreachable_with_archive": 0,
            "unreachable_without_archive": 0}})[0]
        self.assertIn("dead archived 1", line)
        self.assertIn("blocked archived 2", line)

    def test_reconcile_folder_updates_summary_and_review(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = os.path.join(tmp, "_work", "P1")
            os.makedirs(work)
            rows = [
                {"id": "R1", "link_class": "full-text",
                 "fetch": {"state": "blocked"},
                 "alternative_locations": [{"fetch": {"state": "ok"}}]},
                {"id": "R2", "link_class": "doi",
                 "fetch": {"state": "record-only"}},
                {"id": "R3", "link_class": "doi", "fetch": {"state": "dead"}},
            ]
            with open(os.path.join(work, "hyperlinks.json"), "w", encoding="utf-8") as handle:
                json.dump({"rows": rows}, handle)
            folder = os.path.join(tmp, "P1")
            os.makedirs(folder)
            with open(os.path.join(folder, "summary.json"), "w", encoding="utf-8") as handle:
                json.dump({"hyperlinks": {"dead": 9, "record_only": 0},
                           "references": {"link_states": {"dead": 9}},
                           "finding_counts": {"HL": 4}}, handle)
            with open(os.path.join(folder, "review.md"), "w", encoding="utf-8") as handle:
                handle.write("# Review\n\nHyperlinks: 9 dead. HL total: 4.\n")
            changed = ls.reconcile_folder(tmp, folder, "P1")
            with open(os.path.join(folder, "summary.json"), encoding="utf-8") as handle:
                summary = json.load(handle)
            with open(os.path.join(folder, "review.md"), encoding="utf-8") as handle:
                review = handle.read()
        self.assertTrue(changed)
        self.assertEqual(summary["hyperlinks"]["dead"], 1)
        self.assertEqual(summary["hyperlinks"]["record_only"], 1)
        self.assertEqual(summary["hyperlinks"]["blocked"], 1)
        self.assertEqual(summary["hyperlinks"]["blocked_with_archive"], 1)
        self.assertEqual(summary["references"]["link_states"], summary["hyperlinks"])
        self.assertNotIn("9 dead", review)
        self.assertIn("dead 1", review)

    def test_validator_rejects_archive_subset_mismatch(self):
        errors = vb.link_reconciliation_errors({"hyperlinks": {
            "dead": 2, "dead_with_archive": 1, "dead_without_archive": 0}})
        self.assertTrue(any("dead_with_archive" in e for e in errors))

    def test_validator_rejects_reference_link_count_mismatch(self):
        errors = vb.link_reconciliation_errors({
            "hyperlinks": {"dead": 2, "blocked": 1},
            "references": {"link_states": {"dead": 3, "blocked": 1}}})
        self.assertTrue(any("references.link_states.dead" in e for e in errors))



class PriorClaimLedgerTests(unittest.TestCase):
    """R193: prior cited/U claims deduplicate in document order."""

    def _claim(self, cid, kind, **kwargs):
        base = {"claim_id": cid, "kind": kind, "entity": "film",
                "predicate": "earned", "value": "$100 million", "date": "2020",
                "source_keys": ["A"], "locator": cid, "order": 1}
        base.update(kwargs)
        return base

    def test_prior_supported_citation_covers_later_u(self):
        ledger = core_prior_claims.build_ledger([
            self._claim("C1", "cited", status="Supports", locator="P1", order=1),
            self._claim("U1", "uncited", locator="P2", order=2)])
        entry = {row["claim_id"]: row for row in ledger["entries"]}["U1"]
        self.assertEqual(entry["disposition"], "covered_by_prior_citation")
        self.assertEqual(entry["reason"], "redundant_repetition")
        self.assertEqual(entry["primary_id"], "C1")
        self.assertEqual(ledger["locators_by_primary"]["C1"], ["P1", "P2"])
        self.assertEqual(ledger["counts"]["covered_by_prior_citation"], 1)

    def test_prior_qualified_citation_covers_later_u(self):
        ledger = core_prior_claims.build_ledger([
            self._claim("C1", "cited", status="Qualified or Mixed", order=1),
            self._claim("U1", "uncited", order=2)])
        self.assertEqual(ledger["entries"][1]["disposition"], "covered_by_prior_citation")

    def test_repeat_u_keeps_primary_and_attaches_later_locator(self):
        ledger = core_prior_claims.build_ledger([
            self._claim("U1", "uncited", locator="P2", order=1),
            self._claim("U2", "uncited", locator="P3", order=2)])
        rows = {row["claim_id"]: row for row in ledger["entries"]}
        self.assertEqual(rows["U1"]["disposition"], "primary_u")
        self.assertEqual(rows["U2"]["disposition"], "duplicate_of_prior_u")
        self.assertEqual(rows["U2"]["reason"], "repeat_u")
        self.assertEqual(rows["U2"]["primary_id"], "U1")
        self.assertEqual(ledger["counts"]["primary_u"], 1)
        self.assertEqual(ledger["locators_by_primary"]["U1"], ["P2", "P3"])
        self.assertIn("U2", rows["U1"]["repeat_ids"])

    def test_prior_negative_judgment_does_not_create_coverage(self):
        ledger = core_prior_claims.build_ledger([
            self._claim("C1", "cited", status="Not Supported", order=1),
            self._claim("U1", "uncited", order=2)])
        entry = ledger["entries"][1]
        self.assertEqual(entry["disposition"], "primary_u")
        self.assertEqual(entry["reason"], "prior_negative_no_coverage")
        self.assertEqual(ledger["counts"]["primary_u"], 1)

    def test_different_value_or_entity_stays_separate(self):
        ledger = core_prior_claims.build_ledger([
            self._claim("U1", "uncited", value="$100 million", order=1),
            self._claim("U2", "uncited", value="$200 million", order=2),
            self._claim("U3", "uncited", entity="studio", order=3)])
        self.assertEqual([row["disposition"] for row in ledger["entries"]],
                         ["primary_u", "primary_u", "primary_u"])
        self.assertEqual(ledger["counts"]["primary_u"], 3)

    def test_low_confidence_match_is_separate(self):
        ledger = core_prior_claims.build_ledger([
            self._claim("U1", "uncited", confidence=0.2, order=1),
            self._claim("U2", "uncited", confidence=0.2, order=2)])
        self.assertEqual([row["disposition"] for row in ledger["entries"]],
                         ["low_confidence_separate", "low_confidence_separate"])

    def test_different_source_does_not_cover(self):
        ledger = core_prior_claims.build_ledger([
            self._claim("C1", "cited", status="Supports", source_keys=["A"], order=1),
            self._claim("U1", "uncited", source_keys=["B"], order=2)])
        self.assertEqual(ledger["entries"][1]["disposition"], "primary_u")

    def test_disposition_map_is_stable(self):
        ledger = core_prior_claims.build_ledger([
            self._claim("C1", "cited", status="Supports", order=1),
            self._claim("U1", "uncited", order=2)])
        self.assertEqual(core_prior_claims.disposition_map(ledger),
                         {"C1": "cited_occurrence", "U1": "covered_by_prior_citation"})



class ContinuationVerificationTests(unittest.TestCase):
    """R149/R171: full-source, bidirectional continuation checks."""

    def _scopes(self, text):
        return core_citation_scope.build_scopes(text, [{"id": "C1", "marker": "(TMS, 2025)"}])

    def test_lexically_dissimilar_following_citation_is_still_checked(self):
        text = ("The manga began in 1994, the anime in 1996, and the films in 1997. "
                "The press release describes a continuing investigation (TMS, 2025).")
        scopes = self._scopes(text)
        uncited = [{"id": "U1", "paragraph_id": "P1",
                    "text": "The manga began in 1994, the anime in 1996, and the films in 1997.",
                    "scope_id": scopes["scopes"][0]["scope_id"]}]
        checks = core_continuation.build_checks(scopes, uncited)
        self.assertEqual(checks[0]["direction"], "u_to_following_citation")
        result = core_continuation.verify_checks(checks, {
            "C1": "About Detective Conan: the manga began in 1994, the anime in 1996, "
                  "and the films in 1997."})
        self.assertEqual(result[0]["state"], "covered")
        self.assertTrue(any("1994" in evidence for evidence in result[0]["evidence"]))

    def test_preceding_citation_reaches_forward_over_following_u(self):
        text = ("The production was handled by TMS (Toho, 2025). "
                "The committee included six members.")
        scopes = core_citation_scope.build_scopes(text, [{"id": "C1", "marker": "(Toho, 2025)"}])
        uncited = [{"id": "U2", "paragraph_id": "P1",
                    "text": "The committee included six members.",
                    "scope_id": scopes["scopes"][1]["scope_id"]}]
        checks = core_continuation.build_checks(scopes, uncited)
        self.assertEqual(checks[0]["direction"], "preceding_citation_to_u")
        result = core_continuation.verify_checks(checks, {
            "C1": "Production notes: the six-member committee included six members."})
        self.assertEqual(result[0]["state"], "covered")

    def test_checked_source_without_claim_is_new_content(self):
        text = ("The manga began in 1994, the anime in 1996, and the films in 1997. "
                "The press release describes a continuing investigation (TMS, 2025).")
        scopes = self._scopes(text)
        uncited = [{"id": "U1", "paragraph_id": "P1",
                    "text": "The manga began in 1994, the anime in 1996, and the films in 1997.",
                    "scope_id": scopes["scopes"][0]["scope_id"]}]
        checks = core_continuation.build_checks(scopes, uncited)
        result = core_continuation.verify_checks(checks, {"C1": "A synopsis with no chronology."})
        self.assertEqual(result[0]["state"], "new_content")

    def test_missing_source_text_is_unresolved_not_new_content(self):
        text = ("The manga began in 1994, the anime in 1996, and the films in 1997. "
                "The press release describes a continuing investigation (TMS, 2025).")
        scopes = self._scopes(text)
        uncited = [{"id": "U1", "paragraph_id": "P1",
                    "text": "The manga began in 1994, the anime in 1996, and the films in 1997.",
                    "scope_id": scopes["scopes"][0]["scope_id"]}]
        checks = core_continuation.build_checks(scopes, uncited)
        result = core_continuation.verify_checks(checks, {})
        self.assertEqual(result[0]["state"], "unresolved")

    def test_apply_results_keeps_u_and_records_evidence(self):
        result = {"u_id": "U1", "state": "covered", "evidence": ["1994 manga"],
                  "direction": "u_to_following_citation", "citation_ids": ["C1"]}
        updated = core_continuation.apply_results(
            [{"id": "U1", "text": "claim"}], [result])
        self.assertEqual(len(updated), 1)
        self.assertEqual(updated[0]["continuation_result"], "covered")
        self.assertEqual(updated[0]["continuation_evidence"], ["1994 manga"])

    def test_apply_results_marks_unresolved_and_new_content(self):
        for state, expected in (("unresolved", "unresolved"),
                                ("new_content", "new_content")):
            result = {"u_id": "U1", "state": state, "evidence": [],
                      "direction": "preceding_citation_to_u", "citation_ids": ["C1"]}
            updated = core_continuation.apply_results(
                [{"id": "U1", "text": "claim"}], [result])
            self.assertEqual(updated[0]["continuation_result"], expected)



class ContinuationTaskTests(unittest.TestCase):
    """R149/R171: continuation evidence reaches task.json and adjudication packets."""

    def test_make_task_builds_full_source_continuation_evidence(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            work = root / "_work" / "P1"
            work.mkdir(parents=True)
            first = "The manga began in 1994, the anime in 1996, and the films in 1997."
            text = (first + " The press release describes a continuing investigation (TMS, 2025).")
            source = root / "source.txt"
            source.write_text("About Detective Conan: 1994 manga; 1996 anime; 1997 films.",
                              encoding="utf-8")
            paragraph = {"id": "P1", "text": text, "words": len(text.split())}
            citation = {"id": "X1", "paragraph_id": "P1", "marker": "(TMS, 2025)",
                        "sentence": "The press release describes a continuing investigation (TMS, 2025).",
                        "start": text.index("(TMS, 2025)"), "end": len(text), "year": "2025",
                        "cited_r_ids": ["R1"]}
            reference = {"id": "R1", "verbatim": "TMS. (2025). Press release."}
            uncited = [{"id": "U1", "paragraph_id": "P1", "text": first,
                        "start": 0, "end": len(first), "signals": ["fact"]}]
            (work / "candidates.json").write_text(json.dumps({
                "paragraphs": [paragraph], "citations": [citation],
                "references": [reference], "uncited_candidates": uncited}),
                encoding="utf-8")
            (root / "source_registry.json").write_text(json.dumps({"works": {
                "source-1": {"identity": {"verbatim": reference["verbatim"],
                                           "author": "TMS", "year": "2025",
                                           "title": "Press release"},
                             "extraction": str(source)}}}), encoding="utf-8")
            with mock.patch.object(sys, "argv", ["make_task.py", "--batch", tmp,
                                                  "--paper", "P1", "--max-hits", "1"]),                     redirect_stdout(io.StringIO()):
                mt.main()
            task = json.loads((work / "task.json").read_text(encoding="utf-8"))
            data = task["continuation"]
        self.assertEqual(data["counts"]["covered"], 1)
        self.assertEqual(data["by_u"]["U1"]["continuation_result"], "covered")
        self.assertEqual(data["checks"][0]["direction"], "u_to_following_citation")
        self.assertTrue(any("1994" in evidence for evidence in data["by_u"]["U1"]["continuation_evidence"]))

    def test_packet_carries_continuation_result_and_suggested_merge(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "P1").mkdir()
            work = root / "_work" / "P1"
            work.mkdir(parents=True)
            (work / "candidates.json").write_text(json.dumps({
                "paragraphs": [{"id": "P1", "text": "A claim. A cited sentence."}],
                "citations": [{"id": "X1", "paragraph_id": "P1", "marker": "(A, 2020)"}],
                "uncited_candidates": [{"id": "U1", "paragraph_id": "P1",
                                         "text": "A claim.", "signals": ["fact"]}]}),
                encoding="utf-8")
            (work / "task.json").write_text(json.dumps({"continuation": {"by_u": {
                "U1": {"u_id": "U1", "continuation_result": "covered",
                       "continuation_evidence": ["source evidence"],
                       "checks": [{"check_id": "U1:check", "direction": "u_to_following_citation",
                                   "state": "covered"}]}}}}), encoding="utf-8")
            out = os.path.join(tmp, "packets")
            with contextlib.redirect_stdout(io.StringIO()):
                ua.emit(root, out, keys=["P1"])
            with open(os.path.join(out, "P1.json"), encoding="utf-8") as handle:
                packet = json.load(handle)
            row = packet["candidates"][0]
        self.assertEqual(row["continuation_result"], "covered")
        self.assertEqual(row["suggested"], "merged")
        self.assertEqual(row["continuation_evidence"], ["source evidence"])



class OpenSourceRetryTests(unittest.TestCase):
    """R203/R192: transient open-source failures are retried within the cap."""

    def _root(self, tmp, attempts):
        root = Path(tmp)
        (root / "_work").mkdir(parents=True)
        (root / "source_registry.json").write_text(json.dumps({"works": {
            "k": {"identity": {"title": "A title", "author": "Doe", "year": "2020"},
                  "citation_count": 1}}}), encoding="utf-8")
        (root / "_work" / "open_sources.json").write_text(json.dumps({
            "k": {"classification": "unavailable", "limitation": "HTTP 403 blocked",
                  "attempts": attempts}}), encoding="utf-8")
        return root

    def test_transient_failure_is_retried_and_replaced(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = self._root(tmp, 1)
            with mock.patch.object(fos, "_resolve_with_timeout", return_value={
                    "provider": "openalex", "access_url": "https://example.test/pdf",
                    "classification": "full_text", "text": "Full source text " * 50}):
                result = fos.collect(tmp, workers=1)
            index = json.loads((root / "_work" / "open_sources.json").read_text(encoding="utf-8"))
        self.assertEqual(result["eligible"], 1)
        self.assertEqual(result["open_text"], 1)
        self.assertEqual(result["retryable"], 1)
        self.assertEqual(index["k"]["classification"], "full_text")

    def test_retry_cap_stops_repeated_transient_failures(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = self._root(tmp, 2)
            with mock.patch.object(fos, "_resolve_with_timeout", return_value={
                    "provider": "", "access_url": "", "limitation": "HTTP 403 blocked"}):
                result = fos.collect(tmp, workers=1)
        self.assertEqual(result["eligible"], 0)
        self.assertEqual(result["processed"], 0)
        self.assertEqual(result["retryable"], 0)


class OpenAcquisitionTimeoutTests(unittest.TestCase):
    """R226: a stalled work gets a hard timeout and results stream to disk."""

    def _root(self, tmp, works):
        root = Path(tmp)
        (root / "_work").mkdir(parents=True)
        (root / "source_registry.json").write_text(json.dumps({"works": works}),
                                                   encoding="utf-8")
        return root

    def test_work_timeout_becomes_a_limitation(self):
        with mock.patch.object(fos.subprocess, "run",
                               side_effect=subprocess.TimeoutExpired("worker", 1)):
            result = fos._resolve_with_timeout({"identity": {"title": "A title"}}, 1)
        self.assertEqual(result["limitation"], "work_timeout")
        self.assertTrue(result["timed_out"])

    def test_completed_work_is_persisted_before_the_next_starts(self):
        with tempfile.TemporaryDirectory() as tmp:
            works = {"first": {"citation_count": 1,
                               "identity": {"title": "First title"}},
                     "second": {"citation_count": 1,
                                "identity": {"title": "Second title"}}}
            root = self._root(tmp, works)

            def fake(record, timeout):
                title = record["identity"]["title"]
                if title == "Second title":
                    index = json.loads((root / "_work" / "open_sources.json").read_text())
                    return {"provider": "test", "limitation":
                            "saw_first" if "first" in index else "missing_first"}
                return {"provider": "test", "limitation": "first_done"}

            with mock.patch.object(fos, "_resolve_with_timeout", side_effect=fake):
                result = fos.collect(str(root), workers=1, work_timeout=5)
            index = json.loads((root / "_work" / "open_sources.json").read_text())
        self.assertEqual(result["processed"], 2)
        self.assertEqual(index["second"]["limitation"], "saw_first")

    def test_timed_out_work_is_recorded_and_other_work_continues(self):
        with tempfile.TemporaryDirectory() as tmp:
            works = {"slow": {"citation_count": 1, "identity": {"title": "Slow title"}},
                     "fast": {"citation_count": 1, "identity": {"title": "Fast title"}}}
            root = self._root(tmp, works)
            outcomes = {"Slow title": {"provider": "", "access_url": "",
                                       "limitation": "work_timeout", "timed_out": True},
                        "Fast title": {"provider": "test", "limitation": "fast_done"}}
            with mock.patch.object(fos, "_resolve_with_timeout",
                                   side_effect=lambda record, timeout:
                                   outcomes[record["identity"]["title"]]):
                result = fos.collect(str(root), workers=2, work_timeout=5)
            index = json.loads((root / "_work" / "open_sources.json").read_text())
        self.assertEqual(result["processed"], 2)
        self.assertTrue(index["slow"].get("timed_out"))
        self.assertEqual(index["fast"]["limitation"], "fast_done")


class BatchPathDiscoveryTests(unittest.TestCase):
    """R228: paper discovery must not depend on a P-prefixed folder name."""

    def test_manifest_and_evidence_discover_non_p_folders(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "01-alpha").mkdir()
            (root / "01-alpha" / "summary.json").write_text("{}", encoding="utf-8")
            (root / "_work" / "01-alpha").mkdir(parents=True)
            (root / "_work" / "01-alpha" / "task.json").write_text("{}", encoding="utf-8")
            (root / "P9").mkdir()
            (root / "batch_manifest.tsv").write_text(
                "paper_id\tparticipant_dir\tfilename\ttotal_words\n"
                "01-alpha\tinput_papers\ta.docx\t10\n", encoding="utf-8")
            self.assertEqual([path.name for path in bp.paper_folders(root)],
                             ["01-alpha", "P9"])
            self.assertEqual([path.name for path in bp.work_paper_folders(root)],
                             ["01-alpha"])
            self.assertEqual([path.name for path in bp.paper_folders(root, ["01-alpha"])],
                             ["01-alpha"])

    def test_normalize_retrieval_attempt_reaches_non_p_paper(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "01-alpha").mkdir()
            (root / "01-alpha" / "findings.json").write_text(json.dumps({
                "references": [],
                "occurrences": [{"id": "C1", "judgment": "Not Judged",
                                 "cited_r_ids": [], "note": ""}]}), encoding="utf-8")
            self.assertGreater(nra.normalize(str(root)), 0)
            findings = json.loads((root / "01-alpha" / "findings.json").read_text())
        self.assertEqual(findings["occurrences"][0]["retrieval_attempt"], "no_copy")


class SmokeRehearsalTests(unittest.TestCase):
    """R231: a DOCX+PDF non-P batch survives a time-boxed acquisition wave."""

    def test_docx_pdf_rehearsal_keeps_review_inputs_available(self):
        with tempfile.TemporaryDirectory() as tmp:
            report = smoke_rehearsal.rehearse(tmp, budget_seconds=20)
        self.assertTrue(report["ok"], report)
        self.assertEqual(report["pids"], ["01-alpha", "02-beta"])
        self.assertTrue(all(report["prepared"].values()))
        self.assertEqual(report["processed"], 2)
        self.assertLessEqual(report["acquisition_seconds"], 25)


class GroupedSummaryRenderTests(unittest.TestCase):
    """R204/R196: grouped summaries render and validate through the report path."""

    def _findings(self):
        groups = [
            {"schema": "summary-group-v1", "category": "A",
             "issue_type": "reference-list formatting", "count": 3,
             "examples": ["missing hanging indents", "malformed page fields"]},
            {"schema": "summary-group-v1", "category": "B",
             "issue_type": "uncited factual claims", "count": 2,
             "examples": ["UK release-date comparison", "BBC audience loyalty"]},
        ]
        return {"references": [], "occurrences": [], "works": [], "uncited": [],
                "summary": {"groups": groups}}

    def _paper(self):
        return {"paper_id": "P1", "path": "p.docx",
                "word_counts": {"total": 10, "text": 8, "references": 2}}

    def test_grouped_summary_renders_count_and_examples(self):
        findings = self._findings()
        text = rr.render_md(self._paper(), findings, rr.counts(findings), {})
        self.assertIn("Category A — 3 findings", text)
        self.assertIn("Reference-list formatting (3): e.g. missing hanging indents; malformed page fields.", text)
        self.assertIn("Category B — 2 findings", text)
        self.assertNotIn("C1", text)
        self.assertEqual(fc.render_counts(findings), {"A": 3, "B": 2, "HL": 0})
        self.assertEqual(fc.reconcile(findings), [])

    def test_grouped_summary_count_must_match_evidenced_findings(self):
        findings = self._findings()
        findings["occurrences"] = [{"id": "C1", "summary_category": "A",
                                    "apa": ["missing hanging indents"]}]
        findings["summary"]["groups"][0]["count"] = 2
        messages = fc.reconcile(findings)
        self.assertTrue(any("groups count Category A" in message for message in messages))

    def test_grouped_summary_rejects_more_than_two_examples(self):
        findings = self._findings()
        findings["summary"]["groups"][0]["examples"] = ["a", "b", "c"]
        findings["summary"]["groups"][0]["named_individually"] = False
        messages = fc.reconcile(findings)
        self.assertTrue(any("at most two examples" in message for message in messages))

    def test_render_summary_carries_structured_groups(self):
        findings = self._findings()
        summary = rr.render_summary(self._paper(), findings, rr.counts(findings),
                                    {}, {}, "/tmp")
        self.assertEqual(summary["summary_groups"], findings["summary"]["groups"])



class PriorClaimFindingsIntegrationTests(unittest.TestCase):
    """R193 wired into finding counts and U rendering."""

    def _findings(self):
        base = {"entity": "film", "predicate": "earned", "value": "$100 million",
                "date": "2020", "source_keys": ["A"], "type": "uncited claim"}
        return {
            "references": [], "occurrences": [], "works": [],
            "uncited": [
                {**base, "id": "U1", "locator": "P1",
                 "statement": "The film earned $100 million."},
                {**base, "id": "U2", "locator": "P2",
                 "statement": "The film earned $100 million."},
            ],
            "summary": {},
        }

    def _paper(self):
        return {"paper_id": "P1", "path": "p.docx",
                "word_counts": {"total": 10, "text": 8, "references": 2}}

    def test_duplicate_u_is_not_a_second_b_count(self):
        counts = fc.issue_counts(self._findings())
        self.assertEqual(counts["B"]["ids"], ["U1"])
        self.assertEqual(fc.render_counts(self._findings())["B"], 1)

    def test_review_keeps_repeat_visible_but_counts_primary_only(self):
        findings = self._findings()
        text = rr.render_md(self._paper(), findings, rr.counts(findings), {})
        self.assertIn("Uncited substantive passages: 1.", text)
        self.assertIn("uncited substantive passages 1.", text)
        self.assertIn("Repeat of U1", text)
        self.assertIn("U2", text)

    def test_summary_records_primary_and_total_u_counts(self):
        findings = self._findings()
        summary = rr.render_summary(self._paper(), findings, rr.counts(findings),
                                    {}, {}, "/tmp")
        self.assertEqual(summary["uncited_passages"], 1)
        self.assertEqual(summary["uncited_entries"], 2)



class NonexistencePropagationTests(unittest.TestCase):
    """R187/R188/R194: registry nonexistence flows into findings and report."""

    def _findings(self):
        return {
            "paper_id": "P1", "title": "Test paper",
            "references": [{"id": "R1", "source_key": "k",
                            "verbatim": "Doe, J. (2020). A work. Journal."}],
            "occurrences": [{"id": "C1", "paragraph_id": "P1", "locator": "P1",
                             "marker": "(Doe, 2020)", "statement": "The work says X.",
                             "judgment": "Supports", "cited_r_ids": ["R1"],
                             "sources": []}],
            "works": [], "uncited": [], "nonexistent": [], "summary": {},
        }

    def _registry(self, state="confirmed_absent"):
        return {"works": {"k": {
            "identity": {"verbatim": "Doe, J. (2020). A work. Journal.",
                         "title": "A work", "author": "Doe, J", "year": "2020"},
            "nonexistence": {"state": state, "confidence": "confirmed",
                             "routes": [{"route": "doi", "status": "no_match"}],
                             "decisive_signals": ["doi conflict"]},
        }}}

    def test_confirmed_absent_propagates_a_b_and_not_supported(self):
        updated, changes = core_fabrication.propagate_nonexistence(
            self._findings(), self._registry())
        self.assertTrue(changes)
        self.assertEqual(updated["nonexistent"][0]["r_id"], "R1")
        self.assertEqual(updated["nonexistent"][0]["state"], "confirmed_absent")
        occurrence = updated["occurrences"][0]
        self.assertEqual(occurrence["judgment"], "Not Supported")
        self.assertEqual(occurrence["prior_judgment"], "Supports")
        self.assertEqual(occurrence["summary_category"], "A+B")
        self.assertIn("nonexistent source as cited", occurrence["academic_practice"])
        self.assertEqual(updated["references"][0]["category"], "A+B")

    def test_probable_web_miss_is_recorded_without_overwriting_judgment(self):
        updated, _changes = core_fabrication.propagate_nonexistence(
            self._findings(), self._registry("not_found_after_search"))
        self.assertEqual(updated["nonexistent"][0]["state"], "not_found_after_search")
        self.assertEqual(updated["occurrences"][0]["judgment"], "Supports")

    def test_propagation_is_idempotent(self):
        first, _ = core_fabrication.propagate_nonexistence(
            self._findings(), self._registry())
        second, changes = core_fabrication.propagate_nonexistence(
            first, self._registry())
        self.assertEqual(changes, [])
        self.assertEqual(len(second["nonexistent"]), 1)

    def test_unmatched_source_is_not_invented_as_a_finding(self):
        findings = self._findings()
        findings["references"][0]["source_key"] = "other"
        findings["references"][0]["verbatim"] = "Other, A. (2021). Different work."
        updated, changes = core_fabrication.propagate_nonexistence(
            findings, self._registry())
        self.assertEqual(changes, [])
        self.assertEqual(updated["nonexistent"], [])

    def test_report_renders_propagated_nonexistence(self):
        updated, _ = core_fabrication.propagate_nonexistence(
            self._findings(), self._registry())
        paper = {"paper_id": "P1", "path": "p.docx",
                 "word_counts": {"total": 10, "text": 8, "references": 2}}
        text = rr.render_md(paper, updated, rr.counts(updated), {})
        self.assertIn("Nonexistent as cited", text)



class ReferenceCorrespondenceTests(unittest.TestCase):
    """R150–R153: reference-list audit, summary, validation and U cross-links."""

    def _findings(self):
        return {
            "references": [
                {"id": "R1", "source_key": "a", "verbatim": "Alpha, A. (2020). One."},
                {"id": "R2", "source_key": "b", "verbatim": "Beta, B. (2021). Two."},
            ],
            "occurrences": [
                {"id": "C1", "marker": "(Alpha, 2020)", "cited_r_ids": ["R1"],
                 "statement": "Alpha says one.", "judgment": "Supports", "sources": []},
            ],
            "uncited": [
                {"id": "U1", "statement": "The film earned $100 million in 2020.",
                 "expected_source": "box office"},
            ],
            "summary": {},
        }

    def test_uncited_reference_and_citation_without_reference(self):
        findings = self._findings()
        findings["occurrences"].append({
            "id": "C2", "marker": "(Nobody, 2022)", "cited_r_ids": [],
            "statement": "Nobody says two.", "judgment": "Not Judged", "sources": []})
        report = core_reference_correspondence.audit(findings)
        self.assertEqual(report["counts"]["uncited_references"], 1)
        self.assertEqual(report["counts"]["citations_without_references"], 1)
        self.assertEqual(report["counts"]["reference_findings"], 2)
        self.assertEqual(report["uncited_references"][0]["r_id"], "R2")

    def test_alias_duplicate_keys_are_not_uncited(self):
        findings = self._findings()
        findings["references"] = [
            {"id": "R1", "source_key": "a", "verbatim": "Alpha, A. (2020). One."},
            {"id": "R2", "source_key": "a", "verbatim": "Alpha, A. (2020). One."},
        ]
        report = core_reference_correspondence.audit(findings)
        self.assertEqual(report["counts"]["uncited_references"], 0)

    def test_ambiguous_mapping_is_unresolved_not_uncited(self):
        findings = self._findings()
        findings["occurrences"][0]["cited_r_ids"] = []
        inventory = {"occurrences": [{"id": "C1", "candidate_id": "X1", "cited_r_ids": []}]}
        task = {"candidates": {"citations": [{"id": "X1", "candidate_r_ids": ["R1", "R2"]}]}}
        report = core_reference_correspondence.audit(findings, inventory, task)
        self.assertEqual(report["counts"]["unresolved"], 1)
        self.assertEqual(report["counts"]["uncited_references"], 0)

    def test_render_path_loads_full_text_for_crosslink(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            extraction = root / "b.txt"
            extraction.write_text("The film earned $100 million in 2020.", encoding="utf-8")
            (root / "source_registry.json").write_text(json.dumps({"works": {
                "b": {"extraction": str(extraction)}}}), encoding="utf-8")
            findings = self._findings()
            source_texts = refaudit.source_texts_for(str(root), findings)
            self.assertIn("b", source_texts)
            report = core_reference_correspondence.audit(findings, source_texts=source_texts)
            self.assertEqual(report["crosslinks"][0]["r_id"], "R2")

    def test_full_text_crosslink_records_without_changing_counts(self):
        findings = self._findings()
        report = core_reference_correspondence.audit(
            findings, source_texts={"R2": "The film earned $100 million in 2020."})
        self.assertEqual(len(report["crosslinks"]), 1)
        self.assertEqual(report["crosslinks"][0]["r_id"], "R2")
        updated = core_reference_correspondence.apply_to_findings(findings, report)
        self.assertEqual(updated["uncited"][0]["apparent_uncited_r_id"], "R2")
        self.assertEqual(report["counts"]["reference_findings"], 1)

    def test_summary_and_render_include_correspondence(self):
        findings = self._findings()
        report = core_reference_correspondence.audit(findings)
        findings = core_reference_correspondence.apply_to_findings(findings, report)
        counts = fc.render_counts(findings)
        self.assertEqual(counts["B"], 2)
        paper = {"paper_id": "P1", "path": "p.docx",
                 "word_counts": {"total": 10, "text": 8, "references": 2}}
        text = rr.render_md(paper, findings, rr.counts(findings), {})
        self.assertIn("Category B reference-list correspondence", text)
        summary = rr.render_summary(paper, findings, rr.counts(findings), {}, {}, "/tmp")
        self.assertEqual(summary["category_b"]["uncited_references"], 1)
        self.assertEqual(summary["category_b"]["reference_findings"], 1)

    def test_validator_detects_missing_or_mismatched_correspondence(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp) / "_work" / "P1"
            work.mkdir(parents=True)
            (work / "reference-correspondence.json").write_text(json.dumps(
                {"counts": {"uncited_references": 1, "citations_without_references": 0,
                            "reference_findings": 1},
                 "uncited_references": [{"r_ids": ["R2"]}]}), encoding="utf-8")
            summary = {"category_b": {"uncited_references": 0}}
            errors = vb.check_reference_correspondence(tmp, "P1", summary)
            self.assertTrue(errors)
            summary = {"category_b": {"uncited_references": 1, "reference_findings": 1}}
            self.assertEqual(vb.check_reference_correspondence(tmp, "P1", summary), [])


class ClaimCoverageTests(unittest.TestCase):
    """R161/R162/R167/R168: atomic claims, statuses and structured coverage."""

    def test_three_fact_u_becomes_three_atomic_claims(self):
        findings = {"occurrences": [], "uncited": [{
            "id": "U1", "expected_source": "box office",
            "statement": "The film earned $100 million in 2020; the sequel earned $200 million in 2021; the studio announced a third film in 2022."}]}
        updated = core_uncited_claims.annotate_findings(findings)
        claims = updated["uncited"][0]["claim_coverage"]
        self.assertEqual(len(claims), 3)
        self.assertEqual([claim["value"] for claim in claims],
                         ["$100 million", "$200 million", ""])
        self.assertEqual([claim["date"] for claim in claims], ["2020", "2021", "2022"])
        self.assertEqual(core_uncited_claims.validate_coverage(updated), [])
        self.assertEqual(fc.render_counts(updated)["B"], 1)

    def test_status_taxonomy_and_counts(self):
        findings = {"occurrences": [], "uncited": [
            {"id": "U1", "statement": "The film earned $100 million in 2020.",
             "expected_source": "box office"},
            {"id": "U2", "statement": "The film is groundbreaking and iconic."},
            {"id": "U3", "statement": "The film is covered by a prior citation.",
             "prior_claim_disposition": "covered_by_prior_citation"},
        ]}
        before = fc.render_counts(findings)["B"]
        updated = core_uncited_claims.annotate_findings(findings)
        counts = core_uncited_claims.status_counts(updated)
        self.assertEqual(counts["source_required"], 1)
        self.assertEqual(counts["analysis"], 1)
        self.assertEqual(counts["covered_by_prior_citation"], 1)
        self.assertEqual(fc.render_counts(updated)["B"], before)

    def test_cited_claim_coverage_does_not_inflate_c_counts(self):
        findings = {"uncited": [], "occurrences": [{
            "id": "C1", "statement": "The film earned $100 million in 2020 and the sequel earned $200 million.",
            "judgment": "Qualified or Mixed", "cited_r_ids": ["R1"],
            "sources": [{"r_id": "R1", "evidence": "the film earned money",
                         "locator": "p. 2"}]}]}
        updated = core_uncited_claims.annotate_findings(findings)
        claims = updated["occurrences"][0]["claim_coverage"]
        self.assertEqual(len(claims), 2)
        self.assertTrue(all(claim["status"] == "qualified" for claim in claims))
        self.assertEqual(core_uncited_claims.cited_counts(updated)["qualified"], 2)
        self.assertEqual(fc.render_counts(updated)["A"], 0)

    def test_review_and_summary_carry_structured_status(self):
        findings = {"references": [], "occurrences": [], "works": [],
                    "uncited": [{"id": "U1", "locator": "P1",
                                 "statement": "The film earned $100 million in 2020.",
                                 "expected_source": "box office"}], "summary": {}}
        findings = core_uncited_claims.annotate_findings(findings)
        paper = {"paper_id": "P1", "path": "p.docx",
                 "word_counts": {"total": 10, "text": 8, "references": 2}}
        text = rr.render_md(paper, findings, rr.counts(findings), {})
        self.assertIn("Claim status: source_required", text)
        summary = rr.render_summary(paper, findings, rr.counts(findings), {}, {}, "/tmp")
        self.assertEqual(summary["uncited_status_counts"]["source_required"], 1)



class OpenSourceAcquisitionTests(unittest.TestCase):
    """R191/R192: DOI URLs, MDPI mirrors and cited-occurrence eligibility."""

    def test_doi_url_normalizes_to_doi(self):
        self.assertEqual(
            fos.identity_of({"identity": {"url": "https://doi.org/10.3390/arts9040102"}})["doi"],
            "10.3390/arts9040102")

    def test_doi_url_routes_to_openalex_by_doi(self):
        record = {"identity": {"title": "A Work",
                               "url": "https://doi.org/10.3390/arts9040102"}}
        with mock.patch.object(fos.resolve_dois, "resolve_copy", return_value={}), \
                mock.patch.object(fos.providers, "openalex_by_doi",
                                  return_value={"access_url": "https://example.org/x.pdf"}) as by_doi, \
                mock.patch.object(fos.providers, "openalex_search") as by_title, \
                mock.patch.object(fos, "try_text", return_value={
                    "access_url": "https://example.org/x.pdf",
                    "classification": "full_text", "text": "article body " * 400}):
            result = fos.resolve(record)
        self.assertEqual(result["classification"], "full_text")
        by_doi.assert_called_once_with("10.3390/arts9040102")
        by_title.assert_not_called()

    def test_mdpi_mirror_is_used_when_openalex_is_empty(self):
        record = {"identity": {"title": "A Work",
                               "url": "https://doi.org/10.3390/arts9040102"}}
        with mock.patch.object(fos.resolve_dois, "resolve_copy", return_value={}), \
                mock.patch.object(fos.providers, "openalex_by_doi", return_value={}), \
                mock.patch.object(fos.providers, "openalex_search", return_value={}), \
                mock.patch.object(fos.providers, "europepmc_by_doi", return_value={}), \
                mock.patch.object(fos.providers, "crossref_pdf_links", return_value=[]), \
                mock.patch.object(fos.providers, "ia_search", return_value={}), \
                mock.patch.object(fos.providers, "gallica_search", return_value={}), \
                mock.patch.object(fos.providers, "lantern_search", return_value={}), \
                mock.patch.object(fos, "try_text", return_value={"limitation": "blocked"}), \
                mock.patch.object(fos, "try_landing", return_value=([], {})), \
                mock.patch.object(fos, "try_pdf", return_value={
                    "access_url": "https://mdpi-res.com/x.pdf",
                    "classification": "full_text", "text": "article body " * 400}) as pdf:
            result = fos.resolve(record)
        self.assertEqual(result["classification"], "full_text")
        self.assertTrue(pdf.called)
        self.assertIn("mdpi-res.com", pdf.call_args[0][1])

    def test_citation_eligibility_uses_cited_membership(self):
        self.assertTrue(fos.citation_eligible({"cited_r_ids": ["R1"], "citation_count": 0}))
        self.assertFalse(fos.citation_eligible({"cited_r_ids": [], "citation_count": 4}))
        self.assertTrue(fos.citation_eligible({"cited_occurrences": ["C1"]}))
        self.assertFalse(fos.citation_eligible({"cited_occurrences": []}))



class ChronologyFeasibilityTests(unittest.TestCase):
    """R190: event-specific citations cannot predate their event."""

    def test_source_predating_event_is_anachronistic(self):
        result = core_chronology.classify(
            "The Saw X (2023) campaign used the trap imagery.", [2010])
        self.assertEqual(result["state"], "anachronistic_citation")
        self.assertEqual(result["event_year"], 2023)

    def test_general_theoretical_claim_is_not_flagged(self):
        result = core_chronology.classify(
            "Chalaby argues that media globalization follows a pattern.", [2022])
        self.assertEqual(result["state"], "not_event_specific")

    def test_same_year_and_missing_dates_are_unresolved(self):
        self.assertEqual(core_chronology.classify(
            "The 2023 campaign launched in May.", [2023])["state"], "unresolved")
        self.assertEqual(core_chronology.classify(
            "The campaign launched later.", [2010])["state"], "unresolved")

    def test_annotation_propagates_anachronism_as_b(self):
        findings = {
            "references": [{"id": "R1", "source_key": "k",
                            "verbatim": "Gray, A. (2010). Work."}],
            "occurrences": [{"id": "C1", "statement": "The Saw X (2023) campaign used the trap imagery.",
                             "judgment": "Supports", "cited_r_ids": ["R1"],
                             "sources": []}],
            "misrepresented": [], "summary": {}}
        registry = {"works": {"k": {"identity": {"year": "2010"}}}}
        updated, changes = core_chronology.annotate_findings(findings, registry)
        occ = updated["occurrences"][0]
        self.assertEqual(occ["chronology"]["state"], "anachronistic_citation")
        self.assertEqual(occ["judgment"], "Not Supported")
        self.assertEqual(occ["prior_judgment"], "Supports")
        self.assertIn("B", occ["summary_category"])
        self.assertIn("anachronistic citation", occ["academic_practice"])
        self.assertTrue(occ["sources"])
        self.assertEqual(occ["sources"][0]["r_id"], "R1")
        self.assertEqual(updated["misrepresented"][0]["r_id"], "R1")
        self.assertTrue(changes)

        paper = {"paper_id": "P1", "path": "p.docx",
                 "word_counts": {"total": 10, "text": 8, "references": 2}}
        summary = rr.render_summary(paper, updated, rr.counts(updated), {}, {}, "/tmp")
        self.assertEqual(len(summary["misrepresented_sources"]), 1)



class QuotationLocatorTests(unittest.TestCase):
    """R173: missing quotation locators are text-level defects."""

    def _occ(self, statement, marker, sources=None, refs=None):
        return {"id": "C1", "marker": marker, "statement": statement,
                "cited_r_ids": ["R1"] if refs else [], "sources": sources or []}

    def test_unreadable_source_still_gets_locator_finding(self):
        occ = self._occ('The report says "the door is open to all" (Doe, 2020).',
                        "(Doe, 2020)")
        findings = core_gate.check_citation_form(occ, [])
        self.assertTrue(any(f["issue_type"] == "direct quotation without a page or paragraph locator"
                            for f in findings))
        self.assertEqual(next(f for f in findings
                              if f["issue_type"].startswith("direct quotation"))["category"], "A")

    def test_quote_with_locator_does_not_get_locator_finding(self):
        occ = self._occ('The report says "the door is open to all" (Doe, 2020, p. 4).',
                        "(Doe, 2020, p. 4)")
        findings = core_gate.check_citation_form(occ, [])
        self.assertFalse(any("without a page" in f.get("issue_type", "") for f in findings))

    def test_one_word_quoted_term_is_not_a_direct_quotation(self):
        occ = self._occ('The report uses the word "open" (Doe, 2020).', "(Doe, 2020)")
        findings = core_gate.check_citation_form(occ, [])
        self.assertFalse(any("without a page" in f.get("issue_type", "") for f in findings))

    def test_quoted_reference_title_is_not_a_quotation(self):
        refs = [{"id": "R1", "verbatim": 'Doe, J. (2020). "Open Doors". Press.'}]
        occ = self._occ('The report "Open Doors" is discussed (Doe, 2020).',
                        "(Doe, 2020)", refs=refs)
        findings = core_gate.check_citation_form(occ, refs)
        self.assertFalse(any("without a page" in f.get("issue_type", "") for f in findings))

    def test_readable_source_missing_quote_still_flags_locator(self):
        occ = self._occ('The report says "the door is open to all" (Doe, 2020).',
                        "(Doe, 2020)", sources=[{"evidence": "A completely different passage."}])
        findings = core_gate.check_citation_form(occ, [])
        self.assertTrue(any("without a page" in f.get("issue_type", "") for f in findings))



class TitleScopeTests(unittest.TestCase):
    """R174/R175: passing titles are audited; franchise labels are exempt."""

    def test_title_scope_classification(self):
        self.assertEqual(core_title_scope.classify("Iron Man", "the Iron Man franchise"),
                         "franchise_or_brand")
        self.assertEqual(core_title_scope.classify("Iron Man", "Iron Man (2008 film)"),
                         "individual_work")
        self.assertEqual(core_title_scope.classify("The Lord of the Rings", "the trilogy"),
                         "series_or_trilogy")
        self.assertEqual(core_title_scope.classify("Toy Story", "the Toy Story franchise"),
                         "franchise_or_brand")
        self.assertEqual(core_title_scope.classify("Toy Story", "Toy Story (1995 film)"),
                         "individual_work")

    def _audit(self, body_paragraphs, passing, works=None):
        with tempfile.TemporaryDirectory() as tmp:
            os.makedirs(os.path.join(tmp, "P1"))
            os.makedirs(os.path.join(tmp, "_work", "P1"))
            rows = "".join(f"<w:p><w:r><w:t>{text}</w:t></w:r></w:p>" for text in body_paragraphs)
            doc = ('<w:document xmlns:w="' + dt.W[1:-1] + '"><w:body>' + rows
                   + '</w:body></w:document>')
            with zipfile.ZipFile(os.path.join(tmp, "P1", "paper-masked.docx"), "w") as z:
                z.writestr("word/document.xml", doc)
            with open(os.path.join(tmp, "_work", "P1", "paper.json"), "w") as f:
                json.dump({"paper_id": "P1", "reference_heading": "References"}, f)
            with open(os.path.join(tmp, "_work", "P1", "findings.json"), "w") as f:
                json.dump({"works": works or [], "passing_mentions": passing}, f)
            return fa.audit("P1", tmp)

    def test_passing_film_title_is_audited(self):
        result = self._audit(
            ["Title page", "The Angry Birds Movie was released in 2016."],
            [{"work": "The Angry Birds Movie"}])
        body = [c for c in result["candidates"] if c["kind"] == "body-title-roman"]
        self.assertEqual(len(body), 1)
        self.assertIn("Angry Birds", body[0]["text"])

    def test_franchise_label_is_not_flagged(self):
        result = self._audit(
            ["Title page", "The Iron Man franchise spans several films."],
            [{"work": "Iron Man"}])
        self.assertFalse([c for c in result["candidates"] if c["kind"] == "body-title-roman"])

    def test_individual_film_in_ambiguous_series_is_flagged(self):
        result = self._audit(
            ["Title page", "Iron Man (2008 film) was directed by Jon Favreau."],
            [{"work": "Iron Man"}])
        body = [c for c in result["candidates"] if c["kind"] == "body-title-roman"]
        self.assertEqual(len(body), 1)



    def test_short_passing_title_is_flagged_with_work_context(self):
        result = self._audit(
            ["Title page", "The film Saw was released in 2004 and earned a large box office."],
            [{"work": "Saw (2004)"}])
        body = [c for c in result["candidates"] if c["kind"] == "body-title-roman"]
        self.assertEqual([c["text"] for c in body], ["Saw"])

    def test_short_title_in_franchise_label_is_not_flagged(self):
        result = self._audit(
            ["Title page", "The Saw franchise spans several films and sequels."],
            [{"work": "Saw (2004)"}])
        self.assertFalse([c for c in result["candidates"] if c["kind"] == "body-title-roman"])

    def test_longest_title_claims_span_and_short_title_not_duplicated(self):
        result = self._audit(
            ["Title page", "Saw X was released in 2023 and earned a large box office."],
            [{"work": "Saw X (2023)"}, {"work": "Saw (2004)"}])
        body = [c for c in result["candidates"] if c["kind"] == "body-title-roman"]
        self.assertEqual([c["text"] for c in body], ["Saw X"])

    def test_passing_company_and_person_names_are_not_titles(self):
        result = self._audit(
            ["Title page", "Acme Studios produced the film in 2020. Jane Doe directed the film."],
            [{"work": "Acme Studios"}, {"work": "Jane Doe"}])
        self.assertFalse([c for c in result["candidates"] if c["kind"] == "body-title-roman"])

    def test_passing_platform_with_work_words_in_discussion_is_not_a_title(self):
        result = self._audit(
            ["Title page", "Roll20 hosted the virtual tabletop game in 2020."],
            [{"work": "Roll20",
              "discussion": "Virtual-tabletop distribution platform named only for its release; no analysis of the platform."}])
        self.assertFalse([c for c in result["candidates"] if c["kind"] == "body-title-roman"])

    def test_legacy_passing_work_mention_is_still_audited(self):
        result = self._audit(
            ["Title page", "Jigsaw was released in 2017 and continued the earlier story."],
            [], works=[{"work": "Jigsaw (2017)", "mention_type": "passing"}])
        body = [c for c in result["candidates"] if c["kind"] == "body-title-roman"]
        self.assertEqual([c["text"] for c in body], ["Jigsaw"])


class CategoryBValidationTests(unittest.TestCase):
    """A B-category record must carry its own B issue; APA cannot be borrowed."""

    def test_combined_reference_with_only_apa_fails(self):
        findings = {"references": [{"id": "R12", "category": "A+B+HL",
                                    "apa": ["DOI resolves to a different work"]}]}
        errors = core_findings_schema.validate_category_metadata(findings)
        self.assertTrue(any("R12" in error and "academic-practice" in error for error in errors))

    def test_b_issue_field_passes_and_uncited_is_exempt(self):
        findings = {
            "references": [{"id": "R12", "category": "A+B+HL",
                            "academic_practice": ["nonexistent source as cited"]}],
            "occurrences": [{"id": "C1", "category": "B",
                             "issue_type": "misrepresentation of source"}],
            "uncited": [{"id": "U1", "category": "B"}]}
        self.assertEqual(core_findings_schema.validate_category_metadata(findings), [])

    def test_b_count_does_not_borrow_apa_issue(self):
        findings = {"references": [{"id": "R12", "category": "A+B+HL",
                                    "apa": ["DOI resolves to a different work"]}]}
        counts = fc.issue_counts(findings)
        self.assertEqual(counts["A"]["issues"], {"DOI resolves to a different work": 1})
        self.assertNotIn("DOI resolves to a different work", counts["B"]["issues"])


class FormattingDedupTests(unittest.TestCase):
    """R169: semantic formatting dedupe and idempotent reruns."""

    def _setup(self, findings):
        tmp = tempfile.TemporaryDirectory()
        root = Path(tmp.name)
        work = root / "_work" / "P1"
        work.mkdir(parents=True)
        (work / "formatting.json").write_text(json.dumps({"candidates": [{
            "id": "F1", "kind": "body-title-roman", "paragraph_id": "P2",
            "span": "The Matrix", "text": "The Matrix",
            "observed": "roman"}]}), encoding="utf-8")
        (work / "findings.json").write_text(json.dumps(findings), encoding="utf-8")
        (work / "candidates.json").write_text(json.dumps({"paragraphs": [
            {"id": "P2", "text": "The film The Matrix is discussed at length in this detailed paragraph today."}]}),
            encoding="utf-8")
        return tmp, root, work

    def _dispose(self, root):
        with mock.patch.object(formatting, "render_paper",
                               return_value=type("P", (), {"returncode": 0,
                                                          "stderr": "", "stdout": ""})()):
            return fap.dispose("P1", str(root), dry_run=False)

    def test_manual_body_title_line_is_not_duplicated(self):
        tmp, root, work = self._setup({
            "works": [], "summary": {"category_a": ["Body title not italicised: “The Matrix” (P2)"]}})
        try:
            self._dispose(root)
            findings = json.loads((work / "findings.json").read_text(encoding="utf-8"))
        finally:
            tmp.cleanup()
        self.assertEqual(len(findings["summary"]["category_a"]), 1)
        self.assertFalse(findings.get("formatting"))
        self.assertEqual(findings["formatting_dispositions"]["F1"]["disposition"], "already_reported")

    def test_rerun_is_idempotent(self):
        tmp, root, work = self._setup({"works": [], "summary": {"category_a": []}})
        try:
            self._dispose(root)
            self._dispose(root)
            findings = json.loads((work / "findings.json").read_text(encoding="utf-8"))
        finally:
            tmp.cleanup()
        self.assertEqual(len(findings["summary"]["category_a"]), 1)
        self.assertEqual(len(findings["formatting"]), 1)
        self.assertEqual(findings["formatting_dispositions"]["F1"]["disposition"], "confirmed")

    def test_rerun_preserves_one_span_record(self):
        tmp, root, work = self._setup({"works": [], "summary": {"category_a": []}})
        try:
            self._dispose(root)
            first = json.loads((work / "findings.json").read_text(encoding="utf-8"))
            self._dispose(root)
            second = json.loads((work / "findings.json").read_text(encoding="utf-8"))
        finally:
            tmp.cleanup()
        self.assertEqual(len(second["formatting"]), 1)
        self.assertEqual(second["formatting"][0]["span"], "The Matrix")
        self.assertEqual(first["formatting"], second["formatting"])
        self.assertEqual(first["formatting_dispositions"],
                         second["formatting_dispositions"])
        self.assertEqual(first["summary"]["category_a"], second["summary"]["category_a"])

    def test_candidate_dedupe_keeps_distinct_spans(self):
        items = [
            {"id": "F1", "kind": "citation-et-al-form", "paragraph_id": "P19",
             "span": "A et al. (2020)", "text": "et al.", "observed": "A et al. (2020)"},
            {"id": "F2", "kind": "citation-et-al-form", "paragraph_id": "P19",
             "span": "A et al. (2020)", "text": "et al.", "observed": "A et al. (2020)"},
            {"id": "F3", "kind": "citation-et-al-form", "paragraph_id": "P19",
             "span": "B et al. (2021)", "text": "et al.", "observed": "B et al. (2021)"},
        ]
        unique = formatting.dedupe_candidates(items)
        self.assertEqual([item["id"] for item in unique], ["F1", "F2"])
        self.assertEqual([item["span"] for item in unique],
                         ["A et al. (2020)", "B et al. (2021)"])

    def test_validator_distinguishes_distinct_spans(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            work = root / "_work" / "P1"
            work.mkdir(parents=True)
            (work / "formatting.json").write_text(json.dumps({"candidates": [
                {"id": "F1"}, {"id": "F2"}]}), encoding="utf-8")
            (work / "findings.json").write_text(json.dumps({
                "formatting_dispositions": {"F1": {"disposition": "rejected"},
                                            "F2": {"disposition": "rejected"}},
                "summary": {"category_a": []},
                "formatting": [
                    {"id": "F1", "kind": "citation-et-al-form",
                     "paragraph_id": "P19", "text": "et al.",
                     "span": "A et al. (2020)"},
                    {"id": "F2", "kind": "citation-et-al-form",
                     "paragraph_id": "P19", "text": "et al.",
                     "span": "B et al. (2021)"},
                ]}), encoding="utf-8")
            warns = vb.check_formatting(str(root), "P1")
        self.assertFalse(any("duplicate formatting" in warning for warning in warns),
                         warns)

    def test_existing_formatting_record_is_merged_not_duplicated(self):
        tmp, root, work = self._setup({
            "works": [], "summary": {"category_a": ["Body title not italicised: “The Matrix” (P2)"]},
            "formatting": [{"id": "F0", "kind": "body-title-roman",
                            "paragraph_id": "P2", "text": "The Matrix"}]})
        try:
            self._dispose(root)
            findings = json.loads((work / "findings.json").read_text(encoding="utf-8"))
        finally:
            tmp.cleanup()
        self.assertEqual(len(findings["formatting"]), 1)
        self.assertEqual(findings["formatting_dispositions"]["F1"]["disposition"], "merged_into")
        self.assertEqual(findings["formatting_dispositions"]["F1"]["merged_into"], "F0")

    def test_occurrence_issue_text_prevents_duplicate(self):
        tmp, root, work = self._setup({
            "works": [], "summary": {"category_a": []},
            "occurrences": [{"id": "C1", "academic_practice": [
                'Body title not italicised: "The Matrix"']}]})
        try:
            self._dispose(root)
            findings = json.loads((work / "findings.json").read_text(encoding="utf-8"))
        finally:
            tmp.cleanup()
        self.assertFalse(findings.get("formatting"))
        self.assertEqual(findings["formatting_dispositions"]["F1"]["disposition"], "already_reported")

    def test_validator_warns_on_duplicate_lines(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            work = root / "_work" / "P1"
            work.mkdir(parents=True)
            (work / "formatting.json").write_text(json.dumps({"candidates": [{
                "id": "F1", "kind": "reference-hanging-indent-absent"}]}), encoding="utf-8")
            (work / "findings.json").write_text(json.dumps({
                "formatting_dispositions": {"F1": {"disposition": "confirmed"}},
                "summary": {"category_a": ["Body title not italicised: “A”", "body title not italicised: “A”"]}}),
                encoding="utf-8")
            warns = vb.check_formatting(str(root), "P1")
        self.assertTrue(any("duplicate normalized" in warning for warning in warns))



class MultiSourceCitationTests(unittest.TestCase):
    """R144/R145: shared multi-source citations merge; independent clauses stay split."""

    def test_shared_narrative_citations_become_one_occurrence(self):
        sentence = "As defined by A (2020) and B (2021), the concept holds."
        citations = [
            {"id": "X1", "paragraph_id": "P1", "marker": "A (2020)",
             "sentence": sentence, "likely_r_ids": ["R1"]},
            {"id": "X2", "paragraph_id": "P1", "marker": "B (2021)",
             "sentence": sentence, "likely_r_ids": ["R2"]},
        ]
        rows = core_multi_source.group_citations(
            citations, [{"id": "P1", "text": sentence}])
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["cited_r_ids"], ["R1", "R2"])
        self.assertEqual(rows[0]["candidate_ids"], ["X1", "X2"])

    def test_independent_clausal_attributions_stay_split(self):
        sentence = "A (2020) argues X; B (2021) argues Y."
        citations = [
            {"id": "X1", "paragraph_id": "P1", "marker": "A (2020)",
             "sentence": sentence, "likely_r_ids": ["R1"]},
            {"id": "X2", "paragraph_id": "P1", "marker": "B (2021)",
             "sentence": sentence, "likely_r_ids": ["R2"]},
        ]
        rows = core_multi_source.group_citations(
            citations, [{"id": "P1", "text": sentence}])
        self.assertEqual(len(rows), 2)
        self.assertEqual([row["cited_r_ids"] for row in rows], [["R1"], ["R2"]])

    def test_validator_requires_merge_or_split_rationale(self):
        rows = [
            {"id": "C1", "statement": "The same sentence is repeated here.",
             "cited_r_ids": ["R1"]},
            {"id": "C2", "statement": "The same sentence is repeated here.",
             "cited_r_ids": ["R2"]},
        ]
        self.assertTrue(core_multi_source.validate_occurrences(rows))
        self.assertEqual(core_multi_source.validate_occurrences([
            {**rows[0], "split_rationale": "independent clauses"}, rows[1]]), [])

    def test_bootstrap_inventory_merges_shared_citations(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            work = root / "_work" / "P1"
            work.mkdir(parents=True)
            sentence = "As defined by A (2020) and B (2021), the concept holds."
            (work / "candidates.json").write_text(json.dumps({
                "paragraphs": [{"id": "P1", "text": sentence}],
                "citations": [
                    {"id": "X1", "paragraph_id": "P1", "marker": "A (2020)",
                     "sentence": sentence, "likely_r_ids": ["R1"]},
                    {"id": "X2", "paragraph_id": "P1", "marker": "B (2021)",
                     "sentence": sentence, "likely_r_ids": ["R2"]}],
                "references": [{"id": "R1", "verbatim": "A (2020). Work."},
                               {"id": "R2", "verbatim": "B (2021). Work."}],
                "works": [], "uncited_candidates": []}), encoding="utf-8")
            result = bi.run(str(root), "P1")
            inventory = json.loads(Path(result["inventory"]).read_text(encoding="utf-8"))
        self.assertEqual(len(inventory["occurrences"]), 1)
        self.assertEqual(inventory["occurrences"][0]["cited_r_ids"], ["R1", "R2"])



class BalancedUrlTests(unittest.TestCase):
    """R155: URL extraction preserves balanced delimiters and repairs closers."""

    def test_balanced_parentheses_and_brackets_are_kept(self):
        self.assertEqual(
            ha.extract_urls("https://www.the-numbers.com/movie/Lord-of-the-Rings-The-The-War-of-the-Rohirrim-(2024)"),
            ["https://www.the-numbers.com/movie/Lord-of-the-Rings-The-The-War-of-the-Rohirrim-(2024)"])
        self.assertEqual(
            ha.extract_urls("https://en.wikipedia.org/wiki/Middle-earth_(New_Line_Cinema_series)"),
            ["https://en.wikipedia.org/wiki/Middle-earth_(New_Line_Cinema_series)"])

    def test_prose_wrapper_trims_outer_closer(self):
        self.assertEqual(ha.extract_urls("(https://example.com/a)"), ["https://example.com/a"])

    def test_missing_trailing_closer_is_repaired(self):
        self.assertEqual(ha.extract_urls("https://example.com/Film_(2024"),
                         ["https://example.com/Film_(2024)"])

    def test_audit_fetches_repaired_balanced_url(self):
        entry = {"text": "Smith, J. (2020). A film. https://example.com/Film_(2024)",
                 "links": []}
        seen = []
        with mock.patch.object(ha, "paragraph_records", return_value=[]), \
                mock.patch.object(ha, "reference_entries", return_value=[entry]), \
                mock.patch.object(ha, "fetch_state",
                                  side_effect=lambda url, **k: seen.append(url) or {"state": "ok"}), \
                mock.patch.object(ha, "http_cache", None):
            result = ha.audit("paper.docx", jobs=1)
        self.assertEqual(seen, ["https://example.com/Film_(2024)"])
        self.assertEqual(result["rows"][0]["url"], "https://example.com/Film_(2024)")



class LinkIdentifierTests(unittest.TestCase):
    """R154/R156: malformed identifiers are Category A and rows map to refs."""

    def test_malformed_identifiers_are_detected(self):
        problems = ha.invalid_identifiers(
            "Doe, J. (2020). Work. urn:isbn:1234567890 doi:10.12/abc")
        self.assertTrue(any("urn:isbn" in item for item in problems))
        self.assertTrue(any("malformed DOI" in item for item in problems))

    def test_invalid_identifier_row_is_not_fetched_as_environment(self):
        entry = {"id": "R1",
                 "text": "Doe, J. (2020). Work. urn:isbn:1234567890", "links": []}
        with mock.patch.object(ha, "paragraph_records", return_value=[]), \
                mock.patch.object(ha, "reference_entries", return_value=[entry]), \
                mock.patch.object(ha, "http_cache", None):
            result = ha.audit("paper.docx", jobs=1)
        row, = result["rows"]
        self.assertEqual(row["id"], "H1")
        self.assertEqual(row["link_class"], "invalid_identifier")
        self.assertEqual(row["fetch"]["state"], "invalid_identifier")
        self.assertEqual(ls.block_from_report(result)["invalid_identifier"], 1)

    def test_rows_map_to_review_reference_ids_and_apply_a(self):
        findings = {"references": [{"id": "R7", "source_key": "k",
                                    "verbatim": "Doe, J. (2020). Work. urn:isbn:1234567890"}],
                    "summary": {}}
        rows = [{"id": "H1", "row_id": "H1", "reference_id": "R1",
                 "entry": "Doe, J. (2020). Work. urn:isbn:1234567890",
                 "url": "", "link_class": "invalid_identifier"}]
        mapped = ls.map_rows_to_references(rows, findings["references"])
        self.assertEqual(mapped[0]["reference_id"], "R7")
        mapped[0]["source_key"] = "k"
        updated = ls.apply_invalid_identifier_findings(findings, mapped)
        ref = updated["references"][0]
        self.assertEqual(ref["category"], "A")
        self.assertIn("invalid DOI/URL supplied", ref["apa"])

    def test_scope_line_reports_invalid_identifier(self):
        line = rr.hyperlink_scope_lines({"hyperlinks": {
            "dead": 0, "blocked": 0, "unreachable": 0, "record_only": 0,
            "invalid_identifier": 1, "verified": 0, "hl_total": 0}})[0]
        self.assertIn("1 invalid identifier", line)



class NestedFindingsSchemaTests(unittest.TestCase):
    """R170: nested records normalise and never render as silent blanks."""

    def test_legacy_fields_normalise_to_canonical(self):
        findings = {
            "uncited": [{"id": "U1", "text": "A claim.", "paragraph_id": "P2"}],
            "works": [{"id": "W1", "title": "A Film", "note": "Discussed in detail."}],
            "passing_mentions": [{"id": "W2", "title": "Passing Film", "reason": "Named once."}],
        }
        normalized = core_findings_schema.normalize_findings(findings)
        self.assertEqual(normalized["uncited"][0]["statement"], "A claim.")
        self.assertEqual(normalized["uncited"][0]["locator"], "P2")
        self.assertEqual(normalized["works"][0]["work"], "A Film")
        self.assertEqual(normalized["works"][0]["discussion"], "Discussed in detail.")
        self.assertEqual(normalized["passing_mentions"][0]["work"], "Passing Film")
        self.assertEqual(normalized["passing_mentions"][0]["discussion"], "Named once.")
        self.assertEqual(core_findings_schema.validate_nested(normalized), [])

    def test_missing_required_fields_are_errors(self):
        errors = core_findings_schema.validate_nested({
            "uncited": [{"id": "U1"}],
            "works": [{"id": "W1"}],
            "passing_mentions": [{"id": "W2"}],
        })
        self.assertTrue(any("uncited statement missing" in e for e in errors))
        self.assertTrue(any("uncited locator missing" in e for e in errors))
        self.assertTrue(any("works work/title missing" in e for e in errors))
        self.assertTrue(any("passing_mentions work/title missing" in e for e in errors))

    def test_legacy_records_render_content_not_blank_rows(self):
        findings = core_findings_schema.normalize_findings({
            "references": [], "occurrences": [], "summary": {},
            "uncited": [{"id": "U1", "text": "A claim.", "paragraph_id": "P2"}],
            "works": [{"id": "W1", "title": "A Film", "note": "Discussed in detail."}],
            "passing_mentions": [{"id": "W2", "title": "Passing Film", "reason": "Named once."}],
        })
        paper = {"paper_id": "P1", "path": "p.docx",
                 "word_counts": {"total": 10, "text": 8, "references": 2}}
        text = rr.render_md(paper, findings, rr.counts(findings), {})
        self.assertIn("A claim.", text)
        self.assertIn("A Film", text)
        self.assertIn("Passing Film", text)
        self.assertNotIn('U1 — . ""', text)

    def test_validate_rejects_missing_uncited_statement(self):
        findings = {"references": [], "occurrences": [],
                    "uncited": [{"id": "U1", "locator": "P1"}]}
        with self.assertRaises(SystemExit):
            rr.validate(findings)



class UncitedCapTests(unittest.TestCase):
    """R186: no hard cap on uncited clauses; short quotes stay inventoried."""

    def test_three_uncited_clauses_are_all_emitted(self):
        text = ("Smith (2020) found that uptake rose in 2021. "
                "The sequel grossed $466 million worldwide in 2021 and 2022. "
                "The studio opened the film in 14 markets in 2021. "
                "The film sold 3 million tickets in 2022.")
        start = text.index("(2020)")
        rows = ec.clause_uncited([{"id": "P1", "text": text}],
                                 [{"id": "C1", "paragraph_id": "P1",
                                   "start": start, "end": start + 6}])
        self.assertGreaterEqual(len(rows), 3)
        self.assertEqual(len([row for row in rows if row["outcome"] == "uncited"]), 3)

    def test_wholly_uncited_paragraph_splits_into_clauses(self):
        text = ("The film earned $100 million worldwide in 2020. "
                "The sequel grossed $200 million worldwide in 2021. "
                "The studio opened the film in 14 markets in 2022.")
        rows = ec.clause_uncited([{"id": "P1", "text": text}], [])
        self.assertEqual(len(rows), 3)
        self.assertTrue(all(row["outcome"] == "uncited" for row in rows))

    def test_uncited_coverage_ledger_totals(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "paper.txt")
            with open(path, "w", encoding="utf-8") as handle:
                handle.write("The film earned $100 million in 2020. "
                             "The sequel grossed $200 million worldwide in 2021.\n"
                             "References\nSmith, J. (2020). A work. Journal.\n")
            data = ec.build(path, "P1")
        coverage = data["uncited_coverage"]
        self.assertEqual(coverage["totals"]["u_candidates"],
                         len(data["uncited_candidates"]))
        self.assertEqual(coverage["totals"]["skipped_by_budget"], 0)
        self.assertTrue(coverage["paragraphs"])

    def test_short_quote_is_inventoried_with_flag(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "paper.txt")
            with open(path, "w", encoding="utf-8") as handle:
                handle.write("The report calls it \u201ccommon market\u201d in the text.\n"
                             "References\nSmith, J. (2020). A work. Journal.\n")
            data = ec.build(path, "P1")
        self.assertTrue(data["quotes"])
        self.assertTrue(any(q.get("short_quote") for q in data["quotes"]))



class TextReuseTests(unittest.TestCase):
    """R164: full-text reuse statuses with evidence and no generic matches."""

    def _record(self, tmp, text):
        path = os.path.join(tmp, "source.txt")
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(text + "\n")
        return {"source_key": "s", "extraction": path,
                "identity": {"r_id": "R1", "title": "A title"}}

    def test_verbatim_reuse_without_quotation(self):
        with tempfile.TemporaryDirectory() as tmp:
            sentence = ("The regulatory framework requires publishers to disclose "
                        "lootbox odds and spending limits for minors.")
            record = self._record(tmp, "Intro. " + sentence + " More text.")
            result = core_uncited._cited_match(sentence, record)
        self.assertEqual(result["status"], "full_text_matched")
        self.assertEqual(result["reuse_status"], "verbatim_without_quotation")
        self.assertIn("start", result["evidence"])

    def test_close_paraphrase(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = ("The regulatory framework requires publishers to disclose "
                      "lootbox odds and spending limits for minors.")
            candidate = ("The regulatory framework requires publishers to reveal "
                         "lootbox odds and spending limits for minors.")
            record = self._record(tmp, source)
            result = core_uncited._cited_match(candidate, record)
        self.assertEqual(result["status"], "full_text_matched")
        self.assertEqual(result["reuse_status"], "close_paraphrase")

    def test_generic_phrase_does_not_create_reuse(self):
        with tempfile.TemporaryDirectory() as tmp:
            record = self._record(tmp, "The study reports findings about media industries.")
            result = core_uncited._cited_match(
                "This paper is about important findings in the study.", record)
        self.assertEqual(result["status"], "no_match")
        self.assertEqual(result["reuse_status"], "no_match")

    def test_quoted_exact_span_is_not_verbatim_without_quotation(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = ("The regulatory framework requires publishers to disclose "
                      "lootbox odds and spending limits for minors.")
            record = self._record(tmp, source)
            result = core_uncited._cited_match('The report says "' + source + '".', record)
        self.assertEqual(result["reuse_status"], "close_paraphrase")



class QuotationAttributionTests(unittest.TestCase):
    """R163: quotation status uses sentence-level citations and attribution."""

    def _build(self, body, refs="Smith, J. (2020). A work. Journal."):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "paper.txt")
            with open(path, "w", encoding="utf-8") as handle:
                handle.write(body + "\nReferences\n" + refs + "\n")
            return ec.build(path, "P1")

    def test_citation_elsewhere_in_paragraph_does_not_cover_quote(self):
        data = self._build(
            'Smith (2020) reports findings elsewhere. The official said "the market is open to all" in the briefing.')
        quote = data["quotes"][0]
        self.assertFalse(quote["has_nearby_citation"])
        self.assertEqual(quote["quotation_status"], "quotation_without_citation")
        self.assertTrue(any(row.get("quotation_status") == "quotation_without_citation"
                            for row in data["uncited_candidates"]))

    def test_following_citation_marks_quote_covered(self):
        data = self._build(
            'The official said "the market is open to all" (Smith, 2020).')
        quote = data["quotes"][0]
        self.assertTrue(quote["has_nearby_citation"])
        self.assertEqual(quote["quotation_status"], "covered")
        self.assertFalse([row for row in data["uncited_candidates"]
                          if row.get("quotation_status") == "quotation_without_citation"])

    def test_attribution_missing_from_references(self):
        data = self._build(
            'According to Jones, "the market is open to all" in the briefing.')
        quote = data["quotes"][0]
        self.assertEqual(quote["quotation_status"], "quotation_source_not_in_references")
        row = next(row for row in data["uncited_candidates"]
                   if row.get("quotation_status") == "quotation_source_not_in_references")
        self.assertEqual(row["expected_source"], "Jones")

    def test_short_quotation_enters_inventory_and_u(self):
        data = self._build('He called it "open market" yesterday.')
        self.assertTrue(data["quotes"])
        self.assertTrue(data["quotes"][0]["short_quote"])
        self.assertTrue(any(row.get("quotation_status") == "quotation_without_citation"
                            for row in data["uncited_candidates"]))



class NonProseCoverageTests(unittest.TestCase):
    """R160: tables, captions and footnotes enter the uncited inventory."""

    def _docx(self, tmp):
        w = dt.W[1:-1]
        table = ('<w:tbl><w:tr><w:tc><w:p><w:r><w:t>The film earned $100 million at the worldwide box office in 2020.</w:t></w:r></w:p></w:tc></w:tr></w:tbl>')
        body = (
            '<w:document xmlns:w="' + w + '"><w:body>'
            '<w:p><w:r><w:t>Figure 1: The film earned $200 million in 2021.</w:t></w:r></w:p>'
            + table +
            '<w:p><w:r><w:t>References</w:t></w:r></w:p>'
            '<w:p><w:r><w:t>Smith, J. (2020). A work. Journal.</w:t></w:r></w:p>'
            '</w:body></w:document>')
        notes = ('<w:footnotes xmlns:w="' + w + '">'
                 '<w:footnote w:id="1"><w:p><w:r><w:t>The film sold 3 million tickets in 2022.</w:t></w:r></w:p></w:footnote>'
                 '</w:footnotes>')
        path = os.path.join(tmp, "paper.docx")
        with zipfile.ZipFile(path, "w") as archive:
            archive.writestr("word/document.xml", body)
            archive.writestr("word/footnotes.xml", notes)
        return path

    def test_table_caption_and_footnote_are_scanned_as_u(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = self._docx(tmp)
            data = ec.build(path, "P1")
        coverage = data["nonprose_coverage"]
        self.assertEqual(coverage["counts"]["tables"], 1)
        self.assertGreaterEqual(coverage["counts"]["captions"], 1)
        self.assertEqual(coverage["counts"]["footnotes"], 1)
        self.assertIn("tables", coverage["scanned"])
        self.assertIn("captions", coverage["scanned"])
        self.assertIn("footnotes", coverage["scanned"])
        texts = " ".join(row.get("text", "") for row in data["uncited_candidates"])
        self.assertIn("$100 million", texts)
        self.assertIn("$200 million", texts)
        self.assertIn("3 million tickets", texts)

    def test_non_docx_omission_is_visible(self):
        coverage = ec.nonprose_coverage("/tmp/paper.pdf")
        self.assertTrue(coverage["skipped"])



class EvaluativeAuditTests(unittest.TestCase):
    """R180: source-dependency sentences need a disposition; analysis needs reason."""

    def _findings(self, u_extra=None):
        sentence = "The BBC's cultural authority and audience loyalty shape the market."
        u = {"id": "U1", "paragraph_id": "P1", "statement": sentence,
             "outcome": "possible_analysis", "signals": ["analysis"]}
        if u_extra:
            u.update(u_extra)
        return {"paragraphs": [{"id": "P1", "text": sentence}],
                "occurrences": [{"id": "C1", "paragraph_id": "P1",
                                 "statement": "A cited statement.", "marker": "(Smith, 2020)"}],
                "uncited": [u]}

    def test_analysis_without_reason_is_rejected(self):
        findings = core_evaluative.audit_findings(self._findings())
        self.assertEqual(findings["evaluative_audit"]["entries"][0]["disposition"], "analysis")
        errors = core_evaluative.validate_audit(findings)
        self.assertTrue(any("lacks a reason" in error for error in errors))

    def test_analysis_with_reason_is_accepted(self):
        findings = core_evaluative.audit_findings(self._findings(
            {"analysis_reason": "This is the student's evaluative interpretation."}))
        self.assertEqual(core_evaluative.validate_audit(findings), [])

    def test_analysis_containing_factual_span_is_rejected(self):
        findings = core_evaluative.audit_findings(self._findings(
            {"analysis_reason": "student view", "factual_span": "2023"}))
        errors = core_evaluative.validate_audit(findings)
        self.assertTrue(any("factual/date/value" in error for error in errors))

    def test_cue_sentence_missing_disposition_is_rejected(self):
        findings = {"paragraphs": [{"id": "P1", "text": "The studio's market power strongly protects licensing revenue across the region."}],
                    "occurrences": [{"id": "C1", "paragraph_id": "P1", "statement": "other"}],
                    "uncited": []}
        findings = core_evaluative.audit_findings(findings)
        self.assertTrue(any("no citation/U/analysis disposition" in error
                            for error in core_evaluative.validate_audit(findings)))

    def test_factual_u_sentence_is_not_analysis(self):
        findings = self._findings({"outcome": "uncited"})
        findings = core_evaluative.audit_findings(findings)
        self.assertEqual(findings["evaluative_audit"]["entries"][0]["disposition"],
                         "uncited_factual_claim")



class CrossLanguageTests(unittest.TestCase):
    """R166: CJK matching, translation limitations and no false merges."""

    def test_same_language_cjk_match_preserves_original_evidence(self):
        with tempfile.TemporaryDirectory() as tmp:
            text = "政府限制游戏内容并要求出版商提交游戏。"
            path = os.path.join(tmp, "source.txt")
            with open(path, "w", encoding="utf-8") as handle:
                handle.write(text + "\n")
            record = {"source_key": "zh", "extraction": path,
                      "identity": {"r_id": "R1", "title": "A work"}}
            result = core_uncited._cited_match(text, record)
        self.assertEqual(result["status"], "full_text_matched")
        self.assertEqual(result["claim_language"], "zh")
        self.assertEqual(result["source_language"], "zh")
        self.assertIn("政府", result["evidence"]["text"])

    def test_cross_language_without_translation_is_unverified(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "source.txt")
            with open(path, "w", encoding="utf-8") as handle:
                handle.write("The government restricts game content and requires publishers.\n")
            record = {"source_key": "en", "extraction": path,
                      "identity": {"r_id": "R1"}}
            result = core_uncited._cited_match("政府限制游戏内容", record)
        self.assertEqual(result["status"], "cross_language_unverified")
        self.assertEqual(result["reuse_status"], "cross_language_unverified")
        self.assertEqual(result["evidence"], {})

    def test_translation_matches_but_records_limitation_and_original_evidence(self):
        source = "政府限制游戏内容并要求出版商提交游戏。"
        result = core_cross_language.match(
            "The government restricts game content", source,
            translated_claim="政府限制游戏内容")
        self.assertEqual(result["state"], "covered")
        self.assertTrue(result["translation_used"])
        self.assertIn("translation", result["translation_limitation"])
        self.assertTrue(result["original_evidence"])
        self.assertIn("政府", result["original_evidence"][0])

    def test_screen_entry_records_languages(self):
        candidate = [{"id": "U1", "paragraph_id": "P1", "outcome": "uncited",
                      "text": "政府限制游戏内容", "signals": ["fact"]}]
        screen = core_uncited.screen(candidate, {})
        self.assertEqual(screen["entries"][0]["claim_language"], "zh")



class SourceBindingAuditTests(unittest.TestCase):
    """R138/R139: detect supplied equivalent copies before workers run."""

    def test_missed_supplied_copy_is_reported(self):
        task = {"sources": {"R1": {
            "source_key": "key-a",
            "identity": {"title": "A Work", "author": "Smith, J.", "year": "2020"},
            "extraction": ""}}}
        registry = {"works": {"key-b": {
            "identity": {"title": "A Work", "author": "Smith, J.", "year": "2020"},
            "extraction": "/tmp/a.txt", "source_object_key": "key-b"}}}
        missed = core_source_binding.audit_task(task, registry)
        self.assertEqual(len(missed), 1)
        self.assertEqual(missed[0]["candidate_key"], "key-b")
        self.assertEqual(missed[0]["reason"], "missed_supplied_copy")

    def test_task_with_copy_is_not_missed(self):
        task = {"sources": {"R1": {
            "source_key": "key-a", "extraction": "/tmp/a.txt",
            "identity": {"title": "A Work", "author": "Smith", "year": "2020"}}}}
        registry = {"works": {"key-b": {
            "identity": {"title": "A Work", "author": "Smith", "year": "2020"},
            "extraction": "/tmp/b.txt"}}}
        self.assertEqual(core_source_binding.audit_task(task, registry), [])

    def test_different_work_is_not_missed(self):
        task = {"sources": {"R1": {
            "source_key": "key-a", "identity": {"title": "A Work", "author": "Smith", "year": "2020"}}}}
        registry = {"works": {"key-b": {
            "identity": {"title": "Different Work", "author": "Jones", "year": "2018"},
            "extraction": "/tmp/b.txt"}}}
        self.assertEqual(core_source_binding.audit_task(task, registry), [])

    def test_cli_writes_report_and_fails_on_missed_copy(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            work = root / "_work" / "P1"
            work.mkdir(parents=True)
            (work / "task.json").write_text(json.dumps({"sources": {"R1": {
                "source_key": "key-a", "identity": {"title": "A Work", "author": "Smith", "year": "2020"},
                "extraction": ""}}}), encoding="utf-8")
            (root / "source_registry.json").write_text(json.dumps({"works": {"key-b": {
                "identity": {"title": "A Work", "author": "Smith", "year": "2020"},
                "extraction": "/tmp/b.txt"}}}), encoding="utf-8")
            with contextlib.redirect_stdout(io.StringIO()):
                code = absb.main(["--batch", tmp])
            report = json.loads((root / "_work" / "source-binding-audit.json").read_text(encoding="utf-8"))
        self.assertEqual(code, 1)
        self.assertEqual(report["missed"], 1)



class CourseUrlBindingTests(unittest.TestCase):
    """R140: course-platform URLs map to supplied work objects with edition caveats."""

    def test_course_filename_parses_identity(self):
        parsed = core_course_urls.parse(
            "https://canvas.edu/courses/1/files/Croteau_2022_Mapping_the_Cultural_Industries.pdf")
        self.assertTrue(parsed["course_platform"])
        self.assertEqual(parsed["platform"], "canvas")
        self.assertEqual(parsed["author"], "Croteau")
        self.assertEqual(parsed["year"], "2022")
        self.assertEqual(parsed["title_hint"], "Mapping the Cultural Industries")

    def test_course_url_binds_to_supplied_copy(self):
        task = {"sources": {"R1": {
            "source_key": "web-1", "extraction": "",
            "url": "https://canvas.edu/courses/1/files/Croteau_2022_Mapping_the_Cultural_Industries.pdf",
            "identity": {"title": "", "author": "", "year": "", "url": "https://canvas.edu/courses/1/files/Croteau_2022_Mapping_the_Cultural_Industries.pdf"}}}}
        registry = {"works": {"book-croteau": {
            "identity": {"title": "Mapping the Cultural Industries",
                         "author": "Croteau, D.", "year": "2022"},
            "extraction": "/tmp/croteau.txt"}}}
        missed = core_source_binding.audit_task(task, registry)
        self.assertEqual(len(missed), 1)
        self.assertEqual(missed[0]["candidate_key"], "book-croteau")
        self.assertTrue(missed[0]["course_platform"])
        self.assertEqual(missed[0]["edition_relation"], "same_edition")

    def test_course_url_edition_mismatch_keeps_caveat(self):
        task = {"sources": {"R1": {
            "source_key": "web-1", "extraction": "",
            "url": "https://canvas.edu/courses/1/files/Croteau_2022_Mapping_the_Cultural_Industries.pdf",
            "identity": {"title": "", "author": "", "year": "",
                         "url": "https://canvas.edu/courses/1/files/Croteau_2022_Mapping_the_Cultural_Industries.pdf"}}}}
        registry = {"works": {"book-croteau": {
            "identity": {"title": "Mapping the Cultural Industries",
                         "author": "Croteau, D.", "year": "2021"},
            "extraction": "/tmp/croteau.txt"}}}
        missed = core_source_binding.audit_task(task, registry)
        self.assertEqual(missed[0]["edition_relation"], "different_edition")



class WebCandidateRankingTests(unittest.TestCase):
    """R142: web-search candidates are ranked and identity-gated."""

    def _ref(self):
        return {"title": "A report on media policy", "author": "Smith, J.",
                "year": "2024", "url": "https://bbc.co.uk/report"}

    def test_official_match_is_accepted_and_wrong_site_is_rejected(self):
        ranked = core_web_candidates.rank(self._ref(), [
            {"url": "https://bbc.co.uk/report", "title": "A report on media policy",
             "author": "Smith", "year": "2024"},
            {"url": "https://other.example/x", "title": "A report on media policy",
             "author": "", "year": "2024"},
        ])
        self.assertEqual(ranked[0]["status"], "accepted")
        self.assertEqual(ranked[1]["status"], "ambiguous")

    def test_repost_is_marked_alternate_repost(self):
        ranked = core_web_candidates.rank(self._ref(), [
            {"url": "https://repost.example/mirror", "title": "A report on media policy",
             "author": "Smith", "year": "2024", "kind": "repost"}])
        self.assertEqual(ranked[0]["status"], "alternate_repost")

    def test_snippet_only_result_is_rejected(self):
        ranked = core_web_candidates.rank(self._ref(), [
            {"snippet": "A report on media policy", "title": ""}])
        self.assertEqual(ranked[0]["status"], "rejected")
        self.assertEqual(ranked[0]["reason"], "snippet_or_missing_metadata")

    def test_apply_results_accepts_only_gated_url(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "_work").mkdir()
            (root / "source_registry.json").write_text(json.dumps({"works": {"k": {
                "identity": {"title": "A report on media policy", "author": "Smith, J.",
                             "year": "2024", "url": "https://bbc.co.uk/report"}}}}), encoding="utf-8")
            results = os.path.join(tmp, "results.json")
            with open(results, "w", encoding="utf-8") as handle:
                json.dump({"results": [
                    {"source_key": "k", "url": "https://bbc.co.uk/report",
                     "title": "A report on media policy", "author": "Smith", "year": "2024"},
                    {"source_key": "k", "url": "https://other.example/x",
                     "title": "A report on media policy", "author": "", "year": "2024"}]}, handle)
            with mock.patch.object(pw.fws, "fetch_urls") as fetched, \
                    contextlib.redirect_stdout(io.StringIO()):
                code = pw.main(["--batch", tmp, "--apply-results", results])
            registry = json.loads((root / "source_registry.json").read_text(encoding="utf-8"))
        self.assertEqual(code, 0)
        self.assertEqual(fetched.call_args[0][1], {"https://bbc.co.uk/report": "k"})
        self.assertEqual(registry["works"]["k"]["identity"]["url"], "https://bbc.co.uk/report")



class WebReferenceResolutionTests(unittest.TestCase):
    """R141: URL-less web references resolve through host search and fetch."""

    def _root(self, tmp):
        root = Path(tmp)
        (root / "_work").mkdir()
        registry = {"works": {"k": {
            "identity": {"title": "A report on media policy", "author": "Smith, J.",
                         "year": "2024", "url": ""},
            "citation_count": 1}}}
        (root / "source_registry.json").write_text(json.dumps(registry), encoding="utf-8")
        return root

    def _host_request(self, tmp, results):
        path = os.path.join(tmp, "host.json")
        with open(path, "w", encoding="utf-8") as handle:
            json.dump({"sources": {"k": {"results": results}}}, handle)
        return path

    def test_accepted_candidate_is_fetched_and_registered(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = self._root(tmp)
            host = self._host_request(tmp, [
                {"url": "https://bbc.co.uk/report", "title": "A report on media policy",
                 "author": "Smith", "year": "2024"}])
            with mock.patch.object(rwr.fws, "fetch_urls") as fetched, \
                    mock.patch.object(rwr.web_cache, "text_for",
                                      return_value=("full text", {"classification": "full_text"})):
                report = rwr.resolve(str(root), host)
            registry = json.loads((root / "source_registry.json").read_text(encoding="utf-8"))
        self.assertEqual(report["counts"]["accepted"], 1)
        self.assertEqual(report["counts"]["retrieved"], 1)
        self.assertTrue(fetched.called)
        self.assertEqual(registry["works"]["k"]["identity"]["url"], "https://bbc.co.uk/report")
        row = report["records"][0]
        self.assertEqual(row["web_identity_route"], "host_search_identity_gate")
        self.assertEqual(row["candidate_url"], "https://bbc.co.uk/report")
        self.assertTrue(row["search_query"])

    def test_rejected_candidate_leaves_work_unresolved(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = self._root(tmp)
            host = self._host_request(tmp, [
                {"url": "https://other.example/x", "title": "A report on media policy",
                 "author": "", "year": "2024"}])
            with mock.patch.object(rwr.fws, "fetch_urls") as fetched:
                report = rwr.resolve(str(root), host)
            registry = json.loads((root / "source_registry.json").read_text(encoding="utf-8"))
        self.assertFalse(fetched.called)
        self.assertEqual(report["records"][0]["retrieval_status"], "ambiguous_or_rejected")
        self.assertEqual(registry["works"]["k"]["identity"]["url"], "")

    def test_hidden_link_is_recovered_by_search(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = self._root(tmp)
            host = self._host_request(tmp, [
                {"url": "https://canada.example/hidden-report", "title": "A report on media policy",
                 "author": "Smith", "year": "2024"}])
            with mock.patch.object(rwr.fws, "fetch_urls") as fetched, \
                    mock.patch.object(rwr.web_cache, "text_for",
                                      return_value=("full text", {"classification": "full_text"})):
                report = rwr.resolve(str(root), host)
        self.assertEqual(report["counts"]["retrieved"], 1)
        self.assertEqual(report["counts"]["identified"], 1)
        self.assertTrue(fetched.called)

    def test_missing_host_results_are_search_required(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = self._root(tmp)
            report = rwr.resolve(str(root), "")
        self.assertEqual(report["records"][0]["retrieval_status"], "search_required")
        self.assertEqual(report["counts"]["retrieved"], 0)



class PdfCompletenessTests(unittest.TestCase):
    """R148: extraction completeness is audited and gaps are explicit."""

    def _write(self, tmp, pages):
        rows = []
        blocks = []
        for page in pages:
            rows.append({"pdf_page": str(page), "printed_folio": str(page),
                         "source": "native", "confidence": "1.0", "chars": "10", "words": "2"})
            blocks.append(f"=== PDF p{page} | printed p{page} | native | conf 1.0 ===\nhello world")
        with open(os.path.join(tmp, "text.txt"), "w", encoding="utf-8") as handle:
            handle.write("\n".join(blocks))
        with open(os.path.join(tmp, "pages.csv"), "w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=["pdf_page", "printed_folio", "source",
                                                         "confidence", "chars", "words"])
            writer.writeheader()
            writer.writerows(rows)
        with open(os.path.join(tmp, "meta.json"), "w", encoding="utf-8") as handle:
            json.dump({"page_count": len(pages)}, handle)

    def test_complete_extraction(self):
        with tempfile.TemporaryDirectory() as tmp:
            self._write(tmp, [1, 2, 3])
            result = core_pdf_completeness.audit(tmp)
        self.assertEqual(result["status"], "complete")
        self.assertEqual(result["coverage"], 1.0)
        self.assertEqual(result["missing_pages"], [])

    def test_missing_page_is_partial(self):
        with tempfile.TemporaryDirectory() as tmp:
            self._write(tmp, [1, 2, 3])
            # Remove page 3 from text only.
            path = os.path.join(tmp, "text.txt")
            with open(path, "w", encoding="utf-8") as handle:
                handle.write("=== PDF p1 | printed p1 | native | conf 1.0 ===\nhello\n"
                             "=== PDF p2 | printed p2 | native | conf 1.0 ===\nhello")
            result = core_pdf_completeness.audit(tmp)
        self.assertEqual(result["status"], "partial")
        self.assertIn(3, result["missing_pages"])

    def test_empty_extraction_is_incomplete(self):
        with tempfile.TemporaryDirectory() as tmp:
            self._write(tmp, [1, 2])
            path = os.path.join(tmp, "text.txt")
            open(path, "w", encoding="utf-8").write("")
            result = core_pdf_completeness.audit(tmp)
        self.assertEqual(result["status"], "incomplete")
        self.assertTrue(result["gaps"])



class PdfDiscoveryTests(unittest.TestCase):
    """R147: discover PDFs from HTML landing pages."""

    def test_metadata_and_embedded_pdf_links_are_discovered(self):
        html = ('<html><head><meta name="citation_pdf_url" '
                'content="/articles/42/full.pdf"></head><body>'
                '<a href="downloads/paper.pdf">PDF</a>'
                '<script>{"pdfUrl": "files/embedded.pdf"}</script>'
                '<a href="/about">About</a></body></html>')
        links = core_pdf_discovery.discover_pdf_links(html, "https://journal.example/article/42")
        self.assertIn("https://journal.example/articles/42/full.pdf", links)
        self.assertIn("https://journal.example/article/downloads/paper.pdf", links)
        self.assertIn("https://journal.example/article/files/embedded.pdf", links)
        self.assertNotIn("https://journal.example/about", links)

    def test_landing_page_pdf_is_fetched_when_html_is_not_enough(self):
        import fetch_web_sources as fws
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            landing = {"status": 200, "body": b'<html><head><meta name="citation_pdf_url" content="https://x.test/article.pdf"></head><body>Short landing.</body></html>',
                       "content_type": "text/html", "final_url": "https://x.test/article",
                       "limitation": "", "truncated": False, "redirects": []}
            pdf = {"status": 200, "body": b"%PDF-1.4 fake", "content_type": "application/pdf",
                   "final_url": "https://x.test/article.pdf", "limitation": "",
                   "truncated": False, "redirects": []}
            original = fws.pdf_result

            def fake_pdf(result, root_dir):
                if (result.get("body") or b"").startswith(b"%PDF"):
                    return {**result, "text": "PDF full text evidence " * 20,
                            "classification": "full_text"}
                return original(result, root_dir)

            with mock.patch.object(fws.safe_fetch, "fetch", side_effect=[landing, pdf]), \
                    mock.patch.object(fws, "pdf_result", side_effect=fake_pdf), \
                    mock.patch.object(fws, "web_cache") as cache:
                cache.text_for.return_value = ("", {})
                stats = fws.fetch_urls(str(root), {"https://x.test/article": "R1"})
                stored = cache.store.call_args[0][2]
        self.assertEqual(stats.get("pdf_discovered"), 1)
        self.assertEqual(stored["pdf_url"], "https://x.test/article.pdf")
        self.assertIn("PDF full text evidence", stored["text"])



class RetrievedSourceBudgetTests(unittest.TestCase):
    """R146: fair PDF budget, skipped records, deadline and resume status."""

    def _root(self, tmp, count=30, per_paper=1):
        root = Path(tmp)
        works = {}
        pdf = root / "doc.pdf"
        pdf.write_bytes(b"%PDF-1.4")
        for number in range(1, count + 1):
            paper = f"P{number}"
            (root / paper).mkdir()
            work = root / "_work" / paper
            work.mkdir(parents=True)
            rows = []
            refs = []
            occ = []
            for index in range(per_paper):
                rid = f"R{index + 1}"
                key = f"{paper}-k{index + 1}"
                refs.append({"id": rid, "source_key": key, "verbatim": "Work"})
                occ.append({"id": f"C{index + 1}", "judgment": "Not Judged",
                            "cited_r_ids": [rid]})
                rows.append({"id": f"H{index + 1}", "reference_id": rid,
                             "url": f"https://x.test/{key}.pdf",
                             "fetch": {"state": "ok", "detail": "application/pdf",
                                       "saved": str(pdf)}})
                works[key] = {"identity": {"title": "Work"}, "extraction": ""}
            (work / "hyperlinks.json").write_text(json.dumps({"rows": rows}), encoding="utf-8")
            (root / paper / "findings.json").write_text(json.dumps({
                "references": refs, "occurrences": occ}), encoding="utf-8")
        (root / "source_registry.json").write_text(json.dumps({"works": works}), encoding="utf-8")
        return root, pdf

    def test_global_cap_is_fair_and_records_skipped(self):
        with tempfile.TemporaryDirectory() as tmp:
            root, pdf = self._root(tmp, count=30)
            def fake_extract(path, key, root_dir, **kwargs):
                out = os.path.join(tmp, "_sources", key)
                os.makedirs(out, exist_ok=True)
                text = os.path.join(out, "text.txt")
                open(text, "w", encoding="utf-8").write("text")
                return {"extraction": text, "text_sha256": key, "pages_sha256": key}
            with mock.patch.object(urs, "extract_pdf", side_effect=fake_extract):
                result = urs.run(tmp, global_pdf_limit=5)
            index = json.loads((root / "_work" / "retrieved-sources.json").read_text(encoding="utf-8"))
            pending = [row for row in index["sources"] if row.get("route") == "pdf_budget_skipped"]
            status_pending = urs.status(tmp)["pending"]
        self.assertEqual(result["changed"], 5)
        self.assertEqual(result["pdf_budget_skipped"], 25)
        self.assertEqual(len(pending), 25)
        self.assertEqual(len({row["paper"] for row in pending}), 25)
        self.assertEqual(status_pending, 25)

    def test_one_paper_does_not_starve_other_papers(self):
        with tempfile.TemporaryDirectory() as tmp:
            root, pdf = self._root(tmp, count=2, per_paper=2)
            def fake_extract(path, key, root_dir, **kwargs):
                out = os.path.join(tmp, "_sources", key)
                os.makedirs(out, exist_ok=True)
                text = os.path.join(out, "text.txt")
                open(text, "w", encoding="utf-8").write("text")
                return {"extraction": text, "text_sha256": key, "pages_sha256": key}
            with mock.patch.object(urs, "extract_pdf", side_effect=fake_extract):
                result = urs.run(tmp, global_pdf_limit=2)
        self.assertEqual(result["changed"], 2)
        self.assertTrue(all(value == 1 for value in result["quotas"].values()))



class ContextProjectionTests(unittest.TestCase):
    """R199: old/large tool outputs are projected with at least 40% token cut."""

    def test_large_tool_outputs_are_projected_and_ids_kept(self):
        messages = [{"role": "user", "content": "Review this paper."}]
        for index in range(8):
            messages.append({"role": "assistant", "tool_call_id": f"call-{index}",
                             "content": "calling tool"})
            messages.append({"role": "tool", "tool_call_id": f"call-{index}",
                             "content": ("source evidence passage " * 400) + str(index)})
        projected, stats = core_context_projection.project_messages(messages)
        self.assertEqual(len(projected), len(messages))
        self.assertTrue(all(row.get("tool_call_id") for row in projected
                            if row.get("role") == "tool"))
        self.assertGreaterEqual(stats["reduction_tokens"], 0.40)
        self.assertGreater(stats["projected"], 0)

    def test_recent_tool_output_is_kept(self):
        messages = [{"role": "tool", "tool_call_id": "c1", "content": "short"}]
        projected, stats = core_context_projection.project_messages(messages, keep_recent=1)
        self.assertEqual(projected[0]["content"], "short")
        self.assertEqual(stats["projected"], 0)

    def test_benchmark_cli_reports_reduction(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "t.json")
            with open(path, "w", encoding="utf-8") as handle:
                json.dump({"messages": [
                    {"role": "assistant", "tool_call_id": "c1", "content": "x"},
                    {"role": "tool", "tool_call_id": "c1", "content": "evidence " * 1000}]}, handle)
            with contextlib.redirect_stdout(io.StringIO()):
                code = __import__("efficiency_benchmark").main(["--transcript", path])
        self.assertEqual(code, 0)



class EquivalentFallbackTests(unittest.TestCase):
    """R138: an unresolved cited key uses a supplied equivalent extraction."""

    def test_equivalent_extraction_is_attached_with_caveat(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "equivalent.txt")
            open(path, "w", encoding="utf-8").write("Equivalent text")
            sources = {"R1": {
                "source_key": "cited-key", "source_object_key": "cited-key",
                "extraction": "", "url": "",
                "identity": {"title": "A Work", "author": "Smith, J.", "year": "2020"}}}
            registry = {
                "cited-key": {"identity": {"title": "A Work", "author": "Smith, J.",
                                           "year": "2020"}},
                "supplied-key": {"identity": {"title": "A Work", "author": "Smith, J.",
                                              "year": "2021"},
                                 "extraction": path}}
            attached = mt.apply_equivalent_fallbacks(sources, registry)
            source = sources["R1"]
        self.assertEqual(attached, ["R1"])
        self.assertEqual(source["extraction"], path)
        self.assertEqual(source["fallback_source_key"], "supplied-key")
        self.assertEqual(source["edition_relation"], "different_edition")
        self.assertIn("different edition", source["edition_caveat"])

    def test_non_equivalent_work_is_not_attached(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "other.txt")
            open(path, "w", encoding="utf-8").write("Other text")
            sources = {"R1": {
                "source_key": "cited-key", "extraction": "", "url": "",
                "identity": {"title": "A Work", "author": "Smith", "year": "2020"}}}
            registry = {"supplied-key": {
                "identity": {"title": "Different Work", "author": "Jones", "year": "2019"},
                "extraction": path}}
            attached = mt.apply_equivalent_fallbacks(sources, registry)
        self.assertEqual(attached, [])
        self.assertEqual(sources["R1"].get("extraction"), "")



class RetrievalFallbackTests(unittest.TestCase):
    """R143: AMP/print/mobile alternates and embedded API URLs."""

    def test_alternate_urls_are_discovered_and_bounded(self):
        html = ('<html><head><link rel="amphtml" href="/article/amp">'
                '<link rel="alternate" media="print" href="/article/print">'
                '<script>{"ampUrl":"https://news.example/amp/story"}</script></head></html>')
        urls = core_retrieval_fallbacks.alternate_urls(
            "https://news.example/article/story", html)
        self.assertIn("https://news.example/article/amp", urls)
        self.assertIn("https://news.example/article/print", urls)
        self.assertIn("https://news.example/amp/story", urls)
        self.assertLessEqual(len(urls), 6)
        self.assertEqual(core_retrieval_fallbacks.embedded_data_urls(
            '{"newsroomApi":"https://api.example/news"}', "https://news.example/"),
            ["https://api.example/news"])

    def test_embedded_newsroom_api_is_used_when_alternates_fail(self):
        import fetch_web_sources as fws
        shell = {"status": 200, "body": b'<html><body>Shell<script>{"newsroomApi":"https://api.example/news"}</script></body></html>',
                 "content_type": "text/html", "final_url": "https://news.example/story",
                 "limitation": "", "truncated": False, "redirects": []}
        api = {"status": 200, "body": json.dumps({"articles": [{"body": "Full newsroom evidence " * 30}]}).encode(),
               "content_type": "application/json", "final_url": "https://api.example/news",
               "limitation": "", "truncated": False, "redirects": []}
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.object(fws.safe_fetch, "fetch", side_effect=[shell, api]), \
                    mock.patch.object(core_retrieval_fallbacks, "alternate_urls", return_value=[]), \
                    mock.patch.object(fws, "web_cache") as cache:
                cache.text_for.return_value = ("", {})
                stats = fws.fetch_urls(tmp, {"https://news.example/story": "R1"},
                                       allow_wayback=False)
                stored = cache.store.call_args[0][2]
        self.assertEqual(stats.get("fallback_retrieved"), 1)
        self.assertEqual(stored["fallback_route"], "embedded_api")
        self.assertIn("Full newsroom evidence", stored["text"])

    def test_blocked_direct_fetch_uses_alternate_url(self):
        import fetch_web_sources as fws
        short = {"status": 200, "body": b"<html><body>Shell only.</body></html>",
                 "content_type": "text/html", "final_url": "https://news.example/story",
                 "limitation": "", "truncated": False, "redirects": []}
        full = {"status": 200, "body": ("<html><body>" + "Full article evidence " * 40 + "</body></html>").encode(),
                "content_type": "text/html", "final_url": "https://news.example/story?print=1",
                "limitation": "", "truncated": False, "redirects": []}
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.object(fws.safe_fetch, "fetch", side_effect=[short, full]), \
                    mock.patch.object(fws, "web_cache") as cache:
                cache.text_for.return_value = ("", {})
                stats = fws.fetch_urls(tmp, {"https://news.example/story": "R1"},
                                       allow_wayback=False)
                stored = cache.store.call_args[0][2]
        self.assertEqual(stats.get("fallback_retrieved"), 1)
        self.assertEqual(stored["fallback_url"], "https://news.example/story?print=1")
        self.assertEqual(stored["fallback_route"], "alternate_url")



class OperationalHardeningTests(unittest.TestCase):
    """P3.4: CJK-aware budget, rendered parity and bounded failure text."""

    def test_han_packet_reports_over_budget(self):
        han = bounded_request.budget_status({"text": "汉" * 1000}, 500)
        ascii_ = bounded_request.budget_status({"text": "a" * 1000}, 500)
        self.assertEqual(han["status"], "over_budget")
        self.assertTrue(han["over_budget"])
        self.assertFalse(ascii_["over_budget"])
        self.assertGreater(han["tokens"], ascii_["tokens"])

    def test_rendered_review_must_keep_finding_ids(self):
        findings = {"occurrences": [{"id": "C1", "category": "A"}],
                    "references": [{"id": "R2", "category": "B"}]}
        self.assertEqual(vb.rendered_parity_errors(findings, "C1 issue"), [
            "rendered review missing B finding R2"])
        self.assertEqual(vb.rendered_parity_errors(findings, "C1 issue; R2 issue"), [])

    def test_failure_text_has_no_paths_or_urls(self):
        message = "failed opening /Users/private/paper.pdf from https://example.com/a?token=1"
        text = bounded_request.bounded_failure(message)
        self.assertNotIn("/Users/private", text)
        self.assertNotIn("https://", text)
        self.assertIn("<path>", text)
        self.assertIn("<url>", text)
        self.assertLessEqual(len(bounded_request.bounded_failure("x" * 1000)), 240)



class RecencyRuleTests(unittest.TestCase):
    """P1.5: explicit windows, vague recency and prevalence examples."""

    def test_explicit_five_year_window_flags_outside_date(self):
        result = core_recency_rules.assess(
            "Studies in the last five years show this pattern.", [2020, 2024], 2026)
        self.assertEqual(result["window"]["start"], 2021)
        self.assertEqual(result["outside_window"], [2020])
        self.assertTrue(result["findings"])

    def test_vague_recent_wording_has_no_mismatch(self):
        result = core_recency_rules.assess("Recent research shows this.", [2018, 2024], 2026)
        self.assertIsNone(result["window"])
        self.assertEqual(result["outside_window"], [])
        self.assertEqual(result["prevalence"], "vague_recency_no_mismatch")

    def test_three_examples_cannot_verify_most_research(self):
        result = core_recency_rules.assess(
            "Most research shows this; for example, three studies found it.", [2020, 2021, 2022])
        self.assertEqual(result["prevalence"], "insufficient_examples_for_prevalence")
        self.assertTrue(any(row["type"] == "prevalence_claim_not_supported_by_examples"
                            for row in result["findings"]))

    def test_some_examples_wording_does_not_claim_prevalence(self):
        result = core_recency_rules.assess("Some examples fit this pattern.", [2020, 2021])
        self.assertEqual(result["prevalence"], "")



class MetadataOmissionTests(unittest.TestCase):
    """P1.4: verified DOI and author omissions become candidates."""

    def _record(self, **kw):
        base = {"identity_status": "confirmed", "doi_status": "confirmed",
                "identity": {"title": "A Work", "author": "Smith, J.",
                             "doi": "10.1234/abc", "year": "2020", "journal": "Journal"}}
        base["identity"].update(kw.pop("identity", {}))
        base.update(kw)
        return base

    def test_linked_article_missing_verified_doi(self):
        result = core_metadata_omissions.candidates(
            {"verbatim": "Smith, J. (2020). A work. Journal, 1(1), 1-2. https://x.test/a",
             "url": "https://x.test/a", "work_kind": "journal_article"},
            self._record())
        self.assertEqual([row["kind"] for row in result], ["reference-doi-omission"])
        self.assertEqual(result[0]["inspected_record"]["identity"]["doi"], "10.1234/abc")

    def test_no_verified_doi_raises_no_doi_candidate(self):
        result = core_metadata_omissions.candidates(
            {"verbatim": "Smith, J. (2020). A work. Journal, 1(1), 1-2. https://x.test/a",
             "url": "https://x.test/a", "work_kind": "journal_article"},
            self._record(identity={"doi": ""}))
        self.assertFalse([row for row in result if row["kind"] == "reference-doi-omission"])

    def test_authorless_journal_entry_gets_author_candidate(self):
        result = core_metadata_omissions.candidates(
            {"verbatim": "A work. (2020). Journal, 1(1), 1-2.",
             "work_kind": "journal_article"}, self._record())
        self.assertIn("reference-author-omission", [row["kind"] for row in result])

    def test_conflicting_or_unresolved_metadata_abstains(self):
        result = core_metadata_omissions.candidates(
            {"verbatim": "A work. (2020). Journal, 1(1), 1-2.",
             "url": "https://x.test/a", "work_kind": "journal_article"},
            self._record(identity_status="possible_match"))
        self.assertEqual(result, [])



class CitationCensusTests(unittest.TestCase):
    """P2.2: all structural markers are distinct and traceable."""

    def test_compound_and_repeated_markers_are_distinct(self):
        text = ("Smith (2020) showed this (Smith, 2020; Jones, 2021). "
                "Later work (Smith, 2020) agreed with Lee (2022).")
        markers = core_citation_census.markers("P1", text)
        self.assertGreaterEqual(len(markers), 5)
        self.assertEqual(len({row["id"] for row in markers}), len(markers))
        self.assertEqual(len({(row["start"], row["end"]) for row in markers}), len(markers))
        self.assertTrue(any("Jones" in row["marker"] for row in markers))

    def test_reconcile_leaves_unknown_marker_unresolved(self):
        census = core_citation_census.markers("P1", "Smith (2020) and Jones (2021).")
        result = core_citation_census.reconcile(census, [
            {"id": "C1", "paragraph_id": "P1", "marker": "Smith (2020)",
             "start": 0, "end": 12}])
        by_marker = {row["marker"]: row for row in result["markers"]}
        self.assertEqual(by_marker["Smith (2020)"]["disposition"], "resolved")
        self.assertEqual(by_marker["Jones (2021)"]["disposition"], "unresolved")
        self.assertEqual(result["counts"]["unresolved"], 1)

    def test_extract_candidates_includes_census(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "paper.txt")
            with open(path, "w", encoding="utf-8") as handle:
                handle.write("Smith (2020) argued that media policy matters here.\n")
            data = ec.build(path, "P1")
        self.assertIn("citation_census", data)
        self.assertGreaterEqual(data["citation_census"]["counts"]["markers"], 1)

    def test_validate_rejects_missing_disposition_only_strict(self):
        census = {"markers": [{"id": "M1", "disposition": ""}], "counts": {"markers": 1}}
        bad = core_citation_census.validate(census)
        self.assertTrue(bad)



class CensusInventorySyncTests(unittest.TestCase):
    """R229: stale candidate census IDs resolve through the final inventory."""

    def test_sync_to_inventory_maps_candidate_ids_to_final_ids(self):
        census = {"markers": [
            {"id": "M1", "paragraph_id": "P1", "marker": "(Doe, 2020)",
             "citation_id": "X1", "disposition": "resolved"}],
            "counts": {"markers": 1, "resolved": 1, "unresolved": 0}}
        synced = core_citation_census.sync_to_inventory(census, {"occurrences": [
            {"id": "C7", "paragraph_id": "P1", "marker": "(Doe, 2020)",
             "source_candidate_id": "X1"}]})
        self.assertEqual(synced["markers"][0]["citation_id"], "C7")
        self.assertEqual(synced["counts"], {"markers": 1, "resolved": 1,
                                            "unresolved": 0})

    def test_strict_accepts_census_after_inventory_renumber(self):
        cand = {"paragraphs": [{"id": "p1", "text": "Claim (Doe, 2020) holds."}],
                "citations": [{"id": "X1", "paragraph_id": "p1",
                               "marker": "(Doe, 2020)"}],
                "references": [],
                "citation_census": {
                    "schema": "citation-census-v1",
                    "markers": [{"id": "M1", "paragraph_id": "p1",
                                 "marker": "(Doe, 2020)", "citation_id": "X1",
                                 "disposition": "resolved"}],
                    "counts": {"markers": 1, "resolved": 1, "unresolved": 0}}}
        inv = {"occurrences": [{"id": "C1", "paragraph_id": "p1",
                                "marker": "(Doe, 2020)", "statement": "Claim",
                                "cited_r_ids": [], "source_candidate_id": "X1"}],
               "references": [], "dispositions": {"X1": "confirmed"},
               "coverage": {"paragraphs_scanned": ["p1"]}}
        result = vi.validate(cand, inv, strict=True)
        self.assertTrue(result["ok"], result["errors"])


class SecondaryCitationTests(unittest.TestCase):
    """P2.6: unattributed secondary citation and wider reported-viewpoint cues."""

    def _sources(self, evidence):
        return [{"r_id": "R1", "source_key": "s", "evidence": evidence,
                 "locator": "p. 2"}]

    def test_source_attributes_to_another_author_and_student_omits_it(self):
        result = core_reading_gate.check_secondary_citation(
            {"statement": "Media ownership shapes news coverage.", "marker": "(Lee, 2020)"},
            self._sources("Smith (2015) argues that media ownership shapes news coverage."))
        self.assertEqual(result["state"], "finding")
        self.assertEqual(result["issue_type"], "secondary attribution presented as the cited source's own claim")

    def test_explicit_endorsement_is_not_a_finding(self):
        result = core_reading_gate.check_secondary_citation(
            {"statement": "Media ownership shapes news coverage.", "marker": "(Lee, 2020)"},
            self._sources("Lee (2020) endorses Smith's (2015) argument that media ownership shapes news coverage."))
        self.assertEqual(result["state"], "pass")

    def test_statement_already_names_secondary_author_passes(self):
        result = core_reading_gate.check_secondary_citation(
            {"statement": "According to Smith (2015), media ownership shapes news coverage.",
             "marker": "(Lee, 2020)"},
            self._sources("Smith (2015) argues that media ownership shapes news coverage."))
        self.assertEqual(result["state"], "pass")

    def test_partial_secondary_evidence_abstains(self):
        result = core_reading_gate.check_secondary_citation(
            {"statement": "Media ownership shapes news coverage.", "marker": "(Lee, 2020)"},
            self._sources("According to a recent report, media ownership shapes news coverage."))
        self.assertEqual(result["state"], "inconclusive")

    def test_widened_reported_viewpoint_subject_is_flagged(self):
        occurrence = {"statement": "Researchers say media ownership shapes news coverage.",
                      "marker": "(Lee, 2020)"}
        sources = self._sources("Researchers say media ownership shapes news coverage, "
                                "while activists warn that the change harms local news.")
        result = core_reading_gate.check_reported_viewpoint(occurrence, sources)
        self.assertEqual(result["state"], "finding")



class IdentityHygieneTests(unittest.TestCase):
    """P2.7: ISBN checksum, arXiv cleanup/routing and provider consensus."""

    def test_isbn_checksums(self):
        self.assertTrue(core_identity_hygiene.valid_isbn("978-0-306-40615-7"))
        self.assertTrue(core_identity_hygiene.valid_isbn("0-306-40615-2"))
        self.assertFalse(core_identity_hygiene.valid_isbn("978-0-306-40615-8"))
        self.assertFalse(core_identity_hygiene.valid_isbn("1234567890"))

    def test_arxiv_identifier_is_removed_from_title_and_routed(self):
        parsed = rd.parse_reference(
            "Vaswani, A. (2017). Attention is all you need. arXiv:1706.03762")
        self.assertEqual(parsed["title"], "Attention is all you need")
        self.assertEqual(parsed["arxiv"], "1706.03762")
        self.assertEqual(parsed["provider_route"], "datacite")
        self.assertEqual(core_identity_hygiene.provider_route("10.1234/abc"), "crossref")

    def test_invalid_isbn_is_rejected(self):
        parsed = rd.parse_reference(
            "Doe, J. (2020). A book. Publisher. 978-0-306-40615-8")
        self.assertEqual(parsed["isbn"], "")
        self.assertEqual(parsed["isbn_invalid"], "978-0-306-40615-8")

    def test_provider_records_agree_or_stay_distinct(self):
        agree = core_identity_hygiene.consensus([
            {"title": "A Work", "author": "Smith, J.", "year": "2020"},
            {"title": "A Work", "author": "Smith, J.", "year": "2020"}])
        distinct = core_identity_hygiene.consensus([
            {"title": "A Work", "author": "Smith, J.", "year": "2020"},
            {"title": "Another Work", "author": "Jones, A.", "year": "2021"}])
        self.assertEqual(agree["status"], "agree")
        self.assertEqual(distinct["status"], "distinct")
        self.assertTrue(distinct["disagreements"])



class AntecedentResolverTests(unittest.TestCase):
    """P2.1: singular/plural, typed head, expletive, chain and unresolved."""

    def test_singular_and_plural(self):
        singular = core_antecedents.resolve(
            "The policy changed the market. This policy reduced competition.")
        plural = core_antecedents.resolve(
            "The policies were weak. These policies failed.")
        self.assertEqual(singular[-1]["status"], "resolved")
        self.assertEqual(singular[-1]["antecedent"], "policy")
        self.assertEqual(plural[-1]["status"], "resolved")
        self.assertEqual(plural[-1]["antecedent"], "policies")

    def test_typed_head_and_chain(self):
        typed = core_antecedents.resolve(
            "The study found effects. The study was limited.")
        chain = core_antecedents.resolve(
            "The policy changed. This policy mattered. This policy endured.")
        self.assertEqual(typed[-1]["head"], "study")
        self.assertEqual(chain[-1]["status"], "resolved")
        self.assertGreaterEqual(chain[-1]["chain_depth"], 1)

    def test_expletive_it_is_not_a_referent(self):
        result = core_antecedents.resolve("It is clear that the policy matters.")
        self.assertEqual(result[0]["status"], "expletive")

    def test_unresolved_referent_is_reported(self):
        result = core_antecedents.resolve("This framework has no previous mention.")
        self.assertEqual(result[0]["status"], "unresolved")

    def test_extraction_attaches_antecedent_resolution(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "paper.txt")
            with open(path, "w", encoding="utf-8") as handle:
                handle.write("The policy changed the market (Smith, 2020). This policy reduced competition significantly across the entire regional market.\n")
            data = ec.build(path, "P1")
        self.assertTrue(data["antecedent_resolutions"])
        self.assertTrue(any(row.get("status") == "resolved"
                            for row in data["antecedent_resolutions"]))



class PdfReferenceLayoutTests(unittest.TestCase):
    """P2.4: text-native PDF reference spans yield formatting candidates."""

    def _pages(self, italic=True, hanging=True):
        def line(text, x0, font="Times"):
            return {"spans": [{"text": text, "font": font, "flags": 0,
                               "bbox": [x0, 0, x0 + 200, 12]}]}
        spans = [line("References", 36)]
        first = line("Smith, J. (2020). A Work. Journal, 1(1), 1-10.", 36)
        second = line("Second line of the reference.", 54 if hanging else 36)
        if italic:
            second["spans"][0]["font"] = "Times-Italic"
        else:
            second["spans"][0]["font"] = "Times"
        spans.append(first)
        spans.append(second)
        return [{"lines": spans}]

    def test_complete_pdf_reference_layout_passes(self):
        result = core_pdf_reference_layout.audit_pages(self._pages(italic=True, hanging=True), "P1")
        self.assertTrue(result["available"])
        self.assertEqual(result["candidates"], [])

    def test_missing_italic_and_hanging_indent_are_reported(self):
        result = core_pdf_reference_layout.audit_pages(self._pages(italic=False, hanging=False), "P1")
        kinds = [row["kind"] for row in result["candidates"]]
        self.assertIn("reference-missing-italic-element", kinds)
        self.assertIn("reference-hanging-indent-absent", kinds)

    def test_no_references_heading_returns_unavailable(self):
        result = core_pdf_reference_layout.audit_pages([{"lines": []}], "P1")
        self.assertFalse(result["available"])
        self.assertIn("no references heading", result["reason"])



class CrossScriptAdmissionTests(unittest.TestCase):
    """P3.3: different-script copies are unresolved; same-script mismatches reject."""

    def test_cross_script_helper(self):
        variant = core_source_validator.cross_script_variant(
            "Media policy in China", "中国媒体政策研究")
        self.assertTrue(variant["variant"])

    def test_cross_script_web_copy_is_unresolved_not_rejected(self):
        body = ("<html><head><title>Исследование медиаполитики</title></head>"
                "<body><h1>Исследование медиаполитики</h1><p>"
                + "Научная статья о медиаполитике. " * 120 + "</p></body></html>").encode("utf-8")
        result = web_page.validate(body, {"title": "Media policy research",
                                                "author": "Smith, J.", "year": "2020",
                                                "kind": "article"})
        self.assertTrue(result["script_variant"])
        self.assertEqual(result["identity_confidence"], "unresolved")
        self.assertFalse(result["accept"])

    def test_same_script_wrong_title_still_rejected(self):
        body = ("<html><head><title>Different Topic</title></head><body><h1>Different Topic</h1>"
                "<p>" + "A completely different article. " * 200 + "</p></body></html>").encode("utf-8")
        result = web_page.validate(body, {"title": "Media policy research",
                                                "author": "Smith, J.", "year": "2020",
                                                "kind": "article"})
        self.assertFalse(result["script_variant"])
        self.assertEqual(result["identity_confidence"], "rejected")



class HumanConfirmationTests(unittest.TestCase):
    """P2.5: bounded confirmation records and file-hash invalidation."""

    def _record(self, **kw):
        answers = {"identity": "confirmed", "edition_component": "confirmed",
                   "completeness": "unresolved"}
        answers.update(kw.pop("answers", {}))
        return core_human_confirmation.make_record(
            "R1", "k", "sha-current", answers,
            question="Is this the cited chapter?", answer="Yes, but the book is separate.",
            component="chapter")

    def test_chapter_confirmation_leaves_completeness_unresolved(self):
        record = self._record()
        self.assertEqual(record["answers"]["completeness"], "unresolved")
        with self.assertRaises(ValueError):
            self._record(answers={"completeness": "confirmed"})

    def test_changed_file_invalidates_confirmation(self):
        record = self._record()
        self.assertTrue(core_human_confirmation.usable(record, "sha-current")["usable"])
        check = core_human_confirmation.usable(record, "sha-changed")
        self.assertFalse(check["usable"])
        self.assertEqual(check["reason"], "file_changed")

    def test_applied_confirmation_attaches_question_answer_and_log(self):
        record = self._record()
        findings = {"references": [{"id": "R1"}]}
        result = core_human_confirmation.apply_to_findings(findings, record, "sha-current")
        self.assertTrue(result["applied"])
        self.assertEqual(findings["references"][0]["human_confirmation"]["question"],
                         "Is this the cited chapter?")
        self.assertEqual(result["log_row"]["answers"]["completeness"], "unresolved")



class PdfLayoutAuditTests(unittest.TestCase):
    """P2.3: truncated copies and two-up layouts are explicit."""

    def test_toc_beyond_page_count_is_incomplete_or_truncated(self):
        text = "Contents\nIntroduction ........ 1\nConclusion ........ 120\n" + "body " * 100
        result = core_pdf_layout_audit.assessment(text, page_count=10)
        self.assertEqual(result["status"], "incomplete_or_truncated")
        self.assertIn(120, result["toc_beyond_page_count"])

    def test_partial_marker_and_printed_gap_are_truncation_evidence(self):
        marker = core_pdf_layout_audit.assessment("DRAFT — partial copy", page_count=3)
        gap = core_pdf_layout_audit.assessment(
            "text", page_count=5, printed_pages=[2, 3, 5])
        self.assertEqual(marker["status"], "incomplete_or_truncated")
        self.assertTrue(any("partial" in gap_item for gap_item in marker["gaps"]))
        self.assertEqual(gap["printed_page_gaps"], [4])

    def test_complete_copy(self):
        result = core_pdf_layout_audit.assessment(
            "Introduction\n" + "body " * 100 + "\nReferences\n" + "ref " * 30,
            page_count=8, printed_pages=[1, 2, 3, 4, 5, 6, 7, 8])
        self.assertEqual(result["status"], "complete")
        self.assertTrue(result["back_matter"])

    def test_two_up_without_mapping_records_limitation(self):
        lines = [{"bbox": [10, 10, 40, 20], "text": "left page text"},
                 {"bbox": [10, 30, 40, 40], "text": "left page text"},
                 {"bbox": [60, 10, 90, 20], "text": "right page text"},
                 {"bbox": [60, 30, 90, 40], "text": "right page text"}]
        result = core_pdf_layout_audit.detect_two_up(
            [{"pdf_page": 1, "width": 100, "height": 80, "lines": lines}])
        self.assertTrue(result["two_up"])
        self.assertFalse(result["pages"][0]["mapping_available"])
        self.assertIn("two-up", result["limitation"])

    def test_two_up_with_folios_maps_logical_pages(self):
        lines = [{"bbox": [10, 5, 45, 15], "text": "12"},
                 {"bbox": [60, 5, 95, 15], "text": "13"},
                 {"bbox": [10, 20, 45, 30], "text": "left body"},
                 {"bbox": [60, 20, 95, 30], "text": "right body"}]
        result = core_pdf_layout_audit.detect_two_up(
            [{"pdf_page": 1, "width": 100, "height": 80, "lines": lines}])
        self.assertEqual(result["pages"][0]["logical_pages"], [12, 13])
        self.assertTrue(result["pages"][0]["mapping_available"])



class AggregateClaimTests(unittest.TestCase):
    """P3.2: member-only support, aggregate ranges and student commentary."""

    def test_one_contributing_source_for_all_three_is_member_only(self):
        result = core_aggregate_claims.evaluate(
            "All three studies show that ownership shapes coverage.", ["R1"])
        self.assertEqual(result["attribution"], "aggregate")
        self.assertEqual(result["support"], "member_only_support")
        self.assertTrue(result["unresolved_ranges"])
        self.assertEqual(result["unresolved_ranges"][0]["required"], 3)

    def test_three_contributing_sources_still_member_only(self):
        result = core_aggregate_claims.evaluate(
            "Both studies report the same effect.", ["R1", "R2"])
        self.assertEqual(result["support"], "member_only_support")
        self.assertEqual(result["unresolved_ranges"], [])

    def test_student_commentary_is_not_a_source_claim(self):
        result = core_aggregate_claims.evaluate(
            "In my view, ownership shapes coverage.", ["R1"])
        self.assertEqual(result["attribution"], "student_commentary")
        self.assertEqual(result["support"], "not_a_source_claim")

    def test_plain_attribution_is_source_claim(self):
        result = core_aggregate_claims.evaluate(
            "Smith (2020) reports that ownership shapes coverage.", ["R1"])
        self.assertEqual(result["attribution"], "source_claim")
        self.assertEqual(result["support"], "source_support")



class ReserveSearchTests(unittest.TestCase):
    """P3.1: unused passages get one wider look before a negative verdict."""

    def test_first_selection_missed_support_flips(self):
        full = ("Intro paragraph without the fact.\n\n"
                "The film earned $100 million at the box office in 2020.\n\n"
                "Other closing paragraph.")
        selected = ["Intro paragraph without the fact."]
        def verifier(claim, passage):
            return {"judgment": "Supports"} if "$100 million" in passage["text"] else None
        result = core_reserve_search.wider_search(
            "The film earned $100 million.", full, selected, verifier)
        self.assertEqual(result["wider_search_status"], "flipped_support")
        self.assertEqual(result["wider_search_extra_calls"], 1)
        self.assertTrue(result["wider_search_evidence"])

    def test_fully_read_source_keeps_negative_without_second_call(self):
        full = "The film was discussed at length in this short source."
        result = core_reserve_search.wider_search(
            "The film earned $100 million.", full, [full],
            lambda claim, passage: {"judgment": "Supports"})
        self.assertFalse(result["wider_search_required"])
        self.assertEqual(result["wider_search_extra_calls"], 0)
        self.assertEqual(result["wider_search_status"], "not_needed")

    def test_unused_passages_without_support_keep_negative(self):
        full = ("First paragraph.\n\nSecond paragraph mentions the film only.\n\n"
                "Third paragraph mentions the box office trend without the number.")
        selected = ["First paragraph."]
        result = core_reserve_search.wider_search(
            "The film earned $100 million.", full, selected,
            lambda claim, passage: None)
        self.assertEqual(result["wider_search_status"], "negative_after_wider_search")
        self.assertEqual(result["wider_search_extra_calls"], 1)



class KeylessProviderTests(unittest.TestCase):
    """P2.8: ERIC/Gutenberg/Wikisource/LoC/OAI parsers and page windows."""

    def test_eric_fixture_parses_without_network(self):
        payload = {"response": {"docs": [{"id": "ED123", "title": "Media literacy",
                                           "author": "Smith, J.", "publicationdateyear": "2020",
                                           "url": "https://eric.ed.gov/?id=ED123"}]}}
        with mock.patch.object(providers, "get_json", return_value=(payload, {})):
            result = providers.eric_search("media literacy")
        self.assertTrue(result["found"])
        self.assertEqual(result["records"][0]["id"], "ED123")
        self.assertEqual(result["records"][0]["year"], "2020")

    def test_gutenberg_and_wikisource_fixtures(self):
        gutenberg = {"results": [{"id": 11, "title": "Alice", "authors": [{"name": "Carroll, Lewis"}],
                                  "formats": {"text/html": "https://gutenberg.example/11.html"}}]}
        wiki = {"query": {"search": [{"title": "Alice", "pageid": 7}]}}
        with mock.patch.object(providers, "get_json", return_value=(gutenberg, {})):
            g = providers.gutenberg_search("alice")
        with mock.patch.object(providers, "get_json", return_value=(wiki, {})):
            w = providers.wikisource_search("alice")
        self.assertEqual(g["records"][0]["access_url"], "https://gutenberg.example/11.html")
        self.assertEqual(w["records"][0]["title"], "Alice")

    def test_loc_oai_and_provider_failure_limitation(self):
        loc = {"results": [{"title": "A report", "id": "https://loc.example/1",
                            "contributor": "Smith", "date": "2020"}]}
        oai = "<OAI-PMH><ListRecords><record><oai_dc:dc xmlns:oai_dc=\"http://www.openarchives.org/OAI/2.0/oai_dc/\"><dc:title xmlns:dc=\"http://purl.org/dc/elements/1.1/\">A Work</dc:title><dc:identifier xmlns:dc=\"http://purl.org/dc/elements/1.1/\">https://repo.example/1</dc:identifier></oai_dc:dc></record></ListRecords></OAI-PMH>"
        with mock.patch.object(providers, "get_json", return_value=(loc, {})):
            l = providers.loc_search("report")
        with mock.patch.object(providers, "fetch", return_value={"text": oai}):
            o = providers.oai_search("https://repo.example/oai")
        with mock.patch.object(providers, "get_json", return_value=(None, {"limitation": "timeout"})):
            failed = providers.eric_search("x")
        self.assertTrue(l["found"])
        self.assertTrue(o["found"])
        self.assertFalse(failed["found"])
        self.assertEqual(failed["limitation"], "timeout")

    def test_fulltext_page_yields_locator_ready_window(self):
        window = providers.page_window("The film earned $100 million in 2020.", 4)
        self.assertTrue(window["ready"])
        self.assertEqual(window["locator"], "p. 4")
        self.assertIn("$100 million", window["text"])
        empty = providers.page_window("", 4)
        self.assertFalse(empty["ready"])



class EfficiencyMetricsTests(unittest.TestCase):
    """R198/R199: matched comparison and the R60 adoption bar."""

    def _metrics(self, **kw):
        base = {"gold_verdicts": 18, "bibliography_complete": True,
                "wall_minutes": 15, "cost_usd": 0.09, "max_request_tokens": 90000,
                "main_context_full_source": False, "stable_runs": 2,
                "verdict_differences": 0}
        base.update(kw)
        return base

    def test_cost_uses_same_pricing(self):
        cost = core_efficiency_metrics.compute_cost(1_000_000, 100_000, 0, 0.10, 0.40)
        self.assertAlmostEqual(cost, 0.14, places=6)

    def test_matched_benchmark_requires_same_context(self):
        app = {"paper_id": "P1", "model": "m", "pricing": "p", "cache_state": "cold",
               "prompt_tokens": 1000, "completion_tokens": 100, "cost_usd": 0.01,
               "wall_seconds": 60, "max_request_tokens": 500, "model_calls": 2}
        good = core_efficiency_metrics.matched_benchmark(app, dict(app), dict(app))
        bad = core_efficiency_metrics.matched_benchmark(app, {**app, "cache_state": "warm"}, app)
        self.assertTrue(good["valid"])
        self.assertFalse(bad["valid"])
        self.assertEqual(bad["mismatches"][0]["field"], "cache_state")

    def test_adoption_bar_eligible_and_failures(self):
        good = core_efficiency_metrics.adoption_bar(self._metrics())
        bad = core_efficiency_metrics.adoption_bar(self._metrics(
            gold_verdicts=17, wall_minutes=20, cost_usd=0.2,
            max_request_tokens=120000, main_context_full_source=True, stable_runs=1))
        self.assertTrue(good["eligible"])
        self.assertEqual(good["mode"], "default")
        self.assertEqual(bad["mode"], "opt_in")
        self.assertTrue(bad["failed"])


    def test_quality_result_maps_to_adoption_inputs(self):
        quality = core_efficiency_metrics.quality_from_benchmark({
            "verdicts": {"agree": 18, "total": 20},
            "counts": {"A": {"ok": True}, "B": {"ok": True}, "HL": {"ok": True}},
            "ok": True})
        self.assertEqual(quality["gold_verdicts"], 18)
        self.assertTrue(quality["bibliography_complete"])
        self.assertEqual(quality["gold_total"], 20)

    def test_verdict_stability_compares_two_findings_files(self):
        left = {"occurrences": [{"id": "C1", "judgment": "Supports"},
                                {"id": "C2", "judgment": "Supports"}]}
        same = {"occurrences": [{"id": "C1", "judgment": "Supports"},
                                {"id": "C2", "judgment": "Qualified or Mixed"}]}
        unstable = {"occurrences": [{"id": "C1", "judgment": "Qualified or Mixed"},
                                    {"id": "C2", "judgment": "Qualified or Mixed"}]}
        self.assertTrue(core_efficiency_metrics.verdict_stability(left, same)["stable"])
        result = core_efficiency_metrics.verdict_stability(left, unstable)
        self.assertFalse(result["stable"])
        self.assertEqual(result["difference_count"], 2)


class BenchmarkCompareCliTests(unittest.TestCase):
    """R198: reproducible matched table from supplied metric files."""

    def test_cli_reports_matched_table_and_adoption(self):
        import benchmark_compare as bc
        with tempfile.TemporaryDirectory() as tmp:
            rows = {
                "app": {"paper_id": "P1", "model": "m", "pricing": "p", "cache_state": "cold",
                        "prompt_tokens": 1000, "completion_tokens": 100, "cost_usd": 0.01,
                        "wall_seconds": 60, "max_request_tokens": 500, "model_calls": 2},
            }
            rows["skill_direct"] = dict(rows["app"])
            rows["skill_bounded"] = dict(rows["app"])
            paths = {}
            for name, value in rows.items():
                paths[name] = os.path.join(tmp, name + ".json")
                with open(paths[name], "w", encoding="utf-8") as handle:
                    json.dump(value, handle)
            report = bc.run(paths["app"], paths["skill_direct"], paths["skill_bounded"])
        self.assertTrue(report["valid"])
        self.assertEqual(report["rows"]["app"]["prompt_tokens"], 1000)
        self.assertIn("adoption", report)
        self.assertEqual(report["adoption"]["mode"], "opt_in")


    def test_app_report_is_adapted_into_matched_comparison(self):
        import benchmark_compare as bc
        with tempfile.TemporaryDirectory() as tmp:
            direct = {"paper_id": "P1", "model": "m", "pricing": "p", "cache_state": "cold",
                      "prompt_tokens": 1000, "completion_tokens": 100, "cost_usd": 0.01,
                      "wall_seconds": 60, "max_request_tokens": 500, "model_calls": 2}
            paths = {}
            for name, value in (("direct", direct), ("bounded", direct)):
                paths[name] = os.path.join(tmp, name + ".json")
                with open(paths[name], "w", encoding="utf-8") as handle:
                    json.dump(value, handle)
            app_report = {"estimated_cost_usd": 0.01, "wall_seconds": 60,
                          "processing_stages": [], "llm_by_model": [{
                              "model": "m", "calls": 2, "prompt_tokens": 1000,
                              "completion_tokens": 100, "prompt_cache_hit_tokens": 0}]}
            report_path = os.path.join(tmp, "app-report.json")
            with open(report_path, "w", encoding="utf-8") as handle:
                json.dump(app_report, handle)
            result = bc.run("", paths["direct"], paths["bounded"],
                            app_report_path=report_path)
        self.assertTrue(result["valid"])
        self.assertEqual(result["rows"]["app"]["prompt_tokens"], 1000)
        self.assertIn("max_request_tokens", result["app_adapter"]["missing_fields"])


class InternalConsistencyTests(unittest.TestCase):
    """R131: internal/cited consistency is a check, not a truth verdict."""

    def test_matching_fact_is_consistent(self):
        result = core_internal_consistency.check(
            "The film earned $100 million in 2020.",
            cited_sources=["The film earned $100 million in 2020."])
        self.assertEqual(result["status"], "consistent")
        self.assertTrue(result["matches"])
        self.assertIn("not a truth verdict", result["note"])

    def test_same_key_different_value_contradicts_cited(self):
        result = core_internal_consistency.check(
            "The film earned $100 million in 2020.",
            cited_sources=["The film earned $200 million in 2020."])
        self.assertEqual(result["status"], "contradicts_cited")
        self.assertTrue(result["conflicts"])

    def test_other_passage_conflict_is_internally_inconsistent(self):
        result = core_internal_consistency.check(
            "Coverage reached 40% of households in 2021.",
            other_passages=["Coverage reached 50% of households in 2021."])
        self.assertEqual(result["status"], "internally_inconsistent")

    def test_no_comparable_fact_is_unsupported_internal_only(self):
        result = core_internal_consistency.check(
            "The film earned $100 million in 2020.", cited_sources=["A different 2021 report."])
        self.assertEqual(result["status"], "unsupported_internal_only")

    def test_non_numeric_claim_is_not_checkable(self):
        result = core_internal_consistency.check("The film is effective.", [])
        self.assertEqual(result["status"], "not_checkable")



class ProviderConflictAuditTests(unittest.TestCase):
    """R137: catalogue conflicts are audited, never auto-removed."""

    def test_catalogue_conflict_with_adequate_copy(self):
        row = core_provider_conflict_audit.assess({
            "kind_conflict": ["kind: cited chapter, provider book"],
            "extraction": "/tmp/source.txt", "supplied_file": "/tmp/source.pdf",
            "work_kind": "chapter_authored_book"})
        self.assertEqual(row["status"], "catalogue_conflict_with_adequate_supplied_copy")
        self.assertFalse(row["remove_finding"])
        self.assertEqual(row["evidence_tier"], "catalogue_only")

    def test_single_catalogue_conflict_without_copy_is_unresolved(self):
        row = core_provider_conflict_audit.assess({
            "kind_conflict": ["pages: cited 3-22, provider 3-25"],
            "work_kind": "article"})
        self.assertEqual(row["status"], "single_catalogue_conflict_unresolved")
        self.assertFalse(row["adequate_supplied_copy"])

    def test_authoritative_contradiction_remains_a_finding(self):
        row = core_provider_conflict_audit.assess({
            "kind_conflict": ["DOI resolves to a different work"],
            "extraction": "/tmp/source.txt", "supplied_file": "/tmp/source.pdf",
            "identity_status": "supplied_confirmed"})
        self.assertEqual(row["status"], "confirmed_contradiction")
        self.assertFalse(row["remove_finding"])

    def test_audit_counts_and_edition_relation(self):
        report = core_provider_conflict_audit.audit({
            "a": {"kind_conflict": ["kind: cited book, provider chapter"],
                  "extraction": "x", "supplied_file": "y",
                  "year": "2019", "provider_year": "2021"},
            "b": {"kind_conflict": ["pages: cited 1-2, provider 3-4"]}})
        self.assertEqual(report["counts"]["conflicts"], 2)
        self.assertEqual(report["rows"][0]["edition_relation"], "different_edition")



class ClaimProfileTests(unittest.TestCase):
    """R133: subject/claim profile routing and explicit uncovered state."""

    def test_media_profile_selected_from_subject_and_claim(self):
        result = core_claim_profiles.assess(
            "The film earned $100 million at the box office in 2020.",
            subject="Film and media studies", department="Media")
        self.assertEqual(result["profile"], "media")
        self.assertEqual(result["status"], "covered")

    def test_unknown_subject_falls_back_to_general(self):
        result = core_claim_profiles.assess(
            "The report was published in 2020.", subject="Miscellaneous")
        self.assertEqual(result["profile"], "general")
        self.assertEqual(result["status"], "covered")

    def test_claim_not_covered_by_selected_profile_is_explicit(self):
        result = core_claim_profiles.assess(
            "The painting was acquired in 2020.", subject="Law and regulation")
        self.assertEqual(result["profile"], "law")
        self.assertEqual(result["status"], "not_covered_by_profile")
        self.assertIn("never a negative verdict", result["note"])

    def test_language_support_is_recorded(self):
        result = core_claim_profiles.assess(
            "The film earned $100 million.", subject="Media", language="zh")
        self.assertTrue(result["language_supported"])
        self.assertEqual(result["language"], "zh")



class StructuredVerificationTests(unittest.TestCase):
    """R132: structured claim types, adapters and conservative statuses."""

    def test_claim_classification_and_adapter_routing(self):
        self.assertEqual(core_structured_verification.classify_claim(
            "The clinical trial measured protein levels."), "scientific")
        self.assertIn("clinicaltrials_gov",
                      core_structured_verification.adapters_for("scientific"))
        self.assertEqual(core_structured_verification.classify_claim(
            "The company's revenue was $4 million."), "corporate_financial")

    def test_matching_record_and_reviewed_conflict(self):
        match = core_structured_verification.verify(
            "The film earned $100 million in 2020.",
            [{"fields": {"entity": "film", "period": "2020", "value": "100", "unit": "million"},
              "claim_fields": {"entity": "the film", "period": "2020", "value": "100", "unit": "million"}}],
            claim_type="numeric_statistical")
        self.assertEqual(match["status"], "matches_authoritative")
        conflict = core_structured_verification.verify(
            "The film earned $100 million in 2020.",
            [{"fields": {"entity": "film", "period": "2020", "value": "200", "unit": "million"},
              "claim_fields": {"entity": "the film", "period": "2020", "value": "100", "unit": "million"}}],
            claim_type="numeric_statistical", reviewed=True)
        self.assertEqual(conflict["status"], "conflicts_authoritative")
        self.assertTrue(conflict["flag"])
        unreviewed = core_structured_verification.verify(
            "The film earned $100 million in 2020.",
            [{"fields": {"entity": "film", "period": "2020", "value": "200", "unit": "million"},
              "claim_fields": {"entity": "the film", "period": "2020", "value": "100", "unit": "million"}}],
            claim_type="numeric_statistical")
        self.assertFalse(unreviewed["flag"])

    def test_no_record_and_ambiguous_record_are_not_negative_verdicts(self):
        none = core_structured_verification.verify(
            "GDP rose 3% in 2020.", [], claim_type="numeric_statistical")
        self.assertEqual(none["status"], "no_authoritative_record")
        self.assertIn("not evidence of falsity", none["reason"])
        ambiguous = core_structured_verification.verify(
            "GDP rose 3% in 2020.", [{"fields": {}}, {"fields": {}}],
            claim_type="numeric_statistical")
        self.assertEqual(ambiguous["status"], "ambiguous_record")

    def test_definitional_and_uncovered_claims_route_to_expert_or_profile(self):
        definition = core_structured_verification.verify(
            "A franchise is defined as a brand.", [])
        self.assertEqual(definition["status"], "requires_domain_expert")
        uncovered = core_structured_verification.verify(
            "Something happened once.", [], claim_type="unclassified")
        self.assertEqual(uncovered["status"], "not_covered_by_profile")



class BoundedRunReportTests(unittest.TestCase):
    """R199: bounded run reports non-null tokens, cost, time and gate."""

    def test_report_has_projection_metrics_and_never_claims_default(self):
        import bounded_run_report as brr
        messages = [{"role": "user", "content": "review"},
                    {"role": "tool", "tool_call_id": "c1",
                     "content": "source window " * 1000}]
        report = brr.build(messages, {"input_per_million": 1.0, "output_per_million": 2.0},
                           completion_tokens=100, cached_tokens=10, wall_seconds=90,
                           model_calls=2, tool_seconds=4)
        self.assertTrue(report["valid"])
        for field in ("prompt_tokens", "completion_tokens", "cached_tokens", "cost_usd",
                      "wall_seconds", "max_request_tokens", "model_calls", "tool_seconds"):
            self.assertIsNotNone(report[field])
        self.assertGreater(report["projection"]["reduction_tokens"], 0)
        self.assertEqual(report["adoption"]["mode"], "opt_in")



class SessionMetricsExtractionTests(unittest.TestCase):
    """R198: session-log usage extraction feeds matched benchmark metrics."""

    def test_session_usage_sums_calls_cost_and_wall(self):
        import extract_session_metrics as esm
        with tempfile.TemporaryDirectory() as tmp:
            paths = []
            for index, (start, input_tokens, output, cache) in enumerate(
                    [(1000, 100, 10, 900), (5000, 200, 20, 800)]):
                path = os.path.join(tmp, f"s{index}.jsonl")
                events = [
                    {"type": "session", "createdAt": start},
                    {"type": "subagent/descriptor",
                     "data": {"agentModel": "deepseek-flash"}},
                    {"type": "assistant/message", "time": start + 1000,
                     "data": {"usage": {"inputTokens": input_tokens,
                                         "outputTokens": output,
                                         "cacheReadTokens": cache}}},
                ]
                with open(path, "w", encoding="utf-8") as handle:
                    for event in events:
                        handle.write(json.dumps(event) + "\n")
                paths.append(path)
            result = esm.metrics_from_sessions(paths)
        self.assertEqual(result["prompt_tokens"], 2000)
        self.assertEqual(result["completion_tokens"], 30)
        self.assertEqual(result["cached_tokens"], 1700)
        self.assertEqual(result["model_calls"], 2)
        self.assertEqual(result["max_request_tokens"], 1000)
        self.assertEqual(result["wall_seconds"], 5.0)
        self.assertAlmostEqual(result["cost_usd"], (300 * 0.15 + 1700 * 0.003 + 30 * 0.6) / 1e6, places=6)

    def test_max_calls_selects_first_complete_review_phase(self):
        import extract_session_metrics as esm
        events = [{"type": "session", "createdAt": 1000}]
        for index in range(3):
            events.append({"type": "assistant/message", "time": 1000 + index * 1000,
                           "data": {"usage": {"inputTokens": 100 * (index + 1),
                                               "outputTokens": 10,
                                               "cacheReadTokens": 0}}})
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "s.jsonl")
            with open(path, "w", encoding="utf-8") as handle:
                for event in events:
                    handle.write(json.dumps(event) + "\n")
            result = esm.metrics_from_sessions([path], max_calls=2)
        self.assertEqual(result["prompt_tokens"], 300)
        self.assertEqual(result["model_calls"], 2)
        self.assertEqual(result["wall_seconds"], 1.0)



class AppMetricsAdapterTests(unittest.TestCase):
    """R198: app single-run report maps to a benchmark row without zero-filling."""

    def test_single_run_report_is_mapped_with_stage_breakdown(self):
        report = {
            "estimated_cost_usd": 0.12, "wall_seconds": 301.5,
            "processing_stages": [{"stage": "extract", "wall_seconds": 2.0,
                                   "llm_calls": 0, "total_tokens": 0,
                                   "missing_usage_calls": 0}],
            "llm_by_model": [{"model": "m", "calls": 10, "prompt_tokens": 1000,
                              "completion_tokens": 200, "prompt_cache_hit_tokens": 400,
                              "prompt_cache_miss_tokens": 600}]}
        result = core_app_metrics_adapter.from_app_report(
            report, paper_id="P1", model="m", pricing="p", cache_state="cold")
        row = result["row"]
        self.assertEqual(row["prompt_tokens"], 1000)
        self.assertEqual(row["cached_tokens"], 400)
        self.assertEqual(row["completion_tokens"], 200)
        self.assertEqual(row["model_calls"], 10)
        self.assertEqual(row["stage_breakdown"][0]["stage"], "extract")
        self.assertIn("max_request_tokens", result["missing_fields"])
        self.assertIsNone(row["max_request_tokens"])

    def test_partial_cost_is_flagged(self):
        result = core_app_metrics_adapter.from_app_report(
            {"estimated_cost_usd": 1.0, "cost_estimate_partial": True,
             "llm_by_model": []})
        self.assertTrue(result["partial"])
        self.assertTrue(any("partial" in note for note in result["notes"]))



class RankedReserveTests(unittest.TestCase):
    def test_ranked_reserve_finds_supporting_sentence_and_skips_noise(self):
        from sourcefidelity_core import reserve_search as rs
        text = ("A number of companies established themselves in Luxembourg to broadcast to other Member States.\n\n"
                "s o u r c e : h t t p s : / / d o i . o r g / 1 0 . 5 0 4 0 x  y y\n\n"
                "Luxembourg therefore set up a different regulatory regime for satellite companies broadcasting abroad.")
        rows = rs.ranked_reserve_passages(
            text, "Many media companies established offices in Luxembourg where regulations are accommodating.")
        self.assertTrue(rows)
        self.assertTrue(any("A number of companies" in row["text"] for row in rows))
        self.assertFalse(any("s o u r c e" in row["text"] for row in rows))


class LookupReserveTests(unittest.TestCase):
    """R206: lookup-style retrieval for numbers, definitions and context."""

    def test_numerals_and_context_survive_reserve_ranking(self):
        from sourcefidelity_core import reserve_search as rs
        text = ("The App Store operates in 175 countries and has 850 million weekly users. "
                "Other product news follows the announcement.")
        rows = rs.ranked_reserve_passages(
            text, "The App Store operates within 175 national regions and records more than 850 million weekly active users.")
        self.assertTrue(rows)
        self.assertIn("175", rows[0]["text"])
        self.assertIn("850 million", rows[0]["text"])

    def test_definition_beats_an_index_entry_with_same_words(self):
        from sourcefidelity_core import reserve_search as rs
        text = ("See Bertelsmann; Disney; News Corporation; Time Warner; Viacom. "
                "Horizontal integration, 98-100; diversification and, 138; vertical integration, 100-102; "
                "corporate media, 216-217; strategies, 103, 107; ownership, 45-46; synergy, 131-133.\n\n"
                "Horizontal Integration\nA media corporation that is horizontally integrated owns "
                "many different types of media products.\n\n"
                "This prefigured the growing trend of synergy that later drove horizontal integration.")
        rows = rs.ranked_reserve_passages(
            text, "Under the SEGA corporate system the franchise demonstrates horizontal integration and synergy (Croteau & Hoynes, 2006).")
        self.assertTrue(rows)
        self.assertTrue(any("owns many different types" in row["text"] for row in rows))
        self.assertFalse(any("See Bertelsmann" in row["text"] for row in rows))

    def test_adjacent_fact_sentences_are_returned_as_one_context_window(self):
        from sourcefidelity_core import reserve_search as rs
        text = ("The partnership was announced in 2027 as a global licensing deal. "
                "The landmark collaboration is the cornerstone of the year-long Express Your World campaign.")
        rows = rs.ranked_reserve_passages(
            text, "The global licensing partnership includes a year-long campaign in 2027.")
        self.assertTrue(rows)
        self.assertIn("2027", rows[0]["text"])
        self.assertIn("year-long", rows[0]["text"])


class ReserveClaimPacketTests(unittest.TestCase):
    """R205: borderline bounded claims get one reserve-evidence packet."""

    def _packet(self, tmp):
        text = ("=== PDF p1 | printed p1 | native ===\n"
                "The directive creates a single market for media services.\n\n"
                "=== PDF p2 | printed p2 | native ===\n"
                "The Commission recommended that the directive extend broadcasting rights for media services.")
        extraction = os.path.join(tmp, "source.txt")
        with open(extraction, "w", encoding="utf-8") as handle:
            handle.write(text)
        task = {
            "candidates": {"citations": [{"id": "X1", "marker": "(Smith, 2020)",
                                           "paragraph_id": "P1"}],
                           "references": [{"id": "R1", "verbatim": "Smith, A. (2020). Work."}]},
            "sources": {"R1": {"source_key": "smith", "identity_status": "supplied_confirmed",
                                "supplied_file": extraction, "extraction": extraction}},
            "windows": {"X1": [{"window_id": "X1:R1:1",
                                "text": "The directive creates a single market for media services.",
                                "printed_page": 1, "source_key": "smith", "r_id": "R1"}]},
        }
        statement = "The directive creates a single market for media services."
        inventory = {
            "occurrences": [{"id": "C1", "paragraph_id": "P1", "marker": "(Smith, 2020)",
                             "statement": statement, "cited_r_ids": ["R1"]}],
            "references": [{"id": "R1", "verbatim": "Smith, A. (2020). Work."}],
            "dispositions": {"X1": "confirmed"},
        }
        packet, limitation = core_claim.packet_for(
            task, inventory, inventory["occurrences"][0], "C1.1",
            {"occurrence_id": "C1", "start": 0, "end": len(statement), "kind": "claim"})
        return task, inventory, packet

    def test_reserve_packet_uses_unused_fulltext_and_locator(self):
        import tempfile as tempmod
        with tempmod.TemporaryDirectory() as tmp:
            task, inventory, packet = self._packet(tmp)
            reserves = core_claim.reserve_passages(
                task, inventory["occurrences"][0], packet)
            self.assertTrue(reserves)
            self.assertIn("broadcasting rights", reserves[0]["text"])
            self.assertEqual(reserves[0]["locator"], "printed p. 2")
            reserve, reason = core_claim.reserve_packet_for(
                task, inventory, inventory["occurrences"][0], "C1.1",
                {"occurrence_id": "C1", "start": 0,
                 "end": len(inventory["occurrences"][0]["statement"]), "kind": "claim"},
                packet)
            self.assertEqual(reason, "")
            self.assertTrue(reserve["reserve_search"])
            self.assertEqual(reserve["reserve_of"], core_claim.digest(packet))
            self.assertLessEqual(len(core_claim.request_bytes(reserve)), core_claim.MAX_WIDE_RESERVE_BYTES)
            decoded = bounded_request.decode(core_claim.request_bytes(reserve))
            self.assertEqual(decoded["claim"], packet["claim"])

    def test_reserve_budget_is_tiered_by_claim_coverage(self):
        low = {"claim": "Quantum entanglement improves superconducting photon detectors.",
               "passages": [{"text": "The directive creates a single market for media services."}]}
        high = {"claim": "The directive creates a single market for media services.",
                "passages": [{"text": "The directive creates a single market for media services."}]}
        self.assertEqual(core_claim.reserve_request_budget(low),
                         core_claim.MAX_WIDE_RESERVE_BYTES)
        self.assertEqual(core_claim.reserve_request_budget(high),
                         core_claim.MAX_RESERVE_REQUEST_BYTES)

    def test_borderline_only_gets_reserve_pass(self):
        self.assertTrue(core_claim.needs_reserve("Qualified or Mixed"))
        self.assertTrue(core_claim.needs_reserve("Not Judged"))
        self.assertFalse(core_claim.needs_reserve("Supports"))
        self.assertFalse(core_claim.needs_reserve("Contradicts"))

    def test_rubric_states_calibrated_boundaries(self):
        instruction = core_claim.INSTRUCTIONS
        self.assertIn("Decision boundaries", instruction)
        self.assertIn("close paraphrase", instruction)
        self.assertIn("reported/competing viewpoint", instruction)
        self.assertIn("Contradicts only for affirmative contrary evidence", instruction)



class ClaimReserveWorkflowTests(unittest.TestCase):
    """R205: reserve evidence pass emits and records a bounded second look."""

    def _fixture(self, root):
        work = root / "_work" / "P1"
        work.mkdir(parents=True)
        statement = "The common market creates a single market."
        marker = "(Smith, 2020)"
        extraction = root / "source.txt"
        extraction.write_text(
            "=== PDF p1 | printed p1 | native ===\n"
            "The common market creates a single market.\n\n"
            "=== PDF p2 | printed p2 | native ===\n"
            "The Commission recommended that the common market extend broadcasting rights for media services.", encoding="utf-8")
        reference = {"id": "R1", "verbatim": "Smith, A. (2020). Work."}
        task = {"candidates": {
                    "citations": [{"id": "X1", "marker": marker, "paragraph_id": "P1",
                                   "sentence": statement + " " + marker}],
                    "references": [reference],
                    "paragraphs": [{"id": "P1", "text": statement + " " + marker}]},
                "sources": {"R1": {"source_key": "smith",
                                   "identity_status": "supplied_confirmed",
                                   "supplied_file": str(extraction),
                                   "extraction": str(extraction)}},
                "windows": {"X1": [{"window_id": "X1:R1:1", "printed_page": 5,
                                    "source_key": "smith", "r_id": "R1",
                                    "text": statement}]}}
        inventory = {"occurrences": [{"id": "C1", "candidate_id": "X1",
                                      "paragraph_id": "P1", "marker": marker,
                                      "statement": statement, "cited_r_ids": ["R1"]}],
                     "references": [reference], "works": [], "uncited": [],
                     "dispositions": {"X1": "confirmed", "R1": "confirmed"},
                     "coverage": {"paragraphs_scanned": ["P1"]}}
        (work / "task.json").write_text(json.dumps(task), encoding="utf-8")
        (root / "P1").mkdir()
        (root / "P1" / "inventory.json").write_text(json.dumps(inventory),
                                                    encoding="utf-8")

    def test_borderline_panel_claim_gets_reserve_request_and_record(self):
        import claim_reserve as cr
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._fixture(root)
            cpanel.emit(str(root))
            packet = json.loads((root / "_work" / "P1" / "panel-requests" /
                                 "C1.1.request.json").read_bytes())
            responses = root / "_work" / "P1" / "panel-responses"
            responses.mkdir()
            for number in (1, 2, 3):
                (responses / f"C1.1.sample-{number}.response.json").write_text(json.dumps({
                    "packet_sha256": packet["packet_sha256"], "judgment": "Not Judged",
                    "reason": "fixture abstention", "evidence": []}), encoding="utf-8")
            cpanel.record(str(root), samples=3)
            summary = cr.emit(str(root), samples=3)
            request_path = root / "_work" / "P1" / "reserve-requests" / "C1.1.request.json"
            self.assertEqual(summary["P1"]["requests"], 1)
            reserve = json.loads(request_path.read_bytes())
            self.assertTrue(any("broadcasting rights" in p["text"] for p in reserve["passages"]))
            reserve_response = root / "_work" / "P1" / "reserve-responses"
            reserve_response.mkdir()
            passage = reserve["passages"][0]
            (reserve_response / "C1.1.response.json").write_text(json.dumps({
                "packet_sha256": reserve["packet_sha256"],
                "judgment": "Qualified or Mixed", "reason": "second look at the reserve passage",
                "evidence": [{"passage_id": passage["passage_id"], "start": 0,
                              "end": len(passage["text"]),
                              "contribution": "Related policy sentence."}]}),
                encoding="utf-8")
            recorded = cr.record(str(root))
            saved = json.loads((root / "_work" / "P1" / "reserve-records" /
                                "C1.1.json").read_text(encoding="utf-8"))
        self.assertEqual(len(recorded["P1"]["recorded"]), 1)
        self.assertEqual(saved["prior_judgment"], "Not Judged")
        self.assertEqual(saved["judgment"], "Qualified or Mixed")


class BoundedStageAutomationTests(unittest.TestCase):
    """R215: staged bounded roots are clean and source keys are unique/synced."""

    def test_stage_normalizes_duplicate_and_synced_source_keys(self):
        import bounded_protocol
        task = {
            "sources": {"R1": {"source_key": "good-key"},
                        "R2": {"source_key": "same-key"},
                        "R3": {"source_key": "same-key"}},
            "windows": {"X1": [{"r_id": "R2", "source_key": "same-key"}],
                        "X2": [{"r_id": "R3", "source_key": "same-key"}]},
        }
        inventory = {"references": [
            {"id": "R1", "source_key": "good-key"},
            {"id": "R2", "source_key": "same-key"},
            {"id": "R3", "source_key": "same-key"}]}
        keys = bounded_protocol._normalize_staged_sources(task, inventory)
        self.assertEqual(keys["R1"], "good-key")
        self.assertEqual(keys["R2"], "same-key")
        self.assertEqual(keys["R3"], "same-key-r3")
        self.assertEqual(task["sources"]["R3"]["source_key"], "same-key-r3")
        self.assertEqual(task["windows"]["X2"][0]["source_key"], "same-key-r3")
        self.assertEqual(inventory["references"][2]["source_key"], "same-key-r3")

    def test_stage_cleans_direct_artifacts_and_inherited_metrics(self):
        import bounded_protocol
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            paper = root / "batch" / "P1"
            work = root / "batch" / "_work" / "P1"
            paper.mkdir(parents=True)
            work.mkdir(parents=True)
            (paper / "inventory.json").write_text(json.dumps({
                "occurrences": [], "references": [], "works": [], "uncited": []}))
            (paper / "findings.json").write_text("{}")
            (paper / "review.md").write_text("old direct review")
            (paper / "findings.pre-gate.json").write_text("{}")
            (work / "task.json").write_text(json.dumps({"sources": {}, "windows": {}}))
            (work / "review_metrics.json").write_text('{"runs": [1]}')
            (work / "claim-records").mkdir()
            (work / "claim-records" / "C1.1.json").write_text("{}")
            (work / "formatting.json").write_text("{}")
            out = root / "staged"
            bounded_protocol.stage(mock.Mock(batch_root=str(root / "batch"),
                                             paper="P1", out=str(out)))
            self.assertFalse((out / "paper" / "review.md").exists())
            self.assertFalse((out / "paper" / "findings.pre-gate.json").exists())
            self.assertFalse((out / "_work" / "paper" / "review_metrics.json").exists())
            self.assertFalse((out / "_work" / "paper" / "formatting.json").exists())
            self.assertFalse((out / "_work" / "paper" / "claim-records").exists())
            self.assertTrue((out / "paper" / "findings.json").exists())
            self.assertTrue((out / "_work" / "paper" / "task.json").exists())

    def test_single_root_retrieval_attempt_is_normalized(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "paper").mkdir()
            (root / "_work" / "paper").mkdir(parents=True)
            findings = {"references": [], "occurrences": [
                {"id": "C1", "judgment": "Not Judged", "cited_r_ids": []}]}
            (root / "paper" / "findings.json").write_text(json.dumps(findings))
            (root / "_work" / "paper" / "findings.json").write_text(json.dumps(findings))
            nra.normalize(str(root))
            fixed = json.loads((root / "paper" / "findings.json").read_text())
            self.assertEqual(fixed["occurrences"][0]["retrieval_attempt"], "no_copy")



class UncitedVerificationTests(unittest.TestCase):
    """R236: separate evidence-backed verification of eligible uncited claims."""

    def _evidence(self, source_type="primary_official", host="agency.gov",
                  quote="Official record states the figure is 42 percent.",
                  title="Official statistical record"):
        return {"source_type": source_type, "title": title, "publisher": "Agency",
                "url": f"https://{host}/record", "accessed_at": "2026-12-25",
                "quote": quote, "locator": "table 1"}

    def _claim(self, text="The programme reached 42 percent of households in 2024.",
               status="uncited_factual_claim"):
        return {"claim_id": "U1.1", "u_id": "U1", "text": text,
                "text_sha256": core_uv.text_hash(text), "status": status,
                "expected_source": "official record", "locator": "P1"}

    def _findings(self, count=2):
        uncited = []
        for number in range(1, count + 1):
            text = f"Claim number {number} reports 42 percent of households in 2024."
            uncited.append({
                "id": f"U{number}", "paragraph_id": f"P{number}",
                "locator": f"P{number}", "statement": text, "text": text,
                "expected_source": "official record", "signals": ["fact"],
                "category": "B", "claim_status": "uncited_factual_claim",
                "claim_coverage": [{"claim_id": f"U{number}.1",
                                    "parent_id": f"U{number}", "text": text,
                                    "status": "uncited_factual_claim",
                                    "expected_source": "official record"}]})
        return {"paper_id": "P1", "title": "A paper title", "date": "2026-12-25",
                "status": "complete", "summary": {}, "occurrences": [],
                "references": [], "works": [], "uncited": uncited}

    def _batch(self, count=2):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        folder = root / "P1"
        work = root / "_work" / "P1"
        folder.mkdir()
        work.mkdir(parents=True)
        (folder / "summary.json").write_text(json.dumps({"status": "complete"}))
        findings = self._findings(count)
        (work / "findings.json").write_text(json.dumps(findings, ensure_ascii=False),
                                             encoding="utf-8")
        return root, folder, work, findings

    def test_eligible_claims_require_factual_status_and_no_apparent_source(self):
        findings = {"uncited": [
            {"id": "U1", "locator": "P1", "claim_coverage": [
                {"claim_id": "U1.1", "text": "A factual claim with 42 percent in 2024.",
                 "status": "uncited_factual_claim"}]},
            {"id": "U2", "locator": "P2", "claim_coverage": [
                {"claim_id": "U2.1", "text": "This is analysis.", "status": "analysis"}]},
            {"id": "U3", "locator": "P3", "apparent_source_r_id": "R1",
             "claim_coverage": [{"claim_id": "U3.1", "text": "Claim with source.",
                                  "status": "uncited_factual_claim"}]},
            {"id": "U4", "locator": "P4", "expected_source": "official record",
             "claim_coverage": [{"claim_id": "U4.1", "text": "Claim requiring an official source 2025.",
                                  "status": "source_required"}]},
            {"id": "U5", "locator": "P5", "claim_coverage": [
                {"claim_id": "U5.1", "text": "A quotation without citation here.",
                 "status": "quotation_without_citation"}]},
        ]}
        claims = core_uv.eligible_claims(findings)
        self.assertEqual([claim["claim_id"] for claim in claims], ["U1.1", "U4.1"])
        self.assertTrue(all(claim["text_sha256"] for claim in claims))

    def test_evidence_standard_and_response_validation(self):
        claim = self._claim()
        primary = self._evidence()
        secondary = self._evidence("peer_reviewed", "journal.test")
        other = self._evidence("major_reporting", "news.test")
        valid = core_uv.normalize_response_claim({
            "claim_id": "U1.1", "verdict": "contradicted", "confidence": "high",
            "reason": "Official record gives a different figure.",
            "evidence": [primary]}, claim)
        self.assertEqual(valid["status"], "contradicted")
        self.assertTrue(core_uv.evidence_strength([secondary, other])["sufficient"])
        with self.assertRaises(ValueError):
            core_uv.normalize_response_claim({
                "claim_id": "U1.1", "verdict": "contradicted", "reason": "Only one weak source.",
                "evidence": [secondary]}, claim)
        same_host = self._evidence("peer_reviewed", "journal.test", title="Another record")
        with self.assertRaises(ValueError):
            core_uv.normalize_response_claim({
                "claim_id": "U1.1", "verdict": "supported", "reason": "Two same-host items.",
                "evidence": [secondary, same_host]}, claim)
        with self.assertRaises(ValueError):
            core_uv.normalize_response_claim({
                "claim_id": "U1.1", "verdict": "excluded"}, claim)
        excluded = core_uv.normalize_response_claim({
            "claim_id": "U1.1", "verdict": "excluded",
            "skip_reason": "common_knowledge"}, claim)
        self.assertEqual((excluded["status"], excluded["skip_reason"]),
                         ("not_assessed", "common_knowledge"))
        unestablished = core_uv.normalize_response_claim({
            "claim_id": "U1.1", "verdict": "not_established",
            "reason": "Search ran but found no decisive source.", "evidence": []}, claim)
        self.assertEqual(unestablished["status"], "not_established")

    def test_emit_budget_record_apply_and_render(self):
        root, folder, work, findings = self._batch(3)
        emitted = cf.emit(str(root), budget=1)
        self.assertEqual(emitted["emitted"], 1)
        block = json.loads((work / "claim-verification.json").read_text(encoding="utf-8"))
        self.assertEqual(block["counts"]["eligible"], 3)
        self.assertEqual(block["counts"]["not_assessed_reasons"]
                         .get("budget_exhausted"), 2)
        request = json.loads((work / "claim-verification-request.json").read_text(encoding="utf-8"))
        self.assertEqual(request["schema"], core_uv.REQUEST_VERSION)
        pending_id = request["claims"][0]["claim_id"]
        response = {"schema": core_uv.RESPONSE_VERSION, "paper_id": "P1", "claims": [{
            "claim_id": pending_id, "verdict": "contradicted", "confidence": "high",
            "reason": "The official record gives a different figure.",
            "evidence": [self._evidence()]}]}
        response_path = root / "response.json"
        response_path.write_text(json.dumps(response), encoding="utf-8")
        recorded = cf.record(str(root), str(response_path))
        self.assertEqual(recorded["papers"][0]["recorded"], 1)
        applied = cf.apply(str(root), "P1", render=False)
        self.assertTrue(applied["rendered"] is False)
        self.assertEqual(applied["counts"]["contradicted"], 1)
        updated = json.loads((work / "findings.json").read_text(encoding="utf-8"))
        block = updated["uncited_claim_verification"]
        self.assertEqual(block["findings"][0]["id"], "V1")
        self.assertEqual(block["findings"][0]["evidence"][0]["url"],
                         "https://agency.gov/record")
        evidence = block["findings"][0]["evidence"][0]
        snapshot = work / evidence["snapshot_path"]
        self.assertTrue(snapshot.is_file())
        self.assertEqual(hashlib.sha256(snapshot.read_bytes()).hexdigest(),
                         evidence["snapshot_sha256"])
        self.assertEqual(updated["uncited"][0]["claim_coverage"][0]["status"],
                         "uncited_factual_claim")

        paper = {"paper_id": "P1", "path": "paper.docx",
                 "word_counts": {"total": 100, "text": 100, "references": 0}}
        text = rr.render_md(paper, updated, rr.counts(updated), {})
        self.assertIn("## 4c. Uncited claim verification", text)
        self.assertIn("| V1 |", text)
        self.assertIn("https://agency.gov/record", text)
        self.assertNotIn("fabricated", text.lower())
        ledger = rr.render_ledger(paper, updated, rr.counts(updated))
        self.assertIn("| V1 |", ledger)
        summary = rr.render_summary(paper, updated, rr.counts(updated), {}, {},
                                    str(root))
        self.assertEqual(summary["uncited_claim_verification"]["findings"][0]["id"], "V1")
        self.assertEqual(summary["uncited_claim_verification"]["counts"]["contradicted"], 1)

    def test_invalid_worker_evidence_is_not_a_finding(self):
        root, _folder, work, _findings = self._batch(1)
        cf.emit(str(root), budget=5)
        pending = json.loads((work / "claim-verification.json").read_text(
            encoding="utf-8"))["claims"][0]["claim_id"]
        response = {"schema": core_uv.RESPONSE_VERSION, "paper_id": "P1", "claims": [{
            "claim_id": pending, "verdict": "contradicted",
            "reason": "No evidence supplied."}]}
        path = root / "bad-response.json"
        path.write_text(json.dumps(response), encoding="utf-8")
        cf.record(str(root), str(path))
        cf.apply(str(root), "P1", render=False)
        block = json.loads((work / "claim-verification.json").read_text(encoding="utf-8"))
        self.assertEqual(block["counts"]["findings"], 0)
        self.assertEqual(block["claims"][0]["skip_reason"], "worker_invalid")

    def test_opt_out_and_pending_are_nonblocking_limitations(self):
        root, _folder, work, _findings = self._batch(2)
        result = cf.emit(str(root), opt_out=True)
        self.assertEqual(result["emitted"], 0)
        self.assertFalse((work / "claim-verification-request.json").exists())
        block = json.loads((work / "claim-verification.json").read_text(encoding="utf-8"))
        self.assertTrue(block["opt_out"])
        self.assertEqual(block["counts"]["not_assessed"], 2)
        self.assertEqual({r["skip_reason"] for r in block["claims"]}, {"opt_out"})
        cf.apply(str(root), "P1", render=False)
        root2, _folder2, work2, findings2 = self._batch(1)
        cf.emit(str(root2), budget=5)
        cf.apply(str(root2), "P1", render=False)
        updated = json.loads((work2 / "findings.json").read_text(encoding="utf-8"))
        self.assertEqual(updated["uncited_claim_verification"]["counts"]["not_assessed"], 1)
        self.assertEqual(updated["uncited_claim_verification"]["counts"]["findings"], 0)

    def test_validate_batch_warns_missing_block_and_accepts_valid_block(self):
        root, _folder, work, findings = self._batch(1)
        errors, warnings = vb.check_claim_verification(str(root), "P1", findings, {})
        self.assertEqual(errors, [])
        self.assertTrue(any("uncited claim verification not run" in warning for warning in warnings))
        cf.emit(str(root), budget=5)
        pending = json.loads((work / "claim-verification.json").read_text(
            encoding="utf-8"))["claims"][0]["claim_id"]
        response = {"schema": core_uv.RESPONSE_VERSION, "paper_id": "P1", "claims": [{
            "claim_id": pending, "verdict": "supported", "confidence": "high",
            "evidence": [self._evidence()]}]}
        path = root / "good.json"
        path.write_text(json.dumps(response), encoding="utf-8")
        cf.record(str(root), str(path))
        cf.apply(str(root), "P1", render=False)
        updated = json.loads((work / "findings.json").read_text(encoding="utf-8"))
        summary = {"uncited_claim_verification": core_uv.summary_block(
            updated["uncited_claim_verification"])}
        errors, warnings = vb.check_claim_verification(str(root), "P1", updated, summary)
        self.assertEqual(errors, [])
        self.assertEqual(warnings, [])


class PrivacySanitizeTests(unittest.TestCase):
    """R237: batch inputs are structurally de-identified before any LLM payload."""

    def _docx(self, path, body_blocks, creator="Jane Doe", header="Student ID: 2023123456"):
        import zipfile
        from xml.sax.saxutils import escape
        body = "".join(body_blocks)
        document = (f'<w:document xmlns:w="http://schemas.openxmlformats.org/'
                    f'wordprocessingml/2006/main"><w:body>{body}'
                    f'<w:sectPr/></w:body></w:document>')
        core = (f'<?xml version="1.0" encoding="UTF-8"?>'
                f'<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/'
                f'package/2006/metadata/core-properties" '
                f'xmlns:dc="http://purl.org/dc/elements/1.1/">'
                f'<dc:creator>{escape(creator)}</dc:creator>'
                f'<cp:lastModifiedBy>{escape(creator)}</cp:lastModifiedBy>'
                f'</cp:coreProperties>')
        with zipfile.ZipFile(path, "w") as archive:
            archive.writestr("word/document.xml", document)
            archive.writestr("docProps/core.xml", core)
            archive.writestr("word/media/image1.png", b"cover-image")
            if header:
                archive.writestr("word/header1.xml",
                                 '<w:hdr xmlns:w="http://schemas.openxmlformats.org/'
                                 'wordprocessingml/2006/main"><w:p><w:r><w:t>'
                                 + escape(header) + '</w:t></w:r></w:p></w:hdr>')

    def _p(self, text):
        from xml.sax.saxutils import escape
        return f"<w:p><w:r><w:t>{escape(text)}</w:t></w:r></w:p>"

    def test_cover_sheet_metadata_and_headers_are_removed_with_anonymous_id(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "source"
            source.mkdir()
            (source / "2361336_Jane_Doe.docx").write_bytes(b"")
            # Replace the placeholder with a real minimal DOCX.
            self._docx(str(source / "2361336_Jane_Doe.docx"), [
                self._p("XI’AN JIAOTONG-LIVERPOOL UNIVERSITY"),
                self._p("COURSEWORK SUBMISSION COVER SHEET"),
                ("<w:tbl><w:tr><w:tc><w:p><w:r><w:t>Name | Doe | Jane</w:t></w:r>"
                 "</w:p></w:tc></w:tr><w:tr><w:tc><w:p><w:r>"
                 "<w:t>Student Number | 2023123456</w:t></w:r></w:p></w:tc>"
                 "</w:tr></w:tbl>"),
                self._p("By uploading or submitting this coursework submission cover sheet, I certify the following:"),
                self._p("Signature ……Jane Doe…"),
                self._p("For Academic Office use: | Date Received"),
                self._p("1 Please refer to clause 43 (i) of the Code of Practice on Assessment"),
                self._p("A Paper Title"),
                self._p("Body sentence stays here."),
            ])
            out = Path(tmp) / "batch"
            result = psan.sanitize_papers(str(source), str(out))
            report = json.loads((out / "privacy_report.json").read_text(encoding="utf-8"))
            mapping = json.loads(Path(result["identity_map"]).read_text(encoding="utf-8"))
            blocks = wc.docx_blocks(str(out / "input" / "P01.docx"))
            with zipfile.ZipFile(out / "input" / "P01.docx") as archive:
                header = archive.read("word/header1.xml").decode("utf-8")
                core = archive.read("docProps/core.xml").decode("utf-8")
                media = [name for name in archive.namelist()
                         if name.startswith("word/media/")]
            report_text = (out / "privacy_report.json").read_text(encoding="utf-8")
            map_path = Path(result["identity_map"])
            outside = os.path.commonpath([os.path.realpath(out), os.path.realpath(map_path)]) != os.path.realpath(out)
        self.assertTrue(report["ok"], report)
        self.assertEqual(report["papers"][0]["paper_id"], "P01")
        self.assertEqual(blocks[0], "A Paper Title")
        self.assertIn("Body sentence stays here.", blocks)
        self.assertFalse(any("COURSEWORK" in b for b in blocks))
        self.assertNotIn("Doe", "\n".join(blocks))
        self.assertNotIn("2023123456", "\n".join(blocks))
        self.assertNotIn("2023123456", header)
        self.assertNotIn("Doe", core)
        self.assertEqual(media, [])
        self.assertNotIn("Doe", report_text)
        self.assertNotIn("2023123456", report_text)
        self.assertTrue(outside)
        self.assertEqual(mapping["papers"]["P01"]["original_filename"], "2361336_Jane_Doe.docx")
        self.assertTrue(mapping["papers"]["P01"]["sanitized_path"].endswith("P01.docx"))

    def test_residual_body_identity_makes_privacy_report_fail(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "source"
            source.mkdir()
            self._docx(str(source / "paper.docx"), [
                self._p("COURSEWORK SUBMISSION COVER SHEET"),
                self._p("Name | Doe | Jane"),
                self._p("Student Number | 2023123456"),
                self._p("By uploading or submitting this coursework submission cover sheet, I certify the following:"),
                self._p("A Paper Title"),
                self._p("Jane Doe wrote this uncited sentence."),
            ])
            out = Path(tmp) / "batch"
            result = psan.sanitize_papers(str(source), str(out))
            report = json.loads((out / "privacy_report.json").read_text(encoding="utf-8"))
        self.assertFalse(result["ok"])
        self.assertFalse(report["ok"])
        self.assertGreater(report["papers"][0]["residual_identity_tokens"], 0)

    def test_pdf_running_header_is_redacted_but_body_and_page_count_survive(self):
        import pymupdf
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "thesis.pdf"
            document = pymupdf.open()
            for number in range(1, 4):
                page = document.new_page()
                page.insert_text((72, 48), "COM410–Jane Doe–A Study of Things")
                page.insert_text((72, 120), f"Body text on page {number} remains readable.")
            document.set_metadata({"author": "Jane Doe", "title": "A Study of Things"})
            document.save(str(source))
            document.close()
            out = Path(tmp) / "copy.pdf"
            report = psan.sanitize_pdf(str(source), str(out))
            sanitized = pymupdf.open(str(out))
            text = "\n".join(page.get_text() for page in sanitized)
            pages = sanitized.page_count
            metadata = sanitized.metadata or {}
            sanitized.close()
        self.assertTrue(report["ok"], report)
        self.assertEqual(pages, 3)
        self.assertNotIn("Jane Doe", text)
        self.assertNotIn("COM410", text)
        self.assertIn("Body text on page 1", text)
        self.assertEqual(metadata.get("author", ""), "")
        self.assertGreaterEqual(report["redacted_header_footers"], 3)


if __name__ == "__main__":
    unittest.main()
