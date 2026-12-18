"""Scan Brave session/tab files (SNSS binary format) for URLs and titles."""

from __future__ import annotations

import logging
import re
from pathlib import Path

from models import Finding, SourceStats
from patterns import is_target_related
from scan_utils import context_of, find_term_matches, iter_files, read_bytes, urls_in_bytes

log = logging.getLogger("session")

# Printable strings of length >= 6 that may hold titles/URLs near commands.
_STRING_RE = re.compile(rb"[\x20-\x7e]{6,}")


def _session_files(profile: Path) -> list[Path]:
    files: list[Path] = []
    sessions_dir = profile / "Sessions"
    if sessions_dir.is_dir():
        files.extend(iter_files(sessions_dir))
    for name in ("Current Session", "Current Tabs", "Last Session", "Last Tabs"):
        p = profile / name
        if p.is_file():
            files.append(p)
    return files


def scan(profile: Path, terms: list[str], byte_terms) -> tuple[list[Finding], SourceStats]:
    stats = SourceStats(source="session", path=str(profile / "Sessions"))
    findings: list[Finding] = []
    files = _session_files(profile)
    log.debug("session files under %s: %s", profile, files)

    for f in files:
        stats.files_examined += 1
        data = read_bytes(f)
        if data is None:
            stats.files_inaccessible += 1
            continue
        rel = str(f.relative_to(profile))

        for u in urls_in_bytes(data):
            findings.append(
                Finding(
                    source="session",
                    source_file=rel,
                    kind="url",
                    value=u,
                    matched_target=is_target_related(u, terms),
                )
            )

        for term, s, e in find_term_matches(data, byte_terms):
            findings.append(
                Finding(
                    source="session",
                    source_file=rel,
                    kind="text",
                    value=context_of(data, s, e),
                    context=f"term={term!r} offset={s}",
                    matched_target=True,
                )
            )
            break

        # Titles live as printable strings; keep only target-related ones.
        for m in _STRING_RE.finditer(data):
            txt = m.group(0).decode("latin-1")
            if is_target_related(txt, terms) and not txt.startswith("http"):
                findings.append(
                    Finding(
                        source="session",
                        source_file=rel,
                        kind="text",
                        value=txt[:500],
                        context=f"session string offset={m.start()}",
                        matched_target=True,
                    )
                )

    stats.findings = len(findings)
    return findings, stats
