"""Short-term conversational state and SQLite-backed long-term user memory."""
from dataclasses import dataclass, field
import re
import sqlite3
import time


_SENSITIVE_RE = re.compile(
    r"\b(password|passcode|pin\s*code|secret|api[_\s-]*key|token|credit\s*card|cvv|ssn|otp|private\s*key)\b",
    re.IGNORECASE,
)

_KEY_LABELS = {
    "user_name": "Name",
    "preferred_city": "Preferred city",
    "favorite_teams": "Favorite team",
    "preferred_apps": "Preferred app",
    "custom_aliases": "Custom aliases",
    "response_style": "Response style",
}


@dataclass
class ShortTermMemory:
    recent_turns: list[dict] = field(default_factory=list)
    current_topic: str = "general"
    last_app: str = ""
    last_weather_location: str = ""
    last_sports_teams: list[str] = field(default_factory=list)
    last_music_query: str = ""
    last_search: dict = field(default_factory=dict)
    pending_clarification: dict | None = None

    def add_turn(self, role: str, content: str) -> None:
        text = " ".join((content or "").split())
        if not text:
            return
        self.recent_turns = (self.recent_turns + [{"role": role, "content": text}])[-16:]

    def clear(self) -> None:
        self.recent_turns.clear()
        self.current_topic = "general"
        self.last_app = ""
        self.last_weather_location = ""
        self.last_sports_teams.clear()
        self.last_music_query = ""
        self.pending_clarification = None

    def context_summary(self) -> str:
        parts = [f"Current topic: {self.current_topic}"]
        if self.last_app:
            parts.append(f"Last referenced app: {self.last_app}")
        if self.last_weather_location:
            parts.append(f"Last weather location: {self.last_weather_location}")
        if self.last_sports_teams:
            parts.append(f"Last sports teams: {', '.join(self.last_sports_teams)}")
        if self.last_music_query:
            parts.append(f"Last music request: {self.last_music_query}")
        if self.pending_clarification:
            parts.append(f"Pending clarification: {self.pending_clarification.get('prompt', '')}")
        return " | ".join(parts)


class LongTermMemory:
    """Persistent SQLite memory for user-approved personal preferences."""

    def __init__(self, db: sqlite3.Connection):
        self.db = db
        with self.db:
            self.db.execute(
                """
                CREATE TABLE IF NOT EXISTS user_memory (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL,
                    category TEXT NOT NULL DEFAULT 'preference',
                    updated_at REAL NOT NULL
                )
                """
            )

    @staticmethod
    def is_sensitive(text: str) -> bool:
        return bool(_SENSITIVE_RE.search(text or ""))

    def set_memory(self, key: str, value: str, category: str = "preference") -> tuple[bool, str]:
        clean_key = (key or "").strip()
        clean_val = " ".join((value or "").split()).strip()
        if not clean_key or not clean_val:
            return False, "Nothing to remember."
        if self.is_sensitive(clean_key) or self.is_sensitive(clean_val):
            return False, "I don't store passwords, tokens, or sensitive credentials."
        with self.db:
            self.db.execute(
                """
                INSERT INTO user_memory(key, value, category, updated_at)
                VALUES(?, ?, ?, ?)
                ON CONFLICT(key) DO UPDATE SET
                    value = excluded.value,
                    category = excluded.category,
                    updated_at = excluded.updated_at
                """,
                (clean_key, clean_val, category, time.time()),
            )
        return True, f"I'll remember that {_KEY_LABELS.get(clean_key, clean_key).lower()} is {clean_val}."

    def get_memory(self, key: str, default: str = "") -> str:
        row = self.db.execute("SELECT value FROM user_memory WHERE key = ?", (key,)).fetchone()
        return row[0] if row else default

    def delete_memory(self, key_or_topic: str) -> bool:
        target = (key_or_topic or "").strip().casefold()
        if not target:
            return False
        rows = self.list_all()
        matched_keys = [
            k for k, v, _cat, _ts in rows
            if k.casefold() == target
            or _KEY_LABELS.get(k, k).casefold() == target
            or target in k.casefold()
            or target in _KEY_LABELS.get(k, "").casefold()
            or target in v.casefold()
        ]
        if not matched_keys:
            return False
        with self.db:
            for k in matched_keys:
                self.db.execute("DELETE FROM user_memory WHERE key = ?", (k,))
        return True

    def list_all(self) -> list[tuple[str, str, str, float]]:
        return self.db.execute(
            "SELECT key, value, category, updated_at FROM user_memory ORDER BY updated_at DESC"
        ).fetchall()

    def recall_summary(self) -> str:
        rows = self.list_all()
        if not rows:
            return "I don't have any saved personal memories yet."
        items = []
        for k, v, _cat, _ts in rows[:8]:
            label = _KEY_LABELS.get(k, k.replace("fact:", "").replace("_", " "))
            items.append(f"{label}: {v}")
        return "Here's what I remember: " + "; ".join(items) + "."

    def context_block(self) -> str:
        rows = self.list_all()
        if not rows:
            return ""
        lines = [f"- {_KEY_LABELS.get(k, k)}: {v}" for k, v, _c, _t in rows[:10]]
        return "Saved user preferences:\n" + "\n".join(lines)


