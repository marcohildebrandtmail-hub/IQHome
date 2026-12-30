"""Is this person really gone, or only in the garden? Cases taken from real days."""

from __future__ import annotations

import json
from dataclasses import replace
from datetime import datetime, timedelta

import pytest

from custom_components.iqhome.const import (
    AT_HOUSE,
    AWAY,
    COMING,
    FAR,
    GONE,
    HOME,
    IN_HOUSE,
    NEARBY,
    PRESENT,
)
from custom_components.iqhome.engine import HOTSPOT_DAYS, MAX_LEARNED, Engine, Memory
from custom_components.iqhome.models import Configuration
from custom_components.iqhome.presence import (
    NAME,
    NONE,
    OTHER,
    ROUTER,
    PersonSignals,
    _where,
    evidence,
)

from .conftest import CAMERA, CONFIG, DOOR, INSIDE, SMART, House


# ------------------------------------------------------------------- garden
def test_in_the_garden_without_wifi_is_at_home(smart):
    smart.phone("anna", NONE, 60)
    smart.run(71)
    assert (smart.state_of("anna"), smart.place_of("anna")) == (PRESENT, AT_HOUSE)
    smart.phone("anna", NAME, 15)
    assert smart.place_of("anna") == IN_HOUSE
    assert smart.texts("person") == ["Anna ist da", "Ben ist da"]


def test_a_walk_around_the_block_is_nearby(smart):
    smart.phone("anna", NONE, 30)
    smart.wait(40)
    smart.phone("anna", NONE, 194)
    smart.run(13)
    assert (smart.state_of("anna"), smart.place_of("anna")) == (PRESENT, NEARBY)


def test_lost_wifi_without_a_new_position_is_not_leaving(smart):
    smart.change("anna", network=NONE)
    smart.run(60)
    assert smart.state_of("anna") == PRESENT


# ------------------------------------------------------------------- leaving
def test_leaving_on_foot_needs_distance_and_time(smart):
    smart.phone("anna", NONE, 700)
    smart.run(1)
    assert smart.state_of("anna") == PRESENT
    smart.run(1)
    assert smart.state_of("anna") == GONE


def test_leaving_by_car_is_seen_before_the_position(smart):
    smart.change("anna", car="Rotes Auto")
    smart.wait(60)
    assert smart.state_of("anna") == PRESENT  # still in the garage
    smart.change("anna", network=NONE)
    smart.wait(30)
    assert (smart.state_of("anna"), smart.place_of("anna")) == (GONE, FAR)
    assert smart.engine.memory.persons["anna"].why == "sitzt im Auto (Rotes Auto), WLAN ist weg"
    smart.phone("anna", NONE, 240, car="Rotes Auto")
    assert smart.place_of("anna") == FAR  # driving away is not coming home


def test_the_car_tells_when_the_phone_is_not_connected_to_it(smart):
    smart.signals.cars["blau"] = True
    smart.step()
    smart.wait(60)
    for person_id in ("anna", "ben"):
        smart.change(person_id, network=NONE)
    smart.wait(45)
    assert smart.state_of("ben") == GONE
    # Anna usually takes the other car, but lost the WLAN at the same moment.
    assert smart.state_of("anna") == GONE
    assert smart.engine.memory.persons["anna"].why == "zusammen mit Ben weggefahren"
    assert smart.state == AWAY


def test_nobody_leaves_with_somebody_who_came_back(smart):
    smart.change("ben", car="Blaues Auto")
    smart.change("ben", network=NONE)
    smart.wait(45)
    assert smart.state_of("ben") == GONE
    smart.change("ben", here="Klingel", car="")  # recognised at the door, still without WLAN
    assert smart.state_of("ben") == PRESENT
    smart.engine.memory.persons["ben"].wifi_lost_at = smart.now.timestamp()
    smart.change("anna", network=NONE)
    smart.wait(45)
    assert smart.state_of("anna") == PRESENT


def test_only_who_was_far_away_can_be_on_the_way_home(smart):
    """Right after leaving everybody is still near the house."""
    smart.phone("anna", NONE, 2500)  # one wrong position, long before
    smart.phone("anna", NAME, 5)
    smart.change("ben", car="Blaues Auto")
    for person_id in ("ben", "anna"):
        smart.change(person_id, network=NONE)
    smart.wait(60)
    assert smart.state_of("anna") == GONE
    smart.phone("anna", NONE, 240)
    assert smart.place_of("anna") == FAR
    smart.phone("anna", NONE, 900)
    assert smart.place_of("anna") == FAR
    smart.phone("anna", NONE, 240)
    assert smart.place_of("anna") == COMING


def test_somebody_else_takes_the_car(smart):
    """Ben drives away while Anna is in the garden for ten minutes already."""
    smart.phone("anna", NONE, 40)
    smart.run(10)
    smart.change("ben", car="Blaues Auto")
    smart.change("ben", network=NONE)
    smart.wait(45)
    assert (smart.state_of("ben"), smart.state_of("anna")) == (GONE, PRESENT)


