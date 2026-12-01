# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Gamal Ayman (جمال أيمن)
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import tahdir  # noqa: E402


class Pure(unittest.TestCase):
    def test_abstract_rebuilds_text_in_order(self):
        w = {"abstract_inverted_index": {"world": [1], "hello": [0]}}
        self.assertEqual(tahdir.abstract(w), "hello world")

    def test_abstract_truncates(self):
        w = {"abstract_inverted_index": {"a" * 50: [0], "b" * 50: [1]}}
        self.assertTrue(tahdir.abstract(w, limit=60).endswith("…"))

    def test_abstract_missing(self):
        self.assertEqual(tahdir.abstract({}), "")

    def test_licence_declared(self):
        self.assertIn("cc", tahdir.licence_line({"licenseurl": "https://cc"}))

    def test_licence_modern_book_warns(self):
        self.assertIn("مش ملكية عامة", tahdir.licence_line({"year": "1985"}))

    def test_licence_old_book_no_claim_of_certainty(self):
        self.assertIn("في الغالب", tahdir.licence_line({"year": "1900"}))

    def test_snippet_drops_short_fragments(self):
        text = "header line is long enough here\n" + "x " + "كلمة طويلة كفاية للاختبار هنا" * 2 + "\nثاني سطر طويل كفاية للاختبار هنا"
        self.assertNotIn("x ", tahdir.snippet(text)[:2])

    def test_crossref_empty_doi(self):
        self.assertEqual(tahdir.crossref(""), "")


class Build(unittest.TestCase):
    def test_build_with_fake_network(self):
        def fake_get(url, timeout=25, tries=3):
            if "api.openalex.org" in url:
                return {"results": [{"title": "T1", "publication_year": 2020, "doi": "https://doi.org/10.1/x",
                                     "abstract_inverted_index": {"hi": [0]}}]}
            if "crossref" in url:
                return {"message": {"container-title": ["J"], "author": [{"family": "F"}]}}
            if "doaj.org" in url:
                return {"results": [{"bibjson": {"title": "D1", "year": "2021", "journal": {"title": "JJ"}}}]}
            if "advancedsearch" in url:
                return {"response": {"docs": [{"identifier": "id1", "title": "Book", "year": "1990"}]}}
            return {}
        with tempfile.TemporaryDirectory() as d, \
                mock.patch.object(tahdir, "get", fake_get), \
                mock.patch.object(tahdir, "ocr_ready", lambda *a, **k: False), \
                mock.patch.object(tahdir, "morphology", lambda w: []):
            out = os.path.join(d, "o.md")
            tahdir.build("موضوع", "topic", "", "", 1, out)
            text = open(out, encoding="utf-8").read()
        self.assertIn("T1", text)
        self.assertIn("J · F", text)
        self.assertIn("D1", text)
        self.assertIn("Book", text)
        self.assertIn("مش ملكية عامة", text)
        self.assertIn("OCR غير متاح", text)

    def test_network_failure_is_survivable(self):
        def boom(*a, **k):
            raise OSError("offline")
        with tempfile.TemporaryDirectory() as d, \
                mock.patch.object(tahdir, "get", boom), \
                mock.patch.object(tahdir, "ocr_ready", lambda *a, **k: False), \
                mock.patch.object(tahdir, "morphology", lambda w: []):
            out = os.path.join(d, "o.md")
            tahdir.build("موضوع", "topic", "", "", 1, out)
            self.assertIn("مفيش نتايج", open(out, encoding="utf-8").read())


if __name__ == "__main__":
    unittest.main()
