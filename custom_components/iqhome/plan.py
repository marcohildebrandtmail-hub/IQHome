"""What IQHome would do with the devices when the house changes.

Pure logic: `read` returns the state of an entity or None. Nothing here can switch.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from .const import HOME
from .models import Configuration, DeviceGroup

Read = Callable[[str], str | None]

NOT_READABLE = {None, "unavailable", "unknown"}
OFF_STATES = {
    "off", "standby", "idle", "docked", "disarmed", "closed", "locked",
    "inactive", "ready", "finished",  # ovens, dishwashers and the like
}
# States that count as "Zu" for doors, handles, shutters and their contacts.
CLOSED_STATES = {"locked", "closed", "off"}
# Contacts and handle sensors that say "not properly closed".
OPEN_STATES = {"on", "open", "opening", "tilted", "tilt_ready", "unlatched"}
SECURED_ACTIONS = ("off", "close", "arm")

WOULD = {
    "off": "Ausschalten",
    "close": "Schließen und verriegeln",
    "arm": "Scharf schalten",
    "lower": "Absenken",
    "start": "Starten",
    "notify": "Melden: noch an oder offen",
}
WOULD_RETURN = {
    "off": "Wieder einschalten",
    "close": "Freigeben",
    "arm": "Unscharf schalten",
    "lower": "Wieder normal heizen",
    "start": "Zurückschicken",
}


@dataclass
class Step:
    group: str
    group_id: str
    text: str
    entities: list[str] = field(default_factory=list)
    missing: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "group": self.group,
            "group_id": self.group_id,
            "text": self.text,
            "entities": self.entities,
            "missing": self.missing,
        }


def is_on(state: str | None) -> bool:
    return state not in NOT_READABLE and state not in OFF_STATES


def needs(action: str, state: str | None) -> bool:
    """Would this action have to do something, given the state of the device?"""
    if state is None or state in NOT_READABLE:
        return False
    if action in ("off", "notify"):
        return is_on(state)
    if action == "close":
        return state not in CLOSED_STATES
    if action == "arm":
        return not state.startswith("arm")
    if action == "start":
        return not is_on(state)
    return action == "lower"


def _step(group: DeviceGroup, text: str, entities: list[str], read: Read) -> Step | None:
    missing = [eid for eid in group.entities if read(eid) in NOT_READABLE]
    if not entities and not missing:
        return None
    return Step(group.name, group.id, text, entities, missing)


def leave_plan(config: Configuration, before: str, state: str, read: Read) -> list[Step]:
    """Haus verlassen, Nacht or Urlaub: what would be switched now."""
    steps = []
    for group in config.groups:
        action = group.action(state)
        if action not in WOULD:
            continue
        if before != HOME and action in ("start", "lower") and group.action(before) == action:
            continue  # already done, e.g. the vacuum was started when leaving
        step = _step(
            group, WOULD[action], [eid for eid in group.entities if needs(action, read(eid))], read
        )
        if step:
            steps.append(step)
    return steps


def return_plan(
    config: Configuration, before: str, was_on: set[str], read: Read, *, approach: bool = False
) -> list[Step]:
    """Heimkommen, aufstehen, or on the way back: what would come back now."""
    steps = []
    for group in config.groups:
        action = group.action(before)
        if action not in WOULD_RETURN or group.returns not in ("arrival", "previous", "approach"):
            continue
        if approach and group.returns != "approach":
            continue
        entities = [
            eid
            for eid in group.entities
            if read(eid) not in NOT_READABLE
            and (action == "lower" or not needs(action, read(eid)))
            and (group.returns != "previous" or eid in was_on)
        ]
        if step := _step(group, WOULD_RETURN[action], entities, read):
            steps.append(step)
    return steps


def leave_actions(config: Configuration, state: str) -> dict[str, tuple[str, bool]]:
    """group id → (action, False). Which real switching belongs to this change."""
    return {group.id: (group.action(state), False) for group in config.groups}


def return_actions(config: Configuration, before: str) -> dict[str, tuple[str, bool]]:
    return {
        group.id: (group.action(before), True)
        for group in config.groups
        if group.returns in ("arrival", "previous", "approach")
    }


def still_open(config: Configuration, state: str, read: Read) -> list[Step]:
    """Control after a change: which devices are not where they should be?"""
    steps = []
    for group in config.groups:
        action = group.action(state)
        if action not in SECURED_ACTIONS:
            continue
        step = _step(
            group,
            {"off": "Noch an", "close": "Noch offen", "arm": "Nicht scharf"}[action],
            [eid for eid in group.entities if needs(action, read(eid))],
            read,
        )
        if step:
            steps.append(step)
    return steps


def currently_on(config: Configuration, state: str, read: Read) -> set[str]:
    """Devices the change would switch off. Remembered for „wenn es vorher an war“."""
    return {
        eid
        for group in config.groups
        if group.action(state) == "off"
        for eid in group.entities
        if is_on(read(eid))
    }


def open_contacts(config: Configuration, read: Read) -> list[str]:
    return [eid for eid in config.openings if read(eid) in OPEN_STATES]
