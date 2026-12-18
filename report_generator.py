"""Consolidate results and write the recovery/ output directory."""

from __future__ import annotations

import csv
import json
import logging
from dataclasses import asdict
from datetime import datetime
from pathlib import Path

from models import BookRecord, Finding, SourceStats
from patterns import is_target_related

log = logging.getLogger("report")

BOOK_FIELDS = ["title", "author", "publisher", "isbn", "md5", "url", "source", "inferred"]


def write_all(
    outdir: Path,
    list_id: str,
    terms: list[str],
    books: list[BookRecord],
    dupes: int,
    urls: list[str],
    fragments: list[Finding],
    stats: list[SourceStats],
) -> Path:
    outdir.mkdir(parents=True, exist_ok=True)

    csv_path = outdir / "recovered_books.csv"
    with open(csv_path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=BOOK_FIELDS)
        w.writeheader()
        for b in books:
            w.writerow({k: getattr(b, k) for k in BOOK_FIELDS})

    json_path = outdir / "recovered_books.json"
    with open(json_path, "w", encoding="utf-8") as fh:
        json.dump([asdict(b) for b in books], fh, ensure_ascii=False, indent=2)

    frag_path = outdir / "raw_fragments.txt"
    with open(frag_path, "w", encoding="utf-8", errors="replace") as fh:
        for i, f in enumerate(fragments, 1):
            fh.write(f"\n{'=' * 70}\nFRAGMENT {i}  [{f.source}] {f.source_file}\n{f.context}\n{'-' * 70}\n")
            fh.write(f.value)
            fh.write("\n")

    url_path = outdir / "recovered_urls.txt"
    with open(url_path, "w", encoding="utf-8") as fh:
        for u in urls:
            fh.write(u + "\n")

    report_path = outdir / "recovery_report.txt"
    report_path.write_text(
        _build_report(list_id, terms, books, dupes, urls, fragments, stats),
        encoding="utf-8",
    )
    log.info("report written to %s", outdir)
    return report_path


def _build_report(list_id, terms, books, dupes, urls, fragments, stats) -> str:
    target_urls = [u for u in urls if is_target_related(u, terms)]
    list_hits = [u for u in urls if list_id.lower() in u.lower()]
    complete = [b for b in books if b.title and b.author]
    inferred = [b for b in books if b.inferred]

    lines = [
        "ANNA-RECOVERY - REPORTE DE RECUPERACION",
        "=" * 60,
        f"Fecha: {datetime.now().isoformat(sep=' ', timespec='seconds')}",
        f"Lista objetivo: {list_id}",
        "",
        "FUENTES ANALIZADAS",
        "-" * 60,
    ]
    for s in stats:
        lines.append(f"[{s.source}] {s.path or '(sin ruta)'}")
        lines.append(
            f"  archivos examinados={s.files_examined}  inaccesibles={s.files_inaccessible}  hallazgos={s.findings}"
        )
        if s.note:
            lines.append(f"  nota: {s.note}")
        for err in s.errors:
            lines.append(f"  ERROR: {err}")

    lines += [
        "",
        "RESULTADOS",
        "-" * 60,
        f"URLs recuperadas (total):            {len(urls)}",
        f"URLs relacionadas con el objetivo:   {len(target_urls)}",
        f"URLs que contienen '{list_id}':      {len(list_hits)}",
        f"Fragmentos HTML/texto recuperados:   {len(fragments)}",
        f"Registros bibliograficos extraidos:  {len(books)}",
        f"  - con titulo y autor:              {len(complete)}",
        f"  - solo identificador (inferidos):  {len(inferred)}",
        f"Registros duplicados (descartados):  {dupes}",
        "",
        "LIBROS RECUPERADOS",
        "-" * 60,
    ]
    if not books:
        lines.append("(ninguno)")
    for i, b in enumerate(books, 1):
        lines.append(f"{i}. {b.title or '(sin titulo)'}")
        if b.author:
            lines.append(f"   autor: {b.author}")
        if b.publisher:
            lines.append(f"   editorial: {b.publisher}")
        if b.isbn:
            lines.append(f"   isbn: {b.isbn}")
        if b.md5:
            lines.append(f"   md5: {b.md5}")
        if b.url:
            lines.append(f"   url: {b.url}")
        lines.append(f"   fuente: {b.source}")

    lines += ["", "URLS DEL OBJETIVO", "-" * 60]
    lines += list_hits or ["(ninguna)"]
    lines += ["", "NOTA", "-" * 60,
              "Los campos vacios indican datos no recuperados localmente.",
              "Registros 'inferred' proceden unicamente de un identificador",
              "(md5/isbn/url) sin metadatos asociados recuperables.",
              ""]
    return "\n".join(lines)
