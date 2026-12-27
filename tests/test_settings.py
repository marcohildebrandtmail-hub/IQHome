"""Two windows, half settings, typing errors: nothing is lost and nothing is dropped silently."""

from __future__ import annotations

import copy
import json
from dataclasses import fields

import pytest

from custom_components.iqhome.models import (
    Car,
    Child,
    Compare,
    Configuration,
    DeviceGroup,
    HouseSigns,
    NightSigns,
    Person,
    Rules,
    Sign,
)
from custom_components.iqhome.settings import LABELS, check, combine

from .conftest import SMART


@pytest.fixture
def base() -> dict:
    """What the page got when it was opened."""
    return json.loads(json.dumps(Configuration.from_dict(SMART).to_dict()))


def two_windows(base: dict) -> tuple[dict, dict]:
    return copy.deepcopy(base), copy.deepcopy(base)


# ------------------------------------------------------------------- combine
def test_only_the_difference_is_saved(base):
    mine, theirs = two_windows(base)
    mine["rules"]["still_minutes"] = 20
    theirs["rules"]["yard_m"] = 150
    theirs["house"]["doors"].append("binary_sensor.garage")
    out, conflicts = combine(base, mine, theirs)
    assert conflicts == []
    assert (out["rules"]["still_minutes"], out["rules"]["yard_m"]) == (20, 150)
    assert out["house"]["doors"][-1] == "binary_sensor.garage"


def test_the_same_setting_in_two_windows_is_a_conflict(base):
    mine, theirs = two_windows(base)
    mine["rules"]["yard_m"], theirs["rules"]["yard_m"] = 120, 150
    mine["night"]["bed_sensors"], theirs["night"]["bed_sensors"] = [], ["binary_sensor.neu"]
    out, conflicts = combine(base, mine, theirs)
    assert conflicts == ["Zum Haus gehört alles bis", "Nacht, Melder am Bett"]
    assert out["rules"]["yard_m"] == 120  # after asking, the own window wins
    theirs["rules"]["yard_m"] = 120
    theirs["night"]["bed_sensors"] = []
    assert combine(base, mine, theirs)[1] == []  # both said the same


def test_two_windows_edit_two_persons(base):
    mine, theirs = two_windows(base)
    mine["persons"][0]["name"] = "Anna B."
    mine["persons"][1]["phones"] = ["p2"]
    theirs["persons"][1]["name"] = "Benjamin"
    theirs["persons"].append({"id": "neu", "name": "Cleo"})
    mine["persons"].append({"id": "auch", "name": "Dora"})
    out, conflicts = combine(base, mine, theirs)
    assert conflicts == []
    assert [p["name"] for p in out["persons"]] == ["Anna B.", "Benjamin", "Cleo", "Dora"]
    assert out["persons"][1]["phones"] == ["p2"]


def test_removed_in_one_window(base):
    mine, theirs = two_windows(base)
    del mine["cars"][0]
    theirs["rules"]["yard_m"] = 150
    out, conflicts = combine(base, mine, theirs)
    assert ([car["id"] for car in out["cars"]], conflicts) == (["blau"], [])
    assert [car["id"] for car in combine(base, theirs, mine)[0]["cars"]] == ["blau"]
    theirs["cars"][0]["bluetooth"] = ["Auto"]
    out, conflicts = combine(base, mine, theirs)
    assert ([car["id"] for car in out["cars"]], conflicts) == (["blau"], ["Autos, Rotes Auto"])
    out, conflicts = combine(base, theirs, mine)
    assert conflicts == ["Autos, Rotes Auto"]
    assert sorted(car["id"] for car in out["cars"]) == ["blau", "rot"]


def test_without_another_window_everything_is_taken_as_it_is(base):
    mine, theirs = two_windows(base)
    mine["persons"].reverse()
    mine["rules"]["yard_m"] = 60
    assert combine(base, mine, theirs) == (mine, [])
    assert combine(base, base, theirs) == (theirs, [])


def test_things_without_an_id_are_compared_as_a_whole(base):
    mine, theirs = two_windows(base)
    mine["children"] = [{"name": "Kim"}]
    theirs["children"] = [{"name": "Kira"}]
    out, conflicts = combine(base, mine, theirs)
    assert (out["children"], conflicts) == ([{"name": "Kim"}], ["Kinder"])


