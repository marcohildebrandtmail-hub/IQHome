"""Settings on their way from the page: combine them with what was saved meanwhile, check them."""

from __future__ import annotations

import math
from dataclasses import fields, is_dataclass
from functools import cache
from typing import Any, get_args, get_origin, get_type_hints

from .models import (
    ACTIONS,
    PLANNED_STATES,
    RETURNS,
    SIGN_TESTS,
    Configuration,
    as_number,
    is_entity,
    is_mac,
    is_time,
)

# How the page calls a setting. An empty name is left out.
LABELS = {
    "persons": "Personen",
    "guests": "Bekannter Besuch",
    "cars": "Autos",
    "house": "",
    "children": "Kinder",
    "guest_signs": "Zeichen für Besuch",
    "openings": "Fenster und Türen",
    "rules": "",
    "night": "Nacht",
    "compare": "Vergleich",
    "groups": "Geräte",
    # house
    "wifi_names": "Name eures WLANs",
    "router_ids": "Zusätzliche Router-Kennungen",
    "doors": "Türen",
    "cameras": "Kameras",
    "motion": "Melder im Haus",
    "robots": "Saugroboter",
    "garage_motion_entity": "Bewegung in der Garage",
    "garage_door_entity": "Garagentor",
    "quiet_backups": "Ersatzmelder",
    # rules
    "yard_m": "Zum Haus gehört alles bis",
    "away_distance_m": "„Weg“ ab",
    "away_minutes": "So weit weg seit",
    "network_minutes": "Handy ohne App",
    "silent_hours": "Handy meldet nichts mehr",
    "still_minutes": "Noch jemand im Haus",
    "guest_ends": "Besuch von Hand endet um",
    "night_from": "Nacht frühestens ab",
    "wake_from": "Aufstehen ab",
    "quiet_minutes": "Ruhe im Haus",
    "vacation_time": "Uhrzeit für Urlaub",
    "vacation_km": "Entfernung für Urlaub",
    # night
    "bed_sensors": "Melder am Bett",
    "quiet_sensors": "Melder im übrigen Haus",
    "wake_sensors": "Melder auf dem Weg nach unten",
    "charging": "Handy lädt",
    "awake": "Jemand ist noch wach",
    # compare
    "away": "Abwesend",
    "vacation": "Urlaub",
    "guest": "Besuch",
    # persons, cars, children, groups
    "id": "Kennung",
    "name": "Name",
    "device_name": "Name des Handys",
    "phones": "Handys",
    "macs": "Adresse im WLAN",
    "network_signs": "Sensor im WLAN",
    "here_signs": "An der Tür erkannt",
    "old_signs": "Vergleich",
    "wifi_entity": "WLAN-Sensor",
    "router_entity": "Router-Sensor",
    "location_entity": "Standort",
    "bluetooth": "Bluetooth",
    "driving": "Auto fährt",
    "drivers": "Fahrer",
    "signs": "Zeichen",
    "icon": "Symbol",
    "entities": "Geräte",
    "actions": "Was passiert",
    "returns": "Geht wieder an",
    "note": "Notiz",
    # signs
    "entity_id": "Entität",
    "test": "Bedingung",
    "value": "Wert",
    "attribute": "Attribut",
    "person": "Person",
    # states of the house
    "abwesend": "Abwesend",
    "nacht": "Nacht",
    "urlaub": "Urlaub",
}
# Lists of things with an own id. Two windows may edit two different ones.
_WITH_ID = ("persons", "guests", "cars", "children", "groups")
_ENTITY_LISTS = {
    "openings", "doors", "cameras", "motion", "robots", "entities",
    "bed_sensors", "quiet_sensors", "wake_sensors",
}
_TIMES = {"guest_ends", "night_from", "wake_from", "vacation_time"}
_MISSING: Any = object()

Path = tuple[str, ...]


class ConflictError(ValueError):
    """The same setting was changed in two windows."""


def path_text(path: Path) -> str:
    return ", ".join(text for text in path if text)


# ------------------------------------------------------------------- combine
def combine(
    base: dict[str, Any], edited: dict[str, Any], current: dict[str, Any]
) -> tuple[dict[str, Any], list[str]]:
    """Apply what changed from `base` to `edited` onto `current`.

    Returns the result and the names of the settings that were changed on both sides. There
    `edited` wins.
    """
    conflicts: list[str] = []
    return _combine(base, edited, current, (), conflicts), list(dict.fromkeys(conflicts))


def _combine(base: Any, edited: Any, current: Any, path: Path, conflicts: list[str]) -> Any:
    if edited == base:
        return current
    if current in (base, edited):
        return edited
    if all(isinstance(value, dict) for value in (base, edited, current)):
        out = {}
        for key in dict.fromkeys([*current, *edited]):
            deeper = (*path, LABELS.get(key, str(key)))
            join = _combine_items if key in _WITH_ID and not path else _combine
            old, new, now = (side.get(key, _MISSING) for side in (base, edited, current))
            value = join(old, new, now, deeper, conflicts)
            if value is not _MISSING:
                out[key] = value
        return out
    conflicts.append(path_text(path))
    return edited


