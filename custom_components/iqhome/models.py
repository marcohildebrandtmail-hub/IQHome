"""Settings of IQHome. Plain data, no Home Assistant imports.

Everything that describes one specific home (names, phones, WLAN, sensors, devices)
lives here and is stored in Home Assistant only. The code itself knows no home.
"""

from __future__ import annotations

import re
import uuid
from dataclasses import asdict, dataclass, field, fields
from typing import Any

from .const import AWAY, NIGHT, VACATION

# What happens to a device group in a state of the house.
ACTIONS = {
    "off": "Aus",
    "keep": "Nicht ändern",
    "close": "Zu",
    "arm": "Scharf",
    "lower": "Absenken",
    "schedule": "Nach Uhrzeit",
    "start": "Starten",
    "notify": "Nur melden",
    "never": "Nie anfassen",
}
# When a device group comes back.
RETURNS = {
    "none": "Von Hand",
    "arrival": "Beim Heimkommen",
    "previous": "Beim Heimkommen, wenn es vorher an war",
    "approach": "Auf dem Rückweg",
    "motion": "Bei Bewegung (IQLight)",
    "other": "Macht eine andere Automatik",
}
PLANNED_STATES = (AWAY, NIGHT, VACATION)

SIGN_TESTS = ("on", "off", "is", "is_not", "above", "below")
_TIME = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")
_ENTITY = re.compile(r"^[a-z0-9_]+\.[a-z0-9_]+$")


def new_id() -> str:
    return uuid.uuid4().hex[:10]


def _text(value: Any, default: str = "", limit: int = 80) -> str:
    return str(value).strip()[:limit] if value is not None else default


def _entity(value: Any) -> str:
    value = _text(value, limit=255)
    return value if _ENTITY.match(value) else ""


def _entities(value: Any) -> list[str]:
    if isinstance(value, str):
        value = [value]
    out: list[str] = []
    for item in value or []:
        if (eid := _entity(item)) and eid not in out:
            out.append(eid)
    return out


def _texts(value: Any) -> list[str]:
    if isinstance(value, str):
        value = value.split(",")
    out: list[str] = []
    for item in value or []:
        if (text := _text(item)) and text not in out:
            out.append(text)
    return out


def _number(value: Any, default: float, low: float, high: float) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return default
    if number != number:  # NaN
        return default
    return min(high, max(low, number))


def _time(value: Any, default: str) -> str:
    value = _text(value)[:5]
    return value if _TIME.match(value) else default


def _dicts(value: Any) -> list[dict[str, Any]]:
    return [item for item in value or [] if isinstance(item, dict)]


@dataclass
class Sign:
    """One condition on an entity, e.g. "socket is on" or "lamp below 5 %"."""

    entity_id: str
    test: str = "on"
    value: str = ""
    attribute: str = ""
    # Only for charging phones: counts while this person is at home. Empty: always.
    person: str = ""

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Sign | None:
        entity_id = _entity(data.get("entity_id"))
        if not entity_id:
            return None
        test = data.get("test")
        return cls(
            entity_id=entity_id,
            test=test if test in SIGN_TESTS else "on",
            value=_text(data.get("value")),
            attribute=_text(data.get("attribute")),
            person=_text(data.get("person")),
        )


def _signs(value: Any) -> list[Sign]:
    return [sign for item in _dicts(value) if (sign := Sign.from_dict(item)) is not None]


@dataclass
class Person:
    id: str
    name: str
    # Phone's WLAN: a sensor with the network name, or a tracker of the router (home / on).
    wifi_entity: str = ""
    wifi_names: list[str] = field(default_factory=list)
    # Optional: identifier (BSSID) of the router the phone is connected to.
    router_entity: str = ""
    router_ids: list[str] = field(default_factory=list)
    # Tracker with coordinates, or a sensor with the distance to home.
    location_entity: str = ""

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Person:
        return cls(
            id=_text(data.get("id")) or new_id(),
            name=_text(data.get("name")) or "Person",
            wifi_entity=_entity(data.get("wifi_entity")),
            wifi_names=_texts(data.get("wifi_names")),
            router_entity=_entity(data.get("router_entity")),
            router_ids=[item.lower() for item in _texts(data.get("router_ids"))],
            location_entity=_entity(data.get("location_entity")),
        )