# --------------------------------------------------------------------- check
def test_what_iqhome_saves_itself_is_always_fine(base):
    check(base)
    check(Configuration().to_dict())


@pytest.mark.parametrize("value", [{}, [], None, "alles", {"persons": []}])
def test_half_settings_are_refused(value):
    with pytest.raises(ValueError, match="Das (fehlt|sind keine)"):
        check(value)


def test_a_missing_rule_is_refused(base):
    del base["rules"]["yard_m"]
    with pytest.raises(ValueError, match="^Zum Haus gehört alles bis: Das fehlt"):
        check(base)


@pytest.mark.parametrize(
    ("path", "value", "message"),
    [
        ("persons", None, "Personen: Das muss eine Liste sein"),
        ("persons", 5, "Personen: Das muss eine Liste sein"),
        ("persons.0", "Anna", "Personen: Das sind keine Einstellungen von IQHome"),
        ("persons.0.phones", "p1", "Personen, Anna, Handys: Das muss eine Liste sein"),
        ("persons.0.name", {}, "Personen, Name: Hier fehlt ein Text"),
        ("persons.0.wifi_entity", "WLAN", "Personen, Anna, WLAN-Sensor: „WLAN“ ist keine"),
        ("persons.0.macs", ["12"], "Personen, Anna, Adresse im WLAN: „12“ ist keine Adresse"),
        ("persons.0.old_signs", [{}], "Personen, Anna, Vergleich, Entität: Hier fehlt die"),
        ("guest_signs", [{"entity_id": "a.b", "test": "?"}], "Zeichen für Besuch, Bedingung: „?“"),
        ("guest_signs", [{"entity_id": "a.b", "test": "above"}], "Zeichen für Besuch, Wert: Hier"),
        (
            "guest_signs",
            [{"entity_id": "a.b", "test": "below", "value": "wenig"}],
            "Zeichen für Besuch, Wert: Hier fehlt eine Zahl",
        ),
        ("openings", ["fenster"], "Fenster und Türen: „fenster“ ist keine Entität"),
        ("house.router_ids", ["Router"], "Zusätzliche Router-Kennungen: „Router“ ist keine"),
        ("rules.yard_m", "weit", "Zum Haus gehört alles bis: Hier fehlt eine Zahl"),
        ("rules.yard_m", None, "Zum Haus gehört alles bis: Hier fehlt eine Zahl"),
        ("rules.yard_m", True, "Zum Haus gehört alles bis: Hier fehlt eine Zahl"),
        ("rules.yard_m", float("nan"), "Zum Haus gehört alles bis: Hier fehlt eine Zahl"),
        ("rules.night_from", "", "Nacht frühestens ab: Hier fehlt eine Uhrzeit"),
        ("groups.0.returns", "bald", "Geräte, Licht, Geht wieder an: „bald“ gibt es nicht"),
        ("groups.0.actions", {"nacht": "weg"}, "Geräte, Licht, Was passiert: „nacht: weg“"),
        ("groups.0.actions", [], "Geräte, Licht, Was passiert: Das sind keine"),
    ],
)
def test_what_cannot_be_used_is_named(base, path, value, message):
    *way, last = path.split(".")
    target = base
    for key in way:
        target = target[int(key) if key.isdigit() else key]
    target[int(last) if last.isdigit() else last] = value
    with pytest.raises(ValueError) as error:
        check(base)
    assert str(error.value).startswith(message)


def test_a_file_written_by_hand_may_be_short(base):
    base["persons"] = [{"id": "a", "name": "Anna", "macs": ["AA-BB-CC-DD-EE-FF"]}]
    base["guest_signs"] = [{"entity_id": "sensor.gaeste", "test": "above", "value": "0,5"}]
    base["fremd"] = 1
    check(base)


def test_every_setting_has_a_name():
    for kind in (
        Configuration, Person, Car, HouseSigns, Child, Rules, NightSigns, Compare, DeviceGroup, Sign
    ):
        assert {item.name for item in fields(kind)} <= set(LABELS)
