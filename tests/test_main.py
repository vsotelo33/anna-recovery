import json
import tempfile
import unittest
from pathlib import Path

import main
from tests.fixture import MD5, make_temp_profile


class TestEndToEnd(unittest.TestCase):
    def test_full_pipeline(self):
        ptmp, profile = make_temp_profile()
        self.addCleanup(ptmp.cleanup)
        outdir = Path(tempfile.mkdtemp()) / "recovery"
        rc = main.main(["--profile", str(profile), "--output", str(outdir)])
        self.assertEqual(rc, 0)

        for name in (
            "recovered_books.csv",
            "recovered_books.json",
            "raw_fragments.txt",
            "recovered_urls.txt",
            "recovery_report.txt",
        ):
            self.assertTrue((outdir / name).is_file(), name)

        books = json.loads((outdir / "recovered_books.json").read_text())
        md5s = {b["md5"] for b in books}
        self.assertIn(MD5, md5s)
        urls = (outdir / "recovered_urls.txt").read_text()
        self.assertIn("annas-archive.pk/list/4qdbQyE", urls)
        report = (outdir / "recovery_report.txt").read_text()
        self.assertIn("4qdbQyE", report)


if __name__ == "__main__":
    unittest.main()
