"""What the automations of today really switch."""

from __future__ import annotations

from types import SimpleNamespace

from custom_components.iqhome import plan
from custom_components.iqhome.devices import BY_HAND, ELSEWHERE, DeviceWatch
from custom_components.iqhome.models import Configuration

LAMPS = [f"light.lampe_{number}" for number in range(6)]
CONFIG = Configuration.from_dict(
    {
        "groups": [
            {
                "id": "light", "name": "Licht", "entities": LAMPS, "returns": "motion",
                "actions": {"abwesend": "off", "nacht": "off", "urlaub": "off"},
            },
            {
                "id": "locks", "name": "Schlösser", "entities": ["lock.tuer"],
                "actions": {"abwesend": "close", "nacht": "close", "urlaub": "close"},
            },
            {
                "id": "protected", "name": "Tabu", "entities": ["switch.server"],
                "actions": {"abwesend": "never", "nacht": "never", "urlaub": "never"},
            },
        ]
    }
)


def by(context_id: str = "x", parent: str | None = None, user: str | None = None):
    return SimpleNamespace(id=context_id, parent_id=parent, user_id=user)


def test_everything_one_automation_switches_is_one_entry():
    watch = DeviceWatch()
    watch.automation_started("a1", "Alles aus")
    watch.automation_started("a1", "Skript darin")
    for number, lamp in enumerate(LAMPS):
        watch.changed(1000 + number, lamp, "on", "off", by("a1"))
    watch.changed(1007, "lock.tuer", "unlocked", "locked", by("b", parent="a1"))
    assert watch.finished(CONFIG, 1015) == []
    ((bundle, groups),) = watch.finished(CONFIG, 1025)
    assert (bundle.by, bundle.start) == ("Alles aus", 1000)
    assert [(item["group"], len(item["off"]), item["words"]) for item in groups] == [
        ("Licht", 6, ["an", "aus"]), ("Schlösser", 1, ["auf", "zu"])
    ]
    assert watch.finished(CONFIG, 2000) == []


def test_daily_life_is_not_worth_an_entry():
    watch = DeviceWatch()
    watch.automation_started("a1", "Flur Bewegung")
    watch.changed(1000, LAMPS[0], "off", "on", by("a1"))  # one lamp by motion
    watch.changed(1000, LAMPS[0], "on", "on", by("a1"))  # only brighter
    watch.changed(1001, "switch.server", "on", "off", by(user="u"))  # never touched
    watch.changed(1002, LAMPS[1], "unavailable", "on", by())  # came back from nowhere
    assert watch.finished(CONFIG, 1100) == []
    # Somebody turns the key: that belongs to the topic doors and alarm.
    watch.changed(1200, "lock.tuer", "locked", "unlocked", by())
    ((bundle, groups),) = watch.finished(CONFIG, 1300)
    assert (bundle.by, groups[0]["on"], groups[0]["secure"]) == (ELSEWHERE, ["lock.tuer"], True)
    assert watch.source_of(by(user="u")) == BY_HAND


def test_real_switching_is_matched_to_the_change_of_the_house():
    watch = DeviceWatch()
    states = {**dict.fromkeys(LAMPS, "on"), "lock.tuer": "unlocked", LAMPS[0]: "off"}
    watch.automation_started("a1", "Alles aus")
    watch.changed(900, LAMPS[0], "on", "off", by("a1"))  # already before IQHome
    steps = plan.leave_plan(CONFIG, "zu_hause", "abwesend", states.get)
    devices = watch.expect(CONFIG, steps, plan.leave_actions(CONFIG, "abwesend"), 1000)
    assert [item["group"] for item in devices] == ["Licht", "Schlösser"]
    lights, locks = ({item["id"]: item for item in group["items"]} for group in devices)
    assert (lights[LAMPS[0]]["ts"], lights[LAMPS[0]]["by"]) == (900, "Alles aus")
    assert lights[LAMPS[1]]["ts"] is None

    assert watch.changed(1500, LAMPS[1], "on", "off", by("a1"))
    assert not watch.changed(1501, LAMPS[2], "off", "on", by("a1"))  # the wrong direction
    assert (lights[LAMPS[1]]["ts"], lights[LAMPS[2]]["ts"]) == (1500, None)
    assert not watch.changed(9000, "lock.tuer", "unlocked", "locked", by())  # much too late
    assert locks["lock.tuer"]["ts"] is None


def test_a_new_state_ends_the_waiting():
    watch = DeviceWatch()
    states = dict.fromkeys(LAMPS, "on")
    steps = plan.leave_plan(CONFIG, "zu_hause", "abwesend", states.get)
    watch.expect(CONFIG, steps, plan.leave_actions(CONFIG, "abwesend"), 1000)
    watch.stop_waiting()
    assert not watch.changed(1100, LAMPS[1], "on", "off", by())