@dataclass
class Child:
    id: str
    name: str
    signs: list[Sign] = field(default_factory=list)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Child:
        return cls(
            id=_text(data.get("id")) or new_id(),
            name=_text(data.get("name")) or "Kind",
            signs=_signs(data.get("signs")),
        )


@dataclass
class Rules:
    """Times and distances. The defaults are the ones from the concept."""

    home_radius_km: float = 5.0
    # 0: only the WLAN brings somebody home. Above 0: being this close is enough.
    arrival_radius_m: float = 0.0
    away_distance_m: float = 500.0
    away_minutes: float = 2.0
    night_from: str = "21:00"
    wake_from: str = "05:00"
    quiet_minutes: float = 9.0
    vacation_time: str = "22:00"
    vacation_km: float = 70.0

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Rules:
        d = cls()
        away_distance = _number(data.get("away_distance_m"), d.away_distance_m, 50, 20000)
        return cls(
            home_radius_km=_number(data.get("home_radius_km"), d.home_radius_km, 0.1, 100),
            # Never larger than the distance for leaving, otherwise a person would flicker.
            arrival_radius_m=_number(
                data.get("arrival_radius_m"), d.arrival_radius_m, 0, away_distance
            ),
            away_distance_m=away_distance,
            away_minutes=_number(data.get("away_minutes"), d.away_minutes, 0, 120),
            night_from=_time(data.get("night_from"), d.night_from),
            wake_from=_time(data.get("wake_from"), d.wake_from),
            quiet_minutes=_number(data.get("quiet_minutes"), d.quiet_minutes, 1, 120),
            vacation_time=_time(data.get("vacation_time"), d.vacation_time),
            vacation_km=_number(data.get("vacation_km"), d.vacation_km, 1, 5000),
        )


@dataclass
class NightSigns:
    bed_sensors: list[str] = field(default_factory=list)
    # Motion sensors in the rest of the house. They have to be quiet.
    quiet_sensors: list[str] = field(default_factory=list)
    # Motion here means somebody got up.
    wake_sensors: list[str] = field(default_factory=list)
    # Charging phones, only used when there was no motion at the bed.
    charging: list[Sign] = field(default_factory=list)
    # Running TV and the like: then a charging phone does not count.
    awake: list[Sign] = field(default_factory=list)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> NightSigns:
        return cls(
            bed_sensors=_entities(data.get("bed_sensors")),
            quiet_sensors=_entities(data.get("quiet_sensors")),
            wake_sensors=_entities(data.get("wake_sensors")),
            charging=_signs(data.get("charging")),
            awake=_signs(data.get("awake")),
        )


@dataclass
class Compare:
    """How the existing automations see the house. Only used to compare."""

    away: list[Sign] = field(default_factory=list)
    night: list[Sign] = field(default_factory=list)
    vacation: list[Sign] = field(default_factory=list)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Compare:
        return cls(
            away=_signs(data.get("away")),
            night=_signs(data.get("night")),
            vacation=_signs(data.get("vacation")),
        )

    @property
    def configured(self) -> bool:
        return bool(self.away)


@dataclass
class DeviceGroup:
    id: str
    name: str
    icon: str = "mdi:power-socket-de"
    entities: list[str] = field(default_factory=list)
    actions: dict[str, str] = field(default_factory=dict)
    returns: str = "none"
    note: str = ""

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> DeviceGroup:
        actions = data.get("actions") if isinstance(data.get("actions"), dict) else {}
        icon = _text(data.get("icon"))
        return cls(
            id=_text(data.get("id")) or new_id(),
            name=_text(data.get("name")) or "Geräte",
            icon=icon if re.match(r"^mdi:[a-z0-9-]+$", icon) else "mdi:power-socket-de",
            entities=_entities(data.get("entities")),
            actions={
                state: action if (action := actions.get(state)) in ACTIONS else "keep"
                for state in PLANNED_STATES
            },
            returns=data.get("returns") if data.get("returns") in RETURNS else "none",
            note=_text(data.get("note"), limit=200),
        )

    def action(self, state: str) -> str:
        return self.actions.get(state, "keep")