def parse_memory_command(text: str) -> dict | None:
    """Detect explicit remember / recall / forget commands."""
    raw = " ".join((text or "").split()).strip()
    if not raw:
        return None
    low = raw.casefold().rstrip(".!?")

    if re.match(
        r"^(?:what do you remember(?: about me)?|what are my (?:saved )?(?:memories|preferences)|show my memory)\b",
        low,
    ):
        return {"op": "recall", "key": "", "value": ""}

    forget_m = re.match(r"^(?:please\s+)?forget\s+(?:about\s+)?(?:my\s+)?(.+)$", low)
    if forget_m:
        topic = forget_m.group(1).strip()
        if topic in {"favorite team", "favourite team", "team"}:
            topic = "favorite_teams"
        elif topic in {"preferred city", "city", "location"}:
            topic = "preferred_city"
        elif topic in {"preferred app", "music app", "app"}:
            topic = "preferred_apps"
        elif topic in {"name", "my name"}:
            topic = "user_name"
        return {"op": "forget", "key": topic, "value": ""}

    rem_m = re.match(r"^(?:please\s+)?remember(?:\s+that)?\s+(.+)$", raw, re.IGNORECASE)
    if not rem_m:
        return None
    body = rem_m.group(1).strip().rstrip(".")
    body_low = body.casefold()

    if m := re.match(r"^(?:my\s+)?favou?rite\s+team\s+is\s+(.+)$", body, re.IGNORECASE):
        return {"op": "remember", "key": "favorite_teams", "value": m.group(1).strip()}
    if m := re.match(r"^i\s+(?:prefer|like\s+using|use)\s+(.+)$", body, re.IGNORECASE):
        return {"op": "remember", "key": "preferred_apps", "value": m.group(1).strip()}
    if m := re.match(r"^(?:i\s+live\s+in|my\s+(?:preferred\s+)?city\s+is)\s+(.+)$", body, re.IGNORECASE):
        return {"op": "remember", "key": "preferred_city", "value": m.group(1).strip()}
    if m := re.match(r"^my\s+name\s+is\s+(.+)$", body, re.IGNORECASE):
        return {"op": "remember", "key": "user_name", "value": m.group(1).strip()}
    if m := re.match(r"^(?:i\s+prefer\s+)(.+?)(?:\s+responses?)?$", body, re.IGNORECASE):
        return {"op": "remember", "key": "response_style", "value": m.group(1).strip()}
    # Generic fact: "remember that <fact>"
    slug = re.sub(r"[^a-z0-9]+", "_", body_low[:36]).strip("_") or "note"
    return {"op": "remember", "key": f"fact:{slug}", "value": body}