def test_a_new_position_at_the_house_beats_the_car(smart):
    smart.change("anna", car="Rotes Auto")
    smart.change("anna", network=NONE)
    smart.wait(15)
    smart.phone("anna", NONE, 20, car="Rotes Auto")  # washing the car
    smart.run(30)
    assert smart.state_of("anna") == PRESENT


def test_the_phone_forgets_to_report_but_the_car_is_far_away(smart):
    smart.signals.cars["rot"] = True
    smart.change("anna", car="Auto")
    assert smart.engine.memory.persons["anna"].car_id == "rot"
    smart.run(4)
    smart.signals.cars_far = {"rot": True}
    smart.step()
    assert smart.state_of("anna") == GONE
    assert smart.engine.memory.persons["anna"].why == "unterwegs mit Rotes Auto"
    smart.run(40)
    assert smart.state_of("anna") == GONE
    # Back again: the phone is faster than the car.
    smart.phone("anna", NAME, 20, car="Auto")
    assert smart.state_of("anna") == PRESENT


# ------------------------------------------------- a phone without coordinates
def test_a_phone_that_only_names_its_zone_leaves_and_comes_back(smart):
    smart.zone("anna", NAME, home=True)
    smart.zone("anna", NONE)
    smart.run(1)
    assert smart.state_of("anna") == PRESENT
    smart.run(1)
    assert (smart.state_of("anna"), smart.place_of("anna")) == (GONE, FAR)
    assert smart.engine.memory.persons["anna"].why == "laut Handy nicht zu Hause"
    smart.zone("anna", OTHER, "Arbeit")
    assert smart.engine.memory.persons["anna"].why == "laut Handy in „Arbeit“"
    smart.run(1)
    smart.zone("anna", NONE, home=True)
    assert smart.place_of("anna") == COMING
    smart.zone("anna", NAME, home=True)
    assert smart.place_of("anna") == IN_HOUSE


def test_the_zone_alone_brings_somebody_home_without_wifi(smart):
    smart.zone("anna", NONE)
    smart.run(3)
    smart.zone("anna", NONE, home=True)
    smart.run(9)
    assert smart.state_of("anna") == GONE  # the zone may be larger than the garden
    smart.run(1)
    assert (smart.state_of("anna"), smart.place_of("anna")) == (PRESENT, AT_HOUSE)


def test_the_zone_of_a_phone_without_any_wifi_sensor(smart):
    smart.phone("anna", None, None)
    smart.zone("anna", None)
    smart.engine.memory.persons["anna"].net = ""
    smart.run(3)
    assert smart.state_of("anna") == GONE
    smart.zone("anna", None, home=True)
    smart.run(1)
    assert smart.place_of("anna") == AT_HOUSE


def test_our_router_is_believed_more_than_a_zone(smart):
    smart.phone("anna", ROUTER, None)
    smart.zone("anna", ROUTER)
    smart.run(29)
    assert smart.place_of("anna") == IN_HOUSE
    assert "nicht zu Hause" in smart.engine.memory.persons["anna"].odd
    smart.run(5)  # but a phone may also forget to report that the WLAN is gone
    assert smart.state_of("anna") == GONE


def test_a_hotspot_with_our_name_and_a_phone_that_only_names_its_zone(smart):
    smart.zone("anna", NAME, home=True)
    smart.zone("anna", NAME)
    smart.run(29)
    assert smart.state_of("anna") == PRESENT  # confirmed at home, the zone may be wrong
    smart.run(5)
    assert smart.state_of("anna") == GONE
    assert "Hotspot" in smart.engine.memory.persons["anna"].odd
    smart.zone("anna", NAME, home=True)
    assert smart.place_of("anna") == IN_HOUSE


def test_who_drives_along_is_still_in_the_zone_for_a_while(smart):
    for person_id in ("anna", "ben"):
        smart.zone(person_id, NAME, home=True)
    smart.run(20)
    smart.change("ben", car="Blaues Auto")
    for person_id in ("anna", "ben"):
        smart.change(person_id, network=NONE)
    smart.wait(45)
    assert smart.state_of("anna") == GONE
    smart.zone("anna", NONE, home=True)  # the zone is larger than the garden
    smart.run(8)
    assert smart.state_of("anna") == GONE
    smart.zone("anna", NONE)
    smart.run(30)
    assert smart.texts("person")[2:] == ["Ben ist weg", "Anna ist weg"]


def test_a_phone_that_never_told_a_position_is_like_one_without_the_app():
    house = House(config=SMART)
    for person_id in ("anna", "ben"):
        house.engine.memory.persons[person_id].position_at = None
        house.phone(person_id, NONE, None)
    house.run(9)
    assert house.state == HOME
    house.run(2)
    assert (house.state, house.state_of("anna")) == (AWAY, GONE)
    house.run(60)
    assert house.engine.memory.persons["anna"].why == "nicht mehr im WLAN"


