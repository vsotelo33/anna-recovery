#!/usr/bin/env python3
"""anna-recovery: recover Anna's Archive list metadata from local Brave data.

Usage:
    python main.py --profile "/ruta/al/perfil/Default" --list-id 4qdbQyE
"""

from __future__ import annotations

import argparse
import logging
import sys
import time
from pathlib import Path

import cache_scanner
import content_extractor
import history_scanner
import session_scanner
import storage_scanner
from models import SourceStats
from patterns import DEFAULT_LIST_ID, build_terms, compile_byte_terms
from profile_locator import find_profiles
from report_generator import write_all

log = logging.getLogger("anna-recovery")

SOURCES = ("history", "cache", "storage", "sessions")


def parse_args(argv=None):
    p = argparse.ArgumentParser(
        prog="anna-recovery",
        description="Recover Anna's Archive list data from a local Brave profile (read-only).",
    )
    p.add_argument("--profile", help="Brave profile dir (e.g. .../Brave-Browser/Default). "
                   "If omitted, standard Brave locations are auto-detected.")
    p.add_argument("--list-id", default=DEFAULT_LIST_ID,
                   help=f"Target list identifier (default: {DEFAULT_LIST_ID})")
    p.add_argument("--output", default="./recovery",
                   help="Output directory (default: ./recovery)")
    p.add_argument("--source", default="all",
                   help="all | comma list of history,cache,storage,sessions")
    p.add_argument("--downloads-dir",
                   help="Extra directory (downloads/temp files) to scan")
    p.add_argument("--verbose", "-v", action="store_true",
                   help="Debug logging to console (run.log is always DEBUG)")
    return p.parse_args(argv)


def setup_logging(outdir: Path, verbose: bool) -> Path:
    """Console: INFO (or DEBUG with -v). File run.log: always DEBUG."""
    outdir.mkdir(parents=True, exist_ok=True)
    log_path = outdir / "run.log"
    root = logging.getLogger()
    root.setLevel(logging.DEBUG)

    console = logging.StreamHandler()
    console.setLevel(logging.DEBUG if verbose else logging.INFO)
    console.setFormatter(logging.Formatter("%(levelname)s %(name)s: %(message)s"))

    fileh = logging.FileHandler(log_path, mode="w", encoding="utf-8")
    fileh.setLevel(logging.DEBUG)
    fileh.setFormatter(
        logging.Formatter("%(asctime)s %(levelname)-7s %(name)s: %(message)s")
    )
    root.addHandler(console)
    root.addHandler(fileh)
    return log_path


def pick_sources(spec: str) -> list[str]:
    if spec.strip().lower() == "all":
        return list(SOURCES)
    out = []
    for s in spec.split(","):
        s = s.strip().lower()
        s = "sessions" if s in ("session", "sess") else s
        if s in SOURCES and s not in out:
            out.append(s)
        elif s:
            log.warning("unknown source ignored: %s", s)
    return out


def resolve_profiles(arg: str | None) -> list[Path]:
    if arg:
        p = Path(arg).expanduser()
        found = find_profiles(p)
        if not found and p.is_dir():
            found = [p]  # treat as profile even if markers are missing
        if not found:
            log.error("profile path does not exist: %s", p)
        return found
    found = find_profiles()
    if not found:
        log.error("no Brave profile found in standard locations; pass --profile")
    return found


def _run_source(name: str, profile: Path, terms, byte_terms):
    """Run one scanner; a crash is logged and reported, never silent."""
    try:
        if name == "history":
            return history_scanner.scan(profile, terms)
        if name == "cache":
            return cache_scanner.scan(profile, terms, byte_terms)
        if name == "storage":
            return storage_scanner.scan(profile, terms, byte_terms)
        return session_scanner.scan(profile, terms, byte_terms)
    except Exception as exc:
        log.exception("scanner %s failed on %s", name, profile)
        s = SourceStats(source=name, path=str(profile))
        s.errors.append(f"scanner crash: {exc!r}")
        return [], s


def main(argv=None) -> int:
    args = parse_args(argv)
    outdir = Path(args.output).expanduser()
    log_path = setup_logging(outdir, args.verbose)
    log.info("anna-recovery start | args=%s", vars(args))

    profiles = resolve_profiles(args.profile)
    if not profiles:
        return 2
    sources = pick_sources(args.source)
    terms = build_terms(args.list_id)
    byte_terms = compile_byte_terms(terms)

    print(f"[+] Perfiles: {', '.join(str(p) for p in profiles)}")
    print(f"[+] Fuentes: {', '.join(sources)}  |  lista: {args.list_id}")
    print(f"[+] Log de ejecucion: {log_path}")

    findings, stats_list = [], []
    for profile in profiles:
        print(f"\n[>] Perfil: {profile}")
        for name in sources:
            log.info("profile=%s scanning %s", profile, name)
            t0 = time.monotonic()
            f, s = _run_source(name, profile, terms, byte_terms)
            dt = time.monotonic() - t0
            findings += f
            stats_list.append(s)
            print(
                f"    {name:<8}: {s.files_examined} archivos, "
                f"{len(f)} hallazgos ({dt:.1f}s)"
            )
            log.info(
                "%s done: files=%d findings=%d errors=%d in %.1fs",
                name, s.files_examined, len(f), len(s.errors), dt,
            )
            for err in s.errors:
                log.error("%s: %s", name, err)
            if s.files_inaccessible:
                msg = (
                    f"{s.files_inaccessible} archivos bloqueados en {name}. "
                    "Normalmente es Brave abierto: cierralo por completo "
                    "(incluidos procesos en segundo plano) y reintenta."
                )
                print(f"    [!] {msg}")
                log.warning(msg)

    if args.downloads_dir:
        log.info("scanning extra dir %s", args.downloads_dir)
        t0 = time.monotonic()
        f, s = storage_scanner.scan_directory(
            Path(args.downloads_dir).expanduser(), terms, byte_terms
        )
        findings += f
        stats_list.append(s)
        print(
            f"    extra   : {s.files_examined} archivos, "
            f"{len(f)} hallazgos ({time.monotonic() - t0:.1f}s)"
        )

    print("\n[>] Extrayendo metadatos bibliograficos...")
    log.info("extraction start: %d findings", len(findings))
    urls = content_extractor.collect_urls(findings)
    fragments = content_extractor.collect_fragments(findings)
    books, dupes = content_extractor.extract_books(findings)

    try:
        write_all(outdir, args.list_id, terms, books, dupes, urls, fragments,
                  stats_list)
    except Exception:
        log.exception("failed writing report to %s", outdir)
        print(f"[!] Error escribiendo el reporte en {outdir} (ver run.log)")
        return 1

    print(f"\n[+] URLs recuperadas:          {len(urls)}")
    print(f"[+] Fragmentos relevantes:     {len(fragments)}")
    print(f"[+] Registros bibliograficos:  {len(books)} (duplicados: {dupes})")
    print(f"[+] Salida en: {outdir.resolve()}")
    log.info("done: urls=%d fragments=%d books=%d dupes=%d",
             len(urls), len(fragments), len(books), dupes)
    return 0


if __name__ == "__main__":
    sys.exit(main())
