"""Translates Home Assistant states into the signals of the engine. Reads only."""

from __future__ import annotations

import json
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from math import asin, cos, radians, sin, sqrt
from typing import Any, TypeGuard

from .const import AWAY, HOME, NIGHT, VACATION
from .engine import Signals
from .models import Configuration, Person, Sign, as_number
from .plan import NOT_READABLE, OPEN_STATES, is_on
from .presence import NAME, NONE, OTHER, ROUTER, SOME_CAR, PersonSignals, is_far

GetState = Callable[[str], Any]  # hass.states.get

_METERS = {"m": 1.0, "km": 1000.0, "mi": 1609.344, "ft": 0.3048, "yd": 0.9144}
# Nobody on earth can be further away.
_HALF_WAY_ROUND_M = 20_100_000
_NOT_CONNECTED = ("<not connected>", "not connected")
# Connected, but the app must not see the name. This is no name of a WLAN.
_NO_NAME = ("<unknown ssid>", "unknown ssid")
# Phones report an empty dummy address without permission.
_DUMMY_ROUTERS = ("02:00:00:00:00:00", "00:00:00:00:00:00")
ROBOT_DRIVES = ("cleaning", "returning")
# Curtains still move a little after the robot has passed.
ROBOT_REST_SECONDS = 180
# A text like "Anna at the door" stays until the next one. It only counts while it is new.
HERE_SECONDS = 60


@dataclass
class Phone:
    """The sensors of one phone, found by the runtime or chosen by hand."""

    name: str = ""
    # What the owner calls it. Empty when nobody knows, for example for single sensors.
    device: str = ""
    wifi: str = ""
    router: str = ""
    location: str = ""
    bluetooth: str = ""
    android_auto: str = ""
    # Useful sensors that are switched off in the app.
    missing: list[str] = field(default_factory=list)

    def entities(self) -> set[str]:
        return {
            self.wifi, self.router, self.location, self.bluetooth, self.android_auto
        } - {""}


@dataclass
class Sources:
    """Where the signs of one person come from."""

    phones: list[Phone] = field(default_factory=list)
    # Trackers of the router for the addresses of this person.
    trackers: list[str] = field(default_factory=list)
    # How the router calls them.
    names: dict[str, str] = field(default_factory=dict)

    def entities(self) -> set[str]:
        return set(self.trackers).union(*(phone.entities() for phone in self.phones))


@dataclass
class Network:
    """What belongs to our home network."""

    names: set[str] = field(default_factory=set)
    routers: set[str] = field(default_factory=set)
    foreign: set[str] = field(default_factory=set)


def _readable(state: Any) -> TypeGuard[Any]:
    return state is not None and state.state not in NOT_READABLE


def _changed_at(state: Any, *names: str) -> float | None:
    for name in names:
        if (moment := getattr(state, name, None)) is not None:
            return moment.timestamp()
    return None


