"""Who is there, and which state is the house in?"""

from __future__ import annotations

import json
from datetime import timedelta

import pytest

from custom_components.iqhome.const import AWAY, GONE, HOME, NIGHT, PRESENT, UNKNOWN, VACATION
from custom_components.iqhome.engine import Engine, Memory, in_window

from .conftest import CONFIG, House


def test_leaving_needs_time_and_distance(house):
    house.everybody(False, 0.1)
    house.run(30)
    assert house.state == HOME  # no WLAN, but still in the garden
    house.everybody(False, 0.8)
    assert house.state == AWAY
    assert house.engine.memory.house_why == "Anna und Ben sind weg"


def test_short_wifi_loss_far_away_waits_two_minutes(house):
    house.everybody(False, 3)
    assert house.state == HOME
    house.run(1)
    assert house.state == HOME
    house.run(1)
    assert house.state == AWAY


def test_one_person_at_home_keeps_the_house(house):
    house.person("anna", False, 12)
    house.run(60)
    assert house.engine.memory.persons["anna"].state == GONE
    assert house.state == HOME


def test_same_wifi_name_far_away_does_not_open_the_house(house):
    """A hotspot with the name of the home WLAN, 22 km away."""
    house.everybody(False, 22.5)
    house.run(5)
    assert house.state == AWAY
    house.person("ben", True, 22.5)
    house.run(4)
    assert house.state == AWAY
    assert house.engine.memory.persons["ben"].state == GONE
    assert house.texts("conflict") == ["Ben: Zeichen widersprechen sich, bleibt weg"]
    # Straight into another WLAN: nothing to undo, nothing got stuck.
    house.person("ben", False, 22.5)
    house.run(200)
    assert house.state == AWAY
    assert len(house.texts("conflict")) == 1


def test_wrong_home_heals_itself(house):
    """Nobody saw the moment of leaving, e.g. because Home Assistant was restarting."""
    memory = Memory.from_dict(json.loads(json.dumps(house.engine.memory.to_dict())))
    house.engine = Engine(house.engine.config, memory)
    house.everybody(False, 22.5)
    house.run(3)
    assert house.state == AWAY


def test_phone_position_arrives_later_than_wifi(house):
    house.everybody(False, 8)
    house.run(5)
    house.person("anna", True, 6)  # position is old
    assert house.state == AWAY
    house.now += timedelta(seconds=40)
    house.person("anna", True, 0.05)
    assert house.state == HOME
    assert house.engine.memory.house_why == "Anna ist wieder da"
    assert house.texts("conflict") == []  # a short difference is normal


def test_coming_home_before_the_wifi_connects():
    """Phones often need some minutes for the WLAN. The rule for that is off by default."""
    house = House()
    house.everybody(False, 8)
    house.run(5)
    house.person("anna", False, 0)
    house.run(4)
    assert house.state == AWAY

    house = House(config={**CONFIG, "rules": {"arrival_radius_m": 200}})
    house.everybody(False, 8)
    house.run(5)
    house.person("anna", False, 0.3)
    assert house.state == AWAY
    house.person("anna", False, 0)
    assert house.state == HOME
    house.run(30)  # the WLAN never connects: that changes nothing
    assert house.state == HOME
    house.person("anna", False, 0.8)
    house.run(3)
    assert house.state == AWAY


def test_foreign_router_beats_the_arrival_radius():
    house = House(config={**CONFIG, "rules": {"arrival_radius_m": 200}})
    house.everybody(False, 8)
    house.run(5)
    house.person("anna", True, 0.1, router=False)
    assert house.state == AWAY


def test_router_decides_when_known(house):
    house.everybody(False, 8)
    house.run(5)
    house.person("anna", True, 8, router=False)
    assert house.state == AWAY
    house.person("anna", True, 8, router=True)
    assert house.state == HOME


@pytest.mark.parametrize(("wifi", "km"), [(None, 30), (False, None), (True, None), (None, None)])
def test_missing_signals_change_nothing(house, wifi, km):
    house.everybody(wifi, km)
    house.run(60)
    assert house.state == HOME
    assert house.engine.memory.persons["anna"].state == PRESENT


def test_unknown_person_keeps_the_house_occupied():
    config = {**CONFIG, "persons": [*CONFIG["persons"], {"id": "neu", "name": "Neu"}]}
    house = House(config=config)
    house.everybody(False, 30)
    house.run(10)
    assert house.engine.memory.persons["neu"].state == UNKNOWN
    assert house.state == HOME


def test_without_persons_the_house_is_never_empty():
    house = House(config={"persons": []})
    house.run(60)
    assert house.state == HOME


