"""Scan Chromium HTTP cache directories (Simple Cache + legacy block files)."""

from __future__ import annotations

import logging
import struct
from pathlib import Path

from models import Finding, SourceStats
from patterns import extract_urls, is_target_related
from scan_utils import (
    context_of,
    decompress_payloads,
    detect_format,
    extract_fragment,
    find_term_matches,
    iter_files,
    read_bytes,
    urls_in_bytes,
)

log = logging.getLogger("cache")

SIMPLE_MAGIC = 0xFCFB6D1BA7725C30
SKIP_DIRS = {"Code Cache"}  # JIT/JS bytecode, not HTTP responses


def parse_simple_key(data: bytes) -> str:
    """Extract the entry key (URL) from a Simple Cache stream-0 header."""
    if len(data) < 24:
        return ""
    magic, _ver, key_len, _hash = struct.unpack_from("<QIII", data, 0)
    if magic != SIMPLE_MAGIC or not 0 < key_len < 8192 or 24 + key_len > len(data):
        return ""
    return data[24 : 24 + key_len].decode("utf-8", "replace")


def _cache_dirs(profile: Path) -> list[Path]:
    dirs = []
    for p in profile.rglob("Cache_Data"):
        if p.is_dir() and not any(part in SKIP_DIRS for part in p.parts):
            dirs.append(p)
    gpu = profile / "GPUCache"
    if gpu.is_dir():
        dirs.append(gpu)
    legacy = profile / "Cache"
    if legacy.is_dir() and (legacy / "Cache_Data") not in dirs:
        dirs.append(legacy)
    return dirs


def scan(profile: Path, terms: list[str], byte_terms) -> tuple[list[Finding], SourceStats]:
    stats = SourceStats(source="cache")
    findings: list[Finding] = []
    dirs = _cache_dirs(profile)
    log.debug("cache dirs under %s: %s", profile, dirs)

    for cdir in dirs:
        stats.path = f"{stats.path};{cdir}".lstrip(";")
        for f in iter_files(cdir):
            stats.files_examined += 1
            if stats.files_examined % 500 == 0:
                print(f"    ... cache: {stats.files_examined} archivos", flush=True)
            data = read_bytes(f)
            if data is None:
                stats.files_inaccessible += 1
                continue
            rel = str(f.relative_to(profile))
            fmt = detect_format(data)

            key = parse_simple_key(data) if f.suffix == "_0" or fmt == "simple-cache-entry" else ""
            if key:
                log.debug("simple-cache key %s -> %s", rel, key[:120])
                findings.append(
                    Finding(
                        source="cache",
                        source_file=rel,
                        kind="cache_entry",
                        value=key,
                        matched_target=is_target_related(key, terms),
                    )
                )

            # Raw byte scan for target terms.
            hit = False
            for term, s, e in find_term_matches(data, byte_terms):
                hit = True
                frag = extract_fragment(data, s, e)
                findings.append(
                    Finding(
                        source="cache",
                        source_file=rel,
                        kind="html_fragment" if b"<" in data[max(0, s - 64) : e + 512] else "text",
                        value=frag,
                        context=f"term={term!r} offset={s} format={fmt} key={key or '-'}",
                        matched_target=True,
                    )
                )
                break  # one fragment per file is enough; context records the term

            # URLs in the raw entry (cache keys, redirect targets...).
            for u in urls_in_bytes(data):
                if is_target_related(u, terms) or (hit and u.startswith("http")):
                    findings.append(
                        Finding(
                            source="cache",
                            source_file=rel,
                            kind="url",
                            value=u,
                            context=f"format={fmt} key={key or '-'}",
                            matched_target=is_target_related(u, terms),
                        )
                    )

            # Decompressed payloads (compressed HTTP bodies).
            for text in decompress_payloads(data):
                if is_target_related(text, terms):
                    findings.append(
                        Finding(
                            source="cache",
                            source_file=rel,
                            kind="html_fragment" if "<" in text and ">" in text else "text",
                            value=text[:200_000],
                            context=f"decompressed payload format={fmt} key={key or '-'}",
                            matched_target=True,
                        )
                    )
                    for u in extract_urls(text):
                        if is_target_related(u, terms):
                            findings.append(
                                Finding(
                                    source="cache",
                                    source_file=rel,
                                    kind="url",
                                    value=u,
                                    context="decompressed payload",
                                    matched_target=True,
                                )
                            )

    stats.findings = len(findings)
    return findings, stats
