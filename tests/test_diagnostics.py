"""The file to download must help to find mistakes and must not tell who lives where."""

from __future__ import annotations

import json
from datetime import timedelta

from homeassistant.helpers.json import json_bytes
from homeassistant.util import dt as dt_util

from custom_components.iqhome.diagnostics import async_get_config_entry_diagnostics
from custom_components.iqhome.models import Configuration

from .test_runtime import async_fire_time_changed, clock, entry, world  # noqa: F401

SECRETS = {
    "persons": [
        {
            "id": "zora", "name": "Zora", "device_name": "Klappding 9", "phones": ["geraet77"], 
            "macs": ["aa:bb:cc:00:11:22"],
            "wifi_entity": "sensor.zoras_wlan", "location_entity": "sensor.zoras_weg",
            "here_signs": [{"entity_id": "sensor.tor", "test": "contains", "value": "Zora"}],
            "old_signs": [{"entity_id": "input_boolean.zora_da"}],
        },
        {
            "id": "x2", "name": "Quentin Maria", "macs": ["aa:bb:cc:00:11:33"],
            "wifi_entity": "sensor.quentin_wlan",
        },
    ],
    "guests": [{"id": "x3", "name": "Oma Trude"}],
    "children": [{"id": "x4", "name": "Wilma", "signs": [{"entity_id": "switch.wilmas_licht"}]}],
    "cars": [{"id": "x5", "name": "Zoras Flitzer", "bluetooth": ["MY-CAR 9"], "drivers": ["zora"]}],
    "house": {
        "wifi_names": ["Villa Kunterbunt"], "router_ids": ["de:ad:be:ef:00:01"],
        "doors": ["binary_sensor.tuer"],
    },
    "groups": [
        {
            "id": "g", "name": "Wilmas Lampen", "entities": ["light.wilma"], "note": "bei Trude",
            "actions": {"abwesend": "off"},
        }
    ],
}
NOT_IN_THERE = (
    "zora", "quentin", "trude", "wilma", "flitzer", "my-car", "kunterbunt", "aa:bb:cc", "de:ad",
    "geraet77", "klappding", "faltding", "nebenan", "schwimmbad", "hintertür", "vorname",
    "anna", "ben ",  # from the settings before, still in the journal
)


async def test_the_file_helps_but_names_nobody(world, entry, clock, freezer):  # noqa: F811
    runtime = entry.runtime_data
    set_state = world.states.async_set
    set_state("zone.pool", "0", {"friendly_name": "Schwimmbad", "latitude": 1.0, "longitude": 1.0})
    set_state("binary_sensor.tuer", "off", {"friendly_name": "Hintertür"})
    set_state("light.wilma", "on", {"friendly_name": "Wilmas Lampe"})
    set_state("sensor.zoras_wlan", "Villa Kunterbunt")
    set_state("sensor.zoras_weg", "0", {"unit_of_measurement": "km"})
    set_state("sensor.quentin_wlan", "Villa Kunterbunt")
    router = {"mac": "aa:bb:cc:00:11:33", "host_name": "Faltding"}
    set_state("device_tracker.nr12", "home", router)
    await runtime.save_config(Configuration.from_dict(SECRETS).to_dict())
    memory = runtime.engine.memory
    memory.wifi_seen["Nebenan"] = 600.0
    memory.hotspots["de:ad:be:ef:00:02"] = dt_util.utcnow().timestamp()
    runtime.set_guest(True, "", "Vorname Nachname")
    await clock(2)
    set_state("binary_sensor.tuer", "on", {"friendly_name": "Hintertür"})
    for name in ("zoras", "quentin"):
        set_state(f"sensor.{name}_wlan", "<not connected>")
    set_state("sensor.zoras_weg", "14", {"unit_of_measurement": "km"})
    await clock(20)
    runtime._log("real", "Wilmas Lampen aus (1)", "Vorname geht schlafen", groups=[{"by": "Trude"}])
    runtime._log("system", "Hintertür: Zeichen nicht lesbar", "laut Handy in „Schwimmbad“")
    freezer.tick(timedelta(seconds=30))
    async_fire_time_changed(world, dt_util.utcnow())

    data = await async_get_config_entry_diagnostics(world, entry)
    text = json_bytes(data).decode()
    assert not [word for word in NOT_IN_THERE if word in text.casefold()]

    data = json.loads(text)
    assert [person["name"] for person in data["persons"]] == ["Person 1", "Person 2"]
    assert [person["device"] for person in data["persons"]] == ["Handy 1", "Handy 2"]
    assert data["persons"][0]["state"] == "weg"
    assert data["persons"][0]["why"] == "14 km entfernt"
    assert set(data["memory"]["persons"]) == {"Person 1", "Person 2", "Besuch 1"}
    assert data["learned"] == {"routers": 0, "hotspots": 1, "wifi_questions": 1}
    assert data["config"]["rules"]["away_distance_m"] == 500
    # The same thing has the same number everywhere.
    door = data["config"]["house"]["doors"][0]
    assert door.startswith("binary_sensor.nr_")
    assert data["config"]["cars"][0]["drivers"] == ["Person 1"]
    texts = [item["text"] for item in data["journal"]]
    assert "Person 1 ist weg" in texts
    assert "Gruppe 1 aus (1)" in texts
    assert any(entry["why"] == "laut Handy in „[Name]“" for entry in data["journal"])
    # The reason of what an automation did is its name.
    assert all(item["why"] == "" for item in data["journal"] if item["kind"] == "real")


async def test_the_file_also_works_without_any_settings(world, entry):  # noqa: F811
    await entry.runtime_data.save_config(Configuration().to_dict())
    data = json.loads(json_bytes(await async_get_config_entry_diagnostics(world, entry)))
    assert data["persons"] == []
    assert data["ready"] is True
