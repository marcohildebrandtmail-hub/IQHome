"""Home Assistant states become signals. What cannot be read is never "no"."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from custom_components.iqhome.engine import Memory
from custom_components.iqhome.models import Configuration, Person, Sign
from custom_components.iqhome.presence import NAME, NONE, OTHER, ROUTER, SOME_CAR
from custom_components.iqhome.signals import (
    HERE_SECONDS,
    ROBOT_REST_SECONDS,
    Network,
    Phone,
    Sources,
    any_sign,
    build_signals,
    check_sign,
    read_car,
    read_network,
    read_old_state,
    read_person,
    read_position,
    unusable,
)

HOME = (52.0, 9.0)
OURS, FOREIGN, OTHERS = "aa:bb:cc:dd:ee:ff", "ff:ff:ff:ff:ff:ff", "11:22:33:44:55:66"
KNOWN = Network(names={"Heimnetz"}, routers={OURS}, foreign={FOREIGN})
NOTHING = Configuration()


def state(value: str, **attributes) -> SimpleNamespace:
    return SimpleNamespace(state=value, attributes=attributes)


def reader(states: dict):
    return states.get


@pytest.mark.parametrize(
    ("wifi", "router", "network", "expected"),
    [
        ("Heimnetz", OURS.upper(), KNOWN, ROUTER),
        ("Heimnetz", "unavailable", KNOWN, NAME),
        ("Heimnetz", OTHERS, KNOWN, NAME),  # a new router of ours, or a hotspot
        ("Heimnetz", FOREIGN, KNOWN, OTHER),  # was seen far away before
        ("Gastnetz", OURS, KNOWN, ROUTER),
        ("Café", OTHERS, KNOWN, OTHER),
        ("Café", "unavailable", Network(), None),  # nothing learned yet
        ("<not connected>", "<not connected>", KNOWN, NONE),
        # The app must not see the name. That says nothing about where the phone is.
        ("<unknown ssid>", "02:00:00:00:00:00", KNOWN, None),
        ("<unknown ssid>", OURS, KNOWN, ROUTER),
        ("<unknown ssid>", OTHERS, KNOWN, OTHER),
        ("unavailable", OURS, KNOWN, ROUTER),
        ("unavailable", OTHERS, KNOWN, OTHER),
        ("unavailable", OTHERS, Network(names={"Heimnetz"}), None),
        ("unavailable", "02:00:00:00:00:00", KNOWN, None),
        ("unavailable", "unavailable", KNOWN, None),
    ],
)
def test_network(wifi, router, network, expected):
    assert read_network(state(wifi), state(router), network)[0] == expected


def test_an_unknown_name_is_no_name():
    assert read_network(state("<unknown ssid>"), None, KNOWN) == (None, "", "")


def test_network_without_any_sensor():
    assert read_network(None, None, KNOWN) == (None, "", "")


def test_distance_needs_a_unit():
    def distance(value: str, **attributes):
        return read_position(state(value, **attributes), HOME).distance_m

    assert distance("22.5", unit_of_measurement="km") == 22500
    assert distance("350", unit_of_measurement="m") == 350
    assert distance("22.5") is None
    assert distance("unavailable", unit_of_measurement="km") is None
    assert distance("weit", unit_of_measurement="km") is None


def zone(entity_id: str, name: str, meters: float, radius: float) -> SimpleNamespace:
    return SimpleNamespace(
        entity_id=entity_id,
        name=name,
        state="0",
        attributes={
            "latitude": HOME[0] + meters / 111195, "longitude": HOME[1], "radius": radius
        },
    )


ZONES = [
    zone("zone.home", "Zuhause", 0, 100),
    zone("zone.garten", "Garten", 60, 20),
    zone("zone.schule", "Schule", 400, 100),
    zone("zone.arbeit", "Arbeit", 6000, 150),
    zone("zone.stadt", "Stadt", 2000, 5000),
    SimpleNamespace(entity_id="zone.kaputt", name="Kaputt", state="0", attributes={}),
]


@pytest.mark.parametrize(
    ("value", "more", "meters", "outside", "name"),
    [
        ("not_home", {}, None, True, ""),
        ("not_home", {"in_zones": []}, None, True, ""),
        ("Unterwegs", {}, None, True, "Unterwegs"),  # nobody knows where that is
        ("Kaputt", {}, None, True, "Kaputt"),
        ("Arbeit", {}, 6000, False, "Arbeit"),
        ("Schule", {}, 400, False, "Schule"),
        ("Stadt", {}, None, True, "Stadt"),  # around everything, the distance says nothing
        ("Garten", {}, 0, False, ""),
        ("Arbeit", {"in_zones": ["zone.arbeit", "zone.home"]}, 0, False, ""),
        ("home", {}, 0, False, ""),
        ("unknown", {}, None, False, ""),
    ],
)
def test_a_phone_that_only_names_its_zone(value, more, meters, outside, name):
    phone = state(value, source_type="gps", **more)
    read = read_position(phone, HOME, zones=ZONES)
    assert read.distance_m == (None if meters is None else pytest.approx(meters, abs=1))
    assert (read.outside, read.zone, read.exact) == (outside, name, False)


def test_not_home_of_a_router_is_only_a_lost_wifi():
    states = {
        "device_tracker.router": state("not_home", source_type="router"),
        "device_tracker.app": state("not_home", source_type="gps"),
    }
    assert not read_position(states["device_tracker.router"], HOME, states.get).outside
    assert not read_position(state("not_home"), HOME, states.get).outside
    for tracker, outside in (("router", False), ("app", True), ("weg", False)):
        person = state("not_home", source=f"device_tracker.{tracker}")
        assert read_position(person, HOME, states.get).outside is outside


def test_only_the_zone_is_enough_to_believe_the_first_phone():
    states = {
        "device_tracker.eins": state("not_home", source_type="gps"),
        "device_tracker.zwei": state("home", source_type="gps"),
    }
    phones = [Phone(location="device_tracker.eins"), Phone(location="device_tracker.zwei")]
    person = Person(id="anna", name="Anna")
    read = read_person(person, Sources(phones), NOTHING, states.get, HOME, KNOWN, 0.0, ZONES)
    assert read.outside


def test_position_from_coordinates():
    read = read_position(state("home", latitude=52.01, longitude=9.0, gps_accuracy=20), HOME)
    assert read.distance_m == pytest.approx(1112, abs=2)
    assert (read.accuracy_m, read.exact, read.has_position) == (20, True, True)
    # Some trackers only know "home".
    assert read_position(state("home"), HOME).distance_m == 0
    assert read_position(state("not_home"), HOME).distance_m is None


def test_car_from_the_bluetooth_list_of_the_phone():
    config = Configuration.from_dict(
        {"cars": [{"name": "Rotes Auto", "bluetooth": ["Rot 12"]}, {"name": "Neues Auto"}]}
    )
    phone = Phone(bluetooth="sensor.bt", android_auto="binary_sensor.aa")

    def car(*connected: str, auto: str = "off") -> str | None:
        states = {
            "sensor.bt": state("1", connected_paired_devices=list(connected)),
            "binary_sensor.aa": state(auto),
        }
        return read_car(phone, config.cars, states.get)

    assert car("AA:BB:CC:DD:EE:FF (Uhr)", "AA:BB:CC:DD:EE:00 (ROT 1234)") == "Rotes Auto"
    assert car("AA:BB:CC:DD:EE:FF (Uhr)") == ""
    assert car(auto="on") == "Android Auto"
    assert read_car(phone, config.cars, {}.get) is None

    # Two cars of one brand: the longer name fits better, the same name leaves it open.
    config = Configuration.from_dict(
        {
            "cars": [
                {"name": "Rot", "bluetooth": ["Wagen"]},
                {"name": "Blau", "bluetooth": ["Wagen 2"]},
            ]
        }
    )
    assert car("AA:BB:CC:DD:EE:00 (Wagen 1)") == "Rot"
    assert car("AA:BB:CC:DD:EE:00 (Wagen 2)") == "Blau"
    config.cars[1].bluetooth = ["Wagen"]
    assert car("AA:BB:CC:DD:EE:00 (Wagen 2)") == SOME_CAR


def test_the_second_phone_only_counts_when_the_first_says_nothing():
    person = Person("anna", "Anna")
    sources = Sources(phones=[Phone(wifi="sensor.neu"), Phone(wifi="sensor.alt")])
    states = {"sensor.neu": state("<not connected>"), "sensor.alt": state("Heimnetz")}

    def network() -> str | None:
        return read_person(person, sources, NOTHING, states.get, HOME, KNOWN, 0).network

    assert network() == NONE  # the old phone lies at home
    states["sensor.neu"] = state("unavailable")
    assert network() == NAME


def test_phone_without_the_app():
    person = Person(
        "gast", "Gast", network_signs=[Sign("binary_sensor.ping")],
        here_signs=[Sign("sensor.tuer", "contains", "gast")],
    )
    sources = Sources(trackers=["device_tracker.gast"])

    moment = SimpleNamespace(timestamp=lambda: 1000.0)

    def read(tracker: str, ping: str, door: str = "", now: float = 1010):
        states = {
            "device_tracker.gast": state(tracker),
            "binary_sensor.ping": state(ping),
            "sensor.tuer": SimpleNamespace(state=door, attributes={}, last_changed=moment),
        }
        return read_person(person, sources, NOTHING, states.get, HOME, KNOWN, now)

    assert read("home", "off").lan is True
    assert read("not_home", "on").lan is True
    assert read("not_home", "off").lan is False
    assert read("unavailable", "unavailable").lan is None
    seen = "12:03 | GAST an der Tür"
    assert read("home", "on", seen).here == "sensor.tuer"
    # The text stays until somebody else comes. It does not say that the guest is still here.
    assert read("home", "on", seen, now=1000 + HERE_SECONDS).here == ""
    person.here_signs = [Sign("binary_sensor.ping", "on")]
    assert read("home", "on", now=9999).here == "binary_sensor.ping"


def test_which_phone_the_signs_come_from():
    """The name on the page belongs to the phone that counts right now."""
    person = Person("anna", "Anna")
    phones = [
        Phone(name="Neu", device="Neu", wifi="sensor.neu"),
        Phone(name="Alt", device="Alt", wifi="sensor.alt"),
        Phone(name="von Hand gewählt", wifi="sensor.hand"),
    ]
    sources = Sources(
        phones, ["device_tracker.eins", "device_tracker.zwei"],
        {"device_tracker.eins": "eins", "device_tracker.zwei": "zwei"},
    )
    states = {"sensor.neu": state("Heimnetz"), "sensor.alt": state("Heimnetz")}

    def device() -> str:
        return read_person(person, sources, NOTHING, states.get, HOME, KNOWN, 0).device

    assert device() == "Neu"
    states["sensor.neu"] = state("unavailable")
    assert device() == "Alt"
    states["sensor.alt"] = state("unavailable")
    assert device() == "Neu"  # nothing speaks, the first one is still the one to look for
    sources.phones = phones[2:]
    assert device() == "eins"  # nobody knows what the single sensors belong to
    states["device_tracker.zwei"] = state("home")
    assert device() == "zwei"
    person.device_name = "Klapphandy"
    assert device() == "Klapphandy"
    person, sources = Person("x", "X"), Sources()
    assert device() == ""


def test_robots_make_motion_useless():
    config = Configuration.from_dict(
        {"house": {"motion": ["binary_sensor.flur"], "robots": ["vacuum.unten"]}}
    )
    moment = SimpleNamespace(timestamp=lambda: 1000.0)

    def inside(robot: str, now: float) -> bool | None:
        states = {
            "binary_sensor.flur": state("on"),
            "vacuum.unten": SimpleNamespace(state=robot, attributes={}, last_changed=moment),
        }
        return build_signals(config, {}, states.get, HOME, KNOWN, now).inside["binary_sensor.flur"]

    assert inside("cleaning", 5000) is None
    assert inside("docked", 1000 + ROBOT_REST_SECONDS - 1) is None
    assert inside("docked", 1000 + ROBOT_REST_SECONDS) is True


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
    assert check_sign(Sign("sensor.x", "contains", "Anna"), state("anna an der Tür")) is True
    assert check_sign(Sign("sensor.x", "contains", ""), state("anna")) is False


@pytest.mark.parametrize("test", ["is", "is_not", "contains", "above", "below"])
def test_a_missing_attribute_is_not_readable(test):
    sign = Sign("light.kim", test, "5", "brightness")
    assert check_sign(sign, state("on")) is None
    assert check_sign(sign, state("on", brightness=None)) is None
    # Off is a clear answer: a lamp that is off is not dimmed.
    assert check_sign(sign, state("off")) is False
    assert check_sign(sign, state("off", brightness=None)) is False


@pytest.mark.parametrize("value", ["voll", "", "nan", "inf", [], {}, 10**400, None])
def test_an_unusable_number_is_not_readable(value):
    for test in ("above", "below"):
        for attribute in ("brightness", "brightness_pct"):
            sign = Sign("light.kim", test, "5", attribute)
            assert check_sign(sign, state("on", brightness=value)) is None
            assert unusable(sign, state("on", brightness=value))
        assert check_sign(Sign("sensor.x", test, "5"), state("abc")) is None
        assert check_sign(Sign("sensor.x", test, "viel"), state("7")) is None
    assert not unusable(Sign("sensor.x", "above", "5"), state("unavailable"))
    assert not unusable(Sign("sensor.x", "above", "5"), None)


@pytest.mark.parametrize("value", ["nan", "inf", "1e300", "viel", ""])
def test_a_position_that_is_no_number_is_no_position(value):
    """„nan“ km was read as 0 km, so as being at home."""
    assert read_position(state(value, unit_of_measurement="km"), HOME).distance_m is None
    broken = state("not_home", latitude=value, longitude=9.0, source_type="gps")
    assert read_position(broken, HOME).distance_m is None
    vague = state("home", latitude=52.0, longitude=9.0, gps_accuracy="viel")
    assert not read_position(vague, HOME).exact


def test_one_true_sign_is_enough():
    signs = [Sign("switch.a"), Sign("switch.b")]
    assert any_sign(signs, reader({"switch.a": state("on")})) is True
    assert any_sign(signs, reader({"switch.a": state("off")})) is None
    assert any_sign(signs, reader({"switch.a": state("off"), "switch.b": state("off")})) is False
    assert any_sign([], reader({})) is None


def test_guest_keeps_only_the_last_active_source(house):
    config = Configuration(guest_signs=[Sign("switch.a"), Sign("switch.b")])
    states = {"switch.a": state("on"), "switch.b": state("off")}

    def update():
        signals = build_signals(config, {}, reader(states), HOME, KNOWN, 0)
        house.signals.guest = signals.guest
        house.signals.guest_sources = signals.guest_sources
        return house.step()

    update()
    assert house.engine.memory.guest_why == "„switch.a“"
    house.engine.memory = Memory.from_dict(house.engine.memory.to_dict())
    states.clear()
    update()
    assert house.engine.memory.guest
    assert "nicht erreichbar" in house.engine.memory.guest_why
    states["switch.a"] = state("off")
    events = update()
    assert not house.engine.memory.guest
    assert house.engine.memory.guest_why == ""
    assert any(e.kind == "guest" and "switch.a" in e.why for e in events)


def test_build_signals():
    config = Configuration.from_dict(
        {
            "persons": [{"id": "anna", "name": "Anna"}],
            "guests": [{"id": "gast", "name": "Gast"}],
            "cars": [
                {
                    "id": "rot", "driving": [{"entity_id": "sensor.zuendung", "test": "above"}],
                    "location_entity": "device_tracker.auto",
                }
            ],
            "house": {
                "doors": ["binary_sensor.tuer", "cover.tor"], "cameras": ["binary_sensor.kamera"]
            },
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
    config.cars[0].driving[0].value = "1"
    states = {
        "sensor.wifi": state("Heimnetz"),
        "device_tracker.anna": state("home", latitude=52.0, longitude=9.0, gps_accuracy=5),
        "sensor.zuendung": state("4"),
        "device_tracker.auto": state("not_home", latitude=52.1, longitude=9.0),
        "binary_sensor.tuer": SimpleNamespace(state="on", attributes={}, name="Haustür"),
        "cover.tor": state("closed"),
        "binary_sensor.kamera": state("off"),
        "switch.kim": state("on"),
        "binary_sensor.bett": state("on"),
        "sensor.lader": state("wireless"),
        "media_player.tv": state("standby"),
    }
    phone = Phone(wifi="sensor.wifi", location="device_tracker.anna")
    signals = build_signals(
        config, {"anna": Sources(phones=[phone])}, reader(states), HOME, KNOWN, 0
    )
    anna = signals.persons["anna"]
    assert (anna.network, anna.lan, anna.distance_m, anna.wifi_name) == (NAME, None, 0, "Heimnetz")
    assert signals.persons["gast"].network is None
    assert signals.doors == {"binary_sensor.tuer": True, "cover.tor": False}
    assert signals.cameras == {"binary_sensor.kamera": False}
    assert signals.names["binary_sensor.tuer"] == "Haustür"
    assert (signals.cars, signals.cars_far) == ({"rot": True}, {"rot": True})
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
