import gzip
import unittest
from pathlib import Path

import cache_scanner
import content_extractor
import history_scanner
import session_scanner
import storage_scanner
from patterns import build_terms, compile_byte_terms
from tests.fixture import LIST_URL, MD5, make_temp_profile


class TestScanners(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp, cls.profile = make_temp_profile()
        cls.terms = build_terms("4qdbQyE")
        cls.byte_terms = compile_byte_terms(cls.terms)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_history(self):
        findings, stats = history_scanner.scan(self.profile, self.terms)
        self.assertEqual(stats.files_examined, 1)
        urls = [f.value for f in findings if f.kind == "url"]
        self.assertIn(LIST_URL, urls)
        self.assertNotIn("https://example.com/", urls)

    def test_cache_key_and_gzip(self):
        findings, stats = cache_scanner.scan(
            self.profile, self.terms, self.byte_terms
        )
        self.assertGreaterEqual(stats.files_examined, 2)
        keys = [f.value for f in findings if f.kind == "cache_entry"]
        self.assertIn(LIST_URL, keys)
        # decompressed fragment must reach the extractor
        books, _ = content_extractor.extract_books(findings)
        self.assertTrue(any(b.md5 == MD5 for b in books))

    def test_storage(self):
        findings, stats = storage_scanner.scan(
            self.profile, self.terms, self.byte_terms
        )
        self.assertGreaterEqual(stats.files_examined, 2)
        self.assertTrue(any(MD5 in f.value for f in findings))
        self.assertTrue(
            any("Recoverable Systems" in f.value for f in findings),
            "IndexedDB HTML blob should be recovered",
        )

    def test_sessions(self):
        findings, stats = session_scanner.scan(
            self.profile, self.terms, self.byte_terms
        )
        urls = [f.value for f in findings if f.kind == "url"]
        self.assertIn(LIST_URL, urls)


if __name__ == "__main__":
    unittest.main()
