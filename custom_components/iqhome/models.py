"""Settings of IQHome. Plain data, no Home Assistant imports.

Everything that describes one specific home (names, phones, WLAN, sensors, devices)
lives here and is stored in Home Assistant only. The code itself knows no home.
"""

from __future__ import annotations

import re
import uuid
from dataclasses import asdict, dataclass, field, fields
from math import isfinite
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

SIGN_TESTS = ("on", "off", "is", "is_not", "above", "below", "contains")
_MAC = re.compile(r"^([0-9a-f]{2}:){5}[0-9a-f]{2}$")
_TIME = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")
_ENTITY = re.compile(r"^[a-z0-9_]+\.[a-z0-9_]+$")


def new_id() -> str:
    return uuid.uuid4().hex[:10]


def _text(value: Any, default: str = "", limit: int = 80) -> str:
    return str(value).strip()[:limit] if value is not None else default


def is_entity(text: str) -> bool:
    return bool(_ENTITY.match(text))


def is_mac(text: str) -> bool:
    return bool(_MAC.match(_as_mac(text)))


def is_time(text: str) -> bool:
    return bool(_TIME.match(text[:5]))


def _as_mac(text: str) -> str:
    return text.lower().replace("-", ":")


def _entity(value: Any) -> str:
    value = _text(value, limit=255)
    return value if is_entity(value) else ""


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


def as_number(value: Any) -> float | None:
    """None: this is no number."""
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return number if isfinite(number) else None


def _number(value: Any, default: float, low: float, high: float) -> float:
    number = as_number(value)
    return default if number is None else min(high, max(low, number))


def _time(value: Any, default: str) -> str:
    value = _text(value)[:5]
    return value if is_time(value) else default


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


def _macs(value: Any) -> list[str]:
    return [_as_mac(item) for item in _texts(value) if is_mac(item)]


@dataclass
class Person:
    """Somebody who lives here, or a visitor IQHome shall recognise."""

    id: str
    name: str
    # What the start page calls the phone. Empty: the name from the app or the router.
    device_name: str = ""
    # Phones with the Home Assistant app (device ids). IQHome finds their sensors itself.
    # The first one counts, the others only when it reports nothing.
    phones: list[str] = field(default_factory=list)
    # Phones without the app: their address in the home network, seen by the router.
    macs: list[str] = field(default_factory=list)
    # Signs that this phone is in the home network, e.g. a ping sensor.
    network_signs: list[Sign] = field(default_factory=list)
    # Signs that exactly this person is at the house, e.g. a receiver at the door.
    here_signs: list[Sign] = field(default_factory=list)
    # How the existing automations see this person. Only used to compare.
    old_signs: list[Sign] = field(default_factory=list)
    # By hand, for phones IQHome does not know itself.
    wifi_entity: str = ""
    router_entity: str = ""
    location_entity: str = ""

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Person:
        return cls(
            id=_text(data.get("id")) or new_id(),
            name=_text(data.get("name")) or "Person",
            device_name=_text(data.get("device_name")),
            phones=_texts(data.get("phones")),
            macs=_macs(data.get("macs")),
            network_signs=_signs(data.get("network_signs")),
            here_signs=_signs(data.get("here_signs")),
            old_signs=_signs(data.get("old_signs")),
            wifi_entity=_entity(data.get("wifi_entity")),
            router_entity=_entity(data.get("router_entity")),
            location_entity=_entity(data.get("location_entity")),
        )

    def signs(self) -> list[Sign]:
        return [*self.network_signs, *self.here_signs, *self.old_signs]


@dataclass
class Car:
    """A car that tells when somebody drives away."""

    id: str
    name: str
    # Name of the car in the Bluetooth list of the phones.
    bluetooth: list[str] = field(default_factory=list)
    # On while the car drives or the ignition is on.
    driving: list[Sign] = field(default_factory=list)
    # Its position. The phone sometimes forgets to report, the car does not.
    location_entity: str = ""
    # Who usually drives it.
    drivers: list[str] = field(default_factory=list)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Car:
        return cls(
            id=_text(data.get("id")) or new_id(),
            name=_text(data.get("name")) or "Auto",
            bluetooth=_texts(data.get("bluetooth")),
            driving=_signs(data.get("driving")),
            location_entity=_entity(data.get("location_entity")),
            drivers=_texts(data.get("drivers")),
        )