def meters_between(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    a1, o1, a2, o2 = map(radians, (lat1, lon1, lat2, lon2))
    h = sin((a2 - a1) / 2) ** 2 + cos(a1) * cos(a2) * sin((o2 - o1) / 2) ** 2
    return 2 * 6371000 * asin(sqrt(min(1.0, h)))


def _knows_zones(state: Any, get: GetState) -> bool:
    """A router only knows its own network: its "not_home" means no WLAN, never far away."""
    source = get(str(state.attributes.get("source") or "")) or state  # a person has a tracker
    return source.attributes.get("source_type") == "gps"


def _distance(state: Any, home: tuple[float, float]) -> float | None:
    """From here to our home in meters, None without usable coordinates."""
    lat, lon = (as_number(state.attributes.get(key)) for key in ("latitude", "longitude"))
    if lat is None or lon is None or abs(lat) > 90 or abs(lon) > 180:
        return None
    return meters_between(lat, lon, *home)


def _zone_distance(
    name: str, home: tuple[float, float], zones: Iterable[Any]
) -> tuple[float, float] | None:
    """(distance, radius) of the zone with this name, 0 for one in our own garden."""
    known = {}
    for zone in zones:
        distance, radius = _distance(zone, home), as_number(zone.attributes.get("radius"))
        if distance is not None and radius is not None:
            known[zone.entity_id] = _name(zone, zone.entity_id), distance, radius
    garden = known["zone.home"][2] if "zone.home" in known else 0.0
    for called, distance, radius in known.values():
        if called == name:
            return (0.0, 0.0) if distance <= garden else (distance, radius)
    return None


def _read_zone(
    signals: PersonSignals, state: Any, home: tuple[float, float], zones: Iterable[Any]
) -> None:
    """The phone keeps its coordinates to itself and only names the zone it is in."""
    inside = state.attributes.get("in_zones")
    if isinstance(inside, list | tuple | set) and "zone.home" in inside:
        signals.distance_m = 0.0
        return
    signals.outside = True
    if state.state == "not_home":
        return
    signals.zone = state.state
    if (found := _zone_distance(state.state, home, zones)) is None:
        return
    distance, radius = found
    if not distance:
        signals.outside, signals.zone, signals.distance_m = False, "", 0.0
    elif distance > radius:  # inside a zone around the whole town it would say nothing
        signals.outside, signals.distance_m, signals.accuracy_m = False, distance, radius


def read_position(
    state: Any,
    home: tuple[float, float],
    get: GetState = lambda _entity_id: None,
    zones: Iterable[Any] = (),
) -> PersonSignals:
    """Only the part about the position. A sensor without a unit is not trusted."""
    signals = PersonSignals(has_position=True)
    if not _readable(state):
        return signals
    signals.position_at = _changed_at(state, "last_reported", "last_updated")
    attributes = state.attributes
    if attributes.get("latitude") is not None and attributes.get("longitude") is not None:
        signals.distance_m = _distance(state, home)
        accuracy = as_number(attributes.get("gps_accuracy") or 0)
        if signals.distance_m is not None and accuracy is not None:
            signals.accuracy_m, signals.exact = max(0.0, accuracy), True
        return signals
    if state.state == "home":
        signals.distance_m = 0.0
        return signals
    factor = _METERS.get(str(attributes.get("unit_of_measurement", "")))
    if factor is not None:
        distance = as_number(state.state)
        if distance is not None and distance * factor <= _HALF_WAY_ROUND_M:
            signals.distance_m = max(0.0, distance * factor)
    elif _knows_zones(state, get):
        _read_zone(signals, state, home, zones)
    return signals


def read_router_id(state: Any) -> str:
    if not _readable(state):
        return ""
    value = state.state.strip().lower()
    return "" if value.count(":") != 5 or value in _DUMMY_ROUTERS else value


def read_network(wifi: Any, router: Any, network: Network) -> tuple[str | None, str, str]:
    """(kind of network, name of the WLAN, router)"""
    router_id = read_router_id(router)
    name = wifi.state.strip() if _readable(wifi) else ""
    if name.casefold() in _NOT_CONNECTED:
        return NONE, "", ""
    if name.casefold() in _NO_NAME:
        name = ""
    if router_id and router_id in network.routers:
        return ROUTER, name, router_id
    if not name:
        if _readable(router) and router.state.strip().casefold() in _NOT_CONNECTED:
            return NONE, "", ""
        # A router we do not know: only foreign when we know ours.
        return (OTHER if router_id and network.routers else None), "", router_id
    if router_id in network.foreign:
        return OTHER, name, router_id
    if not network.names:
        return None, name, router_id  # still learning
    return (NAME if name in network.names else OTHER), name, router_id


def read_car(phone: Phone, cars: list[Any], get: GetState) -> str | None:
    """Name of the car the phone is connected to, "" for none, None when nobody knows."""
    known = None
    bluetooth = get(phone.bluetooth) if phone.bluetooth else None
    if _readable(bluetooth):
        known = ""
        connected = bluetooth.attributes.get("connected_paired_devices") or []
        if not isinstance(connected, list | tuple | set):
            connected = [connected]
        text = " ".join(map(str, connected)).casefold()
        # Two cars of one brand may have almost the same name: the longest one fits best.
        fits = [
            (max((len(name) for name in car.bluetooth if name.casefold() in text), default=0), car)
            for car in cars
        ]
        best = max((length for length, _ in fits), default=0)
        if best:
            found = [car.name for length, car in fits if length == best]
            return found[0] if len(found) == 1 else SOME_CAR
    auto = get(phone.android_auto) if phone.android_auto else None
    if _readable(auto):
        return "Android Auto" if auto.state == "on" else known or ""
    return known


def _read_phone(
    phone: Phone,
    config: Configuration,
    get: GetState,
    home: tuple[float, float],
    network: Network,
    zones: Iterable[Any],
) -> PersonSignals:
    signals = (
        read_position(get(phone.location), home, get, zones)
        if phone.location
        else PersonSignals()
    )
    wifi = get(phone.wifi) if phone.wifi else None
    router = get(phone.router) if phone.router else None
    if phone.wifi.startswith(("device_tracker.", "binary_sensor.")):
        signals.lan = wifi.state in ("home", "on") if _readable(wifi) else None
        wifi = None
    signals.network, signals.wifi_name, signals.router_id = read_network(wifi, router, network)
    signals.car = read_car(phone, config.cars, get)
    return signals


def _says_something(signals: PersonSignals) -> bool:
    return (
        signals.network is not None
        or signals.lan is not None
        or signals.distance_m is not None
        or signals.outside
    )


def _name_at_router(sources: Sources, get: GetState) -> str:
    """The phone that is connected, otherwise the first one."""
    here = [
        eid for eid in sources.trackers if _readable(state := get(eid)) and state.state == "home"
    ]
    return next((sources.names.get(eid, "") for eid in here + sources.trackers), "")


def read_person(
    person: Person,
    sources: Sources,
    config: Configuration,
    get: GetState,
    home: tuple[float, float],
    network: Network,
    now: float,
    zones: Iterable[Any] = (),
) -> PersonSignals:
    """The first phone counts, the next one only when that one reports nothing at all."""
    signals = None
    for phone in sources.phones:
        read = _read_phone(phone, config, get, home, network, zones)
        read.device = phone.device
        if signals is None:
            signals = read
        if _says_something(read):
            signals = read
            break
    signals = signals or PersonSignals()
    seen = [
        state.state == "home" for eid in sources.trackers if _readable(state := get(eid))
    ]
    seen += [
        hit
        for sign in person.network_signs
        if (hit := check_sign(sign, get(sign.entity_id))) is not None
    ]
    if seen:
        signals.lan = any(seen) or bool(signals.lan)
    signals.device = person.device_name or signals.device or _name_at_router(sources, get)
    for sign in person.here_signs:
        if check_sign(sign, state := get(sign.entity_id)) and (
            sign.test in ("on", "off")
            or now - (_changed_at(state, "last_changed") or 0.0) < HERE_SECONDS
        ):
            signals.here = _name(state, sign.entity_id)
            break
    return signals


def _name(state: Any, entity_id: str) -> str:
    return getattr(state, "name", None) or entity_id


def _value(sign: Sign, state: Any) -> Any:
    """What the sign looks at, None if the entity does not have it."""
    if not sign.attribute:
        return state.state
    if sign.attribute == "brightness_pct":
        raw = as_number(state.attributes.get("brightness"))
        return None if raw is None else round(raw * 100 / 255, 1)
    return state.attributes.get(sign.attribute)


def check_sign(sign: Sign, state: Any) -> bool | None:
    """True or false, None while it cannot be read."""
    if not _readable(state):
        return None
    if sign.test in ("on", "off"):
        if sign.entity_id.split(".")[0] in ("person", "device_tracker"):
            on = state.state == "home"
        else:
            on = is_on(state.state)
        return on if sign.test == "on" else not on
    if (value := _value(sign, state)) is None:
        # A lamp that is off has no brightness, a player that is off has no source.
        return None if is_on(state.state) else False
    if sign.test in ("is", "is_not"):
        wanted = [item.strip().casefold() for item in sign.value.split(",")]
        hit = str(value).casefold() in wanted
        return hit if sign.test == "is" else not hit
    if sign.test == "contains":
        text = sign.value.strip().casefold()
        return bool(text) and text in str(value).casefold()
    number, limit = as_number(value), as_number(sign.value.replace(",", "."))
    if number is None or limit is None:
        return None
    return number > limit if sign.test == "above" else number < limit


def unusable(sign: Sign, state: Any) -> bool:
    """The entity reports something, but not what this sign needs."""
    return _readable(state) and check_sign(sign, state) is None


def any_sign(signs: list[Sign], get: GetState) -> bool | None:
    """True if one sign is true. None if nothing is true and something is not readable."""
    results = [check_sign(sign, get(sign.entity_id)) for sign in signs]
    return _any_result(results)


def _any_result(results: list[bool | None]) -> bool | None:
    if any(results):
        return True
    return None if None in results or not results else False


def _open(state: Any) -> bool | None:
    return state.state in OPEN_STATES if _readable(state) else None


def _car_is_far(
    state: Any,
    config: Configuration,
    get: GetState,
    home: tuple[float, float],
    zones: Iterable[Any],
) -> bool:
    if not _readable(state):
        return False
    return is_far(read_position(state, home, get, zones), config.rules)


def build_signals(
    config: Configuration,
    sources: dict[str, Sources],
    get: GetState,
    home: tuple[float, float],
    network: Network,
    now: float,
    zones: Iterable[Any] = (),
) -> Signals:
    def on(entities: list[str]) -> dict[str, bool | None]:
        return {
            eid: (state.state == "on" if _readable(state := get(eid)) else None)
            for eid in entities
        }

    def robot_drives(entity_id: str) -> bool:
        if not _readable(state := get(entity_id)):
            return False
        since = _changed_at(state, "last_changed") or 0.0
        return state.state in ROBOT_DRIVES or now - since < ROBOT_REST_SECONDS

    night, house = config.night, config.house
    inside = on(house.motion)
    if any(robot_drives(eid) for eid in house.robots):
        inside = dict.fromkeys(inside)
    around = [*house.doors, *house.cameras, *night.quiet_sensors]
    guest_sources = {}
    for sign in config.guest_signs:
        state = get(sign.entity_id)
        key = json.dumps([sign.entity_id, sign.test, sign.value, sign.attribute])
        guest_sources[key] = (_name(state, sign.entity_id), check_sign(sign, state))
    return Signals(
        persons={
            person.id: read_person(
                person, sources.get(person.id, Sources()), config, get, home, network, now, zones
            )
            for person in config.everybody()
        },
        bed=on(night.bed_sensors),
        quiet=on(night.quiet_sensors),
        wake=on(night.wake_sensors),
        charging={sign.person for sign in night.charging if check_sign(sign, get(sign.entity_id))},
        awake=any_sign(night.awake, get) is True,
        guest_sources=guest_sources,
        guest=_any_result([value for _, value in guest_sources.values()])
        if guest_sources
        else False,
        children={child.id: any_sign(child.signs, get) for child in config.children},
        doors={eid: _open(get(eid)) for eid in house.doors},
        cameras=on(house.cameras),
        inside=inside,
        cars={car.id: any_sign(car.driving, get) for car in config.cars if car.driving},
        cars_far={
            car.id: _car_is_far(get(car.location_entity), config, get, home, zones)
            for car in config.cars
            if car.location_entity
        },
        names={eid: _name(get(eid), eid) for eid in around},
    )


def read_old_state(config: Configuration, get: GetState) -> str | None:
    """The state of the house as the existing automations see it."""
    compare = config.compare
    if not compare.configured:
        return None
    away = any_sign(compare.away, get)
    if away is None:
        return None
    if compare.vacation and any_sign(compare.vacation, get):
        return VACATION
    if away:
        return AWAY
    if compare.night and any_sign(compare.night, get):
        return NIGHT
    return HOME
