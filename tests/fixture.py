"""Build a minimal synthetic Brave profile for tests."""

from __future__ import annotations

import gzip
import sqlite3
import struct
import tempfile
from pathlib import Path

SIMPLE_MAGIC = 0xFCFB6D1BA7725C30

LIST_URL = "https://annas-archive.pk/list/4qdbQyE"
MD5 = "abcdef0123456789abcdef0123456789"
ISBN13 = "9780306406157"

LIST_HTML = f"""<!DOCTYPE html>
<html><head><title>My list - Anna's Archive</title>
<meta name="author" content="List Owner"></head>
<body><h1>List 4qdbQyE</h1>
<table>
<tr><td><a href="/md5/{MD5}">Recoverable Systems</a></td>
<td>Author: Jane Q. Public</td><td>Publisher: Test Press</td>
<td>ISBN {ISBN13}</td></tr>
<tr><td><a href="https://annas-archive.pk/md5/00112233445566778899aabbccddeeff">Second Book</a></td>
<td>Author: John Smith</td></tr>
</table></body></html>"""


def _simple_entry(key: str, body: bytes) -> bytes:
    key_b = key.encode("utf-8")
    header = struct.pack("<QIIII", SIMPLE_MAGIC, 5, len(key_b), 0, 0)
    return header + key_b + body


def make_profile(base: Path) -> Path:
    profile = base / "Brave-Browser" / "Default"
    profile.mkdir(parents=True)

    # History
    con = sqlite3.connect(profile / "History")
    con.execute(
        "CREATE TABLE urls (url TEXT, title TEXT, last_visit_time INTEGER, visit_count INTEGER)"
    )
    con.execute(
        "INSERT INTO urls VALUES (?, ?, ?, ?)",
        (LIST_URL, "My list - Anna's Archive", 13380000000000000, 3),
    )
    con.execute(
        "INSERT INTO urls VALUES (?, ?, ?, ?)",
        ("https://example.com/", "Example", 13380000000000000, 1),
    )
    con.commit()
    con.close()

    # Simple Cache: one entry whose body is a gzip stream with the list HTML
    cache_dir = profile / "Cache" / "Cache_Data"
    cache_dir.mkdir(parents=True)
    (cache_dir / "aaaabbbbccccdddd_0").write_bytes(
        _simple_entry(LIST_URL, gzip.compress(LIST_HTML.encode("utf-8")))
    )
    (cache_dir / "eeeeffff00001111_0").write_bytes(
        _simple_entry("https://example.com/", b"plain unrelated body")
    )

    # Local Storage leveldb log with raw strings
    ls_dir = profile / "Local Storage" / "leveldb"
    ls_dir.mkdir(parents=True)
    (ls_dir / "000003.log").write_bytes(
        b"\x00\x01garbage" + LIST_URL.encode() + b"\x00 more " + MD5.encode()
    )

    # IndexedDB for the annas-archive origin
    idb_dir = profile / "IndexedDB" / "https_annas-archive.pk_0.indexeddb.leveldb"
    idb_dir.mkdir(parents=True)
    (idb_dir / "000005.ldb").write_bytes(
        b"blob\x00" + LIST_HTML.encode("utf-8")
    )

    # Sessions
    sess_dir = profile / "Sessions"
    sess_dir.mkdir()
    (sess_dir / "Tabs_1234").write_bytes(
        b"SNSS\x01\x00\x00\x00" + LIST_URL.encode() + b"\x00My list - Anna's Archive"
    )

    return profile


def make_temp_profile() -> tuple[tempfile.TemporaryDirectory, Path]:
    tmp = tempfile.TemporaryDirectory(prefix="anna_fixture_")
    return tmp, make_profile(Path(tmp.name))


if __name__ == "__main__":
    # Build a synthetic Brave profile under ./demo_profile for a quick
    # end-to-end test on any machine (no Brave installation needed).
    import shutil
    import sys

    dest = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("./demo_profile")
    if dest.exists():
        shutil.rmtree(dest)
    profile = make_profile(dest)
    print(f"Perfil sintetico creado en: {profile.resolve()}")
    print(f"Prueba:  python main.py --profile {profile} --output ./recovery_demo")
