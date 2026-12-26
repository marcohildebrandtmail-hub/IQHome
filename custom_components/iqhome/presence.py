"""Where is this person? Weighs all signs of one person against each other.

The rules follow what the signs can really prove:

* Our router sees the phone: it is in the house. The name of a WLAN alone proves
  nothing, any hotspot can have it. It only counts while the position fits.
* A lost WLAN never means "gone". It means "outside, look closer": garden, a walk
  around the block, or really leaving.
* Really leaving shows in the position, in the phone being connected to a car, or in
  somebody else leaving by car at the same moment.
* Coming home is first seen in the position. It is believed when a second sign agrees:
  the WLAN, the receiver at the door, a camera or a door, or simply staying there.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .const import (
    AT_HOUSE,
    COMING,
    FAR,
    GONE,
    IN_HOUSE,
    NEARBY,
    PRESENT,
    UNKNOWN,
)
from .models import Rules

# What the phone says about its network.
ROUTER = "router"  # connected to one of our routers
NAME = "name"  # a WLAN with our name, the router is not known (yet)
OTHER = "other"  # another WLAN
NONE = "none"  # not connected

# In one of the cars, but nobody can tell which one.
SOME_CAR = "Auto"

# A position may jump. Only a jump that lasts is a move.
JUMP_SECONDS = 180
# The phone reports the new WLAN before the new position.
OLD_POSITION_SECONDS = 300
# Somebody sits in the car and the WLAN is gone: this long, then it drives.
CAR_SECONDS = 30
# Two phones that lose the WLAN within this time and one of them is in a car.
TOGETHER_SECONDS = 60
# The ignition goes on around the moment the phone connects to the car.
SAME_CAR_SECONDS = 180
# A car started to drive around the moment the WLAN was lost.
CAR_BEFORE_SECONDS = 300
CAR_AFTER_SECONDS = 120
# At the house without WLAN and without another sign.
STAY_SECONDS = 60
# A door or a camera saw somebody just now.
ARRIVAL_SECONDS = 120
# The position is some seconds behind, but nobody at the door is further away than this.
ARRIVAL_M = 250
CLEARLY_FAR_M = 2000
CLEARLY_FAR_SECONDS = 60


@dataclass
class PersonSignals:
    """None always means: not known right now."""

    network: str | None = None
    # The router (or a ping) sees the phone.
    lan: bool | None = None
    distance_m: float | None = None
    accuracy_m: float = 0.0
    # From coordinates. A sensor with the distance to a zone is not exact: 0 = "in the zone".
    exact: bool = False
    # When the position was last reported.
    position_at: float | None = None
    # Is there anything that could tell the position at all?
    has_position: bool = False
    # Name of the car the phone is connected to, "" = not in a car.
    car: str | None = None
    # Name of a sign that recognises exactly this person at the house.
    here: str = ""
    # Which router, only to learn from it.
    router_id: str = ""
    wifi_name: str = ""


@dataclass
class PersonMemory:
    state: str = UNKNOWN
    since: float | None = None
    why: str = ""
    place: str = UNKNOWN
    place_since: float | None = None
    # "home" or "out", and since when.
    net: str = ""
    net_at: float | None = None
    # This connection was confirmed at home. Losing it is the only way to take it along.
    net_ok: bool = False
    wifi_lost_at: float | None = None
    far_since: float | None = None
    near_since: float | None = None
    car_since: float | None = None
    here_since: float | None = None
    # Id of the car the phone is in, when IQHome could tell which one it is.
    car_id: str = ""
    left_by_car_at: float | None = None
    # Was really far away since leaving. Before that nobody is on the way home.
    was_far: bool = False
    # A WLAN with our name far away, usually the hotspot of a phone.
    hotspot: bool = False
    odd: str = ""
    # Corrected by hand, until the signs say something new.
    fixed: str = ""
    fixed_on: str = ""


@dataclass
class CarStart:
    """A car started to drive."""

    ts: float
    car_id: str
    name: str
    drivers: list[str]


@dataclass
class Around:
    """What else happens around the house right now."""

    # Cars that are far away right now: id → (name, since when).
    far_cars: dict[str, tuple[str, float]] = field(default_factory=dict)
    # Last time a door or a camera noticed somebody, and which one.
    arrival_at: float | None = None
    arrival: str = ""
    cars: list[CarStart] = field(default_factory=list)
    # The others: (name, memory).
    others: list[tuple[str, PersonMemory]] = field(default_factory=list)


@dataclass
class Verdict:
    """place None: nothing new, leave it."""

    place: str | None
    why: str
    # Something does not fit together, worth showing.
    odd: str = ""


def distance_text(meters: float) -> str:
    if meters < 1000:
        return f"{round(meters)} m"
    return f"{meters / 1000:.1f} km".replace(".", ",")


def _in_car(name: str) -> str:
    return "im Auto" if name == SOME_CAR else f"im Auto ({name})"


def _nearest(signals: PersonSignals) -> float | None:
    if signals.distance_m is None:
        return None
    return max(0.0, signals.distance_m - signals.accuracy_m)


def at_house(signals: PersonSignals, rules: Rules) -> bool:
    """Certainly on the property, not only somewhere in the zone."""
    return (
        signals.exact
        and signals.distance_m is not None
        and signals.distance_m <= rules.yard_m
        and signals.accuracy_m <= max(50.0, rules.yard_m)
    )


def is_far(signals: PersonSignals, rules: Rules) -> bool:
    nearest = _nearest(signals)
    return nearest is not None and nearest > rules.away_distance_m


def _remember(
    mem: PersonMemory, signals: PersonSignals, rules: Rules, around: Around, ts: float
) -> None:
    net = ""
    if mem.hotspot and signals.network == NAME and not signals.lan and is_far(signals, rules):
        net = "out"
    elif signals.lan or signals.network in (ROUTER, NAME):
        net = "home"
    elif signals.network is not None or signals.lan is False:
        net = "out"
    if net and net != mem.net:
        # The first look after the start says nothing about when it happened.
        mem.net_at = ts
        if net == "out":
            mem.wifi_lost_at = ts
        mem.net, mem.net_ok = net, False
    if net == "home" and (signals.lan or signals.network == ROUTER):
        mem.net_ok = True

    def since(active: bool, before: float | None) -> float | None:
        return (before if before is not None else ts) if active else None

    mem.far_since = since(is_far(signals, rules), mem.far_since)
    mem.was_far = mem.state == GONE and (mem.was_far or mem.far_since is not None)
    mem.near_since = since(at_house(signals, rules), mem.near_since)
    mem.car_since = since(bool(signals.car), mem.car_since)
    mem.here_since = since(bool(signals.here), mem.here_since)
    if mem.net == "home":
        mem.left_by_car_at = None
    if mem.car_since is None:
        mem.car_id = ""
    elif not mem.car_id:
        started = {
            car.car_id for car in around.cars if abs(car.ts - mem.car_since) <= SAME_CAR_SECONDS
        }
        mem.car_id = started.pop() if len(started) == 1 else ""


def _in_our_network(
    mem: PersonMemory, signals: PersonSignals, rules: Rules, ts: float
) -> Verdict | None:
    """None: this is not our network, whatever its name is."""
    far = is_far(signals, rules)
    old = signals.position_at is None or signals.position_at < (mem.net_at or ts)
    lasts = far and ts - (mem.far_since or ts) >= JUMP_SECONDS
    where = "" if signals.distance_m is None else distance_text(signals.distance_m)
    if signals.network == ROUTER or signals.lan:
        seen = "im WLAN, euer Router erkannt" if signals.network == ROUTER else (
            "am Router angemeldet"
        )
        # A router keeps a phone in its list for a while after it left.
        if signals.network != ROUTER and far and signals.car:
            return None
        if lasts and not old:
            return None
        if far and not old:
            return Verdict(IN_HOUSE, seen, f"Die Ortung springt gerade ({where})")
        return Verdict(IN_HOUSE, seen)
    if signals.network != NAME or (mem.hotspot and far):
        return None
    if not signals.has_position:
        return Verdict(IN_HOUSE, "im WLAN, Ortung gibt es nicht")
    if signals.distance_m is None:
        if mem.net_ok or mem.state == PRESENT:
            return Verdict(IN_HOUSE, "im WLAN, der Ort fehlt gerade")
        return Verdict(None, "im WLAN, der Ort fehlt noch")
    if not far:
        mem.net_ok = True
        return Verdict(IN_HOUSE, f"im WLAN, {where} vom Haus")
    if mem.net_ok and not lasts:
        return Verdict(IN_HOUSE, "im WLAN", f"Die Ortung springt gerade ({where})")
    if old and not mem.net_ok and ts - (mem.net_at or ts) < OLD_POSITION_SECONDS:
        return Verdict(None, "im WLAN, aber der Ort ist noch der alte")
    return None


def _car_took(mem: PersonMemory, signals: PersonSignals, rules: Rules, around: Around) -> bool:
    """The phone is in a car and the car is far away.

    A phone may forget to report that the WLAN is gone, a car does not. But when both come
    home, the car is often the slower one: then a new position of the phone counts.
    """
    if mem.car_id not in around.far_cars:
        return False
    since = around.far_cars[mem.car_id][1]
    if mem.state != GONE and since < (mem.since or 0.0):
        return False
    known = max(since, mem.since or 0.0) if mem.state == GONE else since
    near = signals.distance_m is not None and not is_far(signals, rules)
    return not (near and (signals.position_at or 0.0) > known)


def _left_by_car(
    person_id: str, mem: PersonMemory, signals: PersonSignals, around: Around, ts: float
) -> str:
    """Why this person must be on the road now, although no position says so yet."""
    lost = mem.wifi_lost_at
    if mem.net != "out" or lost is None:
        return ""
    came = mem.since or 0.0
    # Still sitting in the car after coming home is not leaving.
    if (
        signals.car
        and max(lost, mem.car_since or ts) >= came
        and ts - max(lost, mem.car_since or ts) >= CAR_SECONDS
    ):
        return f"sitzt {_in_car(signals.car)}, WLAN ist weg"
    if lost < came:
        return ""
    for car in around.cars:
        if (
            person_id in car.drivers
            and car.ts - CAR_AFTER_SECONDS <= lost <= car.ts + CAR_BEFORE_SECONDS
            and ts - lost >= CAR_SECONDS
        ):
            return f"{car.name} ist losgefahren, WLAN ist weg"
    for name, other in around.others:
        if (
            other.left_by_car_at is not None
            and other.wifi_lost_at is not None
            and other.state == GONE
            and abs(other.wifi_lost_at - lost) <= TOGETHER_SECONDS
        ):
            return f"zusammen mit {name} weggefahren"
    return ""


def _outside(
    person_id: str,
    mem: PersonMemory,
    signals: PersonSignals,
    rules: Rules,
    around: Around,
    ts: float,
) -> Verdict:
    gone = mem.state == GONE
    distance = signals.distance_m
    where = "" if distance is None else distance_text(distance)
    far = is_far(signals, rules)
    # Who goes out of the door is seen there too. That is neither staying nor coming back.
    new = (mem.here_since or ts) > (mem.since or 0.0) if gone else not signals.car
    if signals.here and not far and new:
        return Verdict(AT_HOUSE, f"an der Tür erkannt ({signals.here})")

    if far:
        if gone:
            return Verdict(FAR, f"{where} entfernt")
        if signals.car:
            wait = 0.0
        elif mem.net == "out" and _nearest(signals) > CLEARLY_FAR_M:
            wait = min(CLEARLY_FAR_SECONDS, rules.away_minutes * 60)
        else:
            wait = rules.away_minutes * 60
        if ts - (mem.far_since or ts) >= wait:
            return Verdict(FAR, f"{where} entfernt" + (", im Auto" if signals.car else ""))
        return Verdict(None, f"{where} entfernt, wird noch geprüft")

    here_now = (
        at_house(signals, rules)
        and signals.position_at is not None
        and signals.position_at >= (mem.wifi_lost_at or 0.0)
    )
    if not gone and not here_now:
        if why := _left_by_car(person_id, mem, signals, around, ts):
            mem.left_by_car_at = ts
            return Verdict(FAR, why)

    if distance is None:
        lost = mem.wifi_lost_at
        if not signals.has_position and mem.net == "out" and lost is not None:
            if ts - lost >= rules.network_minutes * 60:
                return Verdict(FAR, "nicht mehr im WLAN")
            return Verdict(None, "gerade nicht im WLAN")
        if mem.net == "out":
            return Verdict(None, "WLAN ist weg, der Ort fehlt noch")
        return Verdict(None, "das Handy meldet gerade nichts")

    if gone:
        # Right after leaving the position is still the one at home.
        if signals.position_at is None or signals.position_at <= (mem.since or 0.0):
            return Verdict(None, mem.why)
        if (
            mem.near_since is not None
            and not signals.car
            and ts - mem.near_since >= STAY_SECONDS
        ):
            return Verdict(AT_HOUSE, f"am Haus angekommen ({where}), noch ohne WLAN")
        if (
            around.arrival_at is not None
            and 0 <= ts - around.arrival_at <= ARRIVAL_SECONDS
            and mem.place == COMING
            and around.arrival_at >= (mem.place_since or ts)
            and distance <= ARRIVAL_M
        ):
            return Verdict(AT_HOUSE, f"am Haus angekommen ({around.arrival})")
        if not mem.was_far:
            return Verdict(None, mem.why)
        return Verdict(COMING, f"nur noch {where} entfernt" if distance else "schon in der Nähe")

    if (
        mem.place == AT_HOUSE
        and mem.place_since == mem.since
        and (signals.position_at or 0.0) <= (mem.since or 0.0)
    ):
        return Verdict(None, mem.why)  # just arrived, the position is still on the way
    if here_now and mem.net != "out":
        return Verdict(IN_HOUSE, f"laut Ortung zu Hause ({where})")
    if here_now:
        return Verdict(AT_HOUSE, f"ohne WLAN, aber nur {where} vom Haus")
    if signals.exact and distance > rules.yard_m and (
        signals.position_at is None or signals.position_at >= (mem.wifi_lost_at or 0.0)
    ):
        return Verdict(NEARBY, f"nicht im WLAN, {where} vom Haus")
    if mem.place == IN_HOUSE and mem.net != "out":
        return Verdict(None, "WLAN unbekannt, laut Ortung am Haus")
    return Verdict(AT_HOUSE, "WLAN ist weg, aber nichts spricht fürs Wegfahren")


def judge(
    person_id: str,
    mem: PersonMemory,
    signals: PersonSignals,
    rules: Rules,
    around: Around,
    ts: float,
) -> Verdict:
    _remember(mem, signals, rules, around, ts)
    if _car_took(mem, signals, rules, around):
        return Verdict(FAR, f"unterwegs mit {around.far_cars[mem.car_id][0]}")
    verdict = _in_our_network(mem, signals, rules, ts)
    if verdict is not None:
        mem.hotspot = False
        return verdict
    mem.hotspot = signals.network == NAME
    if mem.hotspot and mem.net != "out":
        # From now on it counts like any other foreign WLAN.
        mem.net, mem.net_at, mem.net_ok = "out", ts, False
        mem.wifi_lost_at = mem.wifi_lost_at or ts
    verdict = _outside(person_id, mem, signals, rules, around, ts)
    if mem.hotspot:
        verdict.odd = "Das WLAN heißt wie eures, ist aber ein anderes, zum Beispiel ein Hotspot"
    return verdict


def evidence(signals: PersonSignals, ts: float) -> list[dict[str, object]]:
    """The signs of one person in words. good: speaks for "da", against it, or neither."""
    out: list[dict[str, object]] = []

    def add(kind: str, text: str, good: bool | None = None) -> None:
        out.append({"kind": kind, "text": text, "good": good})

    network: dict[str, tuple[str, bool | None]] = {
        ROUTER: ("euer Router", True),
        NAME: ("Name wie zu Hause", None),
        OTHER: ("anderes WLAN", False),
        NONE: ("nicht verbunden", None),
    }
    if signals.network:
        add("wifi", *network[signals.network])
    if signals.lan is not None:
        text = "am Router angemeldet" if signals.lan else "nicht am Router"
        add("lan", text, signals.lan or None)
    if signals.distance_m is not None:
        text = distance_text(signals.distance_m) if signals.exact or signals.distance_m else (
            "in der Zone"
        )
        if signals.accuracy_m >= 30:
            text += f" (auf {distance_text(signals.accuracy_m)} genau)"
        if signals.position_at is not None and ts - signals.position_at >= 600:
            minutes = round((ts - signals.position_at) / 60)
            text += f", vor {minutes} Min." if minutes < 120 else f", vor {minutes // 60} Std."
        add("position", text, None if signals.distance_m > 100 else True)
    elif signals.has_position:
        add("position", "kein Ort")
    if signals.car:
        add("car", _in_car(signals.car), False)
    if signals.here:
        add("here", signals.here, True)
    return out

