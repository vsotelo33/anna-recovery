"""Scan Brave's History SQLite database (read-only via a temp copy)."""

from __future__ import annotations

import logging
import shutil
import sqlite3
import tempfile
from datetime import datetime, timedelta
from pathlib import Path

from models import Finding, SourceStats
from patterns import is_target_related

log = logging.getLogger("history")

CHROME_EPOCH = datetime(1601, 1, 1)


def chrome_time(microseconds: int) -> str:
    try:
        return (CHROME_EPOCH + timedelta(microseconds=microseconds)).isoformat(
            sep=" ", timespec="seconds"
        )
    except (OverflowError, OSError):
        return ""


def _copy_history(profile: Path) -> tuple[Path, tempfile.TemporaryDirectory] | None:
    """Copy History (+wal/-shm) to a temp dir so the original is untouched."""
    src = profile / "History"
    if not src.is_file():
        return None
    tmp = tempfile.TemporaryDirectory(prefix="anna_hist_")
    dst = Path(tmp.name) / "History"
    try:
        shutil.copy2(src, dst)
        for suffix in ("-wal", "-shm"):
            extra = profile / f"History{suffix}"
            if extra.exists():
                shutil.copy2(extra, Path(tmp.name) / f"History{suffix}")
    except OSError as exc:
        log.warning("cannot copy History: %s", exc)
        tmp.cleanup()
        return None
    return dst, tmp


def scan(profile: Path, terms: list[str]) -> tuple[list[Finding], SourceStats]:
    stats = SourceStats(source="history", path=str(profile / "History"))
    findings: list[Finding] = []

    copied = _copy_history(profile)
    if not copied:
        stats.note = "History file not present or not readable"
        log.warning("%s: %s", stats.path, stats.note)
        return findings, stats
    db_path, tmp = copied

    try:
        con = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
        stats.files_examined = 1
        try:
            rows = con.execute(
                "SELECT url, title, last_visit_time, visit_count FROM urls"
            )
        except sqlite3.Error:
            rows = con.execute("SELECT url, title, last_visit_time FROM urls")

        total = matched = 0
        for url, title, ts, *rest in rows:
            total += 1
            title = title or ""
            blob = f"{url} {title}"
            if not is_target_related(blob, terms):
                continue
            matched += 1
            when = chrome_time(ts or 0)
            findings.append(
                Finding(
                    source="history",
                    source_file="History",
                    kind="url",
                    value=url,
                    context=f"title={title!r} visited={when} visits={rest[0] if rest else '?'}",
                    matched_target=True,
                )
            )
            if title:
                findings.append(
                    Finding(
                        source="history",
                        source_file="History",
                        kind="text",
                        value=title,
                        context=f"page title for {url} ({when})",
                        matched_target=True,
                    )
                )
        stats.note = f"history rows scanned={total} matching={matched}"
    except sqlite3.Error as exc:
        stats.errors.append(f"sqlite: {exc}")
        stats.files_inaccessible += 1
    finally:
        try:
            con.close()  # type: ignore[has-type]
        except Exception:
            pass
        tmp.cleanup()

    stats.findings = len(findings)
    return findings, stats