# ------------------------------------------------------------------ silence
def test_an_old_position_does_not_count_forever(smart):
    smart.change("anna", network=NONE)
    smart.run(5 * 60, every=5)
    assert (smart.state_of("anna"), smart.engine.memory.persons["anna"].odd) == (PRESENT, "")
    smart.run(6 * 60, every=5)
    assert smart.state_of("anna") == PRESENT
    assert "Unsicher" in smart.engine.memory.persons["anna"].odd
    smart.run(65, every=5)
    memory = smart.engine.memory.persons["anna"]
    assert (memory.state, memory.odd) == (GONE, "")
    assert memory.why == "seit 12 Std. kein WLAN und kein neuer Standort"
    smart.run(60 * 24, every=10)
    assert (memory.state, memory.why) == (
        GONE, "seit 12 Std. kein WLAN und kein neuer Standort"
    )


def test_a_position_that_disappears_does_not_count_forever(smart):
    smart.phone("anna", NONE, 20)
    smart.phone("anna", NONE, None)
    smart.run(11 * 60, every=5)
    assert smart.state_of("anna") == PRESENT
    smart.run(65, every=5)
    assert smart.state_of("anna") == GONE
    smart.phone("anna", NONE, None)
    assert "kein neuer Standort" in smart.engine.memory.persons["anna"].why


def test_a_whole_day_in_the_garden_without_wifi(smart):
    for _ in range(4):
        smart.phone("anna", NONE, 40)
        smart.run(6 * 60, every=5)
    assert (smart.state_of("anna"), smart.place_of("anna")) == (PRESENT, AT_HOUSE)


def test_a_new_position_after_the_silence_brings_the_person_back(smart):
    smart.change("anna", network=NONE)
    smart.run(13 * 60, every=5)
    assert smart.state_of("anna") == GONE
    smart.phone("anna", NONE, 20)
    smart.run(1)
    assert (smart.state_of("anna"), smart.place_of("anna")) == (PRESENT, AT_HOUSE)


def test_another_wifi_with_an_old_position_is_not_home(smart):
    smart.change("anna", network=OTHER)
    smart.run(115, every=5)
    assert smart.state_of("anna") == PRESENT
    assert "Unsicher" in smart.engine.memory.persons["anna"].odd
    smart.run(10, every=5)
    assert smart.state_of("anna") == GONE
    assert "anderen WLAN" in smart.engine.memory.persons["anna"].why


def test_the_wifi_of_the_neighbours_seen_from_the_garden(smart):
    smart.change("anna", network=OTHER)
    smart.phone("anna", OTHER, 60)  # told its position from there: only silence counts
    smart.run(11 * 60, every=5)
    assert smart.state_of("anna") == PRESENT


def test_the_silence_starts_anew_when_somebody_is_seen_at_the_door(smart):
    smart.change("anna", network=NONE)
    smart.run(11 * 60, every=5)
    smart.change("anna", here="Empfänger")
    smart.change("anna", here="")
    smart.run(11 * 60, every=5)
    assert smart.state_of("anna") == PRESENT


def test_the_silence_survives_a_restart(smart):
    smart.change("anna", network=NONE)
    smart.run(10 * 60, every=5)
    smart.engine = Engine(
        smart.engine.config, Memory.from_dict(json.loads(json.dumps(smart.engine.memory.to_dict())))
    )
    smart.change("anna", position_at=None)  # the restored position looks new, but is not
    smart.run(110, every=5)
    assert smart.state_of("anna") == PRESENT
    smart.run(20, every=5)
    assert smart.state_of("anna") == GONE


def test_an_update_does_not_make_an_old_silence_count_at_once(smart):
    smart.change("anna", network=NONE)
    smart.run(20 * 60 / 2, every=5)
    memory = smart.engine.memory.persons["anna"]
    memory.position_at = None  # as version 0.2.0 left it
    memory.wifi_lost_at -= 40 * 3600
    memory.since = memory.place_since = memory.wifi_lost_at
    smart.change("anna", position_at=None)
    smart.run(11 * 60, every=5)
    assert smart.state_of("anna") == PRESENT


# ------------------------------------------------------------------ hotspot
def test_same_wifi_name_far_away_does_not_open_the_house(smart):
    """A hotspot with the name of the home WLAN, 22 km away."""
    smart.everybody(False, 22.5)
    smart.run(5)
    assert smart.state == AWAY
    smart.phone("ben", NAME, 22500)
    smart.run(4)
    assert (smart.state, smart.state_of("ben")) == (AWAY, GONE)
    assert "Hotspot" in smart.engine.memory.persons["ben"].odd
    smart.phone("ben", OTHER, 22500)  # straight into another WLAN
    smart.run(200)
    assert (smart.state, smart.state_of("ben")) == (AWAY, GONE)
    assert smart.engine.memory.persons["ben"].odd == ""


