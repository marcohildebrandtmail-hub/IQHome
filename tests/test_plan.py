"""What IQHome would do with the devices."""

from __future__ import annotations

from custom_components.iqhome import plan
from custom_components.iqhome.models import Configuration

CONFIG = Configuration.from_dict(
    {
        "openings": ["binary_sensor.fenster", "sensor.griff"],
        "groups": [
            {
                "id": "light",
                "name": "Licht",
                "entities": ["light.a", "light.b"],
                "actions": {"abwesend": "off", "nacht": "off", "urlaub": "off"},
                "returns": "previous",
            },
            {
                "id": "kitchen",
                "name": "Küche",
                "entities": ["switch.kaffee"],
                "actions": {"abwesend": "keep", "nacht": "keep", "urlaub": "off"},
                "returns": "arrival",
            },
            {
                "id": "water",
                "name": "Heißwasser",
                "entities": ["switch.wasser"],
                "actions": {"abwesend": "keep", "nacht": "keep", "urlaub": "off"},
                "returns": "approach",
            },
            {
                "id": "locks",
                "name": "Schlösser",
                "entities": ["lock.tuer"],
                "actions": {"abwesend": "close", "nacht": "close", "urlaub": "close"},
                "returns": "arrival",
            },
            {
                "id": "alarm",
                "name": "Alarm",
                "entities": ["alarm_control_panel.a"],
                "actions": {"abwesend": "arm", "nacht": "arm", "urlaub": "arm"},
                "returns": "arrival",
            },
            {
                "id": "vacuum",
                "name": "Saugroboter",
                "entities": ["vacuum.robi"],
                "actions": {"abwesend": "start", "nacht": "keep", "urlaub": "start"},
                "returns": "arrival",
            },
            {
                "id": "watch",
                "name": "Nur melden",
                "entities": ["switch.ofen"],
                "actions": {"abwesend": "notify", "nacht": "notify", "urlaub": "notify"},
            },
            {
                "id": "protected",
                "name": "Nie anfassen",
                "entities": ["switch.kuehlschrank"],
                "actions": {"abwesend": "never", "nacht": "never", "urlaub": "never"},
            },
        ],
    }
)
DAY = {
    "light.a": "on",
    "light.b": "off",
    "switch.kaffee": "on",
    "switch.wasser": "on",
    "lock.tuer": "unlocked",
    "alarm_control_panel.a": "disarmed",
    "vacuum.robi": "docked",
    "switch.ofen": "on",
    "switch.kuehlschrank": "on",
}


def told(steps) -> dict[str, tuple[str, list[str]]]:
    return {step.group_id: (step.text, step.entities) for step in steps}


def test_leaving_the_house():
    assert told(plan.leave_plan(CONFIG, "zu_hause", "abwesend", DAY.get)) == {
        "light": ("Ausschalten", ["light.a"]),
        "locks": ("Schließen und verriegeln", ["lock.tuer"]),
        "alarm": ("Scharf schalten", ["alarm_control_panel.a"]),
        "vacuum": ("Starten", ["vacuum.robi"]),
        "watch": ("Melden: noch an oder offen", ["switch.ofen"]),
    }


def test_nothing_to_do_is_no_step():
    states = {**DAY, "light.a": "off", "lock.tuer": "locked", "switch.ofen": "off"}
    states |= {"alarm_control_panel.a": "armed_away", "vacuum.robi": "cleaning"}
    assert plan.leave_plan(CONFIG, "zu_hause", "abwesend", states.get) == []


def test_unreadable_devices_are_named():
    steps = plan.leave_plan(CONFIG, "zu_hause", "nacht", {**DAY, "light.b": "unavailable"}.get)
    light = next(step for step in steps if step.group_id == "light")
    assert (light.entities, light.missing) == (["light.a"], ["light.b"])


