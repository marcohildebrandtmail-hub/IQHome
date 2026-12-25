"""Protokoll: what IQHome noticed and what it would have done, for 35 days."""

from __future__ import annotations

from collections import deque
from typing import Any

KEEP_DAYS = 35
MAX_ENTRIES = 8000
KINDS = (
    "house", "person", "guest", "child", "walk", "approach", "conflict", "reminder",
    "check", "old", "system",
)


class Journal:
    def __init__(self) -> None:
        self.entries: deque[dict[str, Any]] = deque(maxlen=MAX_ENTRIES)
        self._next_id = 1

    def load(self, data: Any) -> None:
        items = [
            item
            for item in data or []
            if isinstance(item, dict)
            and isinstance(item.get("ts"), (int, float))
            and isinstance(item.get("id"), int)
        ]
        items.sort(key=lambda item: (item["ts"], item["id"]))
        self.entries.extend(items)
        self._next_id = max((item["id"] for item in items), default=0) + 1

    def add(self, ts: float, kind: str, text: str, why: str = "", **data: Any) -> dict[str, Any]:
        entry = {"id": self._next_id, "ts": ts, "kind": kind, "text": text, "why": why, **data}
        self._next_id += 1
        self.entries.append(entry)
        while self.entries and self.entries[0]["ts"] < ts - KEEP_DAYS * 86400:
            self.entries.popleft()
        return entry

    def latest(
        self, limit: int = 100, before: int | None = None, kinds: list[str] | None = None
    ) -> list[dict[str, Any]]:
        """Newest first. `before` is the id of the last entry already shown."""
        out = []
        for entry in reversed(self.entries):
            if before is not None and entry["id"] >= before:
                continue
            if kinds and entry["kind"] not in kinds:
                continue
            out.append(entry)
            if len(out) >= limit:
                break
        return out
