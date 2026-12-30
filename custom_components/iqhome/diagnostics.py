"""A file to download when something is wrong. It must not tell who lives where."""

from __future__ import annotations

import re
from collections.abc import Iterable
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

from .const import VERSION
from .models import Person, is_entity
from .runtime import IQHomeRuntime
from .signals import Sources

MAX_ENTRIES = 300
# Never needed to find a mistake: who pressed, which automation, how things are called.
_LEFT_OUT = {
    "guest_blocked", "guest_active", "guest_by", "by", "note", "learned", "hotspots", "wifi_seen"
}
_MAC = re.compile(r"(?:[0-9a-f]{2}[:-]){5}[0-9a-f]{2}", re.IGNORECASE)
_ENTITY = re.compile(r"\b[a-z_]+\.[a-z0-9_]+\b")
_PRESSED_BY = re.compile(r"(?<=von Hand eingeschaltet) \(.*\)")
# What the engine writes about somebody. The names in old entries may be gone from the settings.
_ABOUT = re.compile(r"(.+?)(?: ist (?:da|weg|wach)| schläft|: )")
_QUOTED = re.compile(r"„([^“]*)“")
# These quoted words are from IQHome itself, everything else could be a name.
_OWN_WORDS = {
    "Abwesend", "Aufgestanden", "Besuch", "Gute Nacht", "Nacht", "Regeln", "Urlaub", "Zu Hause",
}


class Mask:
    """The same thing always gets the same number, so the file can still be understood."""

    def __init__(self, hass: HomeAssistant, runtime: IQHomeRuntime) -> None:
        config = runtime.config
        self._known: dict[str, str] = {}
        self._entities: dict[str, str] = {}
        self._name("Person", ((item.id, item.name) for item in config.persons))
        self._name("Besuch", ((item.id, item.name) for item in config.guests))
        self._name("Kind", ((item.id, item.name) for item in config.children))
        self._former_names(runtime.journal.entries)
        self._name("Auto", ((item.id, item.name, *item.bluetooth) for item in config.cars))
        self._name("Gruppe", ((item.id, item.name) for item in config.groups))
        self._name("WLAN", ((name,) for name in config.house.wifi_names))
        self._name("Handy", (tuple(item.phones) for item in config.everybody()))
        # People are also found in „Annas Auto“, everything else only as a whole word.
        people = self._pattern(self._known, "")
        zones = (zone for zone in hass.states.async_all("zone") if zone.entity_id != "zone.home")
        # What the phones are called. Somebody may simply call one „Handy“, so no parts of words.
        self._name("Handy", (self._phone_names(runtime, item) for item in config.everybody()))
        self._name("Zone", ((zone.name,) for zone in zones))
        entities = config.signal_entities().union(*(group.entities for group in config.groups))
        self._name("Entität", ((runtime.name_of(eid),) for eid in sorted(entities)))
        self._patterns = (self._pattern(self._known, r"(?!\w)"), people)

    def _name(self, kind: str, items: Iterable[tuple[str, ...]]) -> None:
        for number, names in enumerate(items, 1):
            for name in names:
                if len(name) > 1:
                    self._known.setdefault(name.casefold(), f"{kind} {number}")

    @staticmethod
    def _phone_names(runtime: IQHomeRuntime, person: Person) -> tuple[str, ...]:
        """All names of the phones of one person, also the ones that are not used right now."""
        sources = runtime.sources.get(person.id, Sources())
        phones = (phone.device for phone in sources.phones)
        return (person.device_name, *phones, *sources.names.values())

    def _former_names(self, entries: Iterable[dict[str, Any]]) -> None:
        for entry in entries:
            owner = str(entry.get("person_id") or entry.get("child_id") or "").casefold()
            about = _ABOUT.match(str(entry.get("text"))) if owner else None
            if about:
                kind = self._known.setdefault(owner, f"Früher {len(self._known) + 1}")
                self._known.setdefault(about[1].casefold(), kind)

    @staticmethod
    def _pattern(words: Iterable[str], end: str) -> re.Pattern[str]:
        """The longest first: „Anna Maria“ before „Anna“."""
        some = "|".join(re.escape(word) for word in sorted(words, key=len, reverse=True))
        return re.compile(rf"(?<!\w)(?:{some or '(?!)'}){end}", re.IGNORECASE)

    def text(self, text: str) -> str:
        if is_entity(text):
            domain = text.partition(".")[0]
            return self._entities.setdefault(text, f"{domain}.nr_{len(self._entities) + 1}")
        text = _PRESSED_BY.sub("", _MAC.sub("[Adresse]", text))
        text = _QUOTED.sub(lambda m: m[0] if m[1] in _OWN_WORDS else "„[Name]“", text)
        for pattern in self._patterns:
            text = pattern.sub(lambda m: self._known[m[0].casefold()], text)
        return _ENTITY.sub(lambda m: self.text(m[0]) if is_entity(m[0]) else m[0], text)

    def _key(self, key: str) -> str:
        """Persons are found by their id, also as "person:<id>"."""
        start, colon, end = key.rpartition(":")
        return start + colon + self._known.get(end.casefold(), end)

    def __call__(self, data: Any) -> Any:
        if isinstance(data, str):
            return self.text(data)
        if isinstance(data, dict):
            return {
                self._key(str(key)): self(value)
                for key, value in data.items()
                if key not in _LEFT_OUT
            }
        if isinstance(data, list | tuple | set):
            return [self(item) for item in data]
        return data


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: ConfigEntry
) -> dict[str, Any]:
    runtime: IQHomeRuntime = entry.runtime_data
    state = runtime.snapshot()
    memory = runtime.engine.memory
    entries = [
        # Here the reason is the name of an automation.
        {**entry, "why": ""} if entry["kind"] in ("real", "secure") else entry
        for entry in runtime.journal.entries
    ]
    mask = Mask(hass, runtime)
    return {
        "version": VERSION,
        "ready": runtime.ready,
        **mask({key: state[key] for key in ("house", "guest", "persons", "guests", "children")}),
        "old_states": mask(state["old_states"]),
        "config": mask(state["config"]),
        "memory": mask(memory.to_dict()),
        "learned": {
            "routers": len(memory.learned.get("routers", {})),
            "hotspots": len(memory.hotspots),
            "wifi_questions": len(memory.wifi_seen),
        },
        "comparison": mask(state["comparison"]["topics"]),
        "journal_entries": len(entries),
        "journal": mask(entries[-MAX_ENTRIES:]),
    }
