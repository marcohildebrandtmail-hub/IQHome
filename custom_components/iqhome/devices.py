"""Watches what the automations of today really switch. Only listens.

Two things come out of it: for every change of the house, when each device really followed
and who switched it. And a line in the journal whenever an automation switched something.
"""

from __future__ import annotations

from collections import OrderedDict, deque
from dataclasses import dataclass, field
from typing import Any

from .const import AWAY
from .models import Configuration, DeviceGroup
from .plan import NOT_READABLE, Step, is_on, needs

# An automation often acts some minutes before IQHome, or some minutes after.
LOOK_BACK_SECONDS = 1800
LOOK_AHEAD_SECONDS = 3600
# Everything one automation switches within this time belongs together.
BUNDLE_SECONDS = 20
MAX_CONTEXTS = 300
MANY = 5
BY_HAND = "von Hand in Home Assistant"
ELSEWHERE = "Gerät, Schalter oder andere App"


@dataclass
class RealChange:
    ts: float
    entity_id: str
    before: str
    after: str
    by: str


@dataclass
class Bundle:
    by: str
    start: float
    changes: list[RealChange] = field(default_factory=list)


def fulfils(step_action: str, back: bool, before: str, after: str) -> bool:
    """Did this change do what the step wanted?"""
    if step_action not in ("off", "close", "arm", "start") or after in NOT_READABLE:
        return False
    return needs(step_action, before) != needs(step_action, after) and (
        needs(step_action, after) == back
    )


class DeviceWatch:
    def __init__(self) -> None:
        self._sources: OrderedDict[str, str] = OrderedDict()
        self._recent: deque[RealChange] = deque(maxlen=2000)
        self._bundles: list[Bundle] = []
        # Steps that wait for the real devices: (until, devices of a record).
        self._waiting: list[tuple[float, list[dict[str, Any]]]] = []

    # ------------------------------------------------------------------ sources
    def automation_started(self, context_id: str, name: str) -> None:
        """The first name counts: an automation starts a script, not the other way round."""
        if context_id not in self._sources:
            self._sources[context_id] = name
            while len(self._sources) > MAX_CONTEXTS:
                self._sources.popitem(last=False)

    def source_of(self, context: Any) -> str:
        for context_id in (context.id, context.parent_id):
            if context_id in self._sources:
                return self._sources[context_id]
        return BY_HAND if context.user_id else ELSEWHERE

    # ------------------------------------------------------------------ changes
    def changed(self, ts: float, entity_id: str, before: str, after: str, context: Any) -> bool:
        """A device changed. True when a waiting step was completed by it."""
        if before in NOT_READABLE or after in NOT_READABLE or before == after:
            return False
        change = RealChange(ts, entity_id, before, after, self.source_of(context))
        self._recent.append(change)
        bundle = next(
            (b for b in self._bundles if b.by == change.by and ts - b.start <= BUNDLE_SECONDS),
            None,
        )
        if bundle is None:
            bundle = Bundle(change.by, ts)
            self._bundles.append(bundle)
        bundle.changes.append(change)
        return self._complete(change)

    def _complete(self, change: RealChange) -> bool:
        done = False
        self._waiting = [item for item in self._waiting if item[0] >= change.ts]
        for _, groups in self._waiting:
            for group in groups:
                for item in group["items"]:
                    if (
                        item["id"] == change.entity_id
                        and item["ts"] is None
                        and fulfils(group["action"], group["back"], change.before, change.after)
                    ):
                        item["ts"], item["by"] = change.ts, change.by
                        done = True
        return done

    # ------------------------------------------------------------ house changes
    def expect(
        self, config: Configuration, steps: list[Step], plan: dict[str, tuple[str, bool]], ts: float
    ) -> list[dict[str, Any]]:
        """What the devices should do now. `plan`: group id → (action, back).

        Devices the automations already switched in the last half hour are part of it.
        """
        wanted = {step.group_id: step for step in steps}
        out = []
        for group in config.groups:
            action, back = plan.get(group.id, ("", False))
            if action not in ("off", "close", "arm", "start"):
                continue
            step = wanted.get(group.id)
            items: dict[str, dict[str, Any]] = {
                eid: {"id": eid, "ts": None, "by": ""} for eid in (step.entities if step else [])
            }
            for change in self._recent:
                if (
                    change.entity_id in group.entities
                    and change.entity_id not in items
                    and ts - change.ts <= LOOK_BACK_SECONDS
                    and fulfils(action, back, change.before, change.after)
                ):
                    items[change.entity_id] = {
                        "id": change.entity_id, "ts": change.ts, "by": change.by,
                    }
            if items:
                out.append({
                    "group": group.name, "group_id": group.id, "action": action, "back": back,
                    "items": list(items.values()),
                })
        if out:
            self._waiting.append((ts + LOOK_AHEAD_SECONDS, out))
        return out

    def stop_waiting(self) -> None:
        """The house changed again: later switching belongs to the new state."""
        self._waiting.clear()

    # ------------------------------------------------------------------ journal
    def finished(self, config: Configuration, ts: float) -> list[tuple[Bundle, list[dict]]]:
        """Bundles that are complete, sorted into the device groups."""
        ready = [b for b in self._bundles if ts - b.start > BUNDLE_SECONDS]
        self._bundles = [b for b in self._bundles if b not in ready]
        out = []
        for bundle in ready:
            groups = [
                item for group in config.groups if (item := _in_group(group, bundle)) is not None
            ]
            if bundle.by == ELSEWHERE:  # somebody uses a device. Only doors and alarm matter.
                groups = [item for item in groups if item["secure"]]
            if groups:
                out.append((bundle, groups))
        return out


def _in_group(group: DeviceGroup, bundle: Bundle) -> dict[str, Any] | None:
    if set(group.actions.values()) <= {"never"}:
        return None
    latest = {
        c.entity_id: c
        for c in bundle.changes
        if c.entity_id in group.entities and is_on(c.before) != is_on(c.after)
    }
    # Light goes on and off with every motion. Only a whole house going dark is worth a line.
    if not latest or (group.returns == "motion" and len(latest) < MANY):
        return None
    secure = group.action(AWAY)
    return {
        "group": group.name,
        "group_id": group.id,
        "on": [eid for eid, c in latest.items() if is_on(c.after)],
        "off": [eid for eid, c in latest.items() if not is_on(c.after)],
        "words": ["auf", "zu"] if secure == "close" else ["an", "aus"],
        "secure": secure in ("close", "arm"),
    }