def test_guest_keeps_the_house_occupied(house):
    house.signals.guest = True
    house.everybody(False, 30)
    house.run(10)
    assert house.state == HOME
    house.signals.guest = False
    house.step()
    assert house.state == AWAY
    house.signals.guest = None  # sensor lost: nothing changes
    house.run(5)
    assert house.state == AWAY


def test_guest_by_button_reminds_once_a_day(house):
    house.engine.set_guest(True)
    house.until("23:00")
    assert len(house.texts("reminder")) == 1
    house.until("23:00")
    assert len(house.texts("reminder")) == 2
    house.engine.set_guest(False)
    house.step()
    assert house.texts("guest") == ["Besuch ist da", "Besuch ist weg"]


# ---------------------------------------------------------------------- night
def go_to_bed(house: House) -> None:
    house.until("22:30")
    house.motion("wake")
    house.motion("bed")


def test_night_after_bed_and_nine_quiet_minutes(house):
    go_to_bed(house)
    house.run(7)
    assert house.state == HOME
    house.run(3)
    assert house.state == NIGHT


def test_second_person_still_up_keeps_the_day(house):
    go_to_bed(house)
    house.run(5)
    house.motion("quiet")
    house.run(60)
    assert house.state == HOME  # the last motion was in the living room
    house.motion("wake")
    house.motion("bed")
    house.run(10)
    assert house.state == NIGHT


def test_bed_motion_during_the_day_is_no_night(house):
    house.until("15:00")
    house.motion("bed")
    house.run(120)
    assert house.state == HOME


def test_charging_phone_replaces_missing_bed_motion(house):
    house.until("22:30")
    house.motion("wake")
    house.signals.charging = {"anna"}
    house.signals.awake = True
    house.run(30)
    assert house.state == HOME  # TV is running
    house.signals.awake = False
    house.step()
    assert house.state == NIGHT
    assert "Handy lädt" in house.engine.memory.house_why


def test_phone_charging_somewhere_else_does_not_count(house):
    house.person("anna", False, 12)
    house.until("22:30")
    house.motion("wake")
    house.signals.charging = {"anna"}  # in the car
    house.run(30)
    assert house.state == HOME


def test_unreadable_sensors_are_not_silence(house):
    go_to_bed(house)
    house.sensors_lost()
    house.run(30)
    assert house.state == HOME
    house.sensors_back()
    house.run(8)
    assert house.state == HOME
    house.run(2)
    assert house.state == NIGHT


def test_restart_does_not_shorten_the_quiet_time(house):
    go_to_bed(house)
    house.run(5)
    house.restart()
    house.run(6)
    assert house.state == HOME
    house.run(5)
    assert house.state == NIGHT


def test_restart_in_the_morning_does_not_end_the_night(house):
    """Sensors come back as "on", but nobody saw a movement begin."""
    go_to_bed(house)
    house.until("05:30")
    house.restart()
    house.sensors_lost()
    house.sensors_back(on=True)
    assert house.state == NIGHT
    house.sensors_back()
    house.motion("wake")
    assert house.state == HOME


def test_short_walk_does_not_end_the_night(house):
    go_to_bed(house)
    house.run(10)
    house.until("02:00")
    house.motion("wake")
    assert house.state == NIGHT
    assert house.engine.memory.walk_since is not None
    house.run(10)
    assert house.engine.memory.walk_since is None
    assert house.texts("walk") == ["Kurzer Gang in der Nacht", "Wieder Ruhe"]


def test_walk_shortly_before_wake_time_stays_night(house):
    go_to_bed(house)
    house.until("04:56")
    house.motion("wake")
    house.until("05:30")
    assert house.state == NIGHT


def test_awake_before_wake_time_becomes_day(house):
    go_to_bed(house)
    house.until("04:56")
    house.motion("wake")
    house.until("05:01")
    house.motion("quiet")
    assert house.state == HOME


def test_getting_up(house):
    go_to_bed(house)
    house.until("06:30")
    assert house.state == NIGHT
    house.motion("wake")
    assert house.state == HOME
    assert house.engine.memory.house_why == "Jemand ist aufgestanden"


def test_late_homecomer_is_a_walk(house):
    house.person("ben", False, 12)
    house.run(3)
    go_to_bed(house)
    house.until("00:30")
    assert house.state == NIGHT
    house.person("ben", True, 0.02)
    assert house.state == NIGHT
    house.run(2)
    assert house.engine.memory.walk_since is not None  # still at the front door
    house.motion("wake")
    house.run(10)
    assert house.engine.memory.walk_since is None
    assert house.texts("walk")[0] == "Ben kommt spät heim"