def test_hotspot_with_an_old_position(smart):
    smart.everybody(False, 22.5)
    smart.run(5)
    smart.change("ben", network=NAME)  # no new position yet
    smart.run(10)
    assert smart.state_of("ben") == GONE


def test_leaving_while_a_hotspot_takes_over_the_name(smart):
    """The passenger's phone changes from the house to the hotspot in the car."""
    smart.phone("ben", NAME, 1500)
    smart.run(1)
    assert smart.state_of("ben") == PRESENT  # a position may jump
    assert "springt" in smart.engine.memory.persons["ben"].odd
    smart.phone("ben", NAME, 4000)
    smart.run(5)
    assert smart.state_of("ben") == GONE


def test_the_own_router_beats_a_jumping_position(smart):
    smart.phone("anna", ROUTER, 900)
    smart.run(2)
    assert smart.state_of("anna") == PRESENT


# ------------------------------------------------------------------- arrival
def test_position_arrives_later_than_the_wifi(smart):
    smart.everybody(False, 8)
    smart.run(5)
    smart.change("anna", network=NAME)
    assert smart.state_of("anna") == GONE
    smart.wait(30)
    smart.phone("anna", NAME, 50)
    assert smart.state == HOME
    assert smart.engine.memory.house_why == "Anna ist wieder da"


def test_the_router_is_enough_to_come_home(smart):
    smart.everybody(False, 8)
    smart.run(5)
    smart.change("anna", network=ROUTER)
    assert smart.state_of("anna") == PRESENT


def drive_home(house: House, person_id: str = "anna") -> None:
    house.everybody(False, 8)
    house.run(5)
    house.phone(person_id, NONE, 220, car="Rotes Auto")
    house.wait(15)
    assert (house.state_of(person_id), house.place_of(person_id)) == (GONE, COMING)


def test_driving_past_the_house_is_not_coming_home(smart):
    drive_home(smart)
    smart.phone("anna", NONE, 90, car="Rotes Auto")
    smart.wait(30)
    smart.phone("anna", NONE, 900, car="Rotes Auto")
    smart.wait(30)
    assert smart.place_of("anna") == FAR
    assert smart.texts("person") == ["Anna ist da", "Ben ist da", "Anna ist weg", "Ben ist weg"]


@pytest.mark.parametrize(
    ("where", "entity", "why"), [("doors", DOOR, "Haustür"), ("cameras", CAMERA, "Kamera Einfahrt")]
)
def test_a_door_or_a_camera_completes_the_way_home(smart, where, entity, why):
    drive_home(smart)
    smart.pulse(where, entity)
    assert smart.state_of("anna") == PRESENT
    assert why in smart.engine.memory.persons["anna"].why
    # Still sitting in the car without WLAN: that is not leaving again.
    smart.wait(120)
    assert smart.state_of("anna") == PRESENT


def test_the_postman_does_not_bring_anybody_home(smart):
    smart.everybody(False, 8)
    smart.run(5)
    smart.pulse("cameras", CAMERA)
    smart.pulse("doors", DOOR)
    smart.run(5)
    assert smart.state == AWAY


def test_at_the_house_without_wifi(smart):
    drive_home(smart)
    smart.phone("anna", NONE, 10)
    assert smart.state_of("anna") == GONE
    smart.run(1)
    assert (smart.state_of("anna"), smart.place_of("anna")) == (PRESENT, AT_HOUSE)


def test_recognised_at_the_door(smart):
    drive_home(smart)
    smart.change("anna", here="Empfänger")
    assert smart.engine.memory.persons["anna"].why == "an der Tür erkannt (Empfänger)"
    assert smart.state == HOME


# ------------------------------------------------------ phones without the app
def test_visitor_is_recognised_by_the_router(smart):
    smart.signals.persons["gast"] = PersonSignals(lan=False)
    smart.run(15)
    assert smart.texts("guest") == []
    smart.change("gast", lan=True)
    assert smart.engine.memory.guest_why == "Gast ist da"
    smart.change("gast", lan=False)
    smart.run(9)
    assert smart.engine.memory.guest  # phones sleep
    why = smart.engine.memory.persons["gast"].why
    assert why == "Handy gerade nicht im WLAN, gilt erst nach 10 Min. als weg"
    smart.run(1)
    assert smart.texts("guest") == ["Besuch ist da", "Besuch ist weg"]


def test_known_visitor_keeps_the_house_occupied(smart):
    smart.signals.persons["gast"] = PersonSignals(lan=True)
    smart.step()
    smart.everybody(False, 30)
    smart.run(120)
    assert smart.state == HOME
    assert smart.engine.memory.persons["gast"].state == PRESENT


# ------------------------------------------------------------ still somebody in
def leave(house: House) -> None:
    for person_id in ("anna", "ben"):
        house.change(person_id, network=NONE)
    house.signals.cars.update(rot=True, blau=True)
    house.step()


