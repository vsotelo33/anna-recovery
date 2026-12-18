"""Data models shared across anna-recovery scanners and reporters."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class Finding:
    """A single piece of evidence recovered from a browser data source."""

    source: str            # history | cache | storage | session | downloads
    source_file: str       # file where the evidence was found
    kind: str              # url | html_fragment | text | cache_entry | metadata
    value: str             # matched text / url / fragment
    context: str = ""      # surrounding snippet for manual verification
    matched_target: bool = False  # contains list id or an annas-archive term


@dataclass
class BookRecord:
    """A bibliographic record reconstructed from recovered data.

    Fields are left empty when the information was not recovered; nothing
    is ever invented.
    """

    title: str = ""
    author: str = ""
    publisher: str = ""
    isbn: str = ""
    md5: str = ""
    url: str = ""
    source: str = ""       # "scanner:relative/path" for verification
    inferred: bool = False  # True when the record only carries an identifier


@dataclass
class SourceStats:
    """Per-source statistics used by the final report."""

    source: str
    path: str = ""
    files_examined: int = 0
    files_inaccessible: int = 0
    errors: list = field(default_factory=list)
    findings: int = 0
    note: str = ""
