"""IQHome: knows who is there and which state the house is in.

Version 0.x only reads along. It shows and logs what it would do, and switches nothing.
"""

from __future__ import annotations

from datetime import date
from pathlib import Path

import voluptuous as vol
from homeassistant.auth.models import User
from homeassistant.auth.permissions.const import POLICY_CONTROL
from homeassistant.components import frontend, panel_custom
from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, ServiceCall, callback
from homeassistant.exceptions import (
    HomeAssistantError,
    ServiceValidationError,
    Unauthorized,
    UnknownUser,
)
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import entity_registry as er

from .const import DOMAIN, NAME, PANEL_WEBCOMPONENT, PLATFORMS, VERSION
from .runtime import IQHomeRuntime
from .store import IQHomeStore
from .websocket_api import get_runtime, register

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)
STATIC_URL = f"/{DOMAIN}_static"


async def async_setup(hass: HomeAssistant, config: dict) -> bool:
    hass.data.setdefault(DOMAIN, {})
    await hass.http.async_register_static_paths(
        [StaticPathConfig(STATIC_URL, str(Path(__file__).parent / "frontend"), False)]
    )
    register(hass)
    _register_services(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    runtime = IQHomeRuntime(hass, entry)
    await runtime.start()
    entry.runtime_data = runtime
    hass.data[DOMAIN]["runtime"] = runtime
    panel_registered = False
    try:
        await panel_custom.async_register_panel(
            hass,
            frontend_url_path=DOMAIN,
            webcomponent_name=PANEL_WEBCOMPONENT,
            sidebar_title=NAME,
            sidebar_icon="mdi:home-heart",
            module_url=f"{STATIC_URL}/iqhome-panel.js?v={VERSION}",
            require_admin=True,
            config_panel_domain=DOMAIN,
        )
        panel_registered = True
        await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    except Exception:
        if panel_registered:
            frontend.async_remove_panel(hass, DOMAIN)
        await runtime.stop()
        hass.data[DOMAIN].pop("runtime", None)
        raise
    runtime.publish()
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    if not await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        return False
    await entry.runtime_data.stop()
    frontend.async_remove_panel(hass, DOMAIN)
    hass.data[DOMAIN].pop("runtime", None)
    return True


async def async_remove_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    await IQHomeStore(hass).async_remove()


@callback
def _register_services(hass: HomeAssistant) -> None:
    """The buttons of the start page, usable in automations and dashboards.

    They only change what IQHome thinks. No device is switched. Whoever may control the state
    of the house may use them: the household, but nobody who only may read. Automations have
    no user and may, too.
    """

    async def caller(call: ServiceCall) -> User | None:
        if (user_id := call.context.user_id) is None:
            return None
        if (user := await hass.auth.async_get_user(user_id)) is None:
            raise UnknownUser(context=call.context)
        house = er.async_get(hass).async_get_entity_id("sensor", DOMAIN, f"{DOMAIN}_house")
        may = user.permissions
        if not (
            may.check_entity(house, POLICY_CONTROL)
            if house
            else may.access_all_entities(POLICY_CONTROL)
        ):
            raise Unauthorized(context=call.context, entity_id=house, permission=POLICY_CONTROL)
        return user

    async def handle(call: ServiceCall) -> None:
        user = await caller(call)
        until: date | None = call.data.get("until")
        day = until.isoformat() if until else ""
        try:
            runtime = get_runtime(hass)
            if call.service == "good_night":
                runtime.good_night()
            elif call.service == "good_morning":
                runtime.good_morning()
            elif call.service == "set_guest":
                by = user.name if user and user.name else "eine Automatisierung"
                runtime.set_guest(call.data["present"], day, by)
            else:
                runtime.end_vacation()
        except (ValueError, HomeAssistantError) as err:
            raise ServiceValidationError(str(err)) from err

    empty = vol.Schema({})
    for name in ("good_night", "good_morning", "end_vacation"):
        hass.services.async_register(DOMAIN, name, handle, schema=empty)
    hass.services.async_register(
        DOMAIN,
        "set_guest",
        handle,
        schema=vol.Schema({vol.Required("present"): cv.boolean, vol.Optional("until"): cv.date}),
    )