def test_vacation_after_leaving_does_not_start_the_vacuum_again():
    away = {**DAY, "light.a": "off", "lock.tuer": "locked", "alarm_control_panel.a": "armed_away"}
    steps = told(plan.leave_plan(CONFIG, "abwesend", "urlaub", away.get))
    assert steps == {
        "kitchen": ("Ausschalten", ["switch.kaffee"]),
        "water": ("Ausschalten", ["switch.wasser"]),
        "watch": ("Melden: noch an oder offen", ["switch.ofen"]),
    }


def test_coming_home():
    away = {**DAY, "light.a": "off", "lock.tuer": "locked", "alarm_control_panel.a": "armed_away"}
    steps = told(plan.return_plan(CONFIG, "abwesend", {"light.a"}, away.get))
    assert steps == {
        "light": ("Wieder einschalten", ["light.a"]),  # light.b was off before
        "locks": ("Freigeben", ["lock.tuer"]),
        "alarm": ("Unscharf schalten", ["alarm_control_panel.a"]),
    }
    away["vacuum.robi"] = "cleaning"
    assert told(plan.return_plan(CONFIG, "abwesend", set(), away.get))["vacuum"] == (
        "Zurückschicken",
        ["vacuum.robi"],
    )


def test_lock_only_group_stays_locked_when_window_handles_are_released():
    actions = dict.fromkeys(("nacht", "abwesend", "urlaub"), "close")
    cfg = Configuration.from_dict({
        "groups": [
            {"id": "door", "actions": actions, "returns": "none", "entities": ["lock.door"]},
            {"id": "handles", "actions": actions, "returns": "arrival", "entities": ["lock.grip"]},
        ]
    })
    for state in actions:
        leave = plan.leave_plan(cfg, "zu_hause", state, lambda _: "unlocked")
        assert told(leave)["door"][1] == ["lock.door"]
        back = plan.return_plan(cfg, state, {"lock.door"}, lambda _: "locked")
        assert told(back) == {"handles": ("Freigeben", ["lock.grip"])}
        assert "door" not in plan.return_actions(cfg, state)
        assert not plan.return_plan(cfg, state, set(), lambda _: "locked", approach=True)


def test_way_back_from_vacation():
    states = {**DAY, "switch.wasser": "off", "switch.kaffee": "off"}
    steps = told(plan.return_plan(CONFIG, "urlaub", set(), states.get, approach=True))
    assert steps == {"water": ("Wieder einschalten", ["switch.wasser"])}


def test_control_finds_what_did_not_work():
    steps = told(plan.still_open(CONFIG, "abwesend", DAY.get))
    assert steps == {
        "light": ("Noch an", ["light.a"]),
        "locks": ("Noch offen", ["lock.tuer"]),
        "alarm": ("Nicht scharf", ["alarm_control_panel.a"]),
    }


def test_what_was_on_and_what_is_open():
    assert plan.currently_on(CONFIG, "abwesend", DAY.get) == {"light.a"}
    assert plan.currently_on(CONFIG, "urlaub", DAY.get) == {
        "light.a",
        "switch.kaffee",
        "switch.wasser",
    }
    states = {"binary_sensor.fenster": "on", "sensor.griff": "tilted"}
    assert plan.open_contacts(CONFIG, states.get) == ["binary_sensor.fenster", "sensor.griff"]
    states = {"binary_sensor.fenster": "off", "sensor.griff": "unavailable"}
    assert plan.open_contacts(CONFIG, states.get) == []


def test_protected_devices_never_appear():
    for state in ("abwesend", "nacht", "urlaub"):
        for steps in (
            plan.leave_plan(CONFIG, "zu_hause", state, DAY.get),
            plan.return_plan(CONFIG, state, set(DAY), DAY.get),
            plan.still_open(CONFIG, state, DAY.get),
        ):
            assert all("switch.kuehlschrank" not in step.entities for step in steps)


def test_what_counts_as_on():
    for state in ("on", "playing", "run", "heat", "unlocked", "open", "cleaning"):
        assert plan.is_on(state), state
    for state in (None, "unavailable", "unknown", "off", "standby", "docked", "inactive", "ready"):
        assert not plan.is_on(state), state