def _group(gid: str, name: str, icon: str, away: str, night: str, vacation: str, back: str):
    return DeviceGroup(
        id=gid,
        name=name,
        icon=icon,
        actions={AWAY: away, NIGHT: night, VACATION: vacation},
        returns=back,
    )


def starter_groups() -> list[DeviceGroup]:
    """The groups of the concept. They start without devices."""
    return [
        _group("light", "Licht", "mdi:lightbulb-group", "off", "off", "off", "motion"),
        _group("office", "Arbeitsplatz", "mdi:monitor", "off", "off", "off", "other"),
        _group("media", "Fernseher und Musik", "mdi:television", "off", "off", "off", "none"),
        _group("kitchen", "Küchengeräte", "mdi:coffee-maker", "keep", "keep", "off", "arrival"),
        _group("water", "Heißwasser", "mdi:water-boiler", "keep", "keep", "off", "approach"),
        _group(
            "heating", "Thermostate", "mdi:thermostat", "schedule", "schedule", "lower", "approach"
        ),
        _group(
            "covers", "Rollläden", "mdi:window-shutter", "keep", "close", "schedule", "other"
        ),
        _group("locks", "Schlösser und Griffe", "mdi:lock", "close", "close", "close", "arrival"),
        _group("alarm", "Alarm", "mdi:shield-home", "arm", "arm", "arm", "arrival"),
        _group("vacuum", "Saugroboter", "mdi:robot-vacuum", "start", "keep", "keep", "arrival"),
        _group("watch", "Nur melden", "mdi:stove", "notify", "notify", "notify", "none"),
        _group("protected", "Nie anfassen", "mdi:shield-lock", "never", "never", "never", "none"),
    ]


@dataclass
class Configuration:
    persons: list[Person] = field(default_factory=list)
    children: list[Child] = field(default_factory=list)
    guest_signs: list[Sign] = field(default_factory=list)
    openings: list[str] = field(default_factory=list)
    rules: Rules = field(default_factory=Rules)
    night: NightSigns = field(default_factory=NightSigns)
    compare: Compare = field(default_factory=Compare)
    groups: list[DeviceGroup] = field(default_factory=starter_groups)

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> Configuration:
        if not isinstance(data, dict):
            return cls()

        def part(key: str) -> dict[str, Any]:
            value = data.get(key)
            return value if isinstance(value, dict) else {}

        config = cls(
            persons=[Person.from_dict(item) for item in _dicts(data.get("persons"))],
            children=[Child.from_dict(item) for item in _dicts(data.get("children"))],
            guest_signs=_signs(data.get("guest_signs")),
            openings=_entities(data.get("openings")),
            rules=Rules.from_dict(part("rules")),
            night=NightSigns.from_dict(part("night")),
            compare=Compare.from_dict(part("compare")),
            groups=(
                [DeviceGroup.from_dict(item) for item in _dicts(data.get("groups"))]
                if isinstance(data.get("groups"), list)
                else starter_groups()
            ),
        )
        config._unique_ids()
        return config

    def _unique_ids(self) -> None:
        for items in (self.persons, self.children, self.groups):
            seen: set[str] = set()
            for item in items:
                if item.id in seen:
                    item.id = new_id()
                seen.add(item.id)
        # A device belongs to one group only, otherwise two rules would fight over it.
        taken: set[str] = set()
        for group in self.groups:
            group.entities = [eid for eid in group.entities if eid not in taken]
            taken.update(group.entities)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    def signal_entities(self) -> set[str]:
        """Every entity whose change can change what IQHome thinks."""
        out: set[str] = set()
        for person in self.persons:
            out.update((person.wifi_entity, person.router_entity, person.location_entity))
        for child in self.children:
            out.update(sign.entity_id for sign in child.signs)
        night = self.night
        out.update(night.bed_sensors, night.quiet_sensors, night.wake_sensors)
        for signs in (
            self.guest_signs,
            night.charging,
            night.awake,
            *(getattr(self.compare, item.name) for item in fields(Compare)),
        ):
            out.update(sign.entity_id for sign in signs)
        out.discard("")
        return out