def test_motion_alone_never_reverses_confirmed_absence(smart):
    leave(smart)
    smart.pulse("doors", DOOR)
    smart.wait(60)
    assert smart.state == AWAY
    smart.wait(20)
    smart.pulse("inside", INSIDE)
    smart.wait(60)
    smart.pulse("inside", INSIDE)
    assert smart.state == AWAY
    smart.change("anna", network=NAME)
    assert smart.state == HOME


def test_garage_occupied_before_departure_and_during_long_stay(smart):
    house = smart.engine.config.house
    house.garage_motion_entity, house.garage_door_entity = INSIDE, DOOR
    smart.pulse("doors", DOOR)
    smart.wait(10)
    smart.signals.inside[INSIDE] = True
    smart.step()
    leave(smart)
    smart.run(35)
    assert smart.state == HOME
    smart.signals.inside[INSIDE] = False
    smart.step()
    assert smart.state == AWAY
    smart.pulse("doors", DOOR)
    smart.pulse("inside", INSIDE)
    assert smart.state == AWAY


def test_garage_movement_after_closing_delays_departure(smart):
    house = smart.engine.config.house
    house.garage_motion_entity, house.garage_door_entity = INSIDE, DOOR
    leave(smart)
    smart.pulse("doors", DOOR, seconds=4)
    smart.wait(3)
    smart.pulse("inside", INSIDE, seconds=3)
    smart.run(2)
    assert smart.state == HOME
    smart.run(31)
    assert smart.state == AWAY


def test_motion_before_a_walk_from_the_garden_is_nobody_inside(smart):
    """The WLAN was lost hours ago in the garden, not when they left."""
    for person_id in ("anna", "ben"):
        smart.phone(person_id, NONE, 40)
    smart.run(60)
    smart.motion("inside")
    smart.run(60)
    for person_id in ("anna", "ben"):
        smart.phone(person_id, NONE, 900)
    smart.run(3)
    assert smart.state == AWAY


def test_motion_later_does_not_bring_the_house_back(smart):
    """A burglar moves too."""
    leave(smart)
    smart.run(30)
    smart.pulse("doors", DOOR)
    for _ in range(4):
        smart.pulse("inside", INSIDE)
        smart.run(2)
    assert smart.state == AWAY


def test_a_driving_robot_is_nobody(smart):
    smart.signals.inside = {INSIDE: None}
    leave(smart)
    smart.run(8)
    assert smart.state == AWAY
    assert smart.texts("still") == []


# -------------------------------------------------------------- guest by hand
def test_guest_by_hand_ends_the_next_morning(smart):
    smart.engine.set_guest(True, "", "Anna", smart.now)
    smart.step()
    assert smart.engine.memory.guest_why == "von Hand eingeschaltet (Anna)"
    smart.until("23:00")
    assert smart.engine.memory.guest
    smart.until("10:00")
    assert not smart.engine.memory.guest_manual
    assert smart.texts("guest") == [
        "Besuch ist da", "„Besuch“ von Hand ist beendet", "Besuch ist weg"
    ]


def test_guest_pressed_by_mistake_while_everybody_is_far_away(smart):
    """This held the empty house on „Zu Hause“ for a whole night."""
    smart.everybody(False, 73)
    smart.until("22:16")
    smart.engine.set_guest(True, "", "", smart.now)
    smart.run(10)
    assert smart.state != HOME
    smart.run(10)
    assert not smart.engine.memory.guest_manual
    assert smart.texts("guest") == ["„Besuch“ von Hand ist beendet"]


def test_guest_who_comes_while_everybody_is_away(smart):
    smart.everybody(False, 12)
    smart.run(5)
    smart.engine.set_guest(True, "", "", smart.now)
    smart.run(5)
    assert smart.state == AWAY
    smart.pulse("doors", DOOR)
    assert smart.state == HOME
    smart.run(50)
    assert smart.state == HOME
    smart.run(15)  # an hour by day without any motion
    assert smart.state == AWAY


def test_guest_who_sleeps_does_not_have_to_move(smart):
    smart.engine.set_guest(True, "2026-01-12", "", smart.now)
    smart.step()
    smart.everybody(False, 30)
    smart.until("21:30")
    assert smart.state == AWAY
    smart.engine.set_guest(True, "2026-01-12", "", smart.now)
    smart.pulse("inside", INSIDE)
    assert smart.state == HOME
    smart.until("07:30")
    assert smart.state == HOME
    smart.until("12:00")
    assert smart.state == AWAY
    smart.pulse("inside", INSIDE)
    assert smart.state == AWAY


def test_a_forgotten_guest_switch_does_not_hold_the_empty_house(smart):
    smart.signals.guest = True
    smart.everybody(False, 30)
    smart.run(30)
    assert smart.state == HOME
    smart.run(40)
    assert smart.state == AWAY


