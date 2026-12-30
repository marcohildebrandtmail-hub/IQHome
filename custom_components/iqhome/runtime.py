"""Connects the engine to Home Assistant.

IQHome 0.x only reads along. This file listens, remembers and reports. It must never
call a service: a test makes sure of that.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable
from datetime import datetime, timedelta
from typing import Any

from homeassistant.config_entries import SIGNAL_CONFIG_ENTRY_CHANGED, ConfigEntry
from homeassistant.const import EVENT_HOMEASSISTANT_STOP
from homeassistant.core import CALLBACK_TYPE, CoreState, Event, HomeAssistant, callback
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.dispatcher import async_dispatcher_connect, async_dispatcher_send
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
from .compare import GUEST, HOUSE, PERSON
from .const import (
    GONE,
    HOME,
    HOUSE_STATE_NAMES,
    NIGHT,
    PLACE_NAMES,
    PRESENT,
    SIGNAL_UPDATE,
    VACATION,
    VERSION,
)
from .devices import Bundle, DeviceWatch
from .models import Configuration, Person, Sign
from .phones import (
    LABELS,
    adopt_phones,
    app_phones,
    find_sources,
    network_devices,
    paired_devices,
)
from .presence import PersonSignals, evidence
from .settings import ConflictError, check, combine
from .signals import Network, Sources, any_sign, build_signals, read_old_state, unusable
from .store import IQHomeStore

_LOGGER = logging.getLogger(__name__)

TICK = timedelta(seconds=20)
CHECK_AFTER_SECONDS = 120
# A phone or the router can bring new sensors at any time.
LOOK_FOR_PHONES_SECONDS = 300
REGISTRY_QUIET_SECONDS = 5
SAVE_STATE_SECONDS = 60
# Some integrations bring their attributes a little later than the state.
UNUSABLE_SECONDS = 600
SOURCES_OF_CHANGES = ("automation_triggered", "script_started")


def _why_unusable(sign: Sign) -> str:
    what = f"Die Eigenschaft „{sign.attribute}“ fehlt oder" if sign.attribute else "Der Zustand"
    return f"{what} passt nicht zur Bedingung. Bitte unter „Regeln“ ansehen"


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
        self._saving = asyncio.Lock()
        # What the existing automations think: topic → state.
        self.old_states: dict[str, str] = {}
        self.sources: dict[str, Sources] = {}
        self.devices = DeviceWatch()
        self.signals = brain.Signals()
        self._unsub_states: CALLBACK_TYPE | None = None
        self._unsub_devices: CALLBACK_TYPE | None = None
        self._unsub_check: CALLBACK_TYPE | None = None
        self._unsub_look: CALLBACK_TYPE | None = None
        self._unsubs: list[CALLBACK_TYPE] = []
        self._shown: Any = None
        self._shown_evidence: dict[str, list[dict[str, object]]] = {}
        self._shown_companions: list[dict[str, Any]] = []
        self._saved_state: dict[str, Any] | None = None
        self._saved_at = 0.0
        self._looked_at = 0.0
        # Positions up to here were only restored by the start of Home Assistant.
        self._restored_until = 0.0
        # Signs that cannot be used: since when, 0 = already written down.
        self._unusable: dict[tuple[str, ...], float] = {}
        # What the devices should do after the last change of the house.
        self._expected: list[dict[str, Any]] = []

    # ---------------------------------------------------------------- lifecycle
    async def start(self) -> None:
        self.config, memory, self.journal, self.comparison = await self.store.async_load()
        await self._names_to_settings(memory)
        await self._sensors_to_phones()
        self.engine = brain.Engine(self.config, memory)
        if self.hass.state is not CoreState.running:
            self._restored_until = float("inf")
        self._unsubs.append(async_at_started(self.hass, self._begin))

    async def _names_to_settings(self, memory: brain.Memory) -> None:
        names = self.config.house.wifi_names
        learned = memory.take_learned_names(dt_util.utcnow().timestamp())
        if new := [name for name in learned if name not in names]:
            names += new
            await self.store.async_save_config(self.config)
            self._log(
                "system",
                "Gelernte WLAN-Namen stehen jetzt unter „Regeln“",
                "Bitte einmal ansehen, ob alle euch gehören",
            )

    async def _sensors_to_phones(self) -> None:
        if names := adopt_phones(self.hass, self.config):
            await self.store.async_save_config(self.config)
            self._log(
                "system",
                "Handys sind jetzt als Ganzes zugeordnet, nicht mehr als einzelne Sensoren",
                brain.join_names(names),
            )

    async def _begin(self, _hass: HomeAssistant) -> None:
        """Home Assistant runs: from now on the states can be trusted."""
        if self.stopped or self.ready:
            return
        self.ready = True
        if self._restored_until:
            self._restored_until = dt_util.utcnow().timestamp()
        self._look_for_phones()
        self._watch()
        self._unsubs += [
            async_track_time_interval(self.hass, self._tick, TICK),
            *(self.hass.bus.async_listen(name, self._source) for name in SOURCES_OF_CHANGES),
            self.hass.bus.async_listen(er.EVENT_ENTITY_REGISTRY_UPDATED, self._registry_changed),
            self.hass.bus.async_listen(dr.EVENT_DEVICE_REGISTRY_UPDATED, self._registry_changed),
            self.hass.bus.async_listen(EVENT_HOMEASSISTANT_STOP, self._before_stop),
            async_dispatcher_connect(self.hass, "iqlight_update", self._companion_changed),
            async_dispatcher_connect(self.hass, "iqalarm_update", self._companion_changed),
            async_dispatcher_connect(
                self.hass, SIGNAL_CONFIG_ENTRY_CHANGED, self._companion_entry_changed
            ),
        ]
        self._log("system", "IQHome liest mit", f"Version {VERSION}")
        if self.store.restored:
            self._log("system", "Einstellungen aus der Sicherung geladen", self.store.restored)
        self.evaluate()
        self.publish()

    async def stop(self) -> None:
        if self.stopped:
            return
        self.stopped = True
        for unsub in (
            *self._unsubs,
            self._unsub_states,
            self._unsub_devices,
            self._unsub_check,
            self._unsub_look,
        ):
            if unsub is not None:
                unsub()
        self._unsubs.clear()
        self._unsub_states = self._unsub_devices = self._unsub_check = self._unsub_look = None
        if self.ready:
            await self.store.async_flush(self._state_data(), self._journal_data())

    @callback
    def _before_stop(self, _event: Event[Any]) -> None:
        """Not everything is written at once: the last motion, the minutes of the comparison."""
        self.store.save_state(self._state_data)
        self.store.save_journal(self._journal_data)

    def _watch(self) -> None:
        for unsub in (self._unsub_states, self._unsub_devices):
            if unsub is not None:
                unsub()
        self._unsub_states = self._unsub_devices = None
        entities = self.config.signal_entities()
        entities.update(*(item.entities() for item in self.sources.values()))
        if entities:
            self._unsub_states = async_track_state_change_event(
                self.hass, sorted(entities), self._changed
            )
        devices = {eid for group in self.config.groups for eid in group.entities}
        if devices:
            self._unsub_devices = async_track_state_change_event(
                self.hass, sorted(devices), self._device_changed
            )

    @callback
    def _look_for_phones(self) -> bool:
        """Which sensors belong to whom. True when something is new."""
        self._looked_at = dt_util.now().timestamp()
        sources = find_sources(self.hass, self.config)
        if sources == self.sources:
            return False
        self.sources = sources
        return True

    @callback
    def _registry_changed(self, _event: Event[Any]) -> None:
        """Many changes come at once, for example when an integration is loaded."""
        if self._unsub_look is not None:
            return

        @callback
        def look(_now: Any) -> None:
            self._unsub_look = None
            if self.stopped or not self._look_for_phones():
                return
            self._watch()
            self.evaluate()
            self.publish()

        self._unsub_look = async_call_later(self.hass, REGISTRY_QUIET_SECONDS, look)

    @callback
    def _changed(self, _event: Event[Any]) -> None:
        self.evaluate()

    @callback
    def _tick(self, _now: Any) -> None:
        now = dt_util.now().timestamp()
        if now - self._looked_at >= LOOK_FOR_PHONES_SECONDS and self._look_for_phones():
            self._watch()
        self._log_real_changes(now)
        self._look_at_signs(now)
        self.evaluate()

    def _look_at_signs(self, ts: float) -> None:
        """A condition that can never be true or false would stay unnoticed. Say it once."""
        for sign in self.config.signs():
            state = self.hass.states.get(sign.entity_id)
            key = (sign.entity_id, sign.attribute, sign.test, sign.value)
            if state is None or not unusable(sign, state):
                if self._unusable.get(key):
                    del self._unusable[key]
                continue
            since = self._unusable.setdefault(key, ts)
            if since and ts - since >= UNUSABLE_SECONDS:
                self._unusable[key] = 0.0
                self._log("system", f"{state.name}: Zeichen nicht lesbar", _why_unusable(sign))
                self.publish()

    # ------------------------------------------------------ what really happens
    @callback
    def _source(self, event: Event[Any]) -> None:
        name = event.data.get("name") or event.data.get("entity_id") or "Automatisierung"
        self.devices.automation_started(event.context.id, str(name))

    @callback
    def _device_changed(self, event: Event[Any]) -> None:
        before, after = event.data["old_state"], event.data["new_state"]
        if before is None or after is None or self.stopped:
            return
        if self.devices.changed(
            after.last_changed.timestamp(), after.entity_id, before.state, after.state,
            event.context,
        ):
            self.store.save_journal(self._journal_data)

    def _log_real_changes(self, ts: float) -> None:
        for bundle, groups in self.devices.finished(self.config, ts):
            for kind in ("secure", "real"):
                if items := [item for item in groups if item["secure"] == (kind == "secure")]:
                    self._log_bundle(kind, bundle, items)

    def _log_bundle(self, kind: str, bundle: Bundle, items: list[dict[str, Any]]) -> None:
        parts = [
            f"{item['group']} {word} ({len(item[side])})"
            for item in items
            for side, word in zip(("on", "off"), item["words"], strict=True)
            if item[side]
        ]
        self.journal.add(bundle.start, kind, ", ".join(parts), bundle.by, groups=items)
        self.store.save_journal(self._journal_data)

    # --------------------------------------------------------------- evaluation
    def _read(self, entity_id: str) -> str | None:
        state = self.hass.states.get(entity_id)
        return None if state is None else state.state

    @callback
    def evaluate(self) -> None:
        if not self.ready or self.stopped:
            return
        now = dt_util.now()
        self.signals = self._read_signals(now.timestamp())
        self._handle(self.engine.evaluate(self.signals, now))
        self._compare(now)
        self._save_state(now.timestamp())
        self._publish_changes()

    def _read_signals(self, ts: float) -> brain.Signals:
        network = Network(
            names=set(self.config.house.wifi_names),
            routers=self.engine.known_routers(),
            foreign=set(self.engine.memory.hotspots),
        )
        home = (self.hass.config.latitude, self.hass.config.longitude)
        get = self.hass.states.get
        zones = self.hass.states.async_all("zone")
        signals = build_signals(self.config, self.sources, get, home, network, ts, zones)
        for seen in signals.persons.values():
            if seen.position_at is not None and seen.position_at <= self._restored_until:
                seen.position_at = None  # looks new, but nobody knows how old it is
        return signals

    def _save_state(self, ts: float) -> None:
        """Motion changes the memory all the time. What matters is saved at once."""
        state = self._state_data()
        if state == self._saved_state:
            return
        if ts - self._saved_at >= SAVE_STATE_SECONDS or self._signature() != self._shown:
            self._saved_state, self._saved_at = state, ts
            self.store.save_state(self._state_data)

    def _handle(self, events: list[brain.Event]) -> None:
        for event in events:
            data = {k: v for k, v in event.data.items() if k != "before"}
            steps: list[plan.Step] = []
            hints: list[str] = []
            if event.kind == "house":
                before, state = event.data["before"], event.data["state"]
                steps, hints = self._plan(before, state)
                wanted = (
                    plan.return_actions(self.config, before)
                    if state == HOME
                    else plan.leave_actions(self.config, state)
                )
                self.devices.stop_waiting()
                self._expected = self.devices.expect(
                    self.config, steps, wanted, dt_util.now().timestamp()
                )
                data["real"] = self._expected
            elif event.kind == "approach":
                steps = plan.return_plan(
                    self.config, VACATION, set(self.engine.memory.was_on), self._read, approach=True
                )
            if steps:
                data["steps"] = [step.to_dict() for step in steps]
            if hints:
                data["hints"] = hints
            self._log(event.kind, event.text, event.why, **data)

    def _plan(self, before: str, state: str) -> tuple[list[plan.Step], list[str]]:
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

    def _topics(self) -> list[tuple[str, str, str | None, str | None, str]]:
        """(key, name, old automations, IQHome, why) for everything that can be compared."""
        memory, get = self.engine.memory, self.hass.states.get

        def there(value: bool | None) -> str | None:
            return None if value is None else (PRESENT if value else GONE)

        out: list[tuple[str, str, str | None, str | None, str]] = []
        if self.config.compare.configured:
            old = read_old_state(self.config, get)
            out.append((HOUSE, "Haus", old, memory.house, memory.house_why))
        for person in self.config.everybody():
            if person.old_signs:
                mem = memory.persons[person.id]
                state = mem.state if mem.state in (PRESENT, GONE) else None
                old = there(any_sign(person.old_signs, get))
                out.append((f"{PERSON}{person.id}", person.name, old, state, mem.why))
        if self.config.compare.guest:
            old = there(any_sign(self.config.compare.guest, get))
            why = memory.guest_why if memory.guest else ""
            out.append((GUEST, "Besuch", old, there(memory.guest), why))
        return out

    def _compare(self, now: datetime) -> None:
        topics = self._topics()
        self.comparison.keep(topic[0] for topic in topics)
        for key, name, old, new, why in topics:
            if old is not None and old != self.old_states.get(key):
                if key in self.old_states:
                    self._log_old(key, name, old)
                self.old_states[key] = old
            for record in self.comparison.update(key, old, new, why, now):
                if key == HOUSE and record.iq == now.timestamp():
                    record.devices = self._expected
                self.store.save_journal(self._journal_data)

    def _log_old(self, key: str, name: str, old: str) -> None:
        if key == HOUSE:
            self._log("old", f"Bisherige Automatik: {HOUSE_STATE_NAMES[old]}", state=old)
        else:
            topic = "guest" if key == GUEST else "persons"
            word = "da" if old == PRESENT else "weg"
            self._log("old", f"Bisherige Automatik: {name} ist {word}", topic=topic)

    # ------------------------------------------------------------------ storage
    def _state_data(self) -> dict[str, Any]:
        return {"memory": self.engine.memory.to_dict()}

    def _journal_data(self) -> dict[str, Any]:
        return {
            "entries": list(self.journal.entries),
            "comparison": self.comparison.to_dict(),
        }

    def _log(self, kind: str, text: str, why: str = "", **data: Any) -> None:
        _LOGGER.debug("%s (%s)", text, why or kind)
        self.journal.add(dt_util.now().timestamp(), kind, text, why, **data)
        self.store.save_journal(self._journal_data)

    # ------------------------------------------------------------ user actions
    async def save_config(
        self, data: dict[str, Any], base: dict[str, Any] | None = None, overwrite: bool = False
    ) -> None:
        """`base` are the settings `data` was made from: only the difference is saved."""
        async with self._saving:
            if base is not None:
                data, conflicts = combine(base, data, self.config.to_dict())
                if conflicts and not overwrite:
                    raise ConflictError(f"Inzwischen woanders geändert: {'; '.join(conflicts)}.")
            check(data)
            config = Configuration.from_dict(data)
            await self.store.async_save_config(config)
            self._use(config)

    def _use(self, config: Configuration) -> None:
        self.config = config
        self.revision += 1
        self.engine.set_config(config)
        if self.ready:
            self._look_for_phones()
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

    def set_guest(self, guest: bool, until: str = "", by: str = "") -> None:
        self._need_ready()
        self.engine.set_guest(guest, until, by, dt_util.now())
        self._press([])

    def correct_person(self, person_id: str, present: bool) -> None:
        self._need_ready()
        state = PRESENT if present else GONE
        self._press(self.engine.correct(person_id, state, self.signals, dt_util.now()))

    async def answer_wifi(self, name: str, ours: bool) -> None:
        """The answer to „Ist das euer WLAN?“."""
        self._need_ready()
        if name not in self.engine.wifi_questions():
            raise ValueError("Diese Frage ist schon beantwortet")
        if not ours:
            self.engine.decide_wifi(name)
            self._press([])
            return
        base, config = self.config.to_dict(), self.config.to_dict()
        config["house"]["wifi_names"].append(name)
        await self.save_config(config, base)

    def end_vacation(self) -> None:
        self._need_ready()
        self._press(self.engine.end_vacation(dt_util.now()))

    def _need_ready(self) -> None:
        if not self.ready:
            raise ValueError("Home Assistant startet noch")

    # ----------------------------------------------------------------- frontend
    @callback
    def _companion_entry_changed(self, _change: Any, entry: Any) -> None:
        if getattr(entry, "domain", None) in ("iqlight", "iqalarm"):
            self._companion_changed()

    @callback
    def _companion_changed(self) -> None:
        if not self.ready or self.stopped:
            return
        if companion_info(self.hass) != self._shown_companions:
            self.publish()

    @callback
    def publish(self) -> None:
        self._shown, self._shown_evidence = self._signature(), self._evidence()
        self._shown_companions = companion_info(self.hass)
        async_dispatcher_send(self.hass, SIGNAL_UPDATE)

    def _signature(self) -> Any:
        last = self.journal.entries[-1]["id"] if self.journal.entries else 0
        memory = self.engine.memory
        people = [(p.state, p.place, p.why, p.odd, p.fixed) for p in memory.persons.values()]
        guest = (memory.guest, memory.guest_manual, memory.guest_until)
        questions = self.engine.wifi_questions()
        devices = [self._device(person) for person in self.config.everybody()]
        old, records = dict(self.old_states), len(self.comparison.records)
        return last, people, devices, guest, questions, old, records

    def _publish_changes(self) -> None:
        """Motion sensors change all the time, but the page only needs what it shows."""
        if self._signature() != self._shown or self._evidence() != self._shown_evidence:
            self.publish()

    def _evidence(self) -> dict[str, list[dict[str, object]]]:
        ts = dt_util.now().timestamp()
        return {
            person.id: evidence(self.signals.persons.get(person.id, PersonSignals()), ts)
            for person in self.config.everybody()
        }

    def _device(self, person: Person) -> str:
        return self.signals.persons.get(person.id, PersonSignals()).device

    def _person(self, person: Person, signs: list[dict[str, object]]) -> dict[str, Any]:
        mem = self.engine.memory.persons[person.id]
        sources = self.sources.get(person.id, Sources())
        return {
            "id": person.id,
            "name": person.name,
            "device": self._device(person),
            "state": mem.state,
            "since": mem.since,
            "place": mem.place,
            "place_name": PLACE_NAMES.get(mem.place, ""),
            "why": mem.why,
            "odd": mem.odd,
            "fixed": bool(mem.fixed),
            "evidence": signs,
            "phones": [
                {"name": phone.name, "missing": [LABELS[item] for item in phone.missing]}
                for phone in sources.phones
            ],
            "trackers": len(sources.trackers),
        }

    def name_of(self, entity_id: str) -> str:
        state = self.hass.states.get(entity_id)
        return entity_id if state is None else state.name

    def _found(self) -> dict[str, Any]:
        """What Home Assistant offers for the settings page."""
        return {
            "phones": app_phones(self.hass),
            "network": network_devices(self.hass),
            "bluetooth": paired_devices(self.hass, self.sources),
            "wifi_questions": self.engine.wifi_questions(),
            "routers": len(self.engine.known_routers() - set(self.config.house.router_ids)),
        }

    def snapshot(self) -> dict[str, Any]:
        memory = self.engine.memory
        signs = self._evidence()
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
            "old_states": self.old_states,
            "persons": [self._person(person, signs[person.id]) for person in self.config.persons],
            "guests": [self._person(person, signs[person.id]) for person in self.config.guests],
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
                "why": memory.guest_why if memory.guest else "",
                "until": memory.guest_until,
            },
            "comparison": self.comparison.summary(),
            "found": self._found(),
            "companions": companion_info(self.hass),
            "last_change": next(
                (entry for entry in reversed(self.journal.entries) if entry["kind"] == "house"),
                None,
            ),
        }
