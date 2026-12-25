"""Connects the engine to Home Assistant.

IQHome 0.x only reads along. This file listens, remembers and reports. It must never
call a service: a test makes sure of that.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import timedelta
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EVENT_HOMEASSISTANT_STOP
from homeassistant.core import CALLBACK_TYPE, Event, HomeAssistant, callback
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.event import (
    async_call_later,
    async_track_state_change_event,
    async_track_time_interval,
)
from homeassistant.helpers.start import async_at_started
from homeassistant.util import dt as dt_util

from . import engine as brain
from . import plan
from .companions import companion_info
from .const import AWAY, HOME, HOUSE_STATE_NAMES, NIGHT, SIGNAL_UPDATE, VACATION, VERSION
from .models import Configuration
from .signals import build_signals, read_old_state
from .store import IQHomeStore

TICK = timedelta(minutes=1)
CHECK_AFTER_SECONDS = 120
STILL_MOVING_SECONDS = 120


class IQHomeRuntime:
    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self.hass = hass
        self.entry = entry
        self.store = IQHomeStore(hass)
        self.config = Configuration()
        self.engine = brain.Engine(self.config)
        self.ready = False
        self.stopped = False
        self.revision = 0
        self.old_state: str | None = None
        self._unsub_states: CALLBACK_TYPE | None = None
        self._unsub_check: CALLBACK_TYPE | None = None
        self._unsubs: list[CALLBACK_TYPE] = []
        self._shown: Any = None
        self._saved_state: dict[str, Any] | None = None

    # ---------------------------------------------------------------- lifecycle
    async def start(self) -> None:
        self.config, memory, self.journal, self.comparison = await self.store.async_load()
        self.engine = brain.Engine(self.config, memory)
        self._unsubs.append(async_at_started(self.hass, self._begin))

    async def _begin(self, _hass: HomeAssistant) -> None:
        """Home Assistant runs: from now on the states can be trusted."""
        if self.stopped or self.ready:
            return
        self.ready = True
        self._watch()
        self._unsubs += [
            async_track_time_interval(self.hass, self._tick, TICK),
            self.hass.bus.async_listen(EVENT_HOMEASSISTANT_STOP, self._before_stop),
        ]
        self._log("system", "IQHome liest mit", f"Version {VERSION}")
        self.evaluate()
        self.publish()

    async def stop(self) -> None:
        if self.stopped:
            return
        self.stopped = True
        for unsub in (*self._unsubs, self._unsub_states, self._unsub_check):
            if unsub is not None:
                unsub()
        self._unsubs.clear()
        self._unsub_states = self._unsub_check = None
        if self.ready:
            await self.store.async_flush(self._state_data(), self._journal_data())

    @callback
    def _before_stop(self, _event: Event) -> None:
        """The comparison counts every minute but is not written every minute."""
        self.store.save_journal(self._journal_data)

    def _watch(self) -> None:
        if self._unsub_states is not None:
            self._unsub_states()
            self._unsub_states = None
        if entities := self.config.signal_entities():
            self._unsub_states = async_track_state_change_event(
                self.hass, sorted(entities), self._changed
            )

    @callback
    def _changed(self, _event: Event) -> None:
        self.evaluate()

    @callback
    def _tick(self, _now: Any) -> None:
        self.evaluate()

    # --------------------------------------------------------------- evaluation
    def _read(self, entity_id: str) -> str | None:
        state = self.hass.states.get(entity_id)
        return None if state is None else state.state

    @callback
    def evaluate(self) -> None:
        if not self.ready or self.stopped:
            return
        now = dt_util.now()
        get = self.hass.states.get
        home = (self.hass.config.latitude, self.hass.config.longitude)
        moved_at = self.engine.memory.quiet_at
        events = self.engine.evaluate(build_signals(self.config, get, home), now)
        self._handle(events, moved_at)
        self._compare(now)
        if (state := self._state_data()) != self._saved_state:
            self._saved_state = state
            self.store.save_state(self._state_data)
        self._publish_changes()

    def _handle(self, events: list[brain.Event], moved_at: float | None = None) -> None:
        for event in events:
            data = {k: v for k, v in event.data.items() if k != "before"}
            steps: list[plan.Step] = []
            hints: list[str] = []
            if event.kind == "house":
                steps, hints = self._plan(event.data["before"], event.data["state"], moved_at)
            elif event.kind == "approach":
                steps = plan.return_plan(
                    self.config, VACATION, set(self.engine.memory.was_on), self._read, approach=True
                )
            if steps:
                data["steps"] = [step.to_dict() for step in steps]
            if hints:
                data["hints"] = hints
            self._log(event.kind, event.text, event.why, **data)

    def _plan(
        self, before: str, state: str, moved_at: float | None
    ) -> tuple[list[plan.Step], list[str]]:
        """What would happen with the devices, and what somebody should know."""
        if self._unsub_check is not None:
            self._unsub_check()
            self._unsub_check = None
        if state == HOME:
            was_on = set(self.engine.memory.was_on)
            steps = plan.return_plan(self.config, before, was_on, self._read)
            self.engine.memory.was_on = []
            return steps, []

        hints = []
        # What was already switched off in the state before still belongs to the list.
        was_on = set() if before == HOME else set(self.engine.memory.was_on)
        was_on |= plan.currently_on(self.config, state, self._read)
        self.engine.memory.was_on = sorted(was_on)
        if before in (HOME, NIGHT):
            if contacts := plan.open_contacts(self.config, self._read):
                hints.append(f"Offen: {', '.join(self.name_of(eid) for eid in contacts)}")
        if (
            state == AWAY
            and before in (HOME, NIGHT)
            and moved_at is not None
            and dt_util.now().timestamp() - moved_at < STILL_MOVING_SECONDS
        ):
            hints.append("Drinnen war gerade noch Bewegung. Würde fragen, ob noch jemand da ist.")
        self._unsub_check = async_call_later(
            self.hass, CHECK_AFTER_SECONDS, self._make_check(state)
        )
        return plan.leave_plan(self.config, before, state, self._read), hints

    def _make_check(self, state: str) -> Callable[[Any], None]:
        @callback
        def check(_now: Any) -> None:
            self._unsub_check = None
            if self.stopped or self.engine.memory.house != state:
                return
            steps = plan.still_open(self.config, state, self._read)
            if any(step.entities for step in steps):
                self._log(
                    "check",
                    f"Kontrolle 2 Min. nach „{HOUSE_STATE_NAMES[state]}“",
                    "Das hätte IQHome noch einmal versucht und dann gemeldet",
                    steps=[step.to_dict() for step in steps],
                )
                self.publish()

        return check

    def _compare(self, now: Any) -> None:
        old = read_old_state(self.config, self.hass.states.get)
        if old is not None and old != self.old_state:
            if self.old_state is not None:
                self._log(
                    "old", f"Bisherige Automatik: {HOUSE_STATE_NAMES[old]}", "", state=old
                )
            self.old_state = old
        memory = self.engine.memory
        if self.comparison.update(old, memory.house, memory.house_why, now):
            self.store.save_journal(self._journal_data)

    # ------------------------------------------------------------------ storage
    def _state_data(self) -> dict[str, Any]:
        return {"memory": self.engine.memory.to_dict()}

    def _journal_data(self) -> dict[str, Any]:
        return {
            "entries": list(self.journal.entries),
            "comparison": self.comparison.to_dict(),
        }

    def _log(self, kind: str, text: str, why: str = "", **data: Any) -> None:
        self.journal.add(dt_util.now().timestamp(), kind, text, why, **data)
        self.store.save_journal(self._journal_data)

    # ------------------------------------------------------------ user actions
    async def save_config(self, data: dict[str, Any], revision: int | None = None) -> None:
        if revision is not None and revision != self.revision:
            raise ValueError(
                "Die Einstellungen wurden inzwischen woanders geändert. Bitte neu laden."
            )
        config = Configuration.from_dict(data)
        await self.store.async_save_config(config)
        self.config = config
        self.revision += 1
        self.engine.set_config(config)
        if self.ready:
            self._watch()
        self.evaluate()
        self.publish()

    def _press(self, events: list[brain.Event]) -> None:
        self._handle(events)
        self.evaluate()
        self.publish()

    def good_night(self) -> None:
        self._need_ready()
        if self.engine.memory.house not in (HOME, NIGHT):
            raise ValueError("Das Haus gilt gerade als leer")
        self._press(self.engine.press_night(dt_util.now()))

    def good_morning(self) -> None:
        self._need_ready()
        self._press(self.engine.press_wake(dt_util.now()))

    def set_guest(self, guest: bool) -> None:
        self._need_ready()
        self.engine.set_guest(guest)
        self._press([])

    def set_vacation(self, on: bool, until: str = "") -> None:
        self._need_ready()
        self._press(self.engine.set_vacation(on, until, dt_util.now()))

    def _need_ready(self) -> None:
        if not self.ready:
            raise ValueError("Home Assistant startet noch")

    # ----------------------------------------------------------------- frontend
    @callback
    def publish(self) -> None:
        self._shown = self._signature()
        async_dispatcher_send(self.hass, SIGNAL_UPDATE)

    def _signature(self) -> Any:
        last = self.journal.entries[-1]["id"] if self.journal.entries else 0
        people = [(p.state, p.why) for p in self.engine.memory.persons.values()]
        return last, people, self.old_state, len(self.comparison.differences)

    def _publish_changes(self) -> None:
        """Motion sensors change all the time, but the page only needs what it shows."""
        if self._signature() != self._shown:
            self.publish()

    def name_of(self, entity_id: str) -> str:
        state = self.hass.states.get(entity_id)
        return entity_id if state is None else state.name

    def snapshot(self) -> dict[str, Any]:
        memory = self.engine.memory
        return {
            "version": VERSION,
            "ready": self.ready,
            "revision": self.revision,
            "config": self.config.to_dict(),
            "house": {
                "state": memory.house,
                "name": HOUSE_STATE_NAMES[memory.house],
                "since": memory.house_since,
                "why": memory.house_why,
                "walk_since": memory.walk_since,
            },
            "old_state": self.old_state,
            "persons": [
                {
                    "id": person.id,
                    "name": person.name,
                    "state": mem.state,
                    "since": mem.since,
                    "why": mem.why,
                    "conflict": bool(mem.conflict),
                }
                for person in self.config.persons
                if (mem := memory.persons.get(person.id)) is not None
            ],
            "children": [
                {"id": child.id, "name": child.name, "asleep": mem.asleep, "since": mem.since}
                for child in self.config.children
                if (mem := memory.children.get(child.id)) is not None
            ],
            "guest": {
                "on": memory.guest,
                "manual": memory.guest_manual,
                "signal": memory.guest_signal,
                "since": memory.guest_since,
            },
            "vacation": {"planned": memory.vacation_manual, "until": memory.vacation_until},
            "comparison": self.comparison.summary(),
            "companions": companion_info(self.hass),
            "last_change": next(
                (entry for entry in reversed(self.journal.entries) if entry["kind"] == "house"),
                None,
            ),
        }