@pytest.mark.parametrize("unavailable", [True, False])
def test_visit_does_not_restart_at_night_or_after_restart(smart, unavailable):
    smart.signals.guest = True
    smart.signals.guest_sources = {"a": ("Schalter", True)}
    smart.everybody(False, 30)
    smart.run(70)
    assert smart.state == AWAY
    if unavailable:
        smart.signals.guest = None
        smart.signals.guest_sources = {"a": ("Schalter", None)}
    smart.restart()
    smart.until("22:01")
    smart.pulse("inside", INSIDE)
    assert smart.state == AWAY
    smart.signals.guest = True
    smart.signals.guest_sources = {"a": ("Schalter", True)}
    smart.step()
    assert smart.state == AWAY
    smart.signals.guest_sources["b"] = ("Neues Zeichen", True)
    smart.step()
    assert smart.state == HOME
    assert smart.engine.memory.guest_why == "„Neues Zeichen“"


def test_guest_date_in_the_past_is_refused(smart):
    with pytest.raises(ValueError):
        smart.engine.set_guest(True, "2026-01-09", "", smart.now)


# ------------------------------------------------------------- correct, learn
def test_correcting_a_person_counts_until_the_signs_change(smart):
    smart.engine.correct("anna", GONE, smart.signals, smart.now)
    smart.run(30)
    assert smart.state_of("anna") == GONE
    smart.change("anna", network=NONE)
    smart.change("anna", network=NAME)
    assert smart.state_of("anna") == PRESENT
    with pytest.raises(ValueError):
        smart.engine.correct("niemand", GONE, smart.signals, smart.now)


def test_a_correction_survives_a_sensor_that_is_gone_for_a_while(smart):
    before = smart.signals.persons["anna"]
    smart.engine.correct("anna", GONE, smart.signals, smart.now)
    for unreadable in (
        replace(before, network=None),
        replace(before, distance_m=None, exact=False, position_at=None),
        PersonSignals(),  # everything, like after a restart
    ):
        smart.signals.persons["anna"] = unreadable
        smart.run(5)
        assert smart.state_of("anna") == GONE
        smart.signals.persons["anna"] = before
        smart.run(5)
        assert smart.state_of("anna") == GONE


def test_a_correction_ends_with_a_sign_nobody_could_read_before(smart):
    smart.change("anna", network=None, distance_m=None, exact=False, position_at=None)
    smart.engine.correct("anna", PRESENT, smart.signals, smart.now)
    smart.run(30)
    assert smart.state_of("anna") == PRESENT
    smart.phone("anna", NONE, 22500)
    smart.run(3)
    assert smart.state_of("anna") == GONE


def test_a_correction_outlasts_the_text_of_the_door(smart):
    """„Anna an der Tür“ only stands for a minute. That it disappears is no news."""
    smart.change("anna", here="Empfänger")
    smart.engine.correct("anna", GONE, smart.signals, smart.now)
    smart.change("anna", here="")
    smart.run(5)
    assert smart.state_of("anna") == GONE


@pytest.mark.parametrize(
    ("pressed", "ends"),
    [
        ("2026-01-10 21:00", "2026-01-11 10:00"),
        ("2026-01-10 23:59", "2026-01-11 10:00"),
        ("2026-01-11 00:30", "2026-01-11 10:00"),  # still the same night
        ("2026-01-11 04:59", "2026-01-11 10:00"),
        ("2026-01-11 05:00", "2026-01-12 10:00"),
        ("2026-01-11 09:55", "2026-01-12 10:00"),  # not after five minutes
        ("2026-03-29 00:30", "2026-03-29 10:00"),  # the clocks change in this night
        ("2026-10-25 00:30", "2026-10-25 10:00"),
    ],
)
def test_guests_by_hand_end_after_this_night(pressed, ends):
    house = House(pressed)
    house.engine.set_guest(True, "", "", house.now)
    until = datetime.fromtimestamp(house.engine.memory.guest_until, house.now.tzinfo)
    assert until.strftime("%Y-%m-%d %H:%M") == ends


def test_guests_end_in_the_future_whatever_the_settings_say():
    house = House("2026-01-11 03:00", {**CONFIG, "rules": {"guest_ends": "02:00"}})
    house.engine.set_guest(True, "", "", house.now)
    assert house.engine.memory.guest_until == (house.now + timedelta(hours=23)).timestamp()


OUR_ROUTER, STRANGE_ROUTER = "aa:aa:aa:aa:aa:aa", "bb:bb:bb:bb:bb:bb"


def settings(house: House, *names: str) -> Configuration:
    data = house.engine.config.to_dict()
    data["house"]["wifi_names"] = list(names)
    return Configuration.from_dict(data)


def test_our_routers_are_learned(smart):
    smart.phone("anna", NAME, 5, wifi_name="Heimnetz", router_id=OUR_ROUTER)
    smart.run(50)
    assert smart.engine.known_routers() == set()
    smart.run(15)
    assert smart.engine.known_routers() == {OUR_ROUTER}
    learned = json.dumps(smart.engine.memory.to_dict()["learned"])
    smart.run(60)
    assert json.dumps(smart.engine.memory.learned) == learned  # nothing to save any more


