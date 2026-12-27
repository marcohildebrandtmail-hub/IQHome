"""Compares IQHome with the automations that run the house today: when was what?

Every topic (house, visitors, each person) has two sides. A change on one side opens a
record, the same change on the other side completes it. So each record tells who noticed
first and by how much, or that only one side saw something.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import asdict, dataclass, field
from datetime import datetime
from typing import Any

KEEP_DAYS = 35
MAX_RECORDS = 1000
# After a restart or a lost connection nobody knows what happened in between.
MAX_STEP_SECONDS = 300

HOUSE = "house"
GUEST = "guest"
PERSON = "person:"


@dataclass
class Record:
    id: int
    key: str
    to: str
    # What the side that did not change (yet) says.
    other: str
    start: float
    iq: float | None = None
    old: float | None = None
    why: str = ""
    end: float | None = None
    # What would have been switched, and when it really happened. Only for the house.
    devices: list[dict[str, Any]] = field(default_factory=list)


@dataclass
class Track:
    iq: str
    old: str
    open: int | None = None


@dataclass
class Comparison:
    since: float | None = None
    # key → day → [seconds, seconds with the same opinion]
    days: dict[str, dict[str, list[float]]] = field(default_factory=dict)
    records: list[Record] = field(default_factory=list)
    tracks: dict[str, Track] = field(default_factory=dict)
    _last: dict[str, float] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> Comparison:
        if not isinstance(data, dict):
            return cls()
        out = cls(since=data.get("since"))
        days = data.get("days")
        if not isinstance(days, dict):
            days = {}
        if any(isinstance(value, list) for value in days.values()):  # saved by 0.1
            days = {HOUSE: days}
        for key, values in days.items():
            if not isinstance(values, dict):
                continue
            out.days[str(key)] = {
                str(day): [float(value[0]), float(value[1])]
                for day, value in values.items()
                if isinstance(value, list) and len(value) == 2
            }
        names = set(Record.__dataclass_fields__)
        for item in data.get("records") or []:
            try:
                out.records.append(Record(**{k: v for k, v in item.items() if k in names}))
            except (TypeError, AttributeError):
                continue
        ids = {record.id for record in out.records}
        for key, item in (data.get("tracks") or {}).items():
            try:
                track = Track(**item)
            except TypeError:
                continue
            track.open = track.open if track.open in ids else None
            out.tracks[key] = track
        return out

    def to_dict(self) -> dict[str, Any]:
        return {
            "since": self.since,
            "days": self.days,
            "records": [asdict(item) for item in self.records],
            "tracks": {key: asdict(item) for key, item in self.tracks.items()},
        }

    def keep(self, keys: Iterable[str]) -> None:
        """A person that was removed or is no longer compared."""
        wanted = set(keys)
        for key in set(self.tracks) - wanted:
            self._close(self.tracks.pop(key), None)
            self._last.pop(key, None)

    def _find(self, record_id: int | None) -> Record | None:
        if record_id is None:
            return None
        return next((item for item in reversed(self.records) if item.id == record_id), None)

    def _close(self, track: Track, ts: float | None) -> Record | None:
        record, track.open = self._find(track.open), None
        if record is not None:
            record.end = ts if ts is not None else record.start
        return record

    def _open(self, key: str, track: Track, side: str, to: str, other: str, ts: float) -> Record:
        next_id = max((item.id for item in self.records), default=0) + 1
        record = Record(id=next_id, key=key, to=to, other=other, start=ts)
        setattr(record, side, ts)
        self.records.append(record)
        track.open = record.id
        return record

    def _change(self, key: str, track: Track, side: str, to: str, ts: float) -> Record | None:
        """One side changed. Returns the record that was opened or completed."""
        other = track.old if side == "iq" else track.iq
        setattr(track, side, to)
        record = self._find(track.open)
        if to == other:
            if record is not None and record.to == to and getattr(record, side) is None:
                setattr(record, side, ts)
                return self._close(track, ts)
            self._close(track, ts)  # this side changed its mind
            return None
        self._close(track, ts)
        return self._open(key, track, side, to, other, ts)

    def update(
        self, key: str, old: str | None, new: str | None, why: str, now: datetime
    ) -> list[Record]:
        """Compare one topic. Returns the records that changed."""
        ts = now.timestamp()
        if old is None or new is None:  # not configured or not readable right now
            self._last.pop(key, None)
            return []
        if self.since is None:
            self.since = ts
        last = self._last.get(key)
        self._last[key] = ts
        if last is not None and 0 <= (step := ts - last) <= MAX_STEP_SECONDS:
            day = self.days.setdefault(key, {}).setdefault(now.date().isoformat(), [0.0, 0.0])
            day[0] += step
            if old == new:
                day[1] += step
        track = self.tracks.get(key)
        if track is None:
            self.tracks[key] = Track(iq=new, old=old)
            return []
        changed = []
        if old != track.old and (record := self._change(key, track, "old", old, ts)):
            changed.append(record)
        if new != track.iq:
            if record := self._change(key, track, "iq", new, ts):
                record.why = why
                changed.append(record)
        if changed:
            self._prune(now)
        return changed

    def _prune(self, now: datetime) -> None:
        cutoff = now.timestamp() - KEEP_DAYS * 86400
        open_ids = {track.open for track in self.tracks.values()}
        self.records = [
            item for item in self.records if item.start >= cutoff or item.id in open_ids
        ][-MAX_RECORDS:]
        for days in self.days.values():
            for day in sorted(days)[:-KEEP_DAYS]:
                del days[day]

    def percent(self, key: str) -> float | None:
        days = self.days.get(key, {}).values()
        seconds, same = sum(day[0] for day in days), sum(day[1] for day in days)
        return round(100 * same / seconds, 1) if seconds >= 3600 else None

    def summary(self, limit: int = 150) -> dict[str, Any]:
        return {
            "since": self.since,
            "topics": [
                {"key": key, "same_percent": self.percent(key)} for key in self.tracks
            ],
            "records": [asdict(item) for item in reversed(self.records[-limit:])],
        }
