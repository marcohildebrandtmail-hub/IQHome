"""IQLight and IQAlarm are shown, but IQHome also works without them."""

from __future__ import annotations

from types import SimpleNamespace

import pytest
from homeassistant.components import frontend
from homeassistant.config_entries import ConfigEntryState
from homeassistant.helpers import entity_registry as er

from custom_components.iqhome.companions import REPOSITORY, companion_info

from .test_runtime import MockConfigEntry


def _info(hass, domain: str) -> dict:
    return next(item for item in companion_info(hass) if item["domain"] == domain)


def test_nothing_is_installed(hass):
    for item in companion_info(hass):
        assert (item["installed"], item["loaded"]) == (False, False)
        assert (item["version"], item["new_version"], item["state"], item["path"]) == ("",) * 4
        assert item["url"] == REPOSITORY + item["name"]


def test_what_the_companion_is_doing(hass):
    entry = MockConfigEntry(domain="iqalarm")
    entry.add_to_hass(hass)
    assert _info(hass, "iqalarm")["installed"]
    assert not _info(hass, "iqalarm")["loaded"]

    entry.mock_state(hass, ConfigEntryState.LOADED)
    registry = er.async_get(hass)
    for domain, name, state in (
        ("sensor", "log", "17"),  # not what counts
        ("alarm_control_panel", "none", None),  # registered, but it has no state
        ("alarm_control_panel", "house", "armed_away"),
        ("alarm_control_panel", "shed", "disarmed"),  # the first one is enough
    ):
        item = registry.async_get_or_create(domain, "iqalarm", name, config_entry=entry)
        if state:
            hass.states.async_set(item.entity_id, state)
    info = _info(hass, "iqalarm")
    assert (info["loaded"], info["state"]) == (True, "armed_away")
    assert info["version"] == ""  # Home Assistant does not know the integration


def test_a_new_version(hass):
    page = f"{REPOSITORY}IQLight/releases/tag/v9.9.9"
    more = {"release_url": page.upper(), "latest_version": "v9.9.9"}
    hass.states.async_set("update.other", "on", {"release_url": f"{REPOSITORY}IQLightning/x"})
    hass.states.async_set("update.nothing", "on")
    hass.states.async_set("update.iqlight", "on", more)
    assert _info(hass, "iqlight")["new_version"] == ""  # not installed
    MockConfigEntry(domain="iqlight").add_to_hass(hass)
    assert _info(hass, "iqlight")["new_version"] == "v9.9.9"
    hass.states.async_set("update.iqlight", "off", more)
    assert _info(hass, "iqlight")["new_version"] == ""


@pytest.mark.parametrize(
    ("panels", "path"),
    [
        ({"map": None, "iqlight": None}, "/iqlight"),
        ({"map": None, "light": "iqlight"}, "/light"),
        ({"map": None, "iqlight-panel": None}, "/iqlight-panel"),
        ({"map": None, "my-iqlight": None}, ""),
    ],
)
def test_the_page_of_the_companion(hass, panels, path):
    hass.data[frontend.DATA_PANELS] = {
        name: SimpleNamespace(config_panel_domain=domain) for name, domain in panels.items()
    }
    assert _info(hass, "iqlight")["path"] == path


def test_live_cockpit_details_from_loaded_companions(hass):
    light_entry = MockConfigEntry(domain="iqlight")
    light_entry.add_to_hass(hass)
    light_entry.mock_state(hass, ConfigEntryState.LOADED)
    light_entry.runtime_data = SimpleNamespace(
        stopped=False,
        snapshot=lambda: {
            "enabled": True,
            "can_activate": True,
            "active_profile_id": "normal",
            "active_profile_name": "Natürliches Licht",
            "profiles": [
                {
                    "id": "normal",
                    "name": "Natürliches Licht",
                    "icon": "mdi:sun",
                    "color": "#3b82f6",
                }
            ],
            "rooms": [{"id": "kitchen", "name": "Küche"}, {"id": "hall", "name": "Flur"}],
            "room_status": {
                "kitchen": {
                    "groups": [
                        {
                            "lights": ["light.k"],
                            "lights_on": ["light.k"],
                            "base_lights": [],
                            "source": "switch",
                        }
                    ]
                },
                "hall": {
                    "groups": [
                        {
                            "lights": ["light.h"],
                            "lights_on": ["light.h"],
                            "base_lights": ["light.h"],
                            "source": "base",
                        }
                    ]
                },
            },
        },
    )

    alarm_entry = MockConfigEntry(domain="iqalarm")
    alarm_entry.add_to_hass(hass)
    alarm_entry.mock_state(hass, ConfigEntryState.LOADED)
    alarm_entry.runtime_data = SimpleNamespace(
        stopped=False,
        snapshot=lambda: {
            "pin_required": True,
            "information": [{"room_id": "kitchen"}],
            "status": {
                "active": True,
                "profile_id": "armed_night",
                "profile_name": "Nacht",
                "level": 1,
                "stage_name": "Sicher",
            },
            "config": {
                "profiles": {"armed_night": {"name": "Nacht", "reactions_enabled": True}}
            },
        },
    )

    light = _info(hass, "iqlight")["live"]
    assert light["lights_on"] == 2
    assert light["lit_rooms"] == [
        {"id": "kitchen", "name": "Küche", "source": "switch", "motion": False, "off_at": None}
    ]
    assert light["base_rooms"] == ["Flur"]
    assert light["profiles"][0]["id"] == "normal"

    alarm = _info(hass, "iqalarm")["live"]
    assert (alarm["active"], alarm["profile_id"], alarm["pin_required"], alarm["warnings"]) == (
        True,
        "armed_night",
        True,
        1,
    )
    assert alarm["profiles"][0]["name"] == "Nacht"