def test_night_button_in_the_evening_counts_until_the_morning(house):
    house.until("20:00")
    house.engine.press_night(house.now)
    assert house.state == NIGHT
    house.motion("wake")
    assert house.state == NIGHT
    assert house.texts("walk") == ["Kurzer Gang in der Nacht"]
    house.until("07:00")
    house.motion("wake")
    assert house.state == HOME


def test_night_button_for_a_nap(house):
    house.until("14:00")
    house.engine.press_night(house.now)
    house.run(60)
    assert house.state == NIGHT
    house.motion("wake")
    assert house.state == HOME


def test_wake_button_does_not_fall_back_to_night(house):
    go_to_bed(house)
    house.run(10)
    assert house.state == NIGHT
    house.engine.press_wake(house.now)
    assert house.state == HOME
    house.run(30)
    assert house.state == HOME


def test_leaving_at_night(house):
    go_to_bed(house)
    house.run(10)
    house.everybody(False, 5.5)
    house.run(3)
    assert house.state == AWAY


# ------------------------------------------------------------------- children
def test_child_sleeps(house):
    house.signals.children["kim"] = True
    house.step()
    house.signals.children["kim"] = None
    house.step()
    assert house.engine.memory.children["kim"].asleep
    house.signals.children["kim"] = False
    house.step()
    assert house.texts("child") == ["Kim schläft", "Kim ist wach"]
    assert house.state == HOME


# ------------------------------------------------------------------- vacation
def test_day_trip_is_no_vacation(house):
    house.everybody(False, 180)
    house.until("21:59")
    assert house.state == AWAY
    house.everybody(False, 40)
    house.until("23:30")
    assert house.state == AWAY


def test_first_night_far_away_is_vacation(house):
    house.everybody(False, 180)
    house.until("22:00")
    assert house.state == VACATION
    house.run(24 * 60)
    assert house.state == VACATION


def test_both_have_to_be_far_away(house):
    house.person("anna", False, 180)
    house.person("ben", False, 20)
    house.until("23:00")
    assert house.state == AWAY
    house.person("ben", False, None)
    house.until("23:30")
    assert house.state == AWAY


def test_way_back_is_reported_once(house):
    house.everybody(False, 180)
    house.until("22:00")
    house.until("15:00")
    house.person("ben", False, 60)
    house.person("ben", False, 80)
    house.person("ben", False, 50)
    assert house.texts("approach") == ["Ihr seid auf dem Rückweg"]
    house.person("ben", True, 0.1)
    assert house.state == HOME


def test_planned_vacation_starts_when_everybody_left(house):
    house.engine.set_vacation(True, "2026-01-14", house.now)
    house.run(30)
    assert house.state == HOME
    house.everybody(False, 12)
    house.run(3)
    assert house.state == VACATION
    house.until("12:00")  # 11th
    house.until("12:00")  # 12th
    house.until("12:00")  # 13th
    house.until("04:59")
    assert house.state == VACATION
    house.until("05:00")  # 14th, day of return
    assert house.state == AWAY
    assert not house.engine.memory.vacation_manual


def test_vacation_ended_by_hand_does_not_restart_the_same_night(house):
    house.everybody(False, 180)
    house.until("23:00")
    house.engine.set_vacation(False, "", house.now)
    house.run(120)
    assert house.state == AWAY
    house.until("22:00")
    assert house.state == VACATION


def test_return_date_in_the_past_is_refused(house):
    with pytest.raises(ValueError):
        house.engine.set_vacation(True, "2026-01-01", house.now)
    with pytest.raises(ValueError):
        house.engine.set_vacation(True, "morgen", house.now)


# --------------------------------------------------------------------- memory
def test_memory_survives_a_restart(house):
    house.everybody(False, 180)
    house.until("23:00")
    data = json.loads(json.dumps(house.engine.memory.to_dict()))
    engine = Engine(house.engine.config, Memory.from_dict(data))
    assert engine.memory.to_dict() == house.engine.memory.to_dict()
    assert engine.evaluate(house.signals, house.now) == []


def test_broken_memory_starts_fresh():
    memory = Memory.from_dict({"house": "unsinn", "persons": [1], "children": {"a": 5}, "x": 1})
    assert memory.house == HOME
    assert memory.persons == {}


def test_window_across_midnight(house):
    at = house.now.replace
    assert in_window(at(hour=23, minute=0), "21:00", "05:00")
    assert in_window(at(hour=4, minute=59), "21:00", "05:00")
    assert not in_window(at(hour=5, minute=0), "21:00", "05:00")
    assert not in_window(at(hour=20, minute=59), "21:00", "05:00")
