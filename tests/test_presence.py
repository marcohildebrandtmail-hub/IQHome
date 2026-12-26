"""Is this person really gone, or only in the garden? Cases taken from real days."""

from __future__ import annotations

import json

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
from custom_components.iqhome.engine import Engine, Memory
from custom_components.iqhome.presence import NAME, NONE, OTHER, ROUTER, PersonSignals, evidence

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


def test_somebody_unknown_stays_inside(smart):
    leave(smart)
    smart.pulse("doors", DOOR)
    smart.wait(60)
    assert smart.state == AWAY
    smart.wait(20)
    smart.pulse("inside", INSIDE)
    smart.wait(60)
    smart.pulse("inside", INSIDE)
    assert smart.state == HOME
    assert "bewegt sich noch jemand" in smart.engine.memory.house_why
    smart.run(35)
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
    smart.pulse("inside", INSIDE)
    assert smart.state == HOME
    smart.until("07:30")
    assert smart.state == HOME
    smart.until("12:00")
    assert smart.state == AWAY
    assert smart.engine.memory.guest_manual  # a chosen day stays
    smart.pulse("inside", INSIDE)
    assert smart.state == HOME


def test_a_forgotten_guest_switch_does_not_hold_the_empty_house(smart):
    smart.signals.guest = True
    smart.everybody(False, 30)
    smart.run(30)
    assert smart.state == HOME
    smart.run(40)
    assert smart.state == AWAY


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


def test_routers_and_names_are_learned(smart):
    smart.change("anna", network=NAME, wifi_name="Heimnetz", router_id="aa:aa:aa:aa:aa:aa")
    smart.phone(
        "anna", NAME, 5, wifi_name="Heimnetz", router_id="aa:aa:aa:aa:aa:aa"
    )
    smart.run(50)
    assert smart.engine.known("routers") == set()
    smart.run(15)
    assert smart.engine.known("routers") == {"aa:aa:aa:aa:aa:aa"}
    assert smart.engine.known("names") == {"Heimnetz"}
    learned = json.dumps(smart.engine.memory.learned)
    smart.run(60)
    assert json.dumps(smart.engine.memory.learned) == learned  # nothing to save any more


def test_a_hotspot_is_never_learned(smart):
    smart.phone("ben", NAME, 22500, wifi_name="Heimnetz", router_id="bb:bb:bb:bb:bb:bb")
    smart.run(90)
    assert smart.engine.memory.learned["routers"] == {"bb:bb:bb:bb:bb:bb": -1}
    smart.phone("ben", NAME, 5, wifi_name="Heimnetz", router_id="bb:bb:bb:bb:bb:bb")
    smart.run(90)
    assert smart.engine.known("routers") == set()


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


def test_config_used_here_is_complete():
    assert House(config=SMART).engine.config.guests[0].name == "Gast"
