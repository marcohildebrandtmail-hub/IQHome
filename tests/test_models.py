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


def test_the_garden_is_never_larger_than_the_distance_for_leaving():
    rules = Configuration.from_dict({"rules": {"yard_m": 900, "away_distance_m": 400}}).rules
    assert rules.yard_m == 400
    assert Configuration.from_dict({"rules": {"away_distance_m": 60}}).rules.yard_m == 60


def test_settings_of_the_first_version_are_taken_over():
    config = Configuration.from_dict(
        {
            "persons": [
                {"id": "a", "wifi_names": ["Heimnetz"], "router_ids": ["AA-BB-CC-DD-EE-FF"]},
                {"id": "b", "wifi_names": ["Heimnetz", "Garten"], "router_ids": ["unsinn"]},
            ],
            "rules": {"home_radius_km": 5, "arrival_radius_m": 200},
        }
    )
    assert config.house.wifi_names == ["Heimnetz", "Garten"]
    assert config.house.router_ids == ["aa:bb:cc:dd:ee:ff"]
    assert "home_radius_km" not in config.to_dict()["rules"]


def test_persons_and_visitors_never_share_an_id():
    config = Configuration.from_dict(
        {"persons": [{"id": "a", "name": "Anna"}], "guests": [{"id": "a", "name": "Gast"}]}
    )
    assert config.persons[0].id == "a"
    assert config.guests[0].id != "a"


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
            "guests": [{"name": "Gast", "network_signs": [{"entity_id": "binary_sensor.ping"}]}],
            "cars": [
                {
                    "driving": [{"entity_id": "sensor.zuendung"}],
                    "location_entity": "device_tracker.auto",
                }
            ],
            "house": {"doors": ["binary_sensor.tuer"], "robots": ["vacuum.unten"]},
            "guest_signs": [{"entity_id": "input_boolean.besuch"}],
            "compare": {
                "away": [{"entity_id": "input_boolean.weg"}],
                "guest": [{"entity_id": "input_boolean.alt"}],
            },
        }
    )
    assert config.signal_entities() == {
        "sensor.a_wifi",
        "sensor.a_router",
        "device_tracker.a",
        "switch.kim",
        "input_boolean.besuch",
        "input_boolean.weg",
        "input_boolean.alt",
        "binary_sensor.ping",
        "sensor.zuendung",
        "device_tracker.auto",
        "binary_sensor.tuer",
        "vacuum.unten",
        "binary_sensor.bett",
        "binary_sensor.wohnzimmer",
        "binary_sensor.treppe",
    }
