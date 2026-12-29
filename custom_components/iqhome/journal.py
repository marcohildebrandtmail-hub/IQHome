"""Protokoll: what IQHome noticed, what it would have done and what really happened."""

from __future__ import annotations

from collections import deque
from typing import Any

from .const import NIGHT, VACATION

KEEP_DAYS = 35
# More would make the file, which is written as a whole, too large.
MAX_ENTRIES = 6000

# Topic → kinds of entries. Entries of 0.1 (conflict, reminder) stay readable.
TOPICS = {
    "persons": ("person", "place", "conflict"),
    "guest": ("guest", "guest_source", "reminder"),
    "house": ("house", "still", "check"),
    "night": ("walk", "child", "coverage"),
    "vacation": ("approach",),
    "devices": ("real",),
    "secure": ("secure",),
    "system": ("system", "hint"),
}
# States of the house that belong to a second topic.
_STATE_TOPIC = {NIGHT: "night", VACATION: "vacation"}


def topics_of(entry: dict[str, Any]) -> set[str]:
    """`old` entries (the automations of today) name their topic themselves."""
    kind = entry["kind"]
    out = {topic for topic, kinds in TOPICS.items() if kind in kinds}
    if kind == "old":
        out.add(entry.get("topic") or "house")
    if kind in ("house", "old") and entry.get("state") in _STATE_TOPIC:
        out.add(_STATE_TOPIC[entry["state"]])
    return out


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
            and isinstance(item.get("kind"), str)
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
        self, limit: int = 100, before: int | None = None, topics: list[str] | None = None
    ) -> list[dict[str, Any]]:
        """Newest first. `before` is the id of the last entry already shown."""
        wanted = set(topics or ())
        out = []
        for entry in reversed(self.entries):
            if before is not None and entry["id"] >= before:
                continue
            if wanted and not wanted & topics_of(entry):
                continue
            out.append(entry)
            if len(out) >= limit:
                break
        return out
