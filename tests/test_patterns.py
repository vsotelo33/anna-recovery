import unittest

from patterns import (
    extract_isbns,
    extract_md5s,
    extract_urls,
    isbn10_valid,
    isbn13_valid,
    md5_from_url,
    norm_key,
)


class TestPatterns(unittest.TestCase):
    def test_isbn13_valid(self):
        self.assertTrue(isbn13_valid("9780306406157"))
        self.assertFalse(isbn13_valid("9780306406158"))
        self.assertFalse(isbn13_valid("97803064061"))

    def test_isbn10_valid(self):
        self.assertTrue(isbn10_valid("0306406152"))
        self.assertFalse(isbn10_valid("0306406153"))

    def test_extract_isbns_hyphens(self):
        self.assertIn("9780306406157", extract_isbns("ISBN 978-0-306-40615-7"))
        self.assertIn("0306406152", extract_isbns("isbn: 0-306-40615-2"))

    def test_extract_md5s(self):
        self.assertEqual(
            extract_md5s("x ABCDEF0123456789ABCDEF0123456789 y"),
            ["abcdef0123456789abcdef0123456789"],
        )
        self.assertEqual(extract_md5s("12345"), [])

    def test_md5_from_url(self):
        self.assertEqual(
            md5_from_url("https://annas-archive.pk/md5/abcdef0123456789abcdef0123456789"),
            "abcdef0123456789abcdef0123456789",
        )
        self.assertEqual(md5_from_url("https://annas-archive.pk/list/4qdbQyE"), "")

    def test_extract_urls(self):
        self.assertEqual(
            extract_urls('see "https://annas-archive.pk/list/4qdbQyE" end'),
            ["https://annas-archive.pk/list/4qdbQyE"],
        )

    def test_norm_key(self):
        self.assertEqual(norm_key("  The  Book!! (2024) "), "the book 2024")


if __name__ == "__main__":
    unittest.main()
