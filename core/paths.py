"""Centralized portable path resolution for development and PyInstaller builds."""
from __future__ import annotations

import os
from pathlib import Path
import sys

IS_FROZEN: bool = getattr(sys, "frozen", False)
_SOURCE_ROOT: Path = Path(__file__).resolve().parent.parent

# Executable/project root (parent of dist/ when running dist/Sayona.exe if .voice-runtime lives there)
APP_ROOT: Path = Path(sys.executable).resolve().parent if IS_FROZEN else _SOURCE_ROOT
RESOURCE_ROOT: Path = Path(getattr(sys, "_MEIPASS", APP_ROOT)) if IS_FROZEN else _SOURCE_ROOT

ASSETS_DIR: Path = RESOURCE_ROOT / "assets"
ICONS_DIR: Path = ASSETS_DIR / "icons"
STYLES_DIR: Path = ASSETS_DIR / "styles"
DATA_DIR: Path = ASSETS_DIR / "data"

# Writable user-local data (kept separate from bundled read-only assets)
USER_DATA_DIR: Path = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "Sayona"
DB_PATH: Path = USER_DATA_DIR / "sayona.sqlite3"
STARTUP_SHORTCUT: Path = (
    Path(os.environ.get("APPDATA", Path.home()))
    / "Microsoft/Windows/Start Menu/Programs/Startup/Sayona.vbs"
)


def resolve_voice_runtime() -> Path:
    """Locate .voice-runtime beside the exe, one level up (for dist/), or in source root."""
    candidates = [
        APP_ROOT / ".voice-runtime",
        APP_ROOT.parent / ".voice-runtime",
        _SOURCE_ROOT / ".voice-runtime",
    ]
    for candidate in candidates:
        if candidate.is_dir():
            return candidate
    return candidates[0]


VOICE_RUNTIME_DIR: Path = resolve_voice_runtime()


def data_file(name: str) -> Path:
    """Return path to a bundled data file under assets/data (with root fallback)."""
    candidate = DATA_DIR / name
    if candidate.is_file():
        return candidate
    return RESOURCE_ROOT / name


def icon_file(name: str) -> Path:
    """Return path to an icon under assets/icons (with root fallback)."""
    candidate = ICONS_DIR / name
    if candidate.is_file():
        return candidate
    return RESOURCE_ROOT / name


def style_file(name: str) -> Path:
    """Return path to a stylesheet under assets/styles (with root fallback)."""
    candidate = STYLES_DIR / name
    if candidate.is_file():
        return candidate
    return RESOURCE_ROOT / name
