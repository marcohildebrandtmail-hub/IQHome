"""Storage of IQHome: settings, what the engine remembers, journal and comparison."""

from __future__ import annotations

import logging
from collections.abc import Callable
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryError
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .compare import Comparison
from .const import DOMAIN, STORAGE_VERSION
from .engine import Memory
from .journal import Journal
from .models import Configuration

_LOGGER = logging.getLogger(__name__)

STATE_DELAY = 5.0
# The whole file is written each time, so not more often than this.
JOURNAL_DELAY = 300.0
# The settings of today and the ones before.
KEEP_VERSIONS = 6


def _parse(data: Any) -> Configuration | None:
    """None: these are no settings."""
    if not isinstance(data, dict):
        return None
    try:
        return Configuration.from_dict(data)
    except Exception:  # noqa: BLE001 - whatever is wrong with it, it cannot be used
        _LOGGER.exception("IQHome: Einstellungen nicht lesbar")
        return None


class _Later:
    """Writes a fixed time after the first change. Later changes go along with it.

    Home Assistant alone starts to wait anew with every change. On a busy day nothing would
    be written for hours. What is still waiting at the end is written by Home Assistant.
    """

    def __init__(self, store: Store[dict[str, Any]], delay: float) -> None:
        self._store = store
        self._delay = delay
        self._waiting = False

    def save(self, data: Callable[[], dict[str, Any]]) -> None:
        if self._waiting:
            return

        def write() -> dict[str, Any]:
            self._waiting = False
            return data()

        self._waiting = True
        self._store.async_delay_save(write, self._delay)

    async def save_now(self, data: dict[str, Any]) -> None:
        self._waiting = False
        await self._store.async_save(data)


class IQHomeStore:
    def __init__(self, hass: HomeAssistant) -> None:
        def make(name: str) -> Store[dict[str, Any]]:
            return Store(hass, STORAGE_VERSION, f"{DOMAIN}.{name}", private=True)

        self._config = make("configuration")
        self._state = make("state")
        self._journal = make("journal")
        self._versions = make("versions")
        self._state_later = _Later(self._state, STATE_DELAY)
        self._journal_later = _Later(self._journal, JOURNAL_DELAY)
        # [{"saved_at", "config"}], the newest first. It is a copy of the settings of today.
        self.versions: list[dict[str, Any]] = []
        # Why the settings had to be taken from that copy.
        self.restored = ""

    async def async_load(self) -> tuple[Configuration, Memory, Journal, Comparison]:
        config = await self._load_config()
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

    async def _load_config(self) -> Configuration:
        """Home Assistant gives None for a damaged file, just like on the very first start."""
        try:
            versions = (await self._versions.async_load() or {}).get("versions")
        except Exception:  # noqa: BLE001 - without the copy everything else still works
            _LOGGER.exception("IQHome: Sicherung der Einstellungen nicht lesbar")
            versions = None
        self.versions = [
            item
            for item in (versions if isinstance(versions, list) else [])
            if isinstance(item, dict) and _parse(item.get("config")) is not None
        ]
        if (config := _parse(await self._config.async_load())) is not None:
            if not self.versions:
                await self._keep(config)
            return config
        if self.versions:
            self.restored = "Die Datei mit den Einstellungen war beschädigt"
            _LOGGER.warning("IQHome: %s, nehme die Sicherung", self.restored)
            config = Configuration.from_dict(self.versions[0]["config"])
            await self._config.async_save(config.to_dict())
            return config
        if await self._remembers_persons():
            raise ConfigEntryError(
                "Die Einstellungen von IQHome sind nicht lesbar. Bitte eine Sicherung von Home "
                "Assistant einspielen, oder IQHome entfernen und neu hinzufügen."
            )
        return Configuration()

    async def _remembers_persons(self) -> bool:
        """Then there were settings. Starting without them would also forget these persons."""
        try:
            data: Any = await self._state.async_load()
            return bool(data["memory"]["persons"])
        except Exception:  # noqa: BLE001 - then nobody knows, and it starts new as well
            return False

    async def _keep(self, config: Configuration) -> None:
        now = {"saved_at": dt_util.utcnow().timestamp(), "config": config.to_dict()}
        before = [item for item in self.versions if item["config"] != now["config"]]
        self.versions = [now, *before][:KEEP_VERSIONS]
        await self._versions.async_save({"versions": self.versions})

    async def async_save_config(self, config: Configuration) -> None:
        await self._config.async_save(config.to_dict())
        await self._keep(config)

    def save_state(self, data: Callable[[], dict[str, Any]]) -> None:
        self._state_later.save(data)

    def save_journal(self, data: Callable[[], dict[str, Any]]) -> None:
        self._journal_later.save(data)

    async def async_flush(self, state: dict[str, Any], journal: dict[str, Any]) -> None:
        await self._state_later.save_now(state)
        await self._journal_later.save_now(journal)

    async def async_remove(self) -> None:
        for store in (self._config, self._versions, self._state, self._journal):
            await store.async_remove()
