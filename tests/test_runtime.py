"""IQHome inside a real Home Assistant."""

from __future__ import annotations

from datetime import timedelta

import pytest
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import EVENT_CALL_SERVICE, EVENT_HOMEASSISTANT_STOP
from homeassistant.core import CoreState
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import entity_registry as er
from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
)

from custom_components.iqhome.const import DOMAIN, VERSION

SETTINGS = {
    "persons": [
        {
            "id": person,
            "name": person.capitalize(),
            "wifi_entity": f"sensor.{person}_wifi",
            "wifi_names": ["Heimnetz"],
            "location_entity": f"sensor.{person}_weit",
        }
        for person in ("anna", "ben")
    ],
    "children": [{"id": "kim", "name": "Kim", "signs": [{"entity_id": "switch.kim"}]}],
    "guest_signs": [{"entity_id": "input_boolean.besuch"}],
    "openings": ["binary_sensor.fenster"],
    "night": {
        "bed_sensors": ["binary_sensor.bett"],
        "quiet_sensors": ["binary_sensor.wohnzimmer"],
        "wake_sensors": ["binary_sensor.treppe"],
    },
    "compare": {"away": [{"entity_id": "input_boolean.da", "test": "off"}]},
    "groups": [
        {
            "id": "light",
            "name": "Licht",
            "entities": ["light.decke", "light.lampe"],
            "actions": {"abwesend": "off", "nacht": "off", "urlaub": "off"},
            "returns": "previous",
        }
    ],
}


def at_home(hass, person: str, home: bool = True) -> None:
    hass.states.async_set(f"sensor.{person}_wifi", "Heimnetz" if home else "<not connected>")
    hass.states.async_set(
        f"sensor.{person}_weit", "0" if home else "12.5", {"unit_of_measurement": "km"}
    )


@pytest.fixture
async def world(hass):
    """The home without IQHome."""
    await hass.config.async_set_time_zone("Europe/Berlin")
    for person in ("anna", "ben"):
        at_home(hass, person)
    for entity_id in ("bett", "wohnzimmer", "treppe", "fenster"):
        hass.states.async_set(f"binary_sensor.{entity_id}", "off")
    hass.states.async_set("binary_sensor.fenster", "on", {"friendly_name": "Küchenfenster"})
    hass.states.async_set("input_boolean.besuch", "off")
    hass.states.async_set("input_boolean.da", "on")
    hass.states.async_set("switch.kim", "off")
    hass.states.async_set("light.decke", "on")
    hass.states.async_set("light.lampe", "off")
    assert await async_setup_component(hass, "homeassistant", {})
    return hass


@pytest.fixture
async def entry(world):
    entry = MockConfigEntry(domain=DOMAIN, title="IQHome")
    entry.add_to_hass(world)
    assert await world.config_entries.async_setup(entry.entry_id)
    await world.async_block_till_done()
    await entry.runtime_data.save_config(SETTINGS)
    await world.async_block_till_done()
    return entry


@pytest.fixture
def clock(hass, freezer):
    """Let time pass, minute by minute."""
    freezer.move_to("2026-01-10 12:00:00+01:00")

    async def run(minutes: float) -> None:
        for _ in range(int(minutes)):
            freezer.tick(timedelta(minutes=1))
            async_fire_time_changed(hass, dt_util.utcnow())
            await hass.async_block_till_done()

    return run


def texts(entry, kind: str) -> list[str]:
    return [e["text"] for e in entry.runtime_data.journal.entries if e["kind"] == kind]


async def test_setup_flow(hass):
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
    assert result["type"] == "form"
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    await hass.async_block_till_done()
    assert result["type"] == "create_entry"
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
    assert result["reason"] == "single_instance_allowed"


async def test_entities(clock, world, entry):
    assert world.states.get("sensor.iqhome_haus").state == "zu_hause"
    assert world.states.get("sensor.iqhome_haus").attributes["nur_mitlesen"] is True
    assert world.states.get("binary_sensor.iqhome_anna_da").state == "on"
    assert world.states.get("binary_sensor.iqhome_kim_schlaft").state == "off"
    assert world.states.get("binary_sensor.iqhome_besuch").state == "off"
    world.states.async_set("switch.kim", "on")
    world.states.async_set("input_boolean.besuch", "on")
    await world.async_block_till_done()
    assert world.states.get("binary_sensor.iqhome_kim_schlaft").state == "on"
    assert world.states.get("binary_sensor.iqhome_besuch").state == "on"


