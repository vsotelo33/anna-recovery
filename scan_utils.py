"""Shared helpers: safe reads, format detection, decompression, byte scanning."""

from __future__ import annotations

import logging
import re
import zlib
from pathlib import Path

from patterns import URL_BYTE_RE

try:
    import brotli  # optional dependency: decompresses brotli-encoded bodies
except ImportError:  # pragma: no cover - depends on environment
    brotli = None

log = logging.getLogger("scan_utils")

MAX_FILE_SIZE = 256 * 1024 * 1024  # do not load absurdly large files whole
CONTEXT_RADIUS = 240
MAX_FRAGMENT = 200_000


def read_bytes(path: Path, max_size: int = MAX_FILE_SIZE):
    """Read a file without ever modifying it. Returns None on failure."""
    try:
        with open(path, "rb") as fh:
            return fh.read(max_size)
    except OSError as exc:
        log.debug("cannot read %s: %s", path, exc)
        return None


def decode(data: bytes) -> str:
    return data.decode("latin-1")


def clean_snippet(text: str, limit: int = 1200) -> str:
    """Make binary soup printable for the report."""
    text = "".join(c if (c.isprintable() or c in "\n\t") else " " for c in text)
    return text[:limit]


def detect_format(data: bytes) -> str:
    """Best-effort identification of the container format."""
    if data[:16] == b"SQLite format 3\x00":
        return "sqlite"
    if data[:4] == b"SNSS":
        return "session-snss"
    if len(data) >= 8 and int.from_bytes(data[:8], "little") == 0xFCFB6D1BA7725C30:
        return "simple-cache-entry"
    if data[:2] == b"\x1f\x8b":
        return "gzip"
    if data[:4] == b"Rar!" or data[:3] == b"RAR":
        return "rar"
    if data[:4] == b"PK\x03\x04":
        return "zip"
    if data[:4] in (b"\x80\x03\x95\x33",):  # chromium pickle-ish, unlikely
        return "pickle"
    if b"leveldb" in data[:256] or data[:1] == b"\x00" and len(data) % 32768 < 8:
        return "leveldb-ish"
    return "binary" if b"\x00" in data[:512] else "text"


def _try_zlib(data: bytes, wbits: int, min_out: int = 64) -> bytes:
    try:
        d = zlib.decompressobj(wbits)
        out = d.decompress(data)
        return out if len(out) >= min_out else b""
    except zlib.error:
        return b""


def decompress_payloads(data: bytes, max_streams: int = 6) -> list[str]:
    """Return decoded texts recovered from compressed payloads.

    Tries the whole buffer and every embedded gzip magic stream. Brotli is
    attempted only on the whole buffer (no reliable magic bytes) and only if
    the optional `brotli` package is installed.
    """
    texts, seen = [], set()

    def push(blob: bytes):
        if not blob or blob in seen:
            return
        seen.add(blob)
        for enc in ("utf-8", "latin-1"):
            try:
                texts.append(blob.decode(enc, "replace"))
                return
            except Exception:
                continue

    push(_try_zlib(data, 31))   # gzip wrapper
    push(_try_zlib(data, 15))   # zlib wrapper
    push(_try_zlib(data, -15))  # raw deflate
    if brotli is not None:
        try:
            push(brotli.decompress(data))
        except Exception:
            pass

    for i, m in enumerate(re.finditer(rb"\x1f\x8b\x08", data)):
        if i >= max_streams:
            break
        push(_try_zlib(data[m.start():], 31))
    return texts


def find_term_matches(data: bytes, byte_terms, max_per_term: int = 500):
    """Yield (term, start, end) for each byte-pattern hit."""
    for term, rx in byte_terms:
        count = 0
        for m in rx.finditer(data):
            yield term, m.start(), m.end()
            count += 1
            if count >= max_per_term:
                break


def context_of(data: bytes, start: int, end: int, radius: int = CONTEXT_RADIUS) -> str:
    lo = max(0, start - radius)
    hi = min(len(data), end + radius)
    return clean_snippet(decode(data[lo:hi]))


def urls_in_bytes(data: bytes) -> list[str]:
    return [
        m.group(0).decode("latin-1").rstrip(".,;:!?")
        for m in URL_BYTE_RE.finditer(data)
    ]


def extract_fragment(data: bytes, start: int, end: int, limit: int = MAX_FRAGMENT) -> str:
    """Cut a generous window around a match for offline HTML inspection."""
    lo = max(0, start - 4096)
    hi = min(len(data), end + limit)
    return decode(data[lo:hi])


def iter_files(root: Path):
    """Yield regular files under *root*, skipping symlinks and .DS_Store."""
    if not root.is_dir():
        return
    for p in sorted(root.rglob("*")):
        try:
            if p.is_file() and not p.is_symlink() and p.name != ".DS_Store":
                yield p
        except OSError:
            continue
