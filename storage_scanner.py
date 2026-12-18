"""Scan Local Storage (leveldb), IndexedDB, Session Storage and CacheStorage."""

from __future__ import annotations

import logging
from pathlib import Path

from models import Finding, SourceStats
from patterns import extract_urls, is_target_related
from scan_utils import (
    decompress_payloads,
    detect_format,
    extract_fragment,
    find_term_matches,
    iter_files,
    read_bytes,
    urls_in_bytes,
)

log = logging.getLogger("storage")

STORAGE_DIRS = [
    ("Local Storage", "local_storage"),
    ("Session Storage", "session_storage"),
    ("IndexedDB", "indexeddb"),
    ("Service Worker/CacheStorage", "cachestorage"),
]
LEVELDB_EXTS = {
    ".log", ".ldb", ".sst", ".bin", ".index", ".leveldb",
    ".localstorage", ".localstorage-journal", "",
}


def _scan_blob(
    findings: list[Finding],
    stats: SourceStats,
    data: bytes,
    rel: str,
    tag: str,
    terms: list[str],
    byte_terms,
    origin_hint: bool = False,
) -> None:
    matched = False
    for term, s, e in find_term_matches(data, byte_terms):
        matched = True
        findings.append(
            Finding(
                source=stats.source,
                source_file=rel,
                kind="html_fragment" if b"<" in data[max(0, s - 64) : e + 512] else "text",
                value=extract_fragment(data, s, e),
                context=f"store={tag} term={term!r} offset={s} format={detect_format(data)}",
                matched_target=True,
            )
        )
        break

    for u in urls_in_bytes(data):
        if is_target_related(u, terms):
            findings.append(
                Finding(
                    source=stats.source,
                    source_file=rel,
                    kind="url",
                    value=u,
                    context=f"store={tag}",
                    matched_target=True,
                )
            )

    if matched or origin_hint:
        for text in decompress_payloads(data):
            if is_target_related(text, terms):
                findings.append(
                    Finding(
                        source=stats.source,
                        source_file=rel,
                        kind="html_fragment" if "<" in text else "text",
                        value=text[:200_000],
                        context=f"decompressed store={tag}",
                        matched_target=True,
                    )
                )
                for u in extract_urls(text):
                    if is_target_related(u, terms):
                        findings.append(
                            Finding(
                                source=stats.source,
                                source_file=rel,
                                kind="url",
                                value=u,
                                context="decompressed payload",
                                matched_target=True,
                            )
                        )


def scan(profile: Path, terms: list[str], byte_terms) -> tuple[list[Finding], SourceStats]:
    stats = SourceStats(source="storage")
    findings: list[Finding] = []
    seen_files: set[Path] = set()

    for rel_dir, tag in STORAGE_DIRS:
        root = profile / rel_dir
        if not root.is_dir():
            log.debug("storage dir missing: %s", root)
            continue
        log.debug("scanning storage dir %s (%s)", root, tag)
        stats.path = f"{stats.path};{rel_dir}".lstrip(";")

        for f in iter_files(root):
            if f in seen_files:
                continue
            if f.suffix.lower() not in LEVELDB_EXTS and tag != "cachestorage":
                continue
            seen_files.add(f)
            stats.files_examined += 1
            if stats.files_examined % 500 == 0:
                print(f"    ... storage: {stats.files_examined} archivos", flush=True)
            data = read_bytes(f)
            if data is None:
                stats.files_inaccessible += 1
                continue
            rel = str(f.relative_to(profile))
            # Directory names like https_annas-archive.pk_0.indexeddb.leveldb
            # already tell us the origin.
            origin_hint = "annas-archive" in str(f.parent).lower()
            _scan_blob(findings, stats, data, rel, tag, terms, byte_terms, origin_hint)

    stats.findings = len(findings)
    return findings, stats


def scan_directory(
    root: Path, terms: list[str], byte_terms, tag: str = "downloads"
) -> tuple[list[Finding], SourceStats]:
    """Generic scanner for extra trees (e.g. a downloads/tmp folder)."""
    stats = SourceStats(source=tag, path=str(root))
    findings: list[Finding] = []
    if not root.is_dir():
        stats.errors.append(f"not a directory: {root}")
        return findings, stats
    for f in iter_files(root):
        stats.files_examined += 1
        data = read_bytes(f)
        if data is None:
            stats.files_inaccessible += 1
            continue
        _scan_blob(findings, stats, data, str(f), tag, terms, byte_terms)
    stats.findings = len(findings)
    return findings, stats
