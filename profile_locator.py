"""Locate Brave Browser profile directories on macOS, Windows and Linux."""

from __future__ import annotations

import os
import sys
from pathlib import Path


def default_user_data_dirs() -> list[Path]:
    home = Path.home()
    if sys.platform == "darwin":
        return [home / "Library" / "Application Support" / "BraveSoftware" / "Brave-Browser"]
    if sys.platform.startswith("win"):
        local = os.environ.get("LOCALAPPDATA", str(home / "AppData" / "Local"))
        return [Path(local) / "BraveSoftware" / "Brave-Browser" / "User Data"]
    # Linux + anything else
    return [
        home / ".config" / "BraveSoftware" / "Brave-Browser",
        home / "snap" / "brave" / "current" / ".config" / "BraveSoftware" / "Brave-Browser",
    ]


def find_profiles(user_data_dir: Path | None = None) -> list[Path]:
    """Return existing profile dirs (Default, Profile 1, ...).

    If *user_data_dir* is itself a profile (contains History or Preferences)
    it is returned as-is.
    """
    dirs = [user_data_dir] if user_data_dir else default_user_data_dirs()
    profiles: list[Path] = []
    for base in dirs:
        if not base or not base.is_dir():
            continue
        if (base / "History").exists() or (base / "Preferences").exists():
            profiles.append(base)
            continue
        for child in sorted(base.iterdir()):
            if child.is_dir() and (child.name == "Default" or child.name.startswith("Profile ")):
                profiles.append(child)
    return profiles
