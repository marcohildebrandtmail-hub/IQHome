"""Decides who is there and which state the house is in.

Pure logic: the runtime translates Home Assistant into `Signals`, the engine compares
them with what it remembers and answers with events. It is asked on every change and
once a minute. That way a wrong state heals itself, even when a moment was missed.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field, fields
from datetime import date, datetime, timedelta
from typing import Any

from .const import (
    AWAY,
    COMING,
    FAR,
    GONE,
    HOME,
    HOUSE_STATE_NAMES,
    HOUSE_STATES,
    IN_HOUSE,
    NIGHT,
    PLACE_NAMES,
    PRESENT,
    STATE_OF_PLACE,
    VACATION,
)
from .models import Configuration, Person
from .presence import (
    NAME,
    ROUTER,
    Around,
    CarStart,
    PersonMemory,
    PersonSignals,
    at_house,
    distance_text,
    is_far,
    judge,
)

# „Gute Nacht“ pressed after this time counts until the morning.
EVENING_FROM = "18:00"
# How long a car or a door helps to explain what a person does.
RECENT_SECONDS = 900
# Everybody left, but behind the closed door somebody still moves.
SETTLE_SECONDS = 30
# „Besuch“ switched on while everybody is away and nobody came in.
GUEST_NOBODY_CAME_SECONDS = 900
GUEST_EMPTY_SECONDS = 3600
DAY = ("08:00", "22:00")
CLOSE_ENOUGH_M = 500
# So long connected at the house, then a router belongs to it.
LEARN_SECONDS = 3600.0
MAX_LEARN_STEP = 120
# So long somebody was in an unknown WLAN at the house, then ask whose it is.
ASK_SECONDS = 600.0
NOT_OURS = -1.0
DAY_SECONDS = 86400
HOTSPOT_DAYS = 90
MAX_LEARNED = 30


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
    guest_sources: dict[str, tuple[str, bool | None]] = field(default_factory=dict)
    children: dict[str, bool | None] = field(default_factory=dict)
    # Around the house. Doors: open, cameras: a person, inside: motion only people cause.
    doors: dict[str, bool | None] = field(default_factory=dict)
    cameras: dict[str, bool | None] = field(default_factory=dict)
    inside: dict[str, bool | None] = field(default_factory=dict)
    cars: dict[str, bool | None] = field(default_factory=dict)
    # Is the car away from the house?
    cars_far: dict[str, bool] = field(default_factory=dict)
    # How to call doors and cameras in a text.
    names: dict[str, str] = field(default_factory=dict)


@dataclass
class Event:
    kind: str  # house, person, place, guest, child, still, walk, approach
    text: str
    why: str = ""
    data: dict[str, Any] = field(default_factory=dict)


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
    guest_why: str = ""
    guest_manual: bool = False
    guest_manual_at: float | None = None
    guest_by: str = ""
    guest_until: float | None = None
    # A date was chosen on purpose: then it also stays while the house is empty.
    guest_long: bool = False
    guest_signal: bool = False
    guest_active: dict[str, str] = field(default_factory=dict)
    guest_signal_at: float | None = None
    # Since when all residents are away.
    empty_since: float | None = None
    # Everybody left, but somebody still moves inside.
    still_inside: bool = False
    inside_at: float | None = None
    garage_closed_at: float | None = None
    garage_motion_at: float | None = None
    # A guest source that timed out must go off before it can count again.
    guest_blocked: list[str] = field(default_factory=list)
    guest_manual_blocked: bool = False
    door_at: float | None = None
    door_closed_at: float | None = None
    # "routers": our routers → seconds they were seen at the house.
    learned: dict[str, dict[str, float]] = field(default_factory=dict)
    # Routers with our WLAN name far away → when that was. They never count.
    hotspots: dict[str, float] = field(default_factory=dict)
    # WLAN names at the house that nobody confirmed yet → seconds, or -1 = not ours.
    wifi_seen: dict[str, float] = field(default_factory=dict)
    # Ended by hand: do not start again in the same night.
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
            names = {item.name for item in fields(target)}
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

    def take_learned_names(self, ts: float) -> list[str]:
        """Until version 0.3 names counted without asking. Now they belong to the settings."""
        routers = self.learned.get("routers", {})
        for router in [router for router, seconds in routers.items() if seconds < 0]:
            del routers[router]
            self.hotspots[router] = ts
        names = self.learned.pop("names", {})
        return [name for name, seconds in names.items() if seconds >= LEARN_SECONDS]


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
        self._seen: dict[str, dict[str, bool | None]] = {}
        # What doors, cameras, cars and phones did lately: (time, text, person id or "").
        self._trail: list[tuple[float, str, str]] = []
        self._cars: list[CarStart] = []
        self._far_cars: dict[str, tuple[str, float]] = {}
        self._arrival: tuple[float, str] | None = None
        # Last time no motion sensor could be used, for example because a robot drives.
        self._blind_at = 0.0
        self._last: float | None = None
        # Since when the sensors can be read. Silence before that says nothing.
        self._readable_since: float | None = None
        self._uncovered: set[str] = set()
        self._events: list[Event] = []
        self._forget_removed()

    def set_config(self, config: Configuration) -> None:
        if config.night != self.config.night:
            self._readable_since = None
            self._uncovered.clear()
            self._motion = {"bed": {}, "quiet": {}, "wake": {}}
        if config.house != self.config.house:
            self._seen.clear()
            self.memory.garage_motion_at = self.memory.garage_closed_at = None
        before, names = self.config.house.wifi_names, config.house.wifi_names
        for name in names:
            self.memory.wifi_seen.pop(name, None)
        if any(name not in names for name in before):
            # Its routers are not ours any more either. The others are learned again. The name
            # may become a question again: it could be missing by mistake, in older settings.
            self.memory.learned["routers"] = {}
        self.config = config
        self._forget_removed()

    def _forget_removed(self) -> None:
        memory, config = self.memory, self.config
        memory.persons = {
            p.id: memory.persons.get(p.id, PersonMemory()) for p in config.everybody()
        }
        memory.children = {c.id: memory.children.get(c.id, ChildMemory()) for c in config.children}

    # --------------------------------------------------------------- evaluation
    def evaluate(self, signals: Signals, now: datetime) -> list[Event]:
        self._events = []
        ts = now.timestamp()
        if self.memory.house_since is None:
            self.memory.house_since = ts
        self._see_around(signals, ts)
        self._learn(signals, ts)
        arrived = []
        for person in self.config.everybody():
            seen = signals.persons.get(person.id, PersonSignals())
            if self._see_person(person, seen, ts) and person in self.config.persons:
                arrived.append(person)
        gone = bool(self.config.persons) and all(
            self.memory.persons[p.id].state == GONE for p in self.config.persons
        )
        if not gone:
            self.memory.empty_since = None
        elif self.memory.empty_since is None:
            self.memory.empty_since = ts
        self._see_guest(signals, now, ts)
        self._see_children(signals, ts)
        woke = self._see_motion(signals, ts)
        self._see_house(signals, now, ts, arrived, woke)
        events, self._events = self._events, []
        return events

    def _event(self, kind: str, text: str, why: str = "", **data: Any) -> None:
        self._events.append(Event(kind, text, why, data))

    # ------------------------------------------------------------ around the house
    def _started(self, name: str, current: dict[str, bool | None]) -> tuple[list[str], list[str]]:
        """Which signs went on and off since the last look. The first look counts nothing."""
        before, self._seen[name] = self._seen.get(name, {}), dict(current)
        on = [eid for eid, value in current.items() if value and before.get(eid) is False]
        off = [eid for eid, value in current.items() if value is False and before.get(eid)]
        return on, off

    def _note(self, ts: float, text: str, person_id: str = "") -> None:
        self._trail = [item for item in self._trail if ts - item[0] <= RECENT_SECONDS]
        self._trail.append((ts, text, person_id))

    def _see_around(self, signals: Signals, ts: float) -> None:
        mem = self.memory

        def name(eid: str) -> str:
            return signals.names.get(eid, eid)

        opened, closed = self._started("doors", signals.doors)
        for eid in opened:
            mem.door_at = ts
            self._note(ts, f"{name(eid)} auf")
            self._arrival = (ts, name(eid))
        for eid in closed:
            mem.door_closed_at = ts
            if eid == self.config.house.garage_door_entity:
                mem.garage_closed_at = ts
            self._note(ts, f"{name(eid)} zu")
        for eid in self._started("cameras", signals.cameras)[0]:
            self._note(ts, f"{name(eid)}: Person")
            self._arrival = (ts, name(eid))
        if all(value is None for value in signals.inside.values()):
            self._blind_at = ts
        moved, _ = self._started("inside", signals.inside)
        if moved:
            mem.inside_at = ts
            if self.config.house.garage_motion_entity in moved:
                mem.garage_motion_at = ts
        driving, _ = self._started("cars", signals.cars)
        for car in self.config.cars:
            if car.id in driving:
                self._cars.append(CarStart(ts, car.id, car.name, car.drivers))
                self._note(ts, f"{car.name} fährt los")
        self._cars = [item for item in self._cars if ts - item.ts <= RECENT_SECONDS]
        self._far_cars = {
            car.id: self._far_cars.get(car.id, (car.name, ts))
            for car in self.config.cars
            if signals.cars_far.get(car.id)
        }

    # ----------------------------------------------------------------- learning
    def known_routers(self) -> set[str]:
        learned = self.memory.learned.get("routers", {})
        return set(self.config.house.router_ids) | {
            router for router, seconds in learned.items() if seconds >= LEARN_SECONDS
        }

    def wifi_questions(self) -> list[str]:
        """Names of a WLAN seen at the house. Only somebody who lives here knows whose it is."""
        return sorted(
            name
            for name, seconds in self.memory.wifi_seen.items()
            if seconds >= ASK_SECONDS and name not in self.config.house.wifi_names
        )

    def _learn(self, signals: Signals, ts: float) -> None:
        """A router with our WLAN name that is seen at the house again and again belongs to it.

        One that shows up far away is a hotspot. Other WLANs far away are nobody's business.
        """
        step = 0.0 if self._last is None else min(MAX_LEARN_STEP, max(0.0, ts - self._last))
        self._last = ts
        mem, house = self.memory, self.config.house
        routers = mem.learned.setdefault("routers", {})
        counted: set[str] = set()
        for person_id, seen in signals.persons.items():
            memory = mem.persons.get(person_id)
            if memory is None or not seen.exact:
                continue
            # The position has to belong to this connection.
            fresh = seen.position_at is not None and seen.position_at >= (memory.net_at or ts)
            if not fresh:
                continue
            router, name = seen.router_id, seen.wifi_name
            if is_far(seen, self.config.rules):
                ours = seen.network in (NAME, ROUTER) and router not in house.router_ids
                if router and ts - (memory.far_since or ts) >= 60 and (
                    router in mem.hotspots or ours
                ):
                    routers.pop(router, None)
                    # Once a day is enough, everything here is written to the disk.
                    if ts - mem.hotspots.get(router, 0.0) >= DAY_SECONDS:
                        mem.hotspots[router] = ts
                continue
            if not at_house(seen, self.config.rules):
                continue
            if name and name not in counted and name not in house.wifi_names:
                counted.add(name)
                if (seconds := mem.wifi_seen.get(name, 0.0)) != NOT_OURS:
                    mem.wifi_seen[name] = min(ASK_SECONDS, seconds + step)
            if router and router not in counted and seen.network == NAME:
                counted.add(router)
                routers[router] = min(LEARN_SECONDS, routers.get(router, 0.0) + step)
        self._forget_old(ts)

    def _forget_old(self, ts: float) -> None:
        mem = self.memory
        for router, at in list(mem.hotspots.items()):
            if ts - at > HOTSPOT_DAYS * DAY_SECONDS:
                del mem.hotspots[router]
        # The ones seen least go first. What somebody answered stays the longest.
        for store in (mem.hotspots, mem.wifi_seen, mem.learned["routers"]):
            while len(store) > MAX_LEARNED:
                del store[min(store, key=lambda key: (store[key] == NOT_OURS, store[key]))]

    def decide_wifi(self, name: str) -> None:
        """No, this WLAN is not ours. Never ask again."""
        self.memory.wifi_seen[name] = NOT_OURS

    # ------------------------------------------------------------------ persons
    def _around(self, person: Person) -> Around:
        arrival_at, arrival = self._arrival or (None, "")
        return Around(
            arrival_at=arrival_at,
            arrival=arrival,
            cars=self._cars,
            far_cars=self._far_cars,
            others=[
                (other.name, self.memory.persons[other.id])
                for other in self.config.everybody()
                if other.id != person.id
            ],
        )

    def _see_person(self, person: Person, signals: PersonSignals, ts: float) -> bool:
        """Update one person. True when the person just came home."""
        mem = self.memory.persons[person.id]
        net_before, car_before = mem.net, mem.car_since
        verdict = judge(person.id, mem, signals, self.config.rules, self._around(person), ts)
        if mem.net != net_before and net_before:
            self._note(ts, f"{person.name}: WLAN {'da' if mem.net == 'home' else 'weg'}", person.id)
        if mem.car_since is not None and car_before is None:
            self._note(ts, f"{person.name}: Handy im Auto", person.id)
        if self._still_fixed(mem, signals, verdict.place):
            return False
        if verdict.why:
            mem.why = verdict.why
        mem.odd = verdict.odd
        if verdict.place is None or verdict.place == mem.place:
            return False
        return self._move(person, verdict.place, verdict.why, ts)

    def _move(self, person: Person, place: str, why: str, ts: float) -> bool:
        mem = self.memory.persons[person.id]
        place_before, mem.place, mem.place_since = mem.place, place, ts
        state = STATE_OF_PLACE[place]
        if state == mem.state:
            if place == COMING:
                self._note(ts, f"{person.name}: Ort in der Nähe", person.id)
            self._event(
                "place", f"{person.name}: {PLACE_NAMES[place]}", why,
                person_id=person.id, place=place, before=place_before,
            )
            return False
        # What led here: since the last change, without what the phones of the others did.
        start = max(ts - RECENT_SECONDS, (mem.since or 0.0) + 1)
        before, mem.state, mem.since = mem.state, state, ts
        trail = [
            {"ts": at, "text": text}
            for at, text, of in self._trail
            if at >= start and of in ("", person.id)
        ]
        self._event(
            "person",
            f"{person.name} ist {'da' if state == PRESENT else 'weg'}",
            why,
            person_id=person.id,
            state=state,
            place=place,
            trail=trail,
        )
        return state == PRESENT and before == GONE

    @staticmethod
    def _signature(signals: PersonSignals) -> str:
        """What the signs say, "None" for each one that cannot be read right now."""
        far: bool | None = True if signals.outside else None
        if far is None and signals.distance_m is not None:
            far = signals.distance_m > CLOSE_ENOUGH_M
        car = None if signals.car is None else bool(signals.car)
        # The door only knows who comes. Nobody there says nothing.
        here = bool(signals.here) or None
        return f"{signals.network}|{signals.lan}|{far}|{car}|{here}"

    @staticmethod
    def _says_new(before: str, now: str) -> bool:
        """A sign that cannot be read for a while is nothing new, and neither is its return."""
        return any(
            new not in ("None", old)
            for old, new in zip(before.split("|"), now.split("|"), strict=False)
        )

    def _still_fixed(self, mem: PersonMemory, signals: PersonSignals, place: str | None) -> bool:
        """„Stimmt nicht“ was pressed: that counts until the signs say something new."""
        if not mem.fixed:
            return False
        if not self._says_new(mem.fixed_on, self._signature(signals)) and (
            place is None or STATE_OF_PLACE[place] != mem.fixed
        ):
            return True
        mem.fixed = mem.fixed_on = ""
        return False

    def correct(self, person_id: str, state: str, signals: Signals, now: datetime) -> list[Event]:
        """The person at the page knows better."""
        self._events = []
        person = next((p for p in self.config.everybody() if p.id == person_id), None)
        if person is None or state not in (PRESENT, GONE):
            raise ValueError("Diese Person gibt es nicht")
        mem = self.memory.persons[person.id]
        mem.fixed = state
        mem.fixed_on = self._signature(signals.persons.get(person_id, PersonSignals()))
        mem.why, mem.odd = "von Hand gesagt", ""
        if mem.state != state:
            self._move(person, IN_HOUSE if state == PRESENT else FAR, mem.why, now.timestamp())
        return self._events

    # -------------------------------------------------------- guests, children
    def _see_guest(self, signals: Signals, now: datetime, ts: float) -> None:
        mem = self.memory
        # Only an unreadable sign that was itself active can retain its last state.
        active = {
            key: name if value else mem.guest_active[key]
            for key, (name, value) in signals.guest_sources.items()
            if value or (value is None and key in mem.guest_active)
        }
        signal = signals.guest
        if signals.guest_sources and (mem.guest_active or active):
            signal = bool(active)
        keys = set(active)
        if not signals.guest_sources and (signal or (signal is None and mem.guest_signal)):
            keys.add("*")
        blocked = set(mem.guest_blocked) & keys
        fresh = keys - set(mem.guest_active) if signals.guest_sources else set()
        mem.guest_active = active
        if signal is not None:
            if signal and (not mem.guest_signal or fresh):
                mem.guest_signal_at = ts
            mem.guest_signal = signal
        if mem.guest_manual and (why := self._guest_over(now, ts)):
            mem.guest_manual, mem.guest_until = False, None
            self._event("guest", "„Besuch“ von Hand ist beendet", why, guest=False)
        # Do not let the night exemption, a restart or an unrelated movement
        # revive a visit which already ended during this absence.
        signal_ok = self._guest_counts(mem.guest_signal_at, now, ts)
        manual_ok = self._guest_counts(mem.guest_manual_at, now, ts)
        if not signal_ok and (
            mem.guest or ts - (mem.guest_signal_at or ts) >= GUEST_NOBODY_CAME_SECONDS
        ):
            blocked.update(keys)
        if mem.guest_manual and not manual_ok and (
            mem.guest or ts - (mem.guest_manual_at or ts) >= GUEST_NOBODY_CAME_SECONDS
        ):
            mem.guest_manual_blocked = True
        mem.guest_blocked = sorted(blocked)
        known = [p.name for p in self.config.guests if mem.persons[p.id].state == PRESENT]
        if known:
            why = f"{join_names(known)} {'sind' if len(known) > 1 else 'ist'} da"
        elif mem.guest_signal and signal_ok and keys - blocked:
            sources = [
                f"„{name}“"
                + (
                    " (zuletzt aktiv, jetzt nicht erreichbar)"
                    if signals.guest_sources[key][1] is None
                    else ""
                )
                for key, name in active.items() if key not in blocked
            ]
            why = join_names(sources) if sources else "ein Zeichen für Besuch"
        elif mem.guest_manual and manual_ok and not mem.guest_manual_blocked:
            why = "von Hand eingeschaltet" + (f" ({mem.guest_by})" if mem.guest_by else "")
        else:
            why = ""
        guest = bool(why)
        previous, mem.guest_why = mem.guest_why, why
        if guest != mem.guest:
            mem.guest, mem.guest_since = guest, ts
            self._event(
                "guest",
                "Besuch ist da" if guest else "Besuch ist weg",
                why or previous,
                guest=guest,
            )
        elif guest and why != previous:
            self._event("guest_source", "Grund für Besuch geändert", why)

    def _guest_counts(self, started: float | None, now: datetime, ts: float) -> bool:
        """A switch alone must never keep an empty house occupied."""
        mem, house = self.memory, self.config.house
        if mem.empty_since is None or not (house.motion and house.doors):
            return True
        started = started or mem.empty_since
        moved = max(mem.inside_at or 0.0, mem.door_at or 0.0)
        if started >= mem.empty_since and moved < started - RECENT_SECONDS:
            return False  # nobody came into the house yet
        quiet = ts - max(moved, self._blind_at, mem.empty_since, started)
        return quiet < GUEST_EMPTY_SECONDS or not in_window(now, *DAY)

    def _guest_over(self, now: datetime, ts: float) -> str:
        """Why „Besuch“ by hand ends now."""
        mem = self.memory
        if mem.guest_until is not None and ts >= mem.guest_until:
            return "Die eingestellte Zeit ist um"
        started = mem.guest_manual_at or ts
        if (
            mem.guest_long
            or ts - started < GUEST_NOBODY_CAME_SECONDS
            or self._guest_counts(started, now, ts)
        ):
            return ""
        return "Alle sind weg, und im Haus bewegt sich niemand"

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
    def _see_motion(self, signals: Signals, ts: float) -> bool:
        """Remember when and where somebody moved.

        Return whether a selected wake sensor actually switched on.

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
        night = self.config.night
        missing = {
            eid for eid in night.quiet_sensors
            if signals.quiet.get(eid) is None
            and signals.quiet.get(night.quiet_backups.get(eid, "")) is None
        }
        if missing != self._uncovered:
            if missing:
                self._event("coverage", "Ruhe nicht feststellbar",
                            join_names([signals.names.get(k, k) for k in sorted(missing)]))
            else:
                self._event("coverage", "Alle Bereiche wieder erfasst", "Ruhezeit beginnt neu")
            self._uncovered = missing
        if missing:
            self._readable_since = None
        elif self._readable_since is None:
            self._readable_since = ts
        moved = started["wake"] or started["quiet"]
        return started["wake"] if self.config.night.wake_sensors else moved

    def _quiet_for(self, ts: float) -> float:
        """Seconds without motion. Time without readable sensors does not count."""
        if self._readable_since is None:
            return 0.0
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
        known = [value for value in values if value is not None]
        return min(known) if known and len(known) == len(values) else None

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
    ) -> None:
        mem = self.memory
        persons = self.config.persons
        empty = (
            bool(persons)
            and all(mem.persons[p.id].state == GONE for p in persons)
            and not mem.guest
        )
        if not empty:
            mem.still_inside = False
        if empty and self._somebody_inside(signals, ts):
            return
        if empty:
            if mem.house in (HOME, NIGHT):
                names = join_names([p.name for p in persons])
                self._set_house(AWAY, f"{names} {'sind' if len(persons) > 1 else 'ist'} weg", ts)
            self._see_vacation(signals, now, ts)
            return

        if mem.house in (AWAY, VACATION):
            if not mem.guest and not any(mem.persons[p.id].state == PRESENT for p in persons):
                return  # unavailable or unknown identities are not an arrival
            there = [p.name for p in arrived] or [
                p.name for p in persons if mem.persons[p.id].state == PRESENT
            ]
            if there:
                why = f"{join_names(there)} {'sind' if len(there) > 1 else 'ist'} wieder da"
            else:
                why = mem.guest_why if mem.guest_why.endswith("da") else "Besuch ist da"
            self._set_house(HOME, why, ts)
            return

        if mem.house == HOME:
            if why := self._night_reason(signals, now, ts):
                self._set_house(NIGHT, why, ts)
            return

        self._see_night(now, ts, arrived, woke)

    @staticmethod
    def _left_at(person: PersonMemory, ts: float) -> float:
        """The WLAN is lost some minutes before anybody can be sure."""
        since, lost = person.since or ts, person.wifi_lost_at
        return lost if lost is not None and 0 <= since - lost <= 2 * RECENT_SECONDS else since

    def _somebody_inside(self, signals: Signals, ts: float) -> bool:
        """Only delay a departure. Motion cannot undo a confirmed absence."""
        mem, house = self.memory, self.config.house
        if mem.house in (AWAY, VACATION) or mem.empty_since is None or not house.motion:
            mem.still_inside = False
            return False
        active = [eid for eid in house.motion if signals.inside.get(eid)]
        moved = mem.inside_at or 0.0
        left = max(self._left_at(mem.persons[p.id], ts) for p in self.config.persons)
        closed = max(left, mem.door_closed_at or 0.0)
        # Ignore the tail of the drive out once it clears. A new pulse
        # behind the closed garage door is evidence that somebody stayed.
        garage = (
            mem.garage_closed_at is not None and mem.garage_motion_at is not None
            and mem.garage_motion_at > max(mem.garage_closed_at, left)
            and ts - mem.garage_motion_at < self.config.rules.still_minutes * 60
        )
        if mem.still_inside:
            if active:
                mem.inside_at = ts
                return True
            quiet = ts - max(moved, self._blind_at, mem.empty_since)
            if quiet < self.config.rules.still_minutes * 60:
                return True
            mem.still_inside = False
            self._event("still", "Im Haus ist jetzt Ruhe", "Es zählt als leer", active=False)
            return False
        if garage or moved >= closed + SETTLE_SECONDS:
            mem.still_inside = True
            self._event(
                "still", "Bewegung in der Garage" if garage else "Im Haus ist noch Bewegung",
                f"Es zählt erst nach {self.config.rules.still_minutes:g} Min. Ruhe als leer",
                active=True,
            )
            return True
        return bool(active)

    def _still_night(self, now: datetime) -> bool:
        """Getting up only ends the night in the morning."""
        rules = self.config.rules
        return in_window(now, rules.night_from, rules.wake_from) or in_window(
            now, EVENING_FROM, rules.wake_from
        )

    def _see_night(
        self, now: datetime, ts: float, arrived: list[Person], woke: bool
    ) -> None:
        mem, rules = self.memory, self.config.rules
        if not self._still_night(now):
            if woke:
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
        if (
            mem.house == AWAY
            and nearest is not None
            and nearest > limit
            and ts >= (mem.vacation_paused_until or 0.0)
            and in_window(now, rules.vacation_time, rules.wake_from)
        ):
            self._set_house(VACATION, f"nachts alle über {rules.vacation_km:g} km weg", ts)
        if mem.house != VACATION or nearest is None or mem.approach_done:
            return
        if nearest > limit:
            mem.approach_armed = True
        elif mem.approach_armed:
            mem.approach_done = True
            self._event(
                "approach", "Ihr seid auf dem Rückweg", f"noch {distance_text(nearest)} entfernt"
            )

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

    def set_guest(self, guest: bool, until: str, by: str, now: datetime) -> None:
        """Without a date it ends in the morning after this night.

        A guest sensor that is on still wins.
        """
        mem = self.memory
        if not guest:
            mem.guest_manual, mem.guest_until = False, None
            return
        ends = minutes_of(self.config.rules.guest_ends)
        end = now.replace(hour=ends // 60, minute=ends % 60, second=0, microsecond=0)
        if until:
            try:
                day = date.fromisoformat(until)
            except ValueError as err:
                raise ValueError(f"„{until}“ ist kein Datum") from err
            if day < now.date():
                raise ValueError("Das Datum liegt in der Vergangenheit")
            end = end.replace(year=day.year, month=day.month, day=day.day, hour=23, minute=59)
        elif end <= now or not in_window(now, "00:00", self.config.rules.wake_from):
            end += timedelta(days=1)
        mem.guest_manual, mem.guest_manual_at, mem.guest_by = True, now.timestamp(), by
        mem.guest_manual_blocked = False
        mem.guest_long = bool(until)
        mem.guest_until = end.timestamp()

    def end_vacation(self, now: datetime) -> list[Event]:
        """It starts by itself. Ended by hand, it starts again the next night at the earliest."""
        self._events = []
        if self.memory.house == VACATION:
            tonight = window_start(now, self.config.rules.vacation_time)
            self.memory.vacation_paused_until = (tonight + timedelta(days=1)).timestamp()
            self._set_house(AWAY, "Urlaub von Hand beendet", now.timestamp())
        return self._events
