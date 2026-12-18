#!/usr/bin/env python3
"""anna-recovery: recover Anna's Archive list metadata from local Brave data.

Usage:
    python main.py --profile "/ruta/al/perfil/Default" --list-id 4qdbQyE
"""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

import cache_scanner
import content_extractor
import history_scanner
import session_scanner
import storage_scanner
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
    p.add_argument("--verbose", "-v", action="store_true", help="Debug logging")
    return p.parse_args(argv)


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


def main(argv=None) -> int:
    args = parse_args(argv)
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(levelname)s %(name)s: %(message)s",
    )

    profiles = resolve_profiles(args.profile)
    if not profiles:
        return 2
    sources = pick_sources(args.source)
    terms = build_terms(args.list_id)
    byte_terms = compile_byte_terms(terms)

    print(f"[+] Perfiles: {', '.join(str(p) for p in profiles)}")
    print(f"[+] Fuentes: {', '.join(sources)}  |  lista: {args.list_id}")

    findings, stats_list = [], []
    for profile in profiles:
        print(f"\n[>] Perfil: {profile}")
        if "history" in sources:
            f, s = history_scanner.scan(profile, terms)
            findings += f; stats_list.append(s)
            print(f"    history : {s.files_examined} archivos, {len(f)} hallazgos")
        if "cache" in sources:
            f, s = cache_scanner.scan(profile, terms, byte_terms)
            findings += f; stats_list.append(s)
            print(f"    cache   : {s.files_examined} archivos, {len(f)} hallazgos")
        if "storage" in sources:
            f, s = storage_scanner.scan(profile, terms, byte_terms)
            findings += f; stats_list.append(s)
            print(f"    storage : {s.files_examined} archivos, {len(f)} hallazgos")
        if "sessions" in sources:
            f, s = session_scanner.scan(profile, terms, byte_terms)
            findings += f; stats_list.append(s)
            print(f"    sessions: {s.files_examined} archivos, {len(f)} hallazgos")

    if args.downloads_dir:
        f, s = storage_scanner.scan_directory(
            Path(args.downloads_dir).expanduser(), terms, byte_terms
        )
        findings += f; stats_list.append(s)
        print(f"    extra   : {s.files_examined} archivos, {len(f)} hallazgos")

    print("\n[>] Extrayendo metadatos bibliograficos...")
    urls = content_extractor.collect_urls(findings)
    fragments = content_extractor.collect_fragments(findings)
    books, dupes = content_extractor.extract_books(findings)

    outdir = Path(args.output).expanduser()
    write_all(outdir, args.list_id, terms, books, dupes, urls, fragments, stats_list)

    print(f"\n[+] URLs recuperadas:          {len(urls)}")
    print(f"[+] Fragmentos relevantes:     {len(fragments)}")
    print(f"[+] Registros bibliograficos:  {len(books)} (duplicados: {dupes})")
    print(f"[+] Salida en: {outdir.resolve()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
