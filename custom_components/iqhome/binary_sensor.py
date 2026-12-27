"""Who is there, which child sleeps, is there a guest."""

from __future__ import annotations

from typing import Any

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.util import dt as dt_util

from .const import DOMAIN, PLACE_NAMES, PRESENT, SIGNAL_UPDATE, UNKNOWN
from .entity import IQHomeEntity
from .runtime import IQHomeRuntime

# Nothing is asked for, everything comes from the runtime.
PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    runtime: IQHomeRuntime = entry.runtime_data
    known: dict[str, IQHomeBinarySensor] = {}

    @callback
    def sync() -> None:
        """Persons and children can be added, renamed and removed in the panel."""
        wanted: dict[str, tuple[type[IQHomeBinarySensor], str, str]] = {
            "guest": (GuestSensor, "", "")
        }
        for person in runtime.config.everybody():
            wanted[f"person_{person.id}"] = (PersonSensor, person.id, f"{person.name} da")
        for child in runtime.config.children:
            wanted[f"child_{child.id}"] = (ChildSensor, child.id, f"{child.name} schläft")

        registry = er.async_get(hass)
        for item in er.async_entries_for_config_entry(registry, entry.entry_id):
            key = item.unique_id.removeprefix(f"{DOMAIN}_")
            if item.domain == "binary_sensor" and key not in wanted:
                registry.async_remove(item.entity_id)
                known.pop(key, None)
        new = []
        for key, (kind, item_id, name) in wanted.items():
            if key not in known:
                known[key] = kind(runtime, key, item_id, name)
                new.append(known[key])
            else:
                known[key].rename(name)
        if new:
            async_add_entities(new)

    sync()
    entry.async_on_unload(async_dispatcher_connect(hass, SIGNAL_UPDATE, sync))


class IQHomeBinarySensor(IQHomeEntity, BinarySensorEntity):
    def __init__(self, runtime: IQHomeRuntime, key: str, item_id: str, name: str) -> None:
        super().__init__(runtime, key)
        self.item_id = item_id
        self.rename(name)

    def rename(self, name: str) -> None:
        """Without a name it has the one from the translations."""
        if name:
            self._attr_name = name

    def _memory(self, items: dict[str, Any]) -> Any:
        return items.get(self.item_id)


class PersonSensor(IQHomeBinarySensor):
    _attr_device_class = BinarySensorDeviceClass.PRESENCE
    # They change with every step. What matters is in the log of IQHome.
    _unrecorded_attributes = frozenset({"grund", "auffällig"})

    @property
    def is_on(self) -> bool | None:
        memory = self._memory(self.runtime.engine.memory.persons)
        if memory is None or memory.state == UNKNOWN:
            return None
        return memory.state == PRESENT

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        memory = self._memory(self.runtime.engine.memory.persons)
        if memory is None:
            return {}
        return {"grund": memory.why, "ort": PLACE_NAMES.get(memory.place), "auffällig": memory.odd}


class ChildSensor(IQHomeBinarySensor):
    _attr_translation_key = "child"

    @property
    def is_on(self) -> bool | None:
        memory = self._memory(self.runtime.engine.memory.children)
        return None if memory is None else memory.asleep


class GuestSensor(IQHomeBinarySensor):
    _attr_device_class = BinarySensorDeviceClass.PRESENCE
    _attr_translation_key = "guest"

    @property
    def is_on(self) -> bool:
        return self.runtime.engine.memory.guest

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        memory = self.runtime.engine.memory
        until = memory.guest_until if memory.guest_manual else None
        return {
            "grund": memory.guest_why if memory.guest else "",
            "bis": dt_util.utc_from_timestamp(until) if until else None,
        }