async def test_persons_can_be_renamed_added_and_removed(clock, world, entry):
    runtime = entry.runtime_data
    persons = [{**SETTINGS["persons"][0], "name": "Anja"}, {"id": "neu", "name": "Neu"}]
    await runtime.save_config({**SETTINGS, "persons": persons})
    await world.async_block_till_done()
    anna = world.states.get("binary_sensor.iqhome_anna_da")
    assert anna.attributes["friendly_name"] == "IQHome Anja da"
    assert world.states.get("binary_sensor.iqhome_neu_da").state == "unknown"
    assert world.states.get("binary_sensor.iqhome_ben_da") is None
    assert er.async_get(world).async_get("binary_sensor.iqhome_ben_da") is None


async def test_leaving_is_noticed_and_only_written_down(clock, world, entry):
    calls = []
    world.bus.async_listen(EVENT_CALL_SERVICE, lambda event: calls.append(event.data))
    at_home(world, "anna", False)
    await clock(3)
    assert world.states.get("binary_sensor.iqhome_anna_da").state == "off"
    assert world.states.get("sensor.iqhome_haus").state == "zu_hause"
    at_home(world, "ben", False)
    await clock(3)
    assert world.states.get("sensor.iqhome_haus").state == "abwesend"
    assert world.states.get("sensor.iqhome_haus").attributes["grund"] == "Anna und Ben sind weg"

    change = entry.runtime_data.snapshot()["last_change"]
    assert change["steps"] == [
        {
            "group": "Licht",
            "group_id": "light",
            "text": "Ausschalten",
            "entities": ["light.decke"],
            "missing": [],
        }
    ]
    assert change["hints"] == ["Offen: Küchenfenster"]
    await clock(3)
    assert texts(entry, "check") == ["Kontrolle 2 Min. nach „Abwesend“"]

    at_home(world, "anna")
    world.states.async_set("light.decke", "off")
    await world.async_block_till_done()
    at_home(world, "anna", False)
    at_home(world, "anna")
    await clock(1)
    assert world.states.get("sensor.iqhome_haus").state == "zu_hause"
    assert calls == []
    assert world.states.get("light.decke").state == "off"


async def test_devices_come_back_that_were_on_before(clock, world, entry):
    for person in ("anna", "ben"):
        at_home(world, person, False)
    await clock(3)
    world.states.async_set("light.decke", "off")
    await clock(3)
    assert texts(entry, "check") == []  # everything is off: nothing to report
    at_home(world, "anna")
    await world.async_block_till_done()
    steps = entry.runtime_data.snapshot()["last_change"]["steps"]
    assert [(step["text"], step["entities"]) for step in steps] == [
        ("Wieder einschalten", ["light.decke"])
    ]
    assert entry.runtime_data.engine.memory.was_on == []


async def test_what_was_on_survives_the_night(clock, world, entry):
    runtime = entry.runtime_data
    runtime.good_night()
    world.states.async_set("light.decke", "off")
    for person in ("anna", "ben"):
        at_home(world, person, False)
    await clock(3)
    assert world.states.get("sensor.iqhome_haus").state == "abwesend"
    assert runtime.engine.memory.was_on == ["light.decke"]


async def test_comparison_with_the_old_automations(clock, world, entry):
    await clock(70)
    for person in ("anna", "ben"):
        at_home(world, person, False)
    await clock(10)
    summary = entry.runtime_data.snapshot()["comparison"]
    assert summary["differences"][0]["old"] == "zu_hause"
    assert summary["differences"][0]["new"] == "abwesend"
    assert 85 < summary["same_percent"] < 100
    world.states.async_set("input_boolean.da", "off")
    await clock(1)
    assert entry.runtime_data.snapshot()["comparison"]["differences"][0]["end"]
    assert texts(entry, "old") == ["Bisherige Automatik: Abwesend"]


async def test_services(clock, world, entry):
    async def call(name: str, **data) -> str:
        await world.services.async_call(DOMAIN, name, data, blocking=True)
        await world.async_block_till_done()
        return world.states.get("sensor.iqhome_haus").state

    assert await call("good_night") == "nacht"
    assert await call("good_morning") == "zu_hause"
    await call("set_guest", present=True)
    for person in ("anna", "ben"):
        at_home(world, person, False)
    await clock(3)
    assert world.states.get("sensor.iqhome_haus").state == "zu_hause"
    assert await call("set_guest", present=False) == "abwesend"
    with pytest.raises(ServiceValidationError):
        await call("good_night")
    with pytest.raises(ServiceValidationError):
        await call("set_vacation", active=True, until="2026-01-09")
    assert await call("set_vacation", active=True, until="2026-01-20") == "urlaub"
    assert await call("set_vacation", active=False) == "abwesend"


