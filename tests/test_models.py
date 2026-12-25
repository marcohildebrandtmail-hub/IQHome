"""Settings: nothing broken gets in, nothing gets lost on the way."""

from __future__ import annotations

import json

from custom_components.iqhome.models import Configuration, starter_groups

from .conftest import CONFIG


def test_empty_settings_start_with_the_groups_of_the_concept():
    config = Configuration.from_dict(None)
    assert config.persons == []
    assert [group.id for group in config.groups] == [group.id for group in starter_groups()]
    assert all(group.entities == [] for group in config.groups)


def test_round_trip_through_json():
    config = Configuration.from_dict(CONFIG)
    again = Configuration.from_dict(json.loads(json.dumps(config.to_dict())))
    assert again.to_dict() == config.to_dict()


def test_an_empty_group_list_stays_empty():
    assert Configuration.from_dict({"groups": []}).groups == []


def test_broken_values_become_defaults():
    config = Configuration.from_dict(
        {
            "persons": [{"name": "  Anna  ", "wifi_entity": "kein gültiger Name"}, "unsinn"],
            "rules": {"away_minutes": "viele", "night_from": "25:00", "vacation_km": -5},
            "groups": [
                {"name": "X", "actions": {"abwesend": "explode"}, "returns": "?", "icon": "<b>"}
            ],
            "openings": ["binary_sensor.fenster", "binary_sensor.fenster", 5, ""],
        }
    )
    assert [person.name for person in config.persons] == ["Anna"]
    assert config.persons[0].wifi_entity == ""
    assert config.rules.away_minutes == 2
    assert config.rules.night_from == "21:00"
    assert config.rules.vacation_km == 1
    assert config.groups[0].action("abwesend") == "keep"
    assert config.groups[0].returns == "none"
    assert config.groups[0].icon == "mdi:power-socket-de"
    assert config.openings == ["binary_sensor.fenster"]


def test_arrival_radius_is_never_larger_than_the_distance_for_leaving():
    rules = Configuration.from_dict(
        {"rules": {"arrival_radius_m": 900, "away_distance_m": 400}}
    ).rules
    assert rules.arrival_radius_m == 400


def test_a_device_belongs_to_one_group_only():
    config = Configuration.from_dict(
        {
            "groups": [
                {"id": "a", "name": "A", "entities": ["light.x", "light.y"]},
                {"id": "a", "name": "B", "entities": ["light.y", "light.z"]},
            ]
        }
    )
    assert [group.entities for group in config.groups] == [["light.x", "light.y"], ["light.z"]]
    assert config.groups[0].id != config.groups[1].id


def test_every_signal_is_watched():
    config = Configuration.from_dict(
        {
            **CONFIG,
            "persons": [
                {
                    "id": "anna",
                    "name": "Anna",
                    "wifi_entity": "sensor.a_wifi",
                    "router_entity": "sensor.a_router",
                    "location_entity": "device_tracker.a",
                }
            ],
            "children": [{"name": "Kim", "signs": [{"entity_id": "switch.kim"}]}],
            "guest_signs": [{"entity_id": "input_boolean.besuch"}],
            "compare": {"away": [{"entity_id": "input_boolean.weg"}]},
        }
    )
    assert config.signal_entities() == {
        "sensor.a_wifi",
        "sensor.a_router",
        "device_tracker.a",
        "switch.kim",
        "input_boolean.besuch",
        "input_boolean.weg",
        "binary_sensor.bett",
        "binary_sensor.wohnzimmer",
        "binary_sensor.treppe",
    }
