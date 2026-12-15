"""Background task tracking, cancellation tokens, and TTL result caching."""
from __future__ import annotations

from dataclasses import dataclass, field
import threading
import time
from typing import Any


@dataclass
class TaskEntry:
    task_id: str
    label: str
    agent: str
    started_at: float = field(default_factory=time.monotonic)
    cancel_event: threading.Event = field(default_factory=threading.Event)
    status: str = "running"


class TaskManager:
    """Tracks active agent jobs, supports cancellation, and caches recent results."""

    def __init__(self):
        self._lock = threading.Lock()
        self._tasks: dict[str, TaskEntry] = {}
        self._cache: dict[str, tuple[float, Any]] = {}
        self._seq = 0

    def start(self, label: str, agent: str) -> TaskEntry:
        with self._lock:
            self._seq += 1
            tid = f"task-{self._seq}"
            entry = TaskEntry(task_id=tid, label=label, agent=agent)
            self._tasks[tid] = entry
            return entry

    def finish(self, task_id: str, status: str = "done") -> None:
        with self._lock:
            if task_id in self._tasks:
                self._tasks[task_id].status = status
                self._tasks.pop(task_id, None)

    def cancel_all(self) -> int:
        with self._lock:
            count = 0
            for t in self._tasks.values():
                t.cancel_event.set()
                t.status = "cancelled"
                count += 1
            self._tasks.clear()
            return count

    def active_tasks(self) -> list[TaskEntry]:
        with self._lock:
            return list(self._tasks.values())

    def cache_get(self, key: str, ttl_seconds: float = 300.0) -> Any:
        with self._lock:
            item = self._cache.get(key)
            if not item:
                return None
            ts, val = item
            if (time.monotonic() - ts) > ttl_seconds:
                self._cache.pop(key, None)
                return None
            return val

    def cache_set(self, key: str, value: Any) -> None:
        with self._lock:
            if len(self._cache) > 128:
                oldest = min(self._cache.items(), key=lambda kv: kv[1][0])[0]
                self._cache.pop(oldest, None)
            self._cache[key] = (time.monotonic(), value)