def test_a_hotspot_is_never_learned(smart):
    smart.phone("ben", NAME, 22500, wifi_name="Heimnetz", router_id=STRANGE_ROUTER)
    smart.run(90)
    assert set(smart.engine.memory.hotspots) == {STRANGE_ROUTER}
    # From now on the router is known as foreign, also at the house.
    smart.phone("ben", OTHER, 5, wifi_name="Heimnetz", router_id=STRANGE_ROUTER)
    smart.run(90)
    assert smart.engine.known_routers() == set()


def test_a_learned_router_that_travels_is_a_hotspot(smart):
    smart.phone("ben", NAME, 5, wifi_name="Heimnetz", router_id=STRANGE_ROUTER)
    smart.run(65)
    assert smart.engine.known_routers() == {STRANGE_ROUTER}
    smart.phone("ben", ROUTER, 22500, wifi_name="Heimnetz", router_id=STRANGE_ROUTER)
    smart.run(3)
    assert smart.engine.known_routers() == set()
    assert set(smart.engine.memory.hotspots) == {STRANGE_ROUTER}


def test_a_router_entered_by_hand_is_no_hotspot(smart):
    data = smart.engine.config.to_dict()
    data["house"]["router_ids"] = [OUR_ROUTER]
    smart.engine.set_config(Configuration.from_dict(data))
    smart.phone("ben", ROUTER, 22500, wifi_name="Heimnetz", router_id=OUR_ROUTER)
    smart.run(5)
    assert smart.engine.known_routers() == {OUR_ROUTER}
    assert smart.engine.memory.hotspots == {}


def test_foreign_routers_are_not_collected(smart):
    """Every train and every shop has one. They are not remembered at all."""
    for number in range(50):
        smart.phone("ben", OTHER, 22500, wifi_name="Zug", router_id=f"cc:cc:cc:cc:cc:{number:02x}")
        smart.run(3)
    memory = smart.engine.memory
    assert (memory.hotspots, memory.wifi_seen, memory.learned["routers"]) == ({}, {}, {})


def test_hotspots_are_forgotten_some_day(smart):
    """Many phones make up a new address every time the hotspot is switched on."""
    memory = smart.engine.memory
    for number in range(MAX_LEARNED + 5):
        smart.phone("ben", NAME, 22500, router_id=f"cc:cc:cc:cc:cc:{number:02x}")
        smart.run(3)
    assert len(memory.hotspots) == MAX_LEARNED
    assert "cc:cc:cc:cc:cc:00" not in memory.hotspots  # the oldest went first
    before = dict(memory.hotspots)
    smart.run(60)
    assert memory.hotspots == before  # nothing to write every minute
    smart.phone("ben", NAME, 5)
    smart.run(HOTSPOT_DAYS * 1440 + 60, every=60)
    assert memory.hotspots == {}


def test_a_new_wifi_at_the_house_is_a_question(smart):
    smart.phone("anna", OTHER, 5, wifi_name="Nachbarn")
    smart.phone("ben", OTHER, 22500, wifi_name="Café")
    smart.run(8)
    assert smart.engine.wifi_questions() == []
    smart.run(5)
    assert smart.engine.wifi_questions() == ["Nachbarn"]
    assert smart.engine.config.house.wifi_names == []  # nothing counts without an answer
    seen = json.dumps(smart.engine.memory.wifi_seen)
    smart.run(60)
    assert json.dumps(smart.engine.memory.wifi_seen) == seen  # nothing to write
    smart.engine.decide_wifi("Nachbarn")
    smart.run(60)
    assert smart.engine.wifi_questions() == []


def test_a_confirmed_wifi_is_no_question_any_more(smart):
    smart.phone("anna", OTHER, 5, wifi_name="Heimnetz")
    smart.run(12)
    assert smart.engine.wifi_questions() == ["Heimnetz"]
    smart.engine.set_config(settings(smart, "Heimnetz"))
    smart.run(60)
    assert smart.engine.wifi_questions() == []
    assert smart.engine.memory.wifi_seen == {}


def test_a_deleted_wifi_takes_its_routers_along(smart):
    smart.engine.set_config(settings(smart, "Heimnetz", "Nachbarn"))
    smart.phone("anna", NAME, 5, wifi_name="Nachbarn", router_id=STRANGE_ROUTER)
    smart.run(65)
    assert smart.engine.known_routers() == {STRANGE_ROUTER}
    smart.engine.set_config(settings(smart, "Heimnetz"))
    assert smart.engine.known_routers() == set()
    smart.phone("anna", OTHER, 5, wifi_name="Nachbarn", router_id=STRANGE_ROUTER)
    smart.run(65)
    assert smart.engine.known_routers() == set()
    # Maybe only older settings were loaded, so ask once instead of never again.
    assert smart.engine.wifi_questions() == ["Nachbarn"]


