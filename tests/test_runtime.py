"""IQHome inside a real Home Assistant."""

from __future__ import annotations

import asyncio
import copy
from datetime import timedelta
from types import SimpleNamespace

import pytest
from homeassistant.auth.const import GROUP_ID_ADMIN, GROUP_ID_READ_ONLY, GROUP_ID_USER
from homeassistant.components import frontend
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import (
    EVENT_CALL_SERVICE,
    EVENT_HOMEASSISTANT_STARTED,
    EVENT_HOMEASSISTANT_STOP,
)
from homeassistant.core import Context, CoreState
from homeassistant.exceptions import ServiceValidationError, Unauthorized, UnknownUser
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.event import async_track_state_change_event
from homeassistant.helpers.json import json_bytes
from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util
from homeassistant.util.json import json_loads

try:
    from pytest_homeassistant.common import MockConfigEntry, async_fire_time_changed
except ImportError:  # Home Assistant before 2026.12
    from pytest_homeassistant_custom_component.common import (
        MockConfigEntry,
        async_fire_time_changed,
    )

from custom_components.iqhome import websocket_api
from custom_components.iqhome.const import DOMAIN, SIGNAL_UPDATE, VERSION
from custom_components.iqhome.models import Configuration

SETTINGS = {
    "persons": [
        {
            "id": person,
            "name": person.capitalize(),
            "wifi_entity": f"sensor.{person}_wifi",
            "location_entity": f"sensor.{person}_weit",
        }
        for person in ("anna", "ben")
    ],
    "house": {"wifi_names": ["Heimnetz"], "doors": ["binary_sensor.fenster"]},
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
# The page always sends everything.
SETTINGS = Configuration.from_dict(SETTINGS).to_dict()


def at_home(hass, person: str, home: bool = True) -> None:
    hass.states.async_set(f"sensor.{person}_wifi", "Heimnetz" if home else "<not connected>")
    hass.states.async_set(
        f"sensor.{person}_weit", "0" if home else "12.5", {"unit_of_measurement": "km"}
    )


@pytest.fixture
async def world(hass):
    """The home without IQHome."""
    await hass.config.async_set_time_zone("Europe/Berlin")
    hass.config.language = "de"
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
    persons = [{**SETTINGS["persons"][0], "name": "Annika"}, {"id": "neu", "name": "Neu"}]
    await runtime.save_config({**SETTINGS, "persons": persons})
    await world.async_block_till_done()
    anna = world.states.get("binary_sensor.iqhome_anna_da")
    assert anna.attributes["friendly_name"] == "IQHome Annika da"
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
    await clock(2)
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
    (record,) = summary["records"]
    assert (record["key"], record["to"], record["old"]) == ("house", "abwesend", None)
    assert 85 < summary["topics"][0]["same_percent"] < 100
    # Now the old automations follow and switch the lamp off.
    context = Context()
    world.bus.async_fire("automation_triggered", {"name": "Alles aus"}, context=context)
    world.states.async_set("light.decke", "off", context=context)
    world.states.async_set("input_boolean.da", "off")
    await clock(1)
    (record,) = entry.runtime_data.snapshot()["comparison"]["records"]
    assert record["old"] - record["iq"] == pytest.approx(8 * 60, abs=60)
    ((lamp,),) = (group["items"] for group in record["devices"])
    assert (lamp["id"], lamp["by"]) == ("light.decke", "Alles aus")
    assert lamp["ts"] is not None
    assert texts(entry, "old") == ["Bisherige Automatik: Abwesend"]


async def test_comparison_of_persons_and_guests(clock, world, entry):
    world.states.async_set("input_boolean.anna_da", "on")
    persons = [
        {**SETTINGS["persons"][0], "old_signs": [{"entity_id": "input_boolean.anna_da"}]},
        SETTINGS["persons"][1],
    ]
    compare = {**SETTINGS["compare"], "guest": [{"entity_id": "input_boolean.besuch"}]}
    await entry.runtime_data.save_config({**SETTINGS, "persons": persons, "compare": compare})
    world.states.async_set("input_boolean.anna_da", "off")
    world.states.async_set("input_boolean.besuch", "on")
    await clock(1)
    assert texts(entry, "old") == [
        "Bisherige Automatik: Anna ist weg", "Bisherige Automatik: Besuch ist da"
    ]
    records = entry.runtime_data.snapshot()["comparison"]["records"]
    assert {item["key"] for item in records} == {"person:anna", "guest"}


async def test_real_switching_is_written_down(clock, world, entry):
    context = Context()
    world.bus.async_fire("automation_triggered", {"name": "Abends"}, context=context)
    groups = [
        {
            "id": "tv", "name": "Fernseher", "entities": ["switch.tv"],
            "actions": {"abwesend": "off", "nacht": "off", "urlaub": "off"},
        }
    ]
    world.states.async_set("switch.tv", "on")
    await entry.runtime_data.save_config({**SETTINGS, "groups": groups})
    world.states.async_set("switch.tv", "off", context=context)
    await clock(2)
    (item,) = (e for e in entry.runtime_data.journal.entries if e["kind"] == "real")
    assert (item["text"], item["why"]) == ("Fernseher aus (1)", "Abends")


async def test_services(clock, world, entry, freezer):
    async def call(name: str, **data) -> str:
        await world.services.async_call(DOMAIN, name, data, blocking=True)
        await world.async_block_till_done()
        return world.states.get("sensor.iqhome_haus").state

    assert await call("good_night") == "nacht"
    assert await call("good_morning") == "zu_hause"
    await call("set_guest", present=True, until="2026-01-12")
    assert "eine Automatisierung" in entry.runtime_data.engine.memory.guest_why
    for person in ("anna", "ben"):
        at_home(world, person, False)
    await clock(3)
    assert world.states.get("sensor.iqhome_haus").state == "zu_hause"
    assert await call("set_guest", present=False) == "abwesend"
    with pytest.raises(ServiceValidationError):
        await call("good_night")
    for person in ("anna", "ben"):
        world.states.async_set(f"sensor.{person}_weit", "180", {"unit_of_measurement": "km"})
    freezer.move_to("2026-01-10 21:59:00+01:00")
    await clock(2)
    assert world.states.get("sensor.iqhome_haus").state == "urlaub"
    assert await call("end_vacation") == "abwesend"
    assert await call("end_vacation") == "abwesend"


@pytest.mark.parametrize(
    ("group", "allowed"),
    [(GROUP_ID_ADMIN, True), (GROUP_ID_USER, True), (GROUP_ID_READ_ONLY, False)],
)
async def test_who_may_use_the_actions(clock, world, entry, group, allowed):
    await world.auth.async_create_user("Anna")  # the first one owns the house
    user = await world.auth.async_create_user("Kim", group_ids=[group])
    for name, data in (
        ("good_night", {}),
        ("good_morning", {}),
        ("set_guest", {"present": True}),
        ("end_vacation", {}),
    ):
        call = world.services.async_call(
            DOMAIN, name, data, blocking=True, context=Context(user_id=user.id)
        )
        if allowed:
            await call
        else:
            with pytest.raises(Unauthorized):
                await call
    guest = entry.runtime_data.engine.memory.guest_why
    assert guest == ("von Hand eingeschaltet (Kim)" if allowed else "")
    with pytest.raises(UnknownUser):
        await world.services.async_call(
            DOMAIN, "good_night", blocking=True, context=Context(user_id="fremd")
        )


async def test_an_unusable_sign_stops_nothing_and_is_said_once(clock, world, entry):
    lamp = {"entity_id": "light.lampe", "test": "above", "value": "5"}
    signs = [{**lamp, "attribute": "brightness_pct"}, {**lamp, "attribute": "brightness_pct"}]
    await entry.runtime_data.save_config({**SETTINGS, "guest_signs": signs})
    world.states.async_set("light.lampe", "on", {"brightness": "voll", "friendly_name": "Lampe"})
    await clock(5)
    assert not [text for text in texts(entry, "system") if "nicht lesbar" in text]
    for person in ("anna", "ben"):
        at_home(world, person, False)
    await clock(20)
    assert world.states.get("sensor.iqhome_haus").state == "abwesend"
    assert [text for text in texts(entry, "system") if "nicht lesbar" in text] == [
        "Lampe: Zeichen nicht lesbar"
    ]
    world.states.async_set("light.lampe", "on", {"brightness": 200})
    await clock(1)
    assert world.states.get("binary_sensor.iqhome_besuch").state == "on"
    world.states.async_set("light.lampe", "off", {"brightness": None})
    await clock(20)
    assert world.states.get("binary_sensor.iqhome_besuch").state == "off"
    assert len([text for text in texts(entry, "system") if "nicht lesbar" in text]) == 1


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


async def test_a_restored_position_is_not_a_new_one(clock, world, entry):
    runtime = entry.runtime_data
    assert runtime.signals.persons["anna"].position_at is not None
    assert await world.config_entries.async_unload(entry.entry_id)
    world.set_state(CoreState.starting)
    assert await world.config_entries.async_setup(entry.entry_id)
    # The start writes the old position again, that looks like a new one.
    world.states.async_set("sensor.anna_weit", "0.1", {"unit_of_measurement": "km"})
    world.set_state(CoreState.running)
    world.bus.async_fire(EVENT_HOMEASSISTANT_STARTED)
    await world.async_block_till_done()
    runtime = entry.runtime_data
    assert runtime.ready
    seen = runtime.signals.persons["anna"]
    assert (seen.distance_m, seen.position_at) == (100, None)

    await clock(1)
    world.states.async_set("sensor.anna_weit", "0.2", {"unit_of_measurement": "km"})
    await world.async_block_till_done()
    assert runtime.signals.persons["anna"].position_at is not None


async def test_a_phone_that_only_tells_its_zone(clock, world, entry):
    """The app can be told to send the zone only. Then there are no coordinates."""
    persons = [
        {**person, "location_entity": f"device_tracker.{person['id']}"}
        for person in SETTINGS["persons"]
    ]
    gps = {"source_type": "gps"}
    for person in ("anna", "ben"):
        world.states.async_set(f"device_tracker.{person}", "home", gps)
    await entry.runtime_data.save_config({**SETTINGS, "persons": persons})
    await clock(1)
    world.states.async_set(
        "zone.arbeit", "0",
        {
            "friendly_name": "Arbeit", "radius": 100,
            "latitude": world.config.latitude + 0.1, "longitude": world.config.longitude,
        },
    )
    for person, zone in (("anna", "not_home"), ("ben", "Arbeit")):
        world.states.async_set(f"sensor.{person}_wifi", "<not connected>")
        world.states.async_set(f"device_tracker.{person}", zone, gps)
    await clock(5)
    anna, ben = (world.states.get(f"binary_sensor.iqhome_{p}_da") for p in ("anna", "ben"))
    assert (anna.state, anna.attributes["grund"]) == ("off", "laut Handy nicht zu Hause")
    assert (ben.state, ben.attributes["grund"]) == ("off", "11 km entfernt")
    assert world.states.get("sensor.iqhome_haus").state == "abwesend"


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


async def test_everything_is_written_before_home_assistant_stops(
    clock, world, entry, hass_storage, freezer
):
    async def motion_at_the_bed() -> None:
        for state in ("on", "off"):
            world.states.async_set("binary_sensor.bett", state)
            await world.async_block_till_done()
            freezer.tick(timedelta(seconds=10))
            async_fire_time_changed(world, dt_util.utcnow())
            await world.async_block_till_done()

    await clock(30)
    await motion_at_the_bed()
    await motion_at_the_bed()  # so soon after the first it only waits in the memory
    moved = entry.runtime_data.engine.memory.bed_at
    assert hass_storage["iqhome.state"]["data"]["memory"]["bed_at"] < moved
    world.bus.async_fire(EVENT_HOMEASSISTANT_STOP)
    await world.async_block_till_done()
    world.bus.async_fire("homeassistant_final_write")
    await world.async_block_till_done()
    saved = hass_storage["iqhome.journal"]["data"]["comparison"]["days"]["house"]["2026-01-10"]
    assert saved == [1840, 1840]
    assert hass_storage["iqhome.state"]["data"]["memory"]["bed_at"] == moved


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
        "live": None,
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


async def test_the_page_only_gets_what_changed(clock, world, entry, page):
    await page.send_json_auto_id({"type": "iqhome/subscribe", "changes": True})
    assert (await page.receive_json())["success"]
    assert (await page.receive_json())["event"] == json_loads(
        json_bytes(entry.runtime_data.snapshot())
    )
    world.states.async_set("switch.kim", "on")
    assert set((await page.receive_json())["event"]) == {"children"}


async def test_all_changes_together_are_the_whole_state(clock, world, entry):
    """Also what is added later to something that was already sent."""
    shown, sizes = {}, []

    def receive(message: dict) -> None:
        changes = json_loads(json_bytes(message["event"]))
        shown.update(changes)
        sizes.append(len(changes))

    page = SimpleNamespace(
        user=SimpleNamespace(is_admin=True),
        subscriptions={},
        send_result=lambda _id: None,
        send_message=receive,
    )
    websocket_api.ws_subscribe(world, page, {"id": 1, "changes": True})

    def same() -> bool:
        entry.runtime_data.publish()
        return shown == json_loads(json_bytes(entry.runtime_data.snapshot()))

    assert same()
    for person in ("anna", "ben"):
        at_home(world, person, False)
    await clock(3)
    assert same()
    assert shown["last_change"]["real"][0]["items"][0]["ts"] is None
    world.states.async_set("light.decke", "off")
    await clock(2)
    assert same()
    assert shown["last_change"]["real"][0]["items"][0]["ts"] is not None
    assert max(sizes[1:]) < sizes[0]
    page.subscriptions[1]()


async def test_small_moves_do_not_fill_the_history(clock, world, entry):
    """Every state change is a line in the database of Home Assistant."""
    persons = [
        {**person, "location_entity": f"device_tracker.{person['id']}"}
        for person in SETTINGS["persons"]
    ]
    await entry.runtime_data.save_config({**SETTINGS, "persons": persons})
    lines = []
    async_track_state_change_event(world, "binary_sensor.iqhome_anna_da", lines.append)
    for step in range(60):
        world.states.async_set(
            "device_tracker.anna",
            "home",
            {
                "latitude": world.config.latitude + step % 7 * 0.00002,  # about 2 m
                "longitude": world.config.longitude,
                "gps_accuracy": 10,
            },
        )
        await clock(1)
    assert len(lines) <= 2
    assert world.states.get("binary_sensor.iqhome_anna_da").state == "on"


async def test_a_busy_day_is_written_too(clock, world, entry, hass_storage, freezer):
    """Each new entry used to put off writing, so nothing was written for hours."""
    runtime = entry.runtime_data
    await clock(6)
    writes = set()
    for number in range(72):  # one hour
        runtime._log("system", f"Eintrag {number}")
        freezer.tick(timedelta(seconds=50))
        async_fire_time_changed(world, dt_util.utcnow())
        await world.async_block_till_done()
        last = hass_storage["iqhome.journal"]["data"]["entries"][-1]["id"]
        writes.add(last)
        waiting = [item["ts"] for item in runtime.journal.entries if item["id"] > last]
        assert not waiting or dt_util.utcnow().timestamp() - waiting[0] <= 350
    assert len(writes) <= 13  # not with every entry either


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

    def edited(**rules):
        return {**SETTINGS, "rules": {**SETTINGS["rules"], **rules}}

    # Two windows, opened at the same time.
    save = {"type": "iqhome/config/save", "base": SETTINGS}
    answer = await send(**save, config=edited(away_minutes=7))
    assert answer["result"]["config"]["rules"]["away_minutes"] == 7
    answer = await send(**save, config=edited(yard_m=150))
    rules = answer["result"]["config"]["rules"]
    assert (rules["away_minutes"], rules["yard_m"]) == (7, 150)

    # Both changed the same: the page has to ask.
    answer = await send(**save, config=edited(away_minutes=9))
    assert answer["error"]["code"] == "conflict"
    assert answer["error"]["message"].startswith("Inzwischen woanders geändert: ")
    assert entry.runtime_data.config.rules.away_minutes == 7
    answer = await send(**save, config=edited(away_minutes=9), overwrite=True)
    rules = answer["result"]["config"]["rules"]
    assert (rules["away_minutes"], rules["yard_m"]) == (9, 150)

    answer = await send(type="iqhome/config/versions")
    versions = [item["config"]["rules"] for item in answer["result"]["versions"]]
    assert [(rules["away_minutes"], rules["yard_m"]) for rules in versions[:2]] == [
        (7, 150),
        (7, SETTINGS["rules"]["yard_m"]),
    ]


async def test_what_the_page_must_not_save(clock, world, entry, page, hass_storage):
    async def send(**message):
        await page.send_json_auto_id({"type": "iqhome/config/save", **message})
        return (await page.receive_json())["error"]["message"]

    before = copy.deepcopy(hass_storage["iqhome.configuration"]["data"])
    assert "neu laden" in await send(config=SETTINGS, revision=1)  # the page of 0.2.1
    assert "Das fehlt" in await send(config={}, base=SETTINGS)
    persons = [{**SETTINGS["persons"][0], "wifi_entity": "Heimnetz"}, *SETTINGS["persons"][1:]]
    text = await send(config={**SETTINGS, "persons": persons}, base=SETTINGS)
    assert text.startswith("Personen, Anna, WLAN-Sensor: „Heimnetz“ ist keine Entität")
    assert entry.runtime_data.config.to_dict() == SETTINGS
    assert hass_storage["iqhome.configuration"]["data"] == before


async def test_two_saves_at_the_same_moment(clock, world, entry):
    runtime = entry.runtime_data
    persons = [{**SETTINGS["persons"][0], "name": "Annika"}, *SETTINGS["persons"][1:]]
    rules = {**SETTINGS["rules"], "yard_m": 150}
    await asyncio.gather(
        runtime.save_config({**SETTINGS, "persons": persons}, SETTINGS),
        runtime.save_config({**SETTINGS, "rules": rules}, SETTINGS),
    )
    assert (runtime.config.persons[0].name, runtime.config.rules.yard_m) == ("Annika", 150)


async def restarted(world, entry):
    assert await world.config_entries.async_unload(entry.entry_id)
    await world.config_entries.async_setup(entry.entry_id)
    await world.async_block_till_done()
    return entry.state


async def test_earlier_settings_are_kept(clock, world, entry, hass_storage):
    runtime = entry.runtime_data
    for yard in range(101, 111):
        await runtime.save_config({**SETTINGS, "rules": {**SETTINGS["rules"], "yard_m": yard}})
    kept = hass_storage["iqhome.versions"]["data"]["versions"]
    assert [item["config"]["rules"]["yard_m"] for item in kept] == [110, 109, 108, 107, 106, 105]
    # Saving the same again, or going back, does not push the others out.
    await runtime.save_config(kept[2]["config"])
    kept = hass_storage["iqhome.versions"]["data"]["versions"]
    assert [item["config"]["rules"]["yard_m"] for item in kept] == [108, 110, 109, 107, 106, 105]
    assert await restarted(world, entry) is ConfigEntryState.LOADED
    assert entry.runtime_data.store.versions == kept


@pytest.mark.parametrize("damaged", [None, [], {"persons": 5}])
async def test_damaged_settings_come_from_the_copy(clock, world, entry, hass_storage, damaged):
    # Home Assistant itself gives nothing at all when a file is not JSON.
    if damaged is None:
        del hass_storage["iqhome.configuration"]
    else:
        hass_storage["iqhome.configuration"]["data"] = damaged
    assert await restarted(world, entry) is ConfigEntryState.LOADED
    assert entry.runtime_data.config.to_dict() == SETTINGS
    assert hass_storage["iqhome.configuration"]["data"] == SETTINGS
    assert world.states.get("binary_sensor.iqhome_anna_da").state == "on"
    assert any("Sicherung" in entry["text"] for entry in entry.runtime_data.journal.entries)


async def test_lost_settings_do_not_start_empty(clock, world, entry, hass_storage):
    assert await world.config_entries.async_unload(entry.entry_id)
    remembered = copy.deepcopy(hass_storage["iqhome.state"]["data"])
    assert remembered["memory"]["persons"]
    del hass_storage["iqhome.configuration"], hass_storage["iqhome.versions"]
    await world.config_entries.async_setup(entry.entry_id)
    await world.async_block_till_done()
    assert entry.state is ConfigEntryState.SETUP_ERROR
    assert "nicht lesbar" in entry.reason
    # Nothing was replaced: with a backup of the file everything is back.
    assert "iqhome.configuration" not in hass_storage
    assert hass_storage["iqhome.state"]["data"] == remembered
    # The other way out: remove IQHome and begin anew.
    await world.config_entries.async_remove(entry.entry_id)
    assert not [key for key in hass_storage if key.startswith("iqhome")]


async def test_a_damaged_copy_costs_only_the_copy(clock, world, entry, hass_storage):
    hass_storage["iqhome.versions"]["data"] = {"versions": [1, {"config": 5}]}
    assert await restarted(world, entry) is ConfigEntryState.LOADED
    assert entry.runtime_data.config.to_dict() == SETTINGS
    # The settings of today are the first copy, also right after the update from 0.2.1.
    kept = hass_storage["iqhome.versions"]["data"]["versions"]
    assert [item["config"] for item in kept] == [SETTINGS]


async def test_restart_before_anything_was_set(world, hass_storage):
    entry = MockConfigEntry(domain=DOMAIN)
    entry.add_to_hass(world)
    assert await world.config_entries.async_setup(entry.entry_id)
    await world.async_block_till_done()
    assert await restarted(world, entry) is ConfigEntryState.LOADED
    assert entry.runtime_data.config.persons == []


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
    assert "von Hand eingeschaltet (" in answer["result"]["guest"]["why"]
    answer = await send(type="iqhome/button", button="person", person="anna", on=False)
    anna = answer["result"]["persons"][0]
    assert (anna["state"], anna["why"], anna["fixed"]) == ("weg", "von Hand gesagt", True)
    answer = await send(type="iqhome/button", button="person", person="niemand")
    assert answer["error"]["message"] == "Diese Person gibt es nicht"
    answer = await send(type="iqhome/button", button="vacation", on=True, until="2026-02-01")
    assert answer["error"]["code"] == "invalid_format"  # the page of version 0.2.2
    answer = await send(type="iqhome/button", button="end_vacation")
    assert answer["result"]["house"]["state"] == "zu_hause"

    answer = await send(type="iqhome/log", topics=["house"], limit=1)
    assert [e["text"] for e in answer["result"]["entries"]] == ["Haus: Zu Hause"]
    before = answer["result"]["entries"][0]["id"]
    answer = await send(type="iqhome/log", topics=["house"], before=before)
    assert [e["text"] for e in answer["result"]["entries"]] == ["Haus: Nacht"]


async def test_a_new_wifi_is_asked_and_not_guessed(clock, world, entry, hass_ws_client):
    async def answer(name: str, ours: bool) -> dict:
        await page.send_json_auto_id(
            {"type": "iqhome/button", "button": "wifi", "name": name, "on": ours}
        )
        return await page.receive_json()

    async def connected(names: dict[str, str]) -> None:
        gps = {"latitude": world.config.latitude, "longitude": world.config.longitude}
        for person, name in names.items():
            world.states.async_set(f"sensor.{person}_wifi", name)
        await clock(1)
        for person in names:
            world.states.async_set(
                f"device_tracker.{person}", "home", {**gps, "gps_accuracy": 10}, force_update=True
            )
        await clock(14)

    runtime = entry.runtime_data
    persons = [
        {**person, "location_entity": f"device_tracker.{person['id']}"}
        for person in SETTINGS["persons"]
    ]
    await runtime.save_config({**SETTINGS, "persons": persons})
    pushed = []
    async_dispatcher_connect(
        world, SIGNAL_UPDATE, lambda: pushed.append(runtime.engine.wifi_questions())
    )
    await connected({"anna": "Neues Netz", "ben": "Nachbarn"})
    assert runtime.snapshot()["found"]["wifi_questions"] == ["Nachbarn", "Neues Netz"]
    assert pushed[-1] == ["Nachbarn", "Neues Netz"]  # an open page shows it by itself

    page = await hass_ws_client(world)
    result = (await answer("Neues Netz", True))["result"]
    assert result["config"]["house"]["wifi_names"] == ["Heimnetz", "Neues Netz"]
    assert result["found"]["wifi_questions"] == ["Nachbarn"]
    result = (await answer("Nachbarn", False))["result"]
    assert result["config"]["house"]["wifi_names"] == ["Heimnetz", "Neues Netz"]
    assert result["found"]["wifi_questions"] == []
    error = (await answer("Nachbarn", True))["error"]
    assert error["message"] == "Diese Frage ist schon beantwortet"

    assert await restarted(world, entry) is ConfigEntryState.LOADED
    await connected({"ben": "Nachbarn"})
    assert entry.runtime_data.snapshot()["found"]["wifi_questions"] == []
    assert entry.runtime_data.config.house.wifi_names == ["Heimnetz", "Neues Netz"]


async def test_names_learned_before_become_visible(world, entry, hass_storage):
    assert await world.config_entries.async_unload(entry.entry_id)
    memory = hass_storage["iqhome.state"]["data"]["memory"]
    memory["learned"] = {
        "names": {"Heimnetz": 3600.0, "Gelernt": 3600.0, "Kurz": 60.0},
        "routers": {"aa:aa:aa:aa:aa:aa": 3600.0, "bb:bb:bb:bb:bb:bb": -1.0},
    }
    await world.config_entries.async_setup(entry.entry_id)
    await world.async_block_till_done()
    runtime = entry.runtime_data
    assert runtime.config.house.wifi_names == ["Heimnetz", "Gelernt"]
    assert runtime.engine.known_routers() == {"aa:aa:aa:aa:aa:aa"}
    assert set(runtime.engine.memory.hotspots) == {"bb:bb:bb:bb:bb:bb"}
    note = "Gelernte WLAN-Namen stehen jetzt unter „Regeln“"
    assert texts(entry, "system").count(note) == 1
    # Deleted is deleted, also after the next start.
    await runtime.save_config(SETTINGS)
    assert await restarted(world, entry) is ConfigEntryState.LOADED
    assert entry.runtime_data.config.house.wifi_names == ["Heimnetz"]
    assert texts(entry, "system").count(note) == 1


async def test_page_is_for_admins_only(clock, world, entry, hass_ws_client, hass_admin_user):
    hass_admin_user.groups = []
    client = await hass_ws_client(world)
    for message in (
        {"type": "iqhome/subscribe"},
        {"type": "iqhome/config/save", "config": SETTINGS, "base": SETTINGS},
        {"type": "iqhome/config/versions"},
        {"type": "iqhome/button", "button": "good_night"},
        {"type": "iqhome/log"},
    ):
        await client.send_json_auto_id(message)
        assert (await client.receive_json())["error"]["code"] == "unauthorized"


# -------------------------------------------------------------------- phones
@pytest.fixture
async def phone(world):
    """A phone with the app, like the mobile_app integration creates it."""
    app = MockConfigEntry(domain="mobile_app", data={"webhook_id": "geheim"})
    app.add_to_hass(world)
    device = dr.async_get(world).async_get_or_create(
        config_entry_id=app.entry_id, identifiers={("mobile_app", "geheim")}, name="Annas Handy"
    )
    registry = er.async_get(world)

    def sensor(domain: str, key: str, off: bool = False) -> str:
        return registry.async_get_or_create(
            domain, "mobile_app", f"geheim_{key}", config_entry=app, device_id=device.id,
            suggested_object_id=f"handy_{key}",
            disabled_by=er.RegistryEntryDisabler.INTEGRATION if off else None,
        ).entity_id

    sensor("device_tracker", "geheim")
    sensor("sensor", "wifi_connection")
    sensor("sensor", "wifi_bssid", off=True)
    sensor("sensor", "bluetooth_connection", off=True)
    sensor("sensor", "battery_level")
    return device


async def test_sensors_of_a_phone_are_found(clock, world, entry, phone):
    persons = [{"id": "anna", "name": "Anna", "phones": [phone.id]}]
    world.states.async_set("sensor.handy_wifi_connection", "Heimnetz")
    await entry.runtime_data.save_config({**SETTINGS, "persons": persons})
    snapshot = entry.runtime_data.snapshot()
    (anna,) = snapshot["persons"]
    assert anna["phones"] == [
        {
            "name": "Annas Handy",
            "missing": [
                "WLAN-BSSID (Wi-Fi BSSID)", "Bluetooth-Verbindung (Bluetooth connection)"
            ],
        }
    ]
    assert snapshot["found"]["phones"] == [{"id": phone.id, "name": "Annas Handy"}]
    assert "geheim" not in str(snapshot)

    # Switched on in the app later: used without touching the settings.
    er.async_get(world).async_update_entity("sensor.handy_bluetooth_connection", disabled_by=None)
    world.states.async_set(
        "sensor.handy_bluetooth_connection", "1",
        {"connected_paired_devices": ["AA:BB:CC:DD:EE:FF (Rot)"]},
    )
    await clock(1)
    snapshot = entry.runtime_data.snapshot()
    assert snapshot["persons"][0]["phones"][0]["missing"] == ["WLAN-BSSID (Wi-Fi BSSID)"]
    assert snapshot["found"]["bluetooth"] == ["Rot"]


async def test_settings_of_the_first_version_find_the_phone(clock, world, entry, phone):
    """A position was chosen as WLAN by mistake. The phone behind it knows better."""
    world.states.async_set("sensor.handy_wifi_connection", "Heimnetz")
    world.states.async_set(
        "device_tracker.handy_geheim", "home", {"source_type": "gps", "latitude": 1.0}
    )
    persons = [{"id": "anna", "name": "Anna", "wifi_entity": "device_tracker.handy_geheim"}]
    await entry.runtime_data.save_config({**SETTINGS, "persons": persons})
    assert entry.runtime_data.snapshot()["persons"][0]["device"] == "Annas Handy"
    (first, second) = entry.runtime_data.sources["anna"].phones
    assert (first.device, second.device) == ("Annas Handy", "Annas Handy")
    assert (first.wifi, first.location) == (
        "sensor.handy_wifi_connection", "device_tracker.handy_geheim"
    )
    assert (second.wifi, second.location) == ("", "device_tracker.handy_geheim")


async def test_single_sensors_become_the_whole_phone(world, entry, phone, hass_storage):
    """At the next start. What does not belong to the phone stays, and so does everybody else."""
    note = "Handys sind jetzt als Ganzes zugeordnet, nicht mehr als einzelne Sensoren"
    anna = {
        "id": "anna", "name": "Anna", "wifi_entity": "sensor.handy_wifi_connection",
        "router_entity": "sensor.handy_wifi_bssid", "location_entity": "sensor.anna_weit",
    }
    kim = {"id": "kim", "name": "Kim", "location_entity": "device_tracker.handy_geheim"}
    settings = {**SETTINGS, "persons": [anna, SETTINGS["persons"][1]], "guests": [kim]}
    world.states.async_set("sensor.handy_wifi_connection", "Heimnetz")
    await entry.runtime_data.save_config(settings)
    before = entry.runtime_data.sources
    assert texts(entry, "system").count(note) == 0

    assert await restarted(world, entry) is ConfigEntryState.LOADED
    runtime = entry.runtime_data
    (anna, ben), (kim,) = runtime.config.persons, runtime.config.guests
    assert (anna.phones, anna.wifi_entity) == ([phone.id], "")
    # This one is off in the app, so the phone does not bring it along. The distance neither.
    assert anna.router_entity == "sensor.handy_wifi_bssid"
    assert anna.location_entity == "sensor.anna_weit"
    assert (kim.phones, kim.location_entity) == ([phone.id], "")
    assert (ben.phones, ben.wifi_entity) == ([], "sensor.ben_wifi")
    # The same phone comes first, as before.
    for who in ("anna", "kim"):
        assert runtime.sources[who].phones[0] == before[who].phones[0]
        assert before[who].entities() == runtime.sources[who].entities()
    assert [e["why"] for e in runtime.journal.entries if e["text"] == note] == ["Anna und Kim"]
    saved = hass_storage["iqhome.configuration"]["data"]
    assert saved["persons"][0]["phones"] == [phone.id]
    # The settings from before can still be chosen.
    versions = hass_storage["iqhome.versions"]["data"]["versions"]
    assert versions[1]["config"]["persons"][0]["wifi_entity"] == "sensor.handy_wifi_connection"

    assert await restarted(world, entry) is ConfigEntryState.LOADED
    assert texts(entry, "system").count(note) == 1


async def test_a_distance_does_not_name_a_phone(world, entry, phone):
    """Only what belongs to a phone tells its name, a typed name always wins."""
    er.async_get(world).async_get_or_create(
        "sensor", "proximity", "weg", device_id=phone.id, suggested_object_id="weg"
    )
    person = {"id": "anna", "name": "Anna", "location_entity": "sensor.weg"}
    runtime = entry.runtime_data
    await runtime.save_config({**SETTINGS, "persons": [person]})
    assert runtime.snapshot()["persons"][0]["device"] == ""
    await runtime.save_config({**SETTINGS, "persons": [{**person, "device_name": " Klappe "}]})
    assert runtime.snapshot()["persons"][0]["device"] == "Klappe"


async def test_the_page_hears_of_another_phone(clock, world, entry):
    """Nothing else changes: the visitor is still there, seen by the router."""
    macs = {"eins": "aa:bb:cc:00:11:01", "zwei": "aa:bb:cc:00:11:02"}

    def seen(name: str, home: bool) -> None:
        world.states.async_set(
            f"device_tracker.{name}", "home" if home else "not_home",
            {"mac": macs[name], "host_name": name},
        )

    seen("eins", True)
    seen("zwei", True)
    guests = [{"id": "gast", "name": "Gast", "macs": list(macs.values())}]
    await entry.runtime_data.save_config({**SETTINGS, "guests": guests})
    await clock(1)
    assert entry.runtime_data.snapshot()["guests"][0]["device"] == "eins"
    updates = []
    async_dispatcher_connect(world, SIGNAL_UPDATE, lambda: updates.append(1))
    seen("eins", False)
    await world.async_block_till_done()
    assert updates == [1]
    assert entry.runtime_data.snapshot()["guests"][0]["device"] == "zwei"


async def test_visitor_is_found_by_the_address_in_the_network(clock, world, entry):
    guests = [{"id": "gast", "name": "Gast", "macs": ["AA:BB:CC:00:11:22"]}]
    await entry.runtime_data.save_config({**SETTINGS, "guests": guests})
    assert world.states.get("binary_sensor.iqhome_gast_da").state == "unknown"
    world.states.async_set(
        "device_tracker.handy_12", "home", {"mac": "AA:BB:CC:00:11:22", "host_name": "handy-12"}
    )
    await clock(6)  # looks for new devices every five minutes
    assert world.states.get("binary_sensor.iqhome_gast_da").state == "on"
    snapshot = entry.runtime_data.snapshot()
    assert snapshot["guest"]["why"] == "Gast ist da"
    assert snapshot["guests"][0]["device"] == "handy-12"
    assert snapshot["found"]["network"] == [
        {
            "mac": "aa:bb:cc:00:11:22", "entity_id": "device_tracker.handy_12",
            "name": "handy-12", "home": True,
        }
    ]


async def test_a_failed_start_leaves_nothing_behind(world, monkeypatch):
    """Otherwise the page stays in the side bar and the old runtime keeps on listening."""
    entry = MockConfigEntry(domain=DOMAIN, title="IQHome")
    entry.add_to_hass(world)
    forward = world.config_entries.async_forward_entry_setups
    started = []

    async def broken(entry, _platforms):
        started.append(entry.runtime_data)
        raise RuntimeError("no platforms today")

    monkeypatch.setattr(world.config_entries, "async_forward_entry_setups", broken)
    assert not await world.config_entries.async_setup(entry.entry_id)
    assert started[0].stopped
    assert DOMAIN not in world.data[frontend.DATA_PANELS]

    monkeypatch.setattr(world.config_entries, "async_forward_entry_setups", forward)
    assert await world.config_entries.async_reload(entry.entry_id)
    assert entry.state is ConfigEntryState.LOADED
    assert DOMAIN in world.data[frontend.DATA_PANELS]
    assert not entry.runtime_data.stopped


async def test_a_refused_unload_keeps_iqhome_running(world, entry, monkeypatch):
    runtime = entry.runtime_data

    async def refuse(_entry, _platforms):
        return False

    with monkeypatch.context() as patch:
        patch.setattr(world.config_entries, "async_unload_platforms", refuse)
        assert not await world.config_entries.async_unload(entry.entry_id)
    assert not runtime.stopped
    assert DOMAIN in world.data[frontend.DATA_PANELS]

    entry.mock_state(world, ConfigEntryState.LOADED)
    assert await world.config_entries.async_unload(entry.entry_id)
    assert runtime.stopped
    assert DOMAIN not in world.data[frontend.DATA_PANELS]
