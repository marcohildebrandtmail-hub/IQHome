"""Translates Home Assistant states into the signals of the engine. Reads only."""

from __future__ import annotations

from collections.abc import Callable
from math import asin, cos, radians, sin, sqrt
from typing import Any

from .const import AWAY, HOME, NIGHT, VACATION
from .engine import PersonSignals, Signals
from .models import Configuration, Person, Sign
from .plan import NOT_READABLE, is_on

GetState = Callable[[str], Any]  # hass.states.get

_METERS = {"m": 1.0, "km": 1000.0, "mi": 1609.344, "ft": 0.3048, "yd": 0.9144}


def _readable(state: Any) -> bool:
    return state is not None and state.state not in NOT_READABLE


def meters_between(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    a1, o1, a2, o2 = map(radians, (lat1, lon1, lat2, lon2))
    h = sin((a2 - a1) / 2) ** 2 + cos(a1) * cos(a2) * sin((o2 - o1) / 2) ** 2
    return 2 * 6371000 * asin(sqrt(min(1.0, h)))


def read_distance(state: Any, home: tuple[float, float]) -> float | None:
    """Distance to home in meters. A sensor without a unit is not trusted."""
    if not _readable(state):
        return None
    attributes = state.attributes
    if attributes.get("latitude") is not None and attributes.get("longitude") is not None:
        try:
            meters = meters_between(
                float(attributes["latitude"]), float(attributes["longitude"]), *home
            )
            # The phone may be this much closer than it thinks.
            return max(0.0, meters - float(attributes.get("gps_accuracy") or 0))
        except (TypeError, ValueError):
            return None
    factor = _METERS.get(str(attributes.get("unit_of_measurement", "")))
    if factor is None:
        return None
    try:
        return max(0.0, float(state.state) * factor)
    except ValueError:
        return None


def read_wifi(person: Person, state: Any) -> bool | None:
    if not _readable(state):
        return None
    if person.wifi_entity.startswith("sensor."):
        name = state.state.strip()
        if name.casefold() == "<not connected>":
            return False
        return name in person.wifi_names if person.wifi_names else None
    return state.state in ("home", "on")


def read_router(person: Person, state: Any) -> bool | None:
    if not person.router_ids or not _readable(state):
        return None
    value = state.state.strip().lower()
    # Phones report "<not connected>" or an empty dummy address without permission.
    if value.count(":") != 5 or value in ("02:00:00:00:00:00", "00:00:00:00:00:00"):
        return None
    return value in person.router_ids


def read_person(
    person: Person, get: GetState, home: tuple[float, float]
) -> PersonSignals:
    wifi = read_wifi(person, get(person.wifi_entity)) if person.wifi_entity else None
    router = read_router(person, get(person.router_entity)) if person.router_entity else None
    # The router says more than the name of the network, and it is enough on its own.
    if router or wifi is None:
        wifi = router
    distance = read_distance(get(person.location_entity), home) if person.location_entity else None
    return PersonSignals(wifi, router, distance)


def test_sign(sign: Sign, state: Any) -> bool | None:
    """True or false, None while the entity cannot be read."""
    if not _readable(state):
        return None
    if sign.attribute == "brightness_pct":
        raw = state.attributes.get("brightness")
        value = None if raw is None else round(float(raw) * 100 / 255, 1)
    elif sign.attribute:
        value = state.attributes.get(sign.attribute)
    else:
        value = state.state
    if sign.test in ("on", "off"):
        if sign.entity_id.split(".")[0] in ("person", "device_tracker"):
            on = state.state == "home"
        else:
            on = is_on(state.state)
        return on if sign.test == "on" else not on
    if sign.test in ("is", "is_not"):
        wanted = [item.strip().casefold() for item in sign.value.split(",")]
        hit = value is not None and str(value).casefold() in wanted
        return hit if sign.test == "is" else not hit
    try:
        number, limit = float(value), float(sign.value.replace(",", "."))
    except (TypeError, ValueError):
        return False
    return number > limit if sign.test == "above" else number < limit


# pytest collects functions called test_*, also imported ones.
test_sign.__test__ = False


def any_sign(signs: list[Sign], get: GetState) -> bool | None:
    """True if one sign is true. None if nothing is true and something is not readable."""
    results = [test_sign(sign, get(sign.entity_id)) for sign in signs]
    if any(results):
        return True
    return None if None in results or not results else False


def build_signals(config: Configuration, get: GetState, home: tuple[float, float]) -> Signals:
    def motion(entities: list[str]) -> dict[str, bool | None]:
        return {
            eid: (state.state == "on" if _readable(state := get(eid)) else None)
            for eid in entities
        }

    night = config.night
    return Signals(
        persons={person.id: read_person(person, get, home) for person in config.persons},
        bed=motion(night.bed_sensors),
        quiet=motion(night.quiet_sensors),
        wake=motion(night.wake_sensors),
        charging={sign.person for sign in night.charging if test_sign(sign, get(sign.entity_id))},
        awake=any_sign(night.awake, get) is True,
        guest=any_sign(config.guest_signs, get) if config.guest_signs else False,
        children={child.id: any_sign(child.signs, get) for child in config.children},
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