@dataclass
class HouseSigns:
    """What the house itself knows about people coming, going and still being inside."""

    # Your WLAN. IQHome learns the names and the routers by itself, this adds to it.
    wifi_names: list[str] = field(default_factory=list)
    router_ids: list[str] = field(default_factory=list)
    # Contacts of the doors to the outside, garage included.
    doors: list[str] = field(default_factory=list)
    # Person detection of the cameras around the house.
    cameras: list[str] = field(default_factory=list)
    # Motion sensors inside.
    motion: list[str] = field(default_factory=list)
    # Vacuum robots trigger motion sensors too. While one drives, motion proves nothing.
    robots: list[str] = field(default_factory=list)
    garage_motion_entity: str = ""
    garage_door_entity: str = ""

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> HouseSigns:
        doors = _entities(data.get("doors"))
        motion = _entities(data.get("motion"))
        gate = _entity(data.get("garage_door_entity"))
        garage = _entity(data.get("garage_motion_entity"))
        return cls(
            garage_door_entity=gate if gate in doors else "",
            garage_motion_entity=garage if garage in motion else "",
            wifi_names=_texts(data.get("wifi_names")),
            router_ids=_macs(data.get("router_ids")),
            doors=doors,
            cameras=_entities(data.get("cameras")),
            motion=motion,
            robots=_entities(data.get("robots")),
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
    """Times and distances."""

    # As far as the garden goes. Somebody this close is at the house.
    yard_m: float = 100.0
    # Up to here somebody only went for a walk around the block.
    away_distance_m: float = 500.0
    away_minutes: float = 2.0
    # Phones without the app: this long without the network means gone.
    network_minutes: float = 10.0
    # The WLAN is gone and the phone tells no new position: after this long it means gone, too.
    silent_hours: float = 12.0
    # Everybody is gone, but somebody still moved inside: wait for this much silence.
    still_minutes: float = 30.0
    # „Besuch“ switched on by hand ends at this time the next morning.
    guest_ends: str = "10:00"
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
            yard_m=_number(data.get("yard_m"), min(d.yard_m, away_distance), 10, away_distance),
            away_distance_m=away_distance,
            away_minutes=_number(data.get("away_minutes"), d.away_minutes, 0, 120),
            network_minutes=_number(data.get("network_minutes"), d.network_minutes, 1, 240),
            silent_hours=_number(data.get("silent_hours"), d.silent_hours, 1, 72),
            still_minutes=_number(data.get("still_minutes"), d.still_minutes, 5, 240),
            guest_ends=_time(data.get("guest_ends"), d.guest_ends),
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
    # Explicit, directional substitutions within the selected quiet sensors.
    quiet_backups: dict[str, str] = field(default_factory=dict)
    # Motion here means somebody got up.
    wake_sensors: list[str] = field(default_factory=list)
    # Charging phones, only used when there was no motion at the bed.
    charging: list[Sign] = field(default_factory=list)
    # Running TV and the like: then a charging phone does not count.
    awake: list[Sign] = field(default_factory=list)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> NightSigns:
        quiet = _entities(data.get("quiet_sensors"))
        backups = data.get("quiet_backups")
        return cls(
            bed_sensors=_entities(data.get("bed_sensors")),
            quiet_sensors=quiet,
            quiet_backups={
                k: v for k, v in (backups.items() if isinstance(backups, dict) else [])
                if k in quiet and v in quiet and k != v
            },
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
    guest: list[Sign] = field(default_factory=list)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Compare:
        return cls(
            away=_signs(data.get("away")),
            night=_signs(data.get("night")),
            vacation=_signs(data.get("vacation")),
            guest=_signs(data.get("guest")),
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
        actions = data.get("actions")
        if not isinstance(actions, dict):
            actions = {}
        icon, returns = _text(data.get("icon")), _text(data.get("returns"))
        return cls(
            id=_text(data.get("id")) or new_id(),
            name=_text(data.get("name")) or "Geräte",
            icon=icon if re.match(r"^mdi:[a-z0-9-]+$", icon) else "mdi:power-socket-de",
            entities=_entities(data.get("entities")),
            actions={
                state: action if (action := _text(actions.get(state))) in ACTIONS else "keep"
                for state in PLANNED_STATES
            },
            returns=returns if returns in RETURNS else "none",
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


def _house_part(data: dict[str, Any], house: dict[str, Any]) -> dict[str, Any]:
    """Until 0.1 every person had an own list of WLAN names and routers."""
    house = dict(house)
    for key in ("wifi_names", "router_ids"):
        old = [text for item in _dicts(data.get("persons")) for text in _texts(item.get(key))]
        house[key] = [*_texts(house.get(key)), *old]
    return house


@dataclass
class Configuration:
    persons: list[Person] = field(default_factory=list)
    # Known visitors: they are recognised, but nobody waits for them.
    guests: list[Person] = field(default_factory=list)
    cars: list[Car] = field(default_factory=list)
    house: HouseSigns = field(default_factory=HouseSigns)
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
            guests=[Person.from_dict(item) for item in _dicts(data.get("guests"))],
            cars=[Car.from_dict(item) for item in _dicts(data.get("cars"))],
            house=HouseSigns.from_dict(_house_part(data, part("house"))),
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
        # Persons and visitors share one memory.
        for items in ([*self.persons, *self.guests], self.children, self.cars, self.groups):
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

    def everybody(self) -> list[Person]:
        return [*self.persons, *self.guests]

    def signs(self) -> list[Sign]:
        """All conditions, wherever they stand."""
        lists = [
            *(person.signs() for person in self.everybody()),
            *(car.driving for car in self.cars),
            *(child.signs for child in self.children),
            self.guest_signs,
            self.night.charging,
            self.night.awake,
            *(getattr(self.compare, item.name) for item in fields(Compare)),
        ]
        return [sign for signs in lists for sign in signs]

    def signal_entities(self) -> set[str]:
        """Every entity whose change can change what IQHome thinks."""
        out = {sign.entity_id for sign in self.signs()}
        for person in self.everybody():
            out.update((person.wifi_entity, person.router_entity, person.location_entity))
        out.update(car.location_entity for car in self.cars)
        house, night = self.house, self.night
        out.update(house.doors, house.cameras, house.motion, house.robots)
        out.update(night.bed_sensors, night.quiet_sensors, night.wake_sensors)
        out.discard("")
        return out
