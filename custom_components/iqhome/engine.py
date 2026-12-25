"""Decides who is there and which state the house is in.

Pure logic: the runtime translates Home Assistant into `Signals`, the engine compares
them with what it remembers and answers with events. It is asked on every change and
once a minute. That way a wrong state heals itself, even when a moment was missed.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import date, datetime, timedelta
from typing import Any

from .const import (
    AWAY,
    GONE,
    HOME,
    HOUSE_STATE_NAMES,
    HOUSE_STATES,
    NIGHT,
    PRESENT,
    UNKNOWN,
    VACATION,
)
from .models import Configuration, Person

# A phone often reports its new position a little later than its new WLAN.
CONFLICT_GRACE_SECONDS = 180
GUEST_REMINDER = "20:00"
# „Gute Nacht“ pressed after this time counts until the morning.
EVENING_FROM = "18:00"


@dataclass
class PersonSignals:
    """None always means: not known right now."""

    wifi: bool | None = None
    router: bool | None = None
    distance_m: float | None = None


@dataclass
class Signals:
    persons: dict[str, PersonSignals] = field(default_factory=dict)
    bed: dict[str, bool | None] = field(default_factory=dict)
    quiet: dict[str, bool | None] = field(default_factory=dict)
    wake: dict[str, bool | None] = field(default_factory=dict)
    # Whose phone is charging. "" stands for a sign that belongs to nobody in particular.
    charging: set[str] = field(default_factory=set)
    awake: bool = False
    guest: bool | None = None
    children: dict[str, bool | None] = field(default_factory=dict)


@dataclass
class Event:
    kind: str  # house, person, guest, child, conflict, walk, approach, reminder
    text: str
    why: str = ""
    data: dict[str, Any] = field(default_factory=dict)


@dataclass
class PersonMemory:
    state: str = UNKNOWN
    since: float | None = None
    why: str = ""
    wifi_lost_at: float | None = None
    # Signals that exclude each other, e.g. home WLAN but 20 km away.
    conflict: str = ""
    conflict_since: float | None = None
    conflict_told: bool = False


@dataclass
class ChildMemory:
    asleep: bool = False
    since: float | None = None


@dataclass
class Memory:
    """What has to survive a restart of Home Assistant."""

    house: str = HOME
    house_since: float | None = None
    house_why: str = ""
    persons: dict[str, PersonMemory] = field(default_factory=dict)
    children: dict[str, ChildMemory] = field(default_factory=dict)
    guest: bool = False
    guest_since: float | None = None
    guest_manual: bool = False
    guest_signal: bool = False
    guest_reminded: str = ""
    vacation_manual: bool = False
    vacation_until: str = ""
    # Switched off by hand: do not start again in the same night.
    vacation_paused_until: float | None = None
    # The way back only counts after everybody was really far away.
    approach_armed: bool = False
    approach_done: bool = False
    bed_at: float | None = None
    quiet_started_at: float | None = None
    quiet_at: float | None = None
    got_up_at: float | None = None
    walk_since: float | None = None
    # Devices that were on when the house was left or went to sleep.
    was_on: list[str] = field(default_factory=list)

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> Memory:
        if not isinstance(data, dict):
            return cls()

        def pick(target: type, source: Any) -> dict[str, Any]:
            names = target.__dataclass_fields__
            return {k: v for k, v in source.items() if k in names}

        def children_of(key: str, target: type) -> dict[str, Any]:
            items = data.get(key)
            if not isinstance(items, dict):
                return {}
            return {
                str(k): target(**pick(target, v)) for k, v in items.items() if isinstance(v, dict)
            }

        memory = cls(**pick(cls, data))
        memory.persons = children_of("persons", PersonMemory)
        memory.children = children_of("children", ChildMemory)
        if memory.house not in HOUSE_STATES:
            memory.house = HOME
        return memory

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def minutes_of(value: str) -> int:
    hours, minutes = value.split(":")
    return int(hours) * 60 + int(minutes)


def in_window(now: datetime, start: str, end: str) -> bool:
    """True from start until just before end, also across midnight."""
    minute, first, last = now.hour * 60 + now.minute, minutes_of(start), minutes_of(end)
    if first <= last:
        return first <= minute < last
    return minute >= first or minute < last


def window_start(now: datetime, start: str) -> datetime:
    """The most recent moment the clock showed `start`."""
    minute = minutes_of(start)
    begin = now.replace(hour=minute // 60, minute=minute % 60, second=0, microsecond=0)
    return begin if begin <= now else begin - timedelta(days=1)


def distance_text(meters: float) -> str:
    if meters < 1000:
        return f"{round(meters)} m"
    return f"{meters / 1000:.1f} km".replace(".", ",")


def join_names(names: list[str]) -> str:
    if len(names) < 2:
        return "".join(names)
    return f"{', '.join(names[:-1])} und {names[-1]}"


class Engine:
    def __init__(self, config: Configuration, memory: Memory | None = None) -> None:
        self.config = config
        self.memory = memory or Memory()
        # Last known state of every motion sensor. Empty after a restart.
        self._motion: dict[str, dict[str, bool | None]] = {"bed": {}, "quiet": {}, "wake": {}}
        # Since when the sensors can be read. Silence before that says nothing.
        self._readable_since: float | None = None
        self._events: list[Event] = []
        self._forget_removed()

    def set_config(self, config: Configuration) -> None:
        self.config = config
        self._forget_removed()

    def _forget_removed(self) -> None:
        memory, config = self.memory, self.config
        memory.persons = {p.id: memory.persons.get(p.id, PersonMemory()) for p in config.persons}
        memory.children = {c.id: memory.children.get(c.id, ChildMemory()) for c in config.children}

    # --------------------------------------------------------------- evaluation
    def evaluate(self, signals: Signals, now: datetime) -> list[Event]:
        self._events = []
        ts = now.timestamp()
        if self.memory.house_since is None:
            self.memory.house_since = ts
        arrived = [
            person
            for person in self.config.persons
            if self._see_person(person, signals.persons.get(person.id, PersonSignals()), ts)
        ]
        self._see_guest(signals, now, ts)
        self._see_children(signals, ts)
        woke, moved = self._see_motion(signals, ts)
        self._see_house(signals, now, ts, arrived, woke, moved)
        events, self._events = self._events, []
        return events

    def _event(self, kind: str, text: str, why: str = "", **data: Any) -> None:
        self._events.append(Event(kind, text, why, data))

    # ------------------------------------------------------------------ persons
    def judge(self, signals: PersonSignals, lost_seconds: float) -> tuple[str | None, str, bool]:
        """(state or None for "leave it", why, do the signals contradict each other?)"""
        rules = self.config.rules
        distance = signals.distance_m
        far = "" if distance is None else distance_text(distance)
        if signals.wifi:
            if signals.router:
                return PRESENT, "im WLAN, euer Router erkannt", False
            if signals.router is False:
                return None, "WLAN-Name passt, aber es ist ein fremder Router", True
            if distance is None:
                return None, "im WLAN, aber ohne Ortung", False
            if distance <= rules.home_radius_km * 1000:
                return PRESENT, f"im WLAN und {far} entfernt", False
            return None, f"WLAN-Name passt, aber {far} entfernt", True
        if signals.wifi is None:
            return None, "WLAN unbekannt", False
        if distance is None:
            return None, "nicht im WLAN, aber ohne Ortung", False
        if distance <= rules.away_distance_m:
            return None, f"nicht im WLAN, aber nur {far} entfernt", False
        if lost_seconds < rules.away_minutes * 60:
            return None, f"gerade nicht im WLAN, {far} entfernt", False
        return GONE, f"nicht im WLAN und {far} entfernt", False

    def _arrived_without_wifi(self, mem: PersonMemory, signals: PersonSignals) -> bool:
        """Optional: the phone often needs some minutes to join the WLAN when coming home."""
        radius = self.config.rules.arrival_radius_m
        return (
            radius > 0
            and mem.state == GONE
            and not signals.wifi
            and signals.distance_m is not None
            and signals.distance_m <= radius
        )

    def _see_person(self, person: Person, signals: PersonSignals, ts: float) -> bool:
        """Update one person. True when the person just came home."""
        mem = self.memory.persons[person.id]
        if signals.wifi:
            mem.wifi_lost_at = None
        elif signals.wifi is False and mem.wifi_lost_at is None:
            mem.wifi_lost_at = ts
        lost = ts - mem.wifi_lost_at if mem.wifi_lost_at is not None else 0.0
        state, why, conflict = self.judge(signals, lost)
        if state is None and self._arrived_without_wifi(mem, signals):
            state = PRESENT
            why = f"am Haus angekommen ({distance_text(signals.distance_m)}), noch ohne WLAN"
        mem.why = why

        if conflict:
            if not mem.conflict:
                mem.conflict_since, mem.conflict_told = ts, False
            mem.conflict = why
            if not mem.conflict_told and ts - mem.conflict_since >= CONFLICT_GRACE_SECONDS:
                mem.conflict_told = True
                kept = {PRESENT: "bleibt da", GONE: "bleibt weg"}.get(mem.state, "bleibt offen")
                self._event(
                    "conflict", f"{person.name}: Zeichen widersprechen sich, {kept}", why,
                    person_id=person.id,
                )
        else:
            mem.conflict, mem.conflict_since, mem.conflict_told = "", None, False

        if state is None or state == mem.state:
            return False
        before, mem.state, mem.since = mem.state, state, ts
        self._event(
            "person",
            f"{person.name} ist {'da' if state == PRESENT else 'weg'}",
            why,
            person_id=person.id,
            state=state,
        )
        return state == PRESENT and before == GONE

    # -------------------------------------------------------- guests, children
    def _see_guest(self, signals: Signals, now: datetime, ts: float) -> None:
        mem = self.memory
        if signals.guest is not None:
            mem.guest_signal = signals.guest
        guest = mem.guest_manual or mem.guest_signal
        if guest != mem.guest:
            mem.guest, mem.guest_since = guest, ts
            self._event("guest", "Besuch ist da" if guest else "Besuch ist weg", guest=guest)
        today = now.date().isoformat()
        if (
            guest
            and mem.guest_reminded != today
            and in_window(now, GUEST_REMINDER, "23:59")
            and mem.guest_since is not None
            and ts - mem.guest_since > 3600
        ):
            mem.guest_reminded = today
            self._event("reminder", "Würde dich erinnern: „Besuch“ ist noch an")

    def _see_children(self, signals: Signals, ts: float) -> None:
        for child in self.config.children:
            asleep = signals.children.get(child.id)
            mem = self.memory.children[child.id]
            if asleep is None or asleep == mem.asleep:
                continue
            mem.asleep, mem.since = asleep, ts
            self._event(
                "child",
                f"{child.name} {'schläft' if asleep else 'ist wach'}",
                child_id=child.id,
                asleep=asleep,
            )

    # ------------------------------------------------------------------- motion
    def _see_motion(self, signals: Signals, ts: float) -> tuple[bool, bool]:
        """Remember when and where somebody moved.

        Returns (somebody seems to get up, somebody moved outside the bedroom).

        A sensor that comes back from "unavailable" as "on" is motion, but nobody saw it
        begin. It does not count as getting up: after a restart that would end the night.
        """
        mem = self.memory
        if mem.quiet_at is None:
            mem.quiet_at = ts  # nothing seen yet: the quiet time starts now
        started: dict[str, bool] = {}
        for name in ("bed", "quiet", "wake"):
            before, current = self._motion[name], dict(getattr(signals, name))
            started[name] = any(on and before.get(eid) is False for eid, on in current.items())
            if any(current.values()) or any(before.values()):
                if name == "bed":
                    mem.bed_at = ts
                else:
                    mem.quiet_at = ts
            if started[name] and name != "bed":
                mem.quiet_started_at = ts
            self._motion[name] = current
        rest = [*self._motion["quiet"].values(), *self._motion["wake"].values()]
        if self._readable_since is None or (rest and all(on is None for on in rest)):
            self._readable_since = ts
        moved = started["wake"] or started["quiet"]
        return (started["wake"] if self.config.night.wake_sensors else moved), moved

    def _quiet_for(self, ts: float) -> float:
        """Seconds without motion. Time without readable sensors does not count."""
        if any(self._motion["quiet"].values()) or any(self._motion["wake"].values()):
            return 0.0
        moments = (self.memory.quiet_at, self._readable_since)
        return ts - max((at for at in moments if at is not None), default=ts)

    def _night_reason(self, signals: Signals, now: datetime, ts: float) -> str:
        """Why everybody at home seems to be in bed. Empty: they are not."""
        rules, night, mem = self.config.rules, self.config.night, self.memory
        if not in_window(now, rules.night_from, rules.wake_from) or not night.quiet_sensors:
            return ""
        if self._quiet_for(ts) < rules.quiet_minutes * 60:
            return ""
        begin = window_start(now, rules.night_from).timestamp()
        moved = mem.quiet_started_at or 0.0
        got_up = mem.got_up_at or 0.0
        quiet = f"{rules.quiet_minutes:g} Min. Ruhe im übrigen Haus"
        if mem.bed_at is not None and mem.bed_at >= max(begin, moved) and mem.bed_at > got_up:
            return f"Bewegung am Bett, danach {quiet}"
        if self._charging_at_home(signals) and not signals.awake and moved >= got_up:
            return f"Handy lädt, {quiet}"
        return ""

    def _charging_at_home(self, signals: Signals) -> bool:
        """A phone that charges in the car says nothing about the bedroom."""
        persons = self.memory.persons
        return any(
            not owner or (owner in persons and persons[owner].state == PRESENT)
            for owner in signals.charging
        )

    # -------------------------------------------------------------------- house
    def _nearest(self, signals: Signals) -> float | None:
        """Distance of the nearest person, None if one of them is unknown."""
        values = [
            signals.persons.get(person.id, PersonSignals()).distance_m
            for person in self.config.persons
        ]
        if not values or any(value is None for value in values):
            return None
        return min(values)

    def _set_house(self, state: str, why: str, ts: float) -> None:
        mem = self.memory
        before = mem.house
        mem.house, mem.house_since, mem.house_why = state, ts, why
        mem.walk_since = None
        if state == VACATION:
            mem.approach_armed = mem.approach_done = False
        self._event("house", f"Haus: {HOUSE_STATE_NAMES[state]}", why, before=before, state=state)

    def _see_house(
        self,
        signals: Signals,
        now: datetime,
        ts: float,
        arrived: list[Person],
        woke: bool,
        moved: bool,
    ) -> None:
        mem = self.memory
        persons = self.config.persons
        empty = (
            bool(persons)
            and all(mem.persons[p.id].state == GONE for p in persons)
            and not mem.guest
        )
        if empty:
            if mem.house in (HOME, NIGHT):
                names = join_names([p.name for p in persons])
                self._set_house(AWAY, f"{names} {'sind' if len(persons) > 1 else 'ist'} weg", ts)
            self._see_vacation(signals, now, ts)
            return

        if mem.house in (AWAY, VACATION):
            if mem.house == VACATION:
                mem.vacation_manual, mem.vacation_until = False, ""
            there = [p.name for p in arrived] or [
                p.name for p in persons if mem.persons[p.id].state == PRESENT
            ]
            if there:
                why = f"{join_names(there)} {'sind' if len(there) > 1 else 'ist'} wieder da"
            elif mem.guest:
                why = "Besuch ist da"
            else:
                why = "nicht mehr sicher, dass alle weg sind"
            self._set_house(HOME, why, ts)
            return

        if mem.house == HOME:
            if why := self._night_reason(signals, now, ts):
                self._set_house(NIGHT, why, ts)
            return

        self._see_night(now, ts, arrived, woke, moved)

    def _still_night(self, now: datetime) -> bool:
        """Getting up only ends the night in the morning."""
        rules = self.config.rules
        return in_window(now, rules.night_from, rules.wake_from) or in_window(
            now, EVENING_FROM, rules.wake_from
        )

    def _see_night(
        self, now: datetime, ts: float, arrived: list[Person], woke: bool, moved: bool
    ) -> None:
        mem, rules = self.memory, self.config.rules
        if not self._still_night(now):
            if woke or (moved and mem.walk_since is not None):
                self._get_up("Jemand ist aufgestanden", ts)
                return
        elif (woke or arrived) and mem.walk_since is None:
            mem.walk_since = ts
            if arrived:
                text = f"{join_names([p.name for p in arrived])} kommt spät heim"
            else:
                text = "Kurzer Gang in der Nacht"
            self._event("walk", text, "Der Alarm drinnen würde pausieren", active=True)
            return
        if mem.walk_since is None:
            return
        # Somebody who comes home late has not moved inside yet.
        if min(self._quiet_for(ts), ts - mem.walk_since) >= rules.quiet_minutes * 60:
            mem.walk_since = None
            self._event("walk", "Wieder Ruhe", "Der Alarm drinnen wäre wieder scharf", active=False)

    def _get_up(self, why: str, ts: float) -> None:
        self.memory.got_up_at = ts
        self._set_house(HOME, why, ts)

    def _see_vacation(self, signals: Signals, now: datetime, ts: float) -> None:
        mem, rules = self.memory, self.config.rules
        nearest = self._nearest(signals)
        limit = rules.vacation_km * 1000
        if mem.house == AWAY:
            if mem.vacation_manual and not self._return_day(now):
                self._set_house(VACATION, "von Hand eingetragen", ts)
            elif (
                nearest is not None
                and nearest > limit
                and ts >= (mem.vacation_paused_until or 0.0)
                and in_window(now, rules.vacation_time, rules.wake_from)
            ):
                self._set_house(
                    VACATION, f"nachts alle über {rules.vacation_km:g} km weg", ts
                )
        elif mem.vacation_manual and self._return_day(now):
            mem.vacation_manual, mem.vacation_until = False, ""
            self._set_house(AWAY, "Rückkehrtag erreicht", ts)
        if mem.house != VACATION or nearest is None or mem.approach_done:
            return
        if nearest > limit:
            mem.approach_armed = True
        elif mem.approach_armed:
            mem.approach_done = True
            self._event(
                "approach", "Ihr seid auf dem Rückweg", f"noch {distance_text(nearest)} entfernt"
            )

    def _return_day(self, now: datetime) -> bool:
        """The day of return starts in the morning, not at midnight."""
        try:
            day = date.fromisoformat(self.memory.vacation_until)
        except ValueError:
            return False
        if now.date() > day:
            return True
        start = minutes_of(self.config.rules.wake_from)
        return now.date() == day and now.hour * 60 + now.minute >= start

    # ------------------------------------------------------------------ buttons
    def press_night(self, now: datetime) -> list[Event]:
        """„Gute Nacht“. Only makes sense while somebody is at home."""
        self._events = []
        if self.memory.house == HOME:
            self._set_house(NIGHT, "Knopf „Gute Nacht“", now.timestamp())
        return self._events

    def press_wake(self, now: datetime) -> list[Event]:
        self._events = []
        if self.memory.house == NIGHT:
            self._get_up("Knopf „Aufgestanden“", now.timestamp())
        return self._events

    def set_guest(self, guest: bool) -> None:
        """A guest sensor that is still on wins: the house must not count as empty."""
        self.memory.guest_manual = guest

    def set_vacation(self, on: bool, until: str, now: datetime) -> list[Event]:
        """Starts when everybody is gone. Without a date it ends with the first arrival."""
        self._events = []
        mem = self.memory
        if on and until and date.fromisoformat(until) <= now.date():
            raise ValueError("Das Rückkehrdatum muss in der Zukunft liegen")
        mem.vacation_manual, mem.vacation_until = on, until if on else ""
        if on:
            mem.vacation_paused_until = None
        elif mem.house == VACATION:
            tonight = window_start(now, self.config.rules.vacation_time)
            mem.vacation_paused_until = (tonight + timedelta(days=1)).timestamp()
            self._set_house(AWAY, "Urlaub von Hand beendet", now.timestamp())
        return self._events
