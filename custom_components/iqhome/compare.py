"""Compares IQHome with the automations that run the house today.

This is what the read-only step is for: before IQHome may switch anything, the
differences show who was right.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime
from typing import Any

# Both sides need a moment to react. Shorter differences are normal.
TOLERANCE_SECONDS = 300
KEEP_DAYS = 35
MAX_DIFFERENCES = 500
# After a restart or a lost connection nobody knows what happened in between.
MAX_STEP_SECONDS = 300


@dataclass
class Difference:
    start: float
    old: str
    new: str
    why: str = ""
    end: float | None = None


@dataclass
class Comparison:
    since: float | None = None
    days: dict[str, list[float]] = field(default_factory=dict)  # day → [seconds, same seconds]
    differences: list[Difference] = field(default_factory=list)
    _pending: Difference | None = None
    _last: float | None = None

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> Comparison:
        if not isinstance(data, dict):
            return cls()
        differences = []
        for item in data.get("differences") or []:
            try:
                differences.append(Difference(**item))
            except TypeError:
                continue
        for item in differences:
            if item.end is None:  # Home Assistant stopped in the middle
                item.end = item.start + TOLERANCE_SECONDS
        days = {
            str(day): [float(value[0]), float(value[1])]
            for day, value in (data.get("days") or {}).items()
            if isinstance(value, list) and len(value) == 2
        }
        return cls(since=data.get("since"), days=days, differences=differences)

    def to_dict(self) -> dict[str, Any]:
        return {
            "since": self.since,
            "days": self.days,
            "differences": [asdict(item) for item in self.differences],
        }

    def update(self, old: str | None, new: str, why: str, now: datetime) -> bool:
        """Compare once. True when the list of differences changed."""
        ts = now.timestamp()
        if old is None:  # not configured or not readable right now
            self._last = None
            return self._finish(ts)
        if self.since is None:
            self.since = ts
        if self._last is not None and 0 <= (step := ts - self._last) <= MAX_STEP_SECONDS:
            day = self.days.setdefault(now.date().isoformat(), [0.0, 0.0])
            day[0] += step
            if old == new:
                day[1] += step
        self._last = ts

        if old == new:
            return self._finish(ts)
        changed = False
        if self._pending is None or (self._pending.old, self._pending.new) != (old, new):
            changed = self._finish(ts)
            self._pending = Difference(start=ts, old=old, new=new, why=why)
        if ts - self._pending.start >= TOLERANCE_SECONDS and (
            not self.differences or self.differences[-1] is not self._pending
        ):
            self.differences.append(self._pending)
            self._prune(now)
            changed = True
        return changed

    def _finish(self, ts: float) -> bool:
        pending, self._pending = self._pending, None
        if pending is None or not self.differences or self.differences[-1] is not pending:
            return False
        pending.end = ts
        return True

    def _prune(self, now: datetime) -> None:
        cutoff = now.timestamp() - KEEP_DAYS * 86400
        self.differences = [
            item for item in self.differences if item.end is None or item.end >= cutoff
        ][-MAX_DIFFERENCES:]
        for day in sorted(self.days)[:-KEEP_DAYS]:
            del self.days[day]

    def summary(self) -> dict[str, Any]:
        seconds = sum(day[0] for day in self.days.values())
        same = sum(day[1] for day in self.days.values())
        return {
            "since": self.since,
            "seconds": round(seconds),
            "same_percent": round(100 * same / seconds, 1) if seconds >= 3600 else None,
            "differences": [asdict(item) for item in reversed(self.differences)],
        }