async def test_restart_keeps_state_settings_and_journal(clock, world, entry, hass_storage):
    for person in ("anna", "ben"):
        at_home(world, person, False)
    await clock(3)
    before = entry.runtime_data.snapshot()
    assert await world.config_entries.async_reload(entry.entry_id)
    await world.async_block_till_done()
    after = entry.runtime_data.snapshot()
    assert after["house"] == before["house"]
    assert after["config"] == before["config"]
    assert after["last_change"] == before["last_change"]
    assert texts(entry, "house") == ["Haus: Abwesend"]
    assert hass_storage["iqhome.state"]["data"]["memory"]["house"] == "abwesend"


async def test_waits_for_home_assistant_to_start(clock, world, entry):
    """Everything is unavailable at first. That must not change anything."""
    for person in ("anna", "ben"):
        at_home(world, person, False)
    await clock(3)
    await world.config_entries.async_unload(entry.entry_id)
    for state in world.states.async_all(["sensor", "binary_sensor"]):
        if ".iqhome_" not in state.entity_id:
            world.states.async_set(state.entity_id, "unavailable")
    world.set_state(CoreState.starting)
    await world.config_entries.async_setup(entry.entry_id)
    await world.async_block_till_done()
    assert world.states.get("sensor.iqhome_haus").state == "unavailable"
    with pytest.raises(ServiceValidationError):
        await world.services.async_call(DOMAIN, "good_night", blocking=True)

    world.set_state(CoreState.running)
    world.bus.async_fire("homeassistant_started")
    await world.async_block_till_done()
    await clock(10)
    assert world.states.get("sensor.iqhome_haus").state == "abwesend"
    assert world.states.get("binary_sensor.iqhome_anna_da").state == "off"


async def test_unreadable_memory_does_not_stop_iqhome(clock, world, hass_storage):
    hass_storage["iqhome.state"] = {"version": 1, "data": {"memory": {"house": "nacht"}}}
    hass_storage["iqhome.journal"] = {
        "version": 1,
        "data": {"entries": [], "comparison": {"days": {"2026-01-01": ["x", "y"]}}},
    }
    entry = MockConfigEntry(domain=DOMAIN)
    entry.add_to_hass(world)
    assert await world.config_entries.async_setup(entry.entry_id)
    await world.async_block_till_done()
    # A broken journal costs only the journal.
    assert world.states.get("sensor.iqhome_haus").state == "nacht"


async def test_everything_is_written_before_home_assistant_stops(clock, world, entry, hass_storage):
    await clock(30)
    world.bus.async_fire(EVENT_HOMEASSISTANT_STOP)
    await world.async_block_till_done()
    world.bus.async_fire("homeassistant_final_write")
    await world.async_block_till_done()
    saved = hass_storage["iqhome.journal"]["data"]["comparison"]["days"]["2026-01-10"]
    assert saved == [1800, 1800]


async def test_unload_and_remove(clock, world, entry, hass_storage):
    assert await world.config_entries.async_unload(entry.entry_id)
    assert entry.state is ConfigEntryState.NOT_LOADED
    assert DOMAIN not in world.data.get("frontend_panels", {})
    with pytest.raises(ServiceValidationError):
        await world.services.async_call(DOMAIN, "good_night", blocking=True)
    assert await world.config_entries.async_setup(entry.entry_id)
    await world.async_block_till_done()
    assert "iqhome.configuration" in hass_storage
    await world.config_entries.async_remove(entry.entry_id)
    await world.async_block_till_done()
    assert not [key for key in hass_storage if key.startswith("iqhome")]


