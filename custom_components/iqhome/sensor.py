"""The state of the house as one sensor."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.util import dt as dt_util

from .const import AWAY, HOME, HOUSE_STATES, NIGHT, VACATION
from .entity import IQHomeEntity
from .runtime import IQHomeRuntime

ICONS = {
    HOME: "mdi:home-heart",
    AWAY: "mdi:home-export-outline",
    NIGHT: "mdi:weather-night",
    VACATION: "mdi:palm-tree",
}


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    async_add_entities([IQHomeHouseSensor(entry.runtime_data)])


class IQHomeHouseSensor(IQHomeEntity, SensorEntity):
    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = list(HOUSE_STATES)
    _attr_translation_key = "house"

    def __init__(self, runtime: IQHomeRuntime) -> None:
        super().__init__(runtime, "house")

    @property
    def native_value(self) -> str:
        return self.runtime.engine.memory.house

    @property
    def icon(self) -> str:
        return ICONS[self.runtime.engine.memory.house]

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        memory = self.runtime.engine.memory
        since: datetime | None = (
            dt_util.utc_from_timestamp(memory.house_since) if memory.house_since else None
        )
        return {
            "grund": memory.house_why,
            "seit": since,
            "kurzer_gang": memory.walk_since is not None,
            "nur_mitlesen": True,
        }
