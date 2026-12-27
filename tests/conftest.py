"""Shared test helpers. The real Home Assistant is used, no stubs."""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from custom_components.iqhome.engine import Engine, Signals
from custom_components.iqhome.models import Configuration
from custom_components.iqhome.presence import NAME, NONE, ROUTER, PersonSignals

TZ = ZoneInfo("Europe/Berlin")

CONFIG = {
    "persons": [
        {"id": "anna", "name": "Anna"},
        {"id": "ben", "name": "Ben"},
    ],
    "children": [{"id": "kim", "name": "Kim"}],
    "night": {
        "bed_sensors": ["binary_sensor.bett"],
        "quiet_sensors": ["binary_sensor.wohnzimmer"],
        "wake_sensors": ["binary_sensor.treppe"],
    },
}
DOOR, CAMERA, INSIDE = "binary_sensor.tuer", "binary_sensor.kamera", "binary_sensor.flur"
# The same home with everything that helps to see people coming and going.
SMART = {
    **CONFIG,
    "guests": [{"id": "gast", "name": "Gast"}],
    "cars": [
        {"id": "rot", "name": "Rotes Auto", "drivers": ["anna"]},
        {"id": "blau", "name": "Blaues Auto", "drivers": ["ben"]},
    ],
    "house": {"doors": [DOOR], "cameras": [CAMERA], "motion": [INSIDE]},
}


@pytest.fixture(autouse=True)
def _custom_integrations(enable_custom_integrations):
    yield


class House:
    """Plays a day step by step, like the runtime does."""

    def __init__(self, start: str = "2026-01-10 12:00", config: dict | None = None) -> None:
        self.engine = Engine(Configuration.from_dict(config or CONFIG))
        self.now = datetime.fromisoformat(start).replace(tzinfo=TZ)
        self.signals = Signals(
            persons={},
            bed={"binary_sensor.bett": False},
            quiet={"binary_sensor.wohnzimmer": False},
            wake={"binary_sensor.treppe": False},
            guest=False,
            children={"kim": False},
            doors={DOOR: False},
            cameras={CAMERA: False},
            inside={INSIDE: False},
            cars={"rot": False, "blau": False},
            names={DOOR: "Haustür", CAMERA: "Kamera Einfahrt"},
        )
        self.events = []
        for person_id in ("anna", "ben"):
            self.phone(person_id, NAME, 5, step=False)
        self.step()

    @property
    def state(self) -> str:
        return self.engine.memory.house

    def step(self):
        events = self.engine.evaluate(self.signals, self.now)
        self.events += [(self.now, event) for event in events]
        return events

    def run(self, minutes: float, every: float = 1) -> None:
        """Let time pass, one evaluation per minute."""
        end = self.now + timedelta(minutes=minutes)
        while self.now < end:
            self.now = min(end, self.now + timedelta(minutes=every))
            self.step()

    def wait(self, seconds: float) -> None:
        self.run(seconds / 60, every=0.25)

    def until(self, clock: str) -> None:
        hour, minute = map(int, clock.split(":"))
        target = self.now.replace(hour=hour, minute=minute, second=0)
        if target <= self.now:
            target += timedelta(days=1)
        self.run((target - self.now).total_seconds() / 60)

    def phone(
        self, person_id: str, network: str | None, meters: float | None, step: bool = True, **more
    ) -> None:
        """What the phone reports right now, with a new position."""
        self.signals.persons[person_id] = PersonSignals(
            network=network,
            distance_m=meters,
            exact=meters is not None,
            position_at=None if meters is None else self.now.timestamp(),
            has_position=True,
            **more,
        )
        if step:
            self.step()

    def zone(self, person_id: str, network: str | None, name: str = "", home: bool = False) -> None:
        """The phone keeps its coordinates to itself and only names its zone."""
        self.signals.persons[person_id] = PersonSignals(
            network=network,
            distance_m=0.0 if home else None,
            outside=not home,
            zone=name,
            position_at=self.now.timestamp(),
            has_position=True,
        )
        self.step()

    def change(self, person_id: str, **changes) -> None:
        """Only this changes, the position stays the old one."""
        self.now += timedelta(seconds=1)
        self.signals.persons[person_id] = replace(self.signals.persons[person_id], **changes)
        self.step()

    def person(self, person_id: str, wifi: bool | None, km: float | None, router=None) -> None:
        network = ROUTER if router else {True: NAME, False: NONE, None: None}[wifi]
        self.phone(person_id, network, None if km is None else km * 1000)

    def state_of(self, person_id: str) -> str:
        return self.engine.memory.persons[person_id].state

    def place_of(self, person_id: str) -> str:
        return self.engine.memory.persons[person_id].place

    def pulse(self, where: str, entity: str, seconds: int = 20) -> None:
        """A door opens and closes, a camera or a motion sensor sees somebody."""
        getattr(self.signals, where)[entity] = True
        self.step()
        self.now += timedelta(seconds=seconds)
        getattr(self.signals, where)[entity] = False
        self.step()

    def everybody(self, wifi: bool | None, km: float | None) -> None:
        for person_id in ("anna", "ben"):
            self.person(person_id, wifi, km)

    def motion(self, where: str, seconds: int = 60) -> None:
        sensors = getattr(self.signals, where)
        entity = next(iter(sensors))
        sensors[entity] = True
        self.step()
        self.now += timedelta(seconds=seconds)
        sensors[entity] = False
        self.step()

    def sensors_lost(self) -> None:
        """Right after a restart many sensors are "unavailable" for a while."""
        for where in ("bed", "quiet", "wake"):
            setattr(self.signals, where, dict.fromkeys(getattr(self.signals, where)))
        self.step()

    def sensors_back(self, on: bool = False) -> None:
        for where in ("bed", "quiet", "wake"):
            setattr(self.signals, where, dict.fromkeys(getattr(self.signals, where), on))
        self.step()

    def restart(self) -> None:
        """Home Assistant starts again: only the memory is left."""
        self.engine = Engine(self.engine.config, self.engine.memory)

    def texts(self, kind: str) -> list[str]:
        return [event.text for _, event in self.events if event.kind == kind]


@pytest.fixture
def house() -> House:
    return House()


@pytest.fixture
def smart() -> House:
    return House(config=SMART)