async def test_companions(clock, world, entry):
    def tile(domain: str) -> dict:
        return next(
            item
            for item in entry.runtime_data.snapshot()["companions"]
            if item["domain"] == domain
        )

    assert tile("iqalarm") == {
        "domain": "iqalarm",
        "name": "IQAlarm",
        "icon": "mdi:shield-home",
        "installed": False,
        "loaded": False,
        "version": "",
        "new_version": "",
        "state": "",
        "path": "",
        "url": "https://github.com/marcohildebrandtmail-hub/IQAlarm",
    }
    alarm = MockConfigEntry(domain="iqalarm", state=ConfigEntryState.LOADED)
    alarm.add_to_hass(world)
    panel = er.async_get(world).async_get_or_create(
        "alarm_control_panel", "iqalarm", "1", config_entry=alarm
    )
    world.states.async_set(panel.entity_id, "armed_away")
    # Another alarm in the house does not belong to IQAlarm.
    world.states.async_set("alarm_control_panel.andere", "disarmed")
    world.states.async_set(
        "update.irgendwas",
        "on",
        {
            "latest_version": "v2.20.0",
            "release_url": "https://github.com/marcohildebrandtmail-hub/IQAlarm/releases/tag/v2",
        },
    )
    found = tile("iqalarm")
    assert (found["installed"], found["loaded"]) == (True, True)
    assert (found["state"], found["new_version"]) == ("armed_away", "v2.20.0")
    assert not tile("iqlight")["installed"]


# ----------------------------------------------------------------- websocket
@pytest.fixture
async def page(world, entry, hass_ws_client):
    return await hass_ws_client(world)


async def test_page_gets_live_updates_also_after_a_reload(clock, world, entry, page):
    await page.send_json_auto_id({"type": "iqhome/subscribe"})
    assert (await page.receive_json())["success"]
    first = (await page.receive_json())["event"]
    assert first["version"] == VERSION
    assert first["house"]["state"] == "zu_hause"
    assert [person["name"] for person in first["persons"]] == ["Anna", "Ben"]
    assert [item["name"] for item in first["companions"]] == ["IQLight", "IQAlarm"]
    assert not first["companions"][0]["installed"]

    world.states.async_set("switch.kim", "on")
    assert (await page.receive_json())["event"]["children"][0]["asleep"] is True

    await world.config_entries.async_reload(entry.entry_id)
    await world.async_block_till_done()
    entry.runtime_data.good_night()
    states = []
    while "nacht" not in states:
        states.append((await page.receive_json())["event"]["house"]["state"])


async def test_motion_alone_does_not_push(clock, world, entry, page):
    await page.send_json_auto_id({"type": "iqhome/subscribe"})
    await page.receive_json()
    await page.receive_json()
    pushes = []
    runtime = entry.runtime_data
    original = runtime.publish
    runtime.publish = lambda: (pushes.append(1), original())
    for value in ("on", "off", "on", "off"):
        world.states.async_set("binary_sensor.wohnzimmer", value)
        await world.async_block_till_done()
    assert pushes == []


async def test_saving_from_the_page(clock, world, entry, page):
    async def send(**message):
        await page.send_json_auto_id(message)
        return await page.receive_json()

    revision = entry.runtime_data.revision
    settings = {**SETTINGS, "rules": {"away_minutes": 7}}
    answer = await send(type="iqhome/config/save", config=settings, revision=revision)
    assert answer["result"]["config"]["rules"]["away_minutes"] == 7
    answer = await send(type="iqhome/config/save", config=settings, revision=revision)
    assert not answer["success"]
    assert "woanders geändert" in answer["error"]["message"]


async def test_buttons_and_log_of_the_page(clock, world, entry, page):
    async def send(**message):
        await page.send_json_auto_id(message)
        return await page.receive_json()

    answer = await send(type="iqhome/button", button="good_night")
    assert answer["result"]["house"]["state"] == "nacht"
    answer = await send(type="iqhome/button", button="good_morning")
    assert answer["result"]["house"]["state"] == "zu_hause"
    answer = await send(type="iqhome/button", button="guest", on=True)
    assert answer["result"]["guest"]["manual"] is True
    answer = await send(type="iqhome/button", button="vacation", on=True, until="2026-01-01")
    assert answer["error"]["message"] == "Das Rückkehrdatum muss in der Zukunft liegen"
    answer = await send(type="iqhome/button", button="vacation", on=True, until="2026-02-01")
    assert answer["result"]["vacation"] == {"planned": True, "until": "2026-02-01"}

    answer = await send(type="iqhome/log", kinds=["house"], limit=1)
    assert [e["text"] for e in answer["result"]["entries"]] == ["Haus: Zu Hause"]
    before = answer["result"]["entries"][0]["id"]
    answer = await send(type="iqhome/log", kinds=["house"], before=before)
    assert [e["text"] for e in answer["result"]["entries"]] == ["Haus: Nacht"]


async def test_page_is_for_admins_only(clock, world, entry, hass_ws_client, hass_admin_user):
    hass_admin_user.groups = []
    client = await hass_ws_client(world)
    await client.send_json_auto_id({"type": "iqhome/subscribe"})
    assert (await client.receive_json())["error"]["code"] == "unauthorized"