def test_other_settings_do_not_forget_the_routers(smart):
    smart.phone("anna", NAME, 5, wifi_name="Heimnetz", router_id=STRANGE_ROUTER)
    smart.engine.set_config(settings(smart, "Heimnetz"))
    smart.run(65)
    assert smart.engine.known_routers() == {STRANGE_ROUTER}
    smart.engine.set_config(settings(smart, "Heimnetz", "Gastnetz"))
    assert smart.engine.known_routers() == {STRANGE_ROUTER}


def test_answers_stay_when_there_is_too_much_to_remember(smart):
    smart.engine.decide_wifi("Nachbarn")
    for number in range(MAX_LEARNED + 5):
        smart.phone("anna", OTHER, 5, wifi_name=f"Netz {number}")
        smart.run(2)
    assert len(smart.engine.memory.wifi_seen) == MAX_LEARNED
    assert smart.engine.memory.wifi_seen["Nachbarn"] < 0


def test_what_version_0_3_learned_is_taken_over():
    memory = Memory.from_dict({
        "learned": {
            "names": {"Heimnetz": 3600.0, "Kurz": 600.0},
            "routers": {OUR_ROUTER: 3600.0, STRANGE_ROUTER: -1.0},
        }
    })
    assert memory.take_learned_names(1000.0) == ["Heimnetz"]
    assert memory.learned == {"routers": {OUR_ROUTER: 3600.0}}
    assert memory.hotspots == {STRANGE_ROUTER: 1000.0}
    assert memory.take_learned_names(2000.0) == []


@pytest.mark.parametrize(
    ("meters", "why", "sign"),
    [
        (4, "0 m", "4 m"),
        (42, "50 m", "42 m"),
        (990, "1 km", "990 m"),
        (3260, "3,5 km", "3,3 km"),
        (22540, "23 km", "22,5 km"),
    ],
)
def test_reasons_are_rounded_and_signs_are_exact(meters, why, sign):
    signals = PersonSignals(distance_m=meters, has_position=True)
    assert _where(signals) == why
    assert evidence(signals, 0)[-1]["text"] == sign


# --------------------------------------------------------------------- basics
def test_missed_leaving_heals_itself(smart):
    memory = Memory.from_dict(json.loads(json.dumps(smart.engine.memory.to_dict())))
    smart.engine = Engine(smart.engine.config, memory)
    smart.everybody(False, 22.5)
    smart.run(3)
    assert smart.state == AWAY


def test_one_person_at_home_keeps_the_house(smart):
    smart.person("anna", False, 12)
    smart.run(60)
    assert smart.state_of("anna") == GONE
    assert smart.state == HOME


def test_works_without_anything_but_the_phones():
    house = House(config=CONFIG)
    house.everybody(False, 8)
    house.run(3)
    assert house.state == AWAY
    house.engine.set_guest(True, "", "", house.now)
    house.step()
    assert house.state == HOME  # nothing could prove the opposite
    house.engine.set_guest(False, "", "", house.now)
    house.phone("anna", NAME, 5)
    assert house.state == HOME


def test_seen_at_the_door_while_leaving(smart):
    smart.change("anna", here="Empfänger")
    smart.change("anna", network=NONE, car="Rotes Auto")
    smart.wait(60)
    assert smart.texts("person")[2:] == ["Anna ist weg"]
    smart.change("anna", here="")
    smart.change("anna", here="Empfänger")
    assert smart.place_of("anna") == AT_HOUSE  # forgot something


def test_a_trail_explains_what_happened_before(smart):
    smart.change("ben", network=NONE)  # belongs to Ben, not to Anna
    smart.signals.cars["rot"] = True
    smart.step()
    smart.change("anna", car="Rotes Auto")
    smart.change("anna", network=NONE)
    smart.wait(45)
    event = next(event for _, event in smart.events if event.text == "Anna ist weg")
    assert [item["text"] for item in event.data["trail"]] == [
        "Rotes Auto fährt los", "Anna: Handy im Auto", "Anna: WLAN weg"
    ]


def test_evidence_in_words(smart):
    now = smart.now.timestamp()
    signals = PersonSignals(
        network=OTHER, lan=False, distance_m=22500, accuracy_m=40, exact=True,
        position_at=now - 1200, has_position=True, car="Rotes Auto",
    )
    assert [item["text"] for item in evidence(signals, now)] == [
        "anderes WLAN", "nicht am Router", "22,5 km (auf 40 m genau), vor 20 Min.",
        "im Auto (Rotes Auto)",
    ]
    assert evidence(PersonSignals(), now) == []
    for signals, text, good in (
        (PersonSignals(outside=True), "nicht zu Hause", False),
        (PersonSignals(outside=True, zone="Arbeit"), "in „Arbeit“", False),
        (PersonSignals(distance_m=0.0), "in der Zone", True),
        (PersonSignals(distance_m=300.0), "300 m", None),
    ):
        assert evidence(signals, now) == [{"kind": "position", "text": text, "good": good}]


def test_config_used_here_is_complete():
    assert House(config=SMART).engine.config.guests[0].name == "Gast"
