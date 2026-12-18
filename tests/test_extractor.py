import unittest

from content_extractor import (
    collect_urls,
    extract_books,
    extract_books_from_text,
)
from models import Finding
from tests.fixture import ISBN13, LIST_HTML, LIST_URL, MD5


class TestExtractor(unittest.TestCase):
    def test_books_from_html(self):
        recs = extract_books_from_text(LIST_HTML, "test:file")
        by_md5 = {r.md5: r for r in recs}
        self.assertIn(MD5, by_md5)
        rec = by_md5[MD5]
        self.assertEqual(rec.title, "Recoverable Systems")
        self.assertEqual(rec.isbn, ISBN13)
        self.assertEqual(rec.author, "Jane Q. Public")
        self.assertEqual(rec.publisher, "Test Press")
        second = by_md5["00112233445566778899aabbccddeeff"]
        self.assertEqual(second.title, "Second Book")
        self.assertEqual(second.author, "John Smith")

    def test_dedup_merges_fields(self):
        findings = [
            Finding("cache", "Cache_Data/x_0", "html_fragment", LIST_HTML,
                    matched_target=True),
            Finding("history", "History", "url",
                    f"https://annas-archive.pk/md5/{MD5}", matched_target=True),
        ]
        books, dupes = extract_books(findings)
        self.assertEqual(dupes, 1)
        self.assertEqual(len(books), 2)
        rec = next(b for b in books if b.md5 == MD5)
        self.assertEqual(rec.url, f"https://annas-archive.pk/md5/{MD5}")
        self.assertEqual(rec.title, "Recoverable Systems")

    def test_collect_urls(self):
        findings = [
            Finding("history", "History", "url", LIST_URL, matched_target=True),
            Finding("cache", "x", "text", "ref https://annas-archive.pk/md5/" + MD5,
                    matched_target=True),
        ]
        urls = collect_urls(findings)
        self.assertIn(LIST_URL, urls)
        self.assertIn(f"https://annas-archive.pk/md5/{MD5}", urls)

    def test_no_invented_fields(self):
        recs = extract_books_from_text("<p>nothing bibliographic here</p>", "t")
        self.assertEqual(recs, [])


if __name__ == "__main__":
    unittest.main()
