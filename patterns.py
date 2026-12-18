"""Target terms and regular expressions used by all scanners."""

from __future__ import annotations

import re

DEFAULT_LIST_ID = "4qdbQyE"

# Terms that flag a finding as related to the Anna's Archive target.
# The concrete list id is prepended at runtime by build_terms().
BASE_TERMS = [
    "annas-archive.pk",
    "annas-archive.org",
    "annas-archive.se",
    "annas-archive.li",
    "annas-archive.net",
    "annas-archive",
    "/list/",
    "/md5/",
    "/isbn/",
]


def build_terms(list_id: str) -> list[str]:
    terms = [list_id] if list_id else []
    return terms + [t for t in BASE_TERMS if t not in terms]


def compile_byte_terms(terms: list[str]) -> list[tuple[str, "re.Pattern[bytes]"]]:
    """Compile each term as a case-insensitive bytes regex for binary scan."""
    out = []
    for t in terms:
        out.append((t, re.compile(re.escape(t).encode("latin-1"), re.IGNORECASE)))
    return out


# http/https URL in text or raw bytes; stops on whitespace/quotes/brackets.
URL_TEXT_RE = re.compile(r"https?://[^\s\"'<>\)\]\}\x00-\x1f\x7f]{4,}")
URL_BYTE_RE = re.compile(rb"https?://[A-Za-z0-9\-._~:/?#\[\]@!$&'()*+,;=%]{4,}")

# 32-hex MD5 identifier not glued to other hex characters.
MD5_RE = re.compile(r"(?<![0-9a-fA-F])[0-9a-fA-F]{32}(?![0-9a-fA-F])")

# Loose ISBN candidates; validated afterwards by checksum. Boundaries
# exclude hex characters so candidates can't be carved out of MD5 hashes.
ISBN_CANDIDATE_RE = re.compile(
    r"(?<![0-9A-Fa-fxX\-])"
    r"(?:97[89](?:[\- ]?[0-9]){10}|(?:[0-9][\- ]?){9}[0-9Xx])"
    r"(?![0-9A-Fa-fxX\-])"
)

_MD5_PATH_RE = re.compile(r"/md5/([0-9a-fA-F]{32})", re.IGNORECASE)
_ISBN_PATH_RE = re.compile(r"/isbn/([0-9Xx\-]{10,17})", re.IGNORECASE)


def md5_from_url(url: str) -> str:
    m = _MD5_PATH_RE.search(url)
    return m.group(1).lower() if m else ""


def isbn_from_url(url: str) -> str:
    m = _ISBN_PATH_RE.search(url)
    return normalize_isbn(m.group(1)) if m else ""


def normalize_isbn(raw: str) -> str:
    return re.sub(r"[\- ]", "", raw).upper()


def isbn10_valid(s: str) -> bool:
    if len(s) != 10 or not s[:9].isdigit() or not re.match(r"[0-9X]", s[9]):
        return False
    total = sum((10 - i) * (10 if s[i] == "X" else int(s[i])) for i in range(10))
    return total % 11 == 0


def isbn13_valid(s: str) -> bool:
    if len(s) != 13 or not s.isdigit() or not s.startswith(("978", "979")):
        return False
    total = sum((1 if i % 2 == 0 else 3) * int(c) for i, c in enumerate(s))
    return total % 10 == 0


def extract_isbns(text: str) -> list[str]:
    """Return checksum-valid ISBN-10/ISBN-13 values found in *text*."""
    found, seen = [], set()
    for m in ISBN_CANDIDATE_RE.finditer(text):
        norm = normalize_isbn(m.group(0))
        ok = (len(norm) == 13 and isbn13_valid(norm)) or (
            len(norm) == 10 and isbn10_valid(norm)
        )
        if ok and norm not in seen:
            seen.add(norm)
            found.append(norm)
    return found


def extract_md5s(text: str) -> list[str]:
    return list(dict.fromkeys(m.lower() for m in MD5_RE.findall(text)))


def extract_urls(text: str) -> list[str]:
    return [u.rstrip(".,;:!?") for u in URL_TEXT_RE.findall(text)]


def is_target_related(text: str, terms: list[str]) -> bool:
    low = text.lower()
    return any(t.lower() in low for t in terms)


def norm_key(text: str) -> str:
    """Normalized key for deduplication of titles/authors."""
    text = re.sub(r"[^\w ]", "", text.lower())
    return re.sub(r"\s+", " ", text).strip()
