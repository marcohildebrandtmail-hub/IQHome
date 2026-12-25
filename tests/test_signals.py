"""Home Assistant states become signals. What cannot be read is never "no"."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from custom_components.iqhome.models import Configuration, Person, Sign
from custom_components.iqhome.signals import (
    any_sign,
    build_signals,
    read_distance,
    read_old_state,
    read_person,
    read_router,
    read_wifi,
)
from custom_components.iqhome.signals import test_sign as check_sign

HOME = (52.0, 9.0)


def state(value: str, **attributes) -> SimpleNamespace:
    return SimpleNamespace(state=value, attributes=attributes)


def reader(states: dict):
    return states.get


PHONE = Person(
    "anna", "Anna", "sensor.wifi", ["Heimnetz"], "sensor.router", ["aa:bb:cc:dd:ee:ff"]
)


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("Heimnetz", True),
        ("Café", False),
        ("<not connected>", False),
        ("unavailable", None),
        ("unknown", None),
    ],
)
def test_wifi_name(value, expected):
    assert read_wifi(PHONE, state(value)) is expected


def test_wifi_without_a_name_in_the_settings_is_unknown():
    person = Person("a", "A", "sensor.wifi")
    assert read_wifi(person, state("Heimnetz")) is None
    assert read_wifi(person, state("<not connected>")) is False


@pytest.mark.parametrize(
    ("names", "wifi", "router", "expected"),
    [
        (["Heimnetz"], "Heimnetz", "aa:bb:cc:dd:ee:ff", (True, True)),
        (["Heimnetz"], "Heimnetz", "11:22:33:44:55:66", (True, False)),
        (["Heimnetz"], "Heimnetz", "unavailable", (True, None)),
        (["Heimnetz"], "Gastnetz", "aa:bb:cc:dd:ee:ff", (True, True)),
        ([], "Heimnetz", "aa:bb:cc:dd:ee:ff", (True, True)),
        ([], "Hotel", "11:22:33:44:55:66", (False, False)),
        ([], "Hotel", "unavailable", (None, None)),
        ([], "<not connected>", "<not connected>", (False, None)),
        (["Heimnetz"], "unavailable", "unavailable", (None, None)),
    ],
)
def test_name_and_router_together(names, wifi, router, expected):
    person = Person("a", "A", "sensor.wifi", names, "sensor.router", ["aa:bb:cc:dd:ee:ff"])
    states = {"sensor.wifi": state(wifi), "sensor.router": state(router)}
    signals = read_person(person, states.get, HOME)
    assert (signals.wifi, signals.router) == expected


def test_tracker_of_the_router_works_as_wifi():
    person = Person("a", "A", "device_tracker.handy")
    assert read_wifi(person, state("home")) is True
    assert read_wifi(person, state("not_home")) is False


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("AA:BB:CC:DD:EE:FF", True),
        ("11:22:33:44:55:66", False),
        ("02:00:00:00:00:00", None),
        ("<not connected>", None),
        ("unavailable", None),
    ],
)
def test_router(value, expected):
    assert read_router(PHONE, state(value)) is expected


def test_distance_needs_a_unit():
    assert read_distance(state("22.5", unit_of_measurement="km"), HOME) == 22500
    assert read_distance(state("350", unit_of_measurement="m"), HOME) == 350
    assert read_distance(state("22.5"), HOME) is None
    assert read_distance(state("unavailable", unit_of_measurement="km"), HOME) is None
    assert read_distance(state("weit", unit_of_measurement="km"), HOME) is None


def test_distance_from_coordinates_respects_the_accuracy():
    near = state("home", latitude=52.01, longitude=9.0)
    assert read_distance(near, HOME) == pytest.approx(1112, abs=2)
    rough = state("home", latitude=52.01, longitude=9.0, gps_accuracy=2000)
    assert read_distance(rough, HOME) == 0


def test_signs():
    lamp = state("on", brightness=5)
    assert check_sign(Sign("light.kim", "below", "10", "brightness"), lamp) is True
    assert check_sign(Sign("light.kim", "below", "10", "brightness"), state("off")) is False
    assert check_sign(Sign("light.kim", "below", "5", "brightness_pct"), lamp) is True
    assert check_sign(Sign("light.kim", "below", "2,5", "brightness"), lamp) is False
    assert check_sign(Sign("sensor.lader", "is_not", "none"), state("ac")) is True
    assert check_sign(Sign("sensor.lader", "is_not", "none"), state("none")) is False
    assert check_sign(Sign("sensor.lader", "is_not", "none"), state("unavailable")) is None
    assert check_sign(Sign("alarm_control_panel.a", "is", "armed_home, armed_away"),
                      state("armed_away")) is True
    assert check_sign(Sign("person.anna", "off"), state("not_home")) is True
    assert check_sign(Sign("switch.x"), None) is None


def test_one_true_sign_is_enough():
    signs = [Sign("switch.a"), Sign("switch.b")]
    assert any_sign(signs, reader({"switch.a": state("on")})) is True
    assert any_sign(signs, reader({"switch.a": state("off")})) is None
    assert any_sign(signs, reader({"switch.a": state("off"), "switch.b": state("off")})) is False
    assert any_sign([], reader({})) is None


def test_build_signals():
    config = Configuration.from_dict(
        {
            "persons": [
                {
                    "id": "anna",
                    "name": "Anna",
                    "wifi_entity": "sensor.wifi",
                    "wifi_names": ["Heimnetz"],
                    "location_entity": "sensor.weit",
                }
            ],
            "children": [{"id": "kim", "name": "Kim", "signs": [{"entity_id": "switch.kim"}]}],
            "night": {
                "bed_sensors": ["binary_sensor.bett"],
                "quiet_sensors": ["binary_sensor.flur"],
                "charging": [
                    {
                        "entity_id": "sensor.lader",
                        "test": "is_not",
                        "value": "none",
                        "person": "anna",
                    }
                ],
                "awake": [{"entity_id": "media_player.tv"}],
            },
        }
    )
    signals = build_signals(
        config,
        reader(
            {
                "sensor.wifi": state("Heimnetz"),
                "sensor.weit": state("0", unit_of_measurement="km"),
                "switch.kim": state("on"),
                "binary_sensor.bett": state("on"),
                "sensor.lader": state("wireless"),
                "media_player.tv": state("standby"),
            }
        ),
        HOME,
    )
    anna = signals.persons["anna"]
    assert (anna.wifi, anna.router, anna.distance_m) == (True, None, 0)
    assert signals.children == {"kim": True}
    assert signals.bed == {"binary_sensor.bett": True}
    assert signals.quiet == {"binary_sensor.flur": None}
    assert signals.charging == {"anna"}
    assert signals.awake is False
    assert signals.guest is False


def test_old_automations_as_a_state():
    config = Configuration.from_dict(
        {
            "compare": {
                "away": [{"entity_id": "input_boolean.da", "test": "off"}],
                "night": [{"entity_id": "input_boolean.bett"}],
                "vacation": [
                    {"entity_id": "alarm_control_panel.a", "test": "is", "value": "armed_vacation"}
                ],
            }
        }
    )

    def old(home: str, bed: str = "off", alarm: str = "disarmed"):
        return read_old_state(
            config,
            reader(
                {
                    "input_boolean.da": state(home),
                    "input_boolean.bett": state(bed),
                    "alarm_control_panel.a": state(alarm),
                }
            ),
        )

    assert old("on") == "zu_hause"
    assert old("on", "on") == "nacht"
    assert old("off", "on") == "abwesend"
    assert old("off", alarm="armed_vacation") == "urlaub"
    assert old("unavailable") is None
    assert read_old_state(Configuration(), reader({})) is None
