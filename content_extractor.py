"""Turn raw Findings into URLs, HTML fragments and bibliographic records."""

from __future__ import annotations

import html
import logging
import re

from models import BookRecord, Finding
from patterns import (
    extract_isbns,
    extract_md5s,
    extract_urls,
    is_target_related,
    isbn_from_url,
    md5_from_url,
    norm_key,
)

log = logging.getLogger("extractor")

ANCHOR_RE = re.compile(
    r"<a\b[^>]*?href=[\"']([^\"']+)[\"'][^>]*>(.*?)</a>", re.IGNORECASE | re.DOTALL
)
TITLE_RE = re.compile(r"<title[^>]*>(.*?)</title>", re.IGNORECASE | re.DOTALL)
TAG_RE = re.compile(r"<[^>]+>")
META_RES = [
    re.compile(
        r"<meta[^>]+(?:name|property)=[\"'](?P<key>author|og:title|twitter:title|description)[\"'][^>]+content=[\"'](?P<val>[^\"']+)[\"']",
        re.IGNORECASE,
    ),
    re.compile(
        r"<meta[^>]+content=[\"'](?P<val>[^\"']+)[\"'][^>]+(?:name|property)=[\"'](?P<key>author|og:title|twitter:title|description)[\"']",
        re.IGNORECASE,
    ),
]
AUTHOR_LABEL_RE = re.compile(
    r"(?i)(?:authors?|autor(?:es)?|by)\s*[:：]\s*([^<;\n]{2,120})"
)
PUBLISHER_LABEL_RE = re.compile(
    r"(?i)(?:publisher|editorial)\s*[:：]\s*([^<;\n]{2,120})"
)

WINDOW = 1500  # chars around a /md5/ anchor searched for companion metadata
ORIGIN_RE = re.compile(r"annas-archive\.[a-z]{2,}", re.IGNORECASE)


def clean_text(s: str, limit: int = 300) -> str:
    s = TAG_RE.sub(" ", s)
    s = html.unescape(s)
    s = re.sub(r"\s+", " ", s).strip()
    return s[:limit]


def looks_like_html(text: str) -> bool:
    return "<" in text and ">" in text and (
        "<a " in text or "<title" in text or "<div" in text or "<html" in text
    )


def collect_urls(findings: list[Finding]) -> list[str]:
    urls: set[str] = set()
    for f in findings:
        if f.value.startswith("http"):
            urls.add(f.value)
        for u in extract_urls(f.value) + extract_urls(f.context):
            urls.add(u)
    return sorted(urls)


def collect_fragments(findings: list[Finding], limit: int = 400) -> list[Finding]:
    """Unique target-related fragments worth dumping to raw_fragments.txt."""
    out, seen = [], set()
    for f in findings:
        if not f.matched_target:
            continue
        if f.kind in ("html_fragment", "text") or looks_like_html(f.value):
            key = hash(f.value[:4096])
            if key not in seen:
                seen.add(key)
                out.append(f)
                if len(out) >= limit:
                    break
    return out


def _meta_lookup(text: str) -> dict[str, str]:
    meta: dict[str, str] = {}
    for rx in META_RES:
        for m in rx.finditer(text):
            meta.setdefault(m.group("key").lower(), clean_text(m.group("val")))
    return meta


def extract_books_from_text(text: str, source: str) -> list[BookRecord]:
    """Heuristic bibliographic extraction from an HTML/text blob."""
    records: list[BookRecord] = []
    meta = _meta_lookup(text)
    page_title = clean_text(TITLE_RE.search(text).group(1)) if TITLE_RE.search(text) else ""
    # Relative hrefs can be resolved against the origin seen in the fragment.
    origin = ORIGIN_RE.search(text)
    base = f"https://{origin.group(0).lower()}" if origin else ""

    for m in ANCHOR_RE.finditer(text):
        href, inner = m.group(1), m.group(2)
        md5 = md5_from_url(href)
        isbn = isbn_from_url(href)
        if not (md5 or isbn or "/list/" in href):
            continue
        if "/list/" in href and not (md5 or isbn):
            continue  # the list itself is not a book record
        url = base + href if (base and href.startswith("/")) else href
        rec = BookRecord(md5=md5, isbn=isbn, url=url, source=source)
        title = clean_text(inner)
        if title and not title.startswith("http"):
            rec.title = title
        # Companion metadata follows the anchor inside the same list row /
        # book card; searching forward avoids leaking the previous entry.
        window = text[m.end() : m.end() + WINDOW]
        if not rec.isbn:
            isbns = extract_isbns(window)
            if isbns:
                rec.isbn = isbns[0]
        am = AUTHOR_LABEL_RE.search(window)
        if am:
            rec.author = clean_text(am.group(1))
        pm = PUBLISHER_LABEL_RE.search(window)
        if pm:
            rec.publisher = clean_text(pm.group(1))
        if not rec.title and page_title:
            rec.title = page_title
        records.append(rec)

    if records:
        return records

    # Fallback: bare identifiers not wrapped in anchors.
    md5s, isbns = extract_md5s(text), extract_isbns(text)
    if md5s or isbns:
        rec = BookRecord(
            title=page_title,
            author=meta.get("author", ""),
            md5=md5s[0] if md5s else "",
            isbn=isbns[0] if isbns else "",
            source=source,
            inferred=True,
        )
        if meta.get("og:title") or meta.get("twitter:title"):
            rec.title = rec.title or meta.get("og:title") or meta.get("twitter:title", "")
        records.append(rec)
    elif page_title and is_target_related(text, ["annas-archive", "/list/"]):
        records.append(
            BookRecord(title=page_title, source=source, inferred=True)
        )
    return records


def _book_from_url(url: str, source: str) -> BookRecord | None:
    md5, isbn = md5_from_url(url), isbn_from_url(url)
    if not (md5 or isbn):
        return None
    return BookRecord(md5=md5, isbn=isbn, url=url, source=source, inferred=True)


def extract_books(findings: list[Finding]) -> tuple[list[BookRecord], int]:
    """Extract + deduplicate. Returns (unique_records, duplicates_removed)."""
    raw: list[BookRecord] = []
    for f in findings:
        if not f.matched_target:
            continue
        src = f"{f.source}:{f.source_file}"
        if f.kind in ("html_fragment", "text") or looks_like_html(f.value):
            raw.extend(extract_books_from_text(f.value, src))
        if f.value.startswith("http"):
            rec = _book_from_url(f.value, src)
            if rec:
                raw.append(rec)
        for u in extract_urls(f.context):
            rec = _book_from_url(u, src)
            if rec:
                raw.append(rec)

    unique: dict[str, BookRecord] = {}
    dupes = 0
    for b in raw:
        key = (
            f"md5:{b.md5}" if b.md5
            else f"isbn:{b.isbn}" if b.isbn
            else f"ta:{norm_key(b.title)}|{norm_key(b.author)}" if (b.title or b.author)
            else f"url:{b.url}"
        )
        if key in unique:
            dupes += 1
            cur = unique[key]
            for attr in ("title", "author", "publisher", "isbn", "md5", "url"):
                if not getattr(cur, attr) and getattr(b, attr):
                    setattr(cur, attr, getattr(b, attr))
            # Prefer an absolute URL over a relative href.
            if b.url.startswith("http") and not cur.url.startswith("http"):
                cur.url = b.url
            if b.source not in cur.source:
                cur.source = f"{cur.source}; {b.source}"
            cur.inferred = cur.inferred and b.inferred
        else:
            unique[key] = b
    return list(unique.values()), dupes
