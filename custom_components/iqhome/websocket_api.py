"""WebSocket API for the IQHome panel."""

from __future__ import annotations

from collections.abc import Callable
from functools import wraps
from typing import Any

import voluptuous as vol
from homeassistant.components import websocket_api
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.json import json_bytes

from .const import DOMAIN, SIGNAL_UPDATE
from .journal import TOPICS
from .runtime import IQHomeRuntime
from .settings import ConflictError

Connection = websocket_api.ActiveConnection


def _find_runtime(hass: HomeAssistant) -> IQHomeRuntime | None:
    """There is only one entry. While IQHome is reloaded there is no runtime."""
    for entry in hass.config_entries.async_entries(DOMAIN):
        runtime = getattr(entry, "runtime_data", None)
        if isinstance(runtime, IQHomeRuntime) and not runtime.stopped:
            return runtime
    return None


def get_runtime(hass: HomeAssistant) -> IQHomeRuntime:
    if (runtime := _find_runtime(hass)) is None:
        raise HomeAssistantError("IQHome ist nicht geladen")
    return runtime


def register(hass: HomeAssistant) -> None:
    for handler in (ws_subscribe, ws_save_config, ws_versions, ws_button, ws_log):
        websocket_api.async_register_command(hass, handler)


def _answers_errors(func: Callable[..., Any]) -> Callable[..., Any]:
    """Send a readable message to the page instead of „Unknown error“."""

    @wraps(func)
    async def wrapper(hass: HomeAssistant, connection: Connection, msg: dict) -> None:
        try:
            await func(hass, connection, msg)
        except ConflictError as err:
            connection.send_error(msg["id"], "conflict", str(err))
        except (ValueError, HomeAssistantError) as err:
            connection.send_error(msg["id"], "iqhome_error", str(err))

    return wrapper


@websocket_api.websocket_command(
    {
        vol.Required("type"): "iqhome/subscribe",
        # After the first message only what changed. The page of version 0.4 wants everything.
        vol.Optional("changes", default=False): bool,
    }
)
@websocket_api.require_admin
@callback
def ws_subscribe(hass: HomeAssistant, connection: Connection, msg: dict) -> None:
    """Not tied to one runtime: the page stays alive when IQHome is reloaded."""
    try:
        get_runtime(hass)
    except HomeAssistantError as err:
        connection.send_error(msg["id"], "not_loaded", str(err))
        return

    # As text: some of it goes on changing in the runtime.
    sent: dict[str, bytes] = {}

    @callback
    def push() -> None:
        if (runtime := _find_runtime(hass)) is None:
            return
        state = runtime.snapshot()
        if msg["changes"]:
            texts = {key: json_bytes(value) for key, value in state.items()}
            state = {key: state[key] for key, text in texts.items() if sent.get(key) != text}
            sent.update(texts)
        connection.send_message(websocket_api.event_message(msg["id"], state))

    connection.subscriptions[msg["id"]] = async_dispatcher_connect(hass, SIGNAL_UPDATE, push)
    connection.send_result(msg["id"])
    push()


@websocket_api.websocket_command(
    {
        vol.Required("type"): "iqhome/config/save",
        vol.Required("config"): dict,
        # The settings as they were when editing began, to see what was really changed.
        vol.Optional("base"): dict,
        # Yes, replace what another window changed in the same place.
        vol.Optional("overwrite", default=False): bool,
        # Sent by the page of version 0.2.1 and before.
        vol.Optional("revision"): int,
    }
)
@websocket_api.require_admin
@websocket_api.async_response
@_answers_errors
async def ws_save_config(hass: HomeAssistant, connection: Connection, msg: dict) -> None:
    runtime = get_runtime(hass)
    if "base" not in msg:
        raise ValueError("Diese Seite ist noch die alte. Bitte neu laden und dann speichern.")
    await runtime.save_config(msg["config"], msg["base"], msg["overwrite"])
    connection.send_result(msg["id"], runtime.snapshot())


@websocket_api.websocket_command({vol.Required("type"): "iqhome/config/versions"})
@websocket_api.require_admin
@callback
def ws_versions(hass: HomeAssistant, connection: Connection, msg: dict) -> None:
    """Earlier settings, the newest first."""
    versions = get_runtime(hass).store.versions[1:]
    connection.send_result(msg["id"], {"versions": versions})


@websocket_api.websocket_command(
    {
        vol.Required("type"): "iqhome/button",
        vol.Required("button"): vol.In(
            ("good_night", "good_morning", "guest", "end_vacation", "person", "wifi")
        ),
        vol.Optional("on", default=True): bool,
        vol.Optional("person", default=""): str,
        vol.Optional("until", default=""): str,
        vol.Optional("name", default=""): str,
    }
)
@websocket_api.require_admin
@websocket_api.async_response
@_answers_errors
async def ws_button(hass: HomeAssistant, connection: Connection, msg: dict) -> None:
    runtime = get_runtime(hass)
    button = msg["button"]
    if button == "good_night":
        runtime.good_night()
    elif button == "good_morning":
        runtime.good_morning()
    elif button == "guest":
        runtime.set_guest(msg["on"], msg["until"], connection.user.name or "")
    elif button == "wifi":
        await runtime.answer_wifi(msg["name"], msg["on"])
    elif button == "person":
        runtime.correct_person(msg["person"], msg["on"])
    else:
        runtime.end_vacation()
    connection.send_result(msg["id"], runtime.snapshot())


@websocket_api.websocket_command(
    {
        vol.Required("type"): "iqhome/log",
        vol.Optional("limit", default=100): vol.All(int, vol.Range(min=1, max=500)),
        vol.Optional("before"): int,
        vol.Optional("topics"): [vol.In(TOPICS)],
    }
)
@websocket_api.require_admin
@websocket_api.async_response
@_answers_errors
async def ws_log(hass: HomeAssistant, connection: Connection, msg: dict) -> None:
    entries = get_runtime(hass).journal.latest(msg["limit"], msg.get("before"), msg.get("topics"))
    connection.send_result(msg["id"], {"entries": entries})