def _by_id(items: Any) -> dict[str, Any] | None:
    """None: something in it has no own id."""
    if not isinstance(items, list):
        return None
    out = {}
    for item in items:
        if not isinstance(item, dict) or not isinstance(key := item.get("id"), str) or key in out:
            return None
        out[key] = item
    return out


def _combine_items(base: Any, edited: Any, current: Any, path: Path, conflicts: list[str]) -> Any:
    before, mine, theirs = (_by_id(items) for items in (base, edited, current))
    if before is None or mine is None or theirs is None or base in (edited, current):
        return _combine(base, edited, current, path, conflicts)
    out = []
    for key in dict.fromkeys([*theirs, *mine]):
        old, new, now = (side.get(key, _MISSING) for side in (before, mine, theirs))
        name = str((now if new is _MISSING else new).get("name") or "")
        value = _combine(old, new, now, (*path, name), conflicts)
        if value is not _MISSING:
            out.append(value)
    return out


# --------------------------------------------------------------------- check
def check(data: Any) -> None:
    """Raise a readable error instead of silently dropping what cannot be used."""
    _check(data, Configuration, "", ())


@cache
def _hints(kind: type) -> dict[str, Any]:
    return get_type_hints(kind)


def _fail(path: Path, problem: str) -> None:
    where = path_text(path)
    raise ValueError(f"{where}: {problem}" if where else problem)


def _check(value: Any, kind: Any, name: str, path: Path) -> None:
    if is_dataclass(kind):
        _check_fields(value, kind, path)
    elif get_origin(kind) is list:
        if not isinstance(value, list):
            _fail(path, "Das muss eine Liste sein")
        for item in value:
            called = item.get("name") if isinstance(item, dict) else None
            deeper = (*path, called) if isinstance(called, str) else path
            _check(item, get_args(kind)[0], name, deeper)
    elif get_origin(kind) is dict:
        if name == "quiet_backups":
            if not isinstance(value, dict) or any(
                not isinstance(eid, str) or not is_entity(eid)
                for pair in value.items() for eid in pair
            ):
                _fail(path, "Ersatzmelder müssen Entitäten sein")
        else:
            _check_actions(value, path)
    elif kind is float:
        number = isinstance(value, int | float) and not isinstance(value, bool)
        if not number or not math.isfinite(value):
            _fail(path, "Hier fehlt eine Zahl")
    else:
        _check_text(value, name, path)


def _check_fields(value: Any, kind: Any, path: Path) -> None:
    if not isinstance(value, dict):
        _fail(path, "Das sind keine Einstellungen von IQHome")
    # A whole part that is missing would be lost. A single thing may leave out what it has not.
    whole = kind is Configuration or "id" not in _hints(kind) and "entity_id" not in _hints(kind)
    for item in fields(kind):
        deeper = (*path, LABELS.get(item.name, item.name))
        if item.name in value:
            _check(value[item.name], _hints(kind)[item.name], item.name, deeper)
        elif whole and item.name not in (
            "garage_motion_entity", "garage_door_entity", "quiet_backups"
        ):
            _fail((*path, LABELS.get(item.name) or item.name), "Das fehlt in den Einstellungen")
        elif item.name == "entity_id":
            _fail(deeper, "Hier fehlt die Entität")
    if value.get("test") in ("above", "below"):
        if as_number(str(value.get("value")).replace(",", ".")) is None:
            _fail((*path, LABELS["value"]), "Hier fehlt eine Zahl")


def _check_actions(value: Any, path: Path) -> None:
    if not isinstance(value, dict):
        _fail(path, "Das sind keine Einstellungen von IQHome")
    for state, action in value.items():
        if state not in PLANNED_STATES or action not in ACTIONS:
            _fail(path, f"„{state}: {action}“ gibt es nicht")


def _check_text(value: Any, name: str, path: Path) -> None:
    if isinstance(value, bool) or not isinstance(value, str | int | float):
        _fail(path, "Hier fehlt ein Text")
    text = str(value).strip()
    if name == "entity_id" or name in _ENTITY_LISTS or (name.endswith("_entity") and text):
        if not is_entity(text):
            _fail(path, f"„{text}“ ist keine Entität")
    elif name in _TIMES:
        if not is_time(text):
            _fail(path, "Hier fehlt eine Uhrzeit")
    elif name in ("macs", "router_ids"):
        if not is_mac(text):
            _fail(path, f"„{text}“ ist keine Adresse wie aa:bb:cc:dd:ee:ff")
    elif name == "test" and value not in SIGN_TESTS or name == "returns" and value not in RETURNS:
        _fail(path, f"„{value}“ gibt es nicht")
