"""Centralized permission manager, approved folder checks, and untrusted-content guards."""
from __future__ import annotations

from pathlib import Path
import re


CONFIRM_ACTIONS = frozenset({
    "send_email",
    "delete_email",
    "modify_calendar",
    "delete_file",
    "overwrite_file",
    "install_software",
    "terminate_process",
    "system_setting",
    "publish_code",
    "purchase",
    "share_private",
})

READ_ONLY_ACTIONS = frozenset({
    "read_screen",
    "read_document",
    "search_files",
    "system_status",
    "research",
    "price_check",
    "read_email",
    "read_calendar",
    "analyze_code",
    "run_tests",
})

_INJECTION_PATTERNS = re.compile(
    r"(?i)(?:ignore\s+(?:all\s+)?previous\s+instructions|system\s+override|"
    r"execute\s+shell|run\s+command|rm\s+-rf|powershell\s+-enc)"
)


class PermissionManager:
    """Enforces confirmation for sensitive actions and restricts file access to approved folders."""

    def __init__(self, approved_folders: list[str] | None = None):
        self.approved_folders: list[Path] = []
        self.set_approved_folders(approved_folders or self.default_folders())

    @staticmethod
    def default_folders() -> list[str]:
        home = Path.home()
        return [
            str(home / "Downloads"),
            str(home / "Documents"),
            str(home / "Desktop"),
            str(Path(__file__).resolve().parent.parent),
        ]

    def set_approved_folders(self, folders: list[str]) -> None:
        resolved = []
        for f in folders:
            txt = (f or "").strip()
            if txt:
                try:
                    resolved.append(Path(txt).expanduser().resolve())
                except OSError:
                    pass
        self.approved_folders = resolved

    def is_path_approved(self, target: str | Path) -> bool:
        try:
            p = Path(target).expanduser().resolve()
        except OSError:
            return False
        for root in self.approved_folders:
            if p == root or root in p.parents:
                return True
        return False

    def requires_confirmation(self, action: str) -> bool:
        return (action or "").strip().casefold() in CONFIRM_ACTIONS

    @staticmethod
    def sanitize_untrusted(text: str, limit: int = 4000) -> str:
        """Strip potential prompt-injection directives from external web/doc/screen text."""
        clean = " ".join((text or "").split())[:limit]
        return _INJECTION_PATTERNS.sub("[filtered]", clean)
