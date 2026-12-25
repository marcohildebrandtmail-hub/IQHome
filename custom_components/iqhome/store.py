"""Storage of IQHome: settings, what the engine remembers, journal and comparison."""

from __future__ import annotations

import logging
from collections.abc import Callable
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import Store

from .compare import Comparison
from .const import DOMAIN, STORAGE_VERSION
from .engine import Memory
from .journal import Journal
from .models import Configuration

_LOGGER = logging.getLogger(__name__)

STATE_DELAY = 15.0
JOURNAL_DELAY = 60.0


class IQHomeStore:
    def __init__(self, hass: HomeAssistant) -> None:
        def make(name: str) -> Store[dict[str, Any]]:
            return Store(hass, STORAGE_VERSION, f"{DOMAIN}.{name}", private=True)

        self._config = make("configuration")
        self._state = make("state")
        self._journal = make("journal")

    async def async_load(self) -> tuple[Configuration, Memory, Journal, Comparison]:
        # Without the settings IQHome must not start: an empty default would be saved later.
        config = Configuration.from_dict(await self._config.async_load())
        journal = Journal()
        memory, comparison = Memory(), Comparison()
        try:
            state = await self._state.async_load() or {}
            memory = Memory.from_dict(state.get("memory"))
        except Exception:  # noqa: BLE001 - IQHome finds the right state again by itself
            _LOGGER.exception("IQHome: gemerkter Stand nicht lesbar, beginne neu")
        try:
            saved = await self._journal.async_load() or {}
            journal.load(saved.get("entries"))
            comparison = Comparison.from_dict(saved.get("comparison"))
        except Exception:  # noqa: BLE001 - an unreadable log must never stop IQHome
            _LOGGER.exception("IQHome: Protokoll nicht lesbar, beginne neu")
        return config, memory, journal, comparison

    async def async_save_config(self, config: Configuration) -> None:
        await self._config.async_save(config.to_dict())

    def save_state(self, data: Callable[[], dict[str, Any]]) -> None:
        self._state.async_delay_save(data, STATE_DELAY)

    def save_journal(self, data: Callable[[], dict[str, Any]]) -> None:
        self._journal.async_delay_save(data, JOURNAL_DELAY)

    async def async_flush(self, state: dict[str, Any], journal: dict[str, Any]) -> None:
        await self._state.async_save(state)
        await self._journal.async_save(journal)

    async def async_remove(self) -> None:
        for store in (self._config, self._state, self._journal):
            await store.async_remove()
