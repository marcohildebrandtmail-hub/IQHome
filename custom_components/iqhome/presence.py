"""Where is this person? Weighs all signs of one person against each other.

The rules follow what the signs can really prove:

* Our router sees the phone: it is in the house. The name of a WLAN alone proves
  nothing, any hotspot can have it. It only counts while the position fits.
* A lost WLAN never means "gone". It means "outside, look closer": garden, a walk
  around the block, or really leaving.
* Really leaving shows in the position, in the phone being connected to a car, or in
  somebody else leaving by car at the same moment.
* Silence is no proof either, but it must not count forever: without the WLAN and without
  a new position nobody stays "at home" for longer than `Rules.silent_hours`.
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
# A phone that only names its zone may be wrong for longer than one with coordinates.
ZONE_SECONDS = 1800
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
# Connected to another WLAN, so the phone can talk, but it never said a new position.
FOREIGN_SECONDS = 7200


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
    # A phone that sends no coordinates: it is not in the zone "home", its distance is unknown.
    outside: bool = False
    # The name of the other zone it is in.
    zone: str = ""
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
    # Name of the phone these signs come from, only to show it.
    device: str = ""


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
    # Connected to a WLAN that is not ours.
    foreign_since: float | None = None
    # The last news about where the phone is. None: it never said anything.
    position_at: float | None = None
    # In the zone "home", but without coordinates.
    zone_since: float | None = None
    far_since: float | None = None
    near_since: float | None = None
    car_since: float | None = None
    here_since: float | None = None
    here_at: float | None = None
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
    return f"{meters / 1000:.1f}".removesuffix(".0").replace(".", ",") + " km"


def _roughly(meters: float) -> float:
    """A phone is never that exact, and each new number is a line in the history."""
    step = 50 if meters < 1000 else 500 if meters < 10_000 else 1000
    return round(meters / step) * step


def _where(signals: PersonSignals) -> str:
    if signals.distance_m is not None:
        return distance_text(_roughly(signals.distance_m))
    if signals.outside:
        return f"in „{signals.zone}“" if signals.zone else "nicht zu Hause"
    return ""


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
    if signals.outside:
        return True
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
    mem.foreign_since = since(signals.network == OTHER, mem.foreign_since)
    in_zone = signals.distance_m == 0 and not signals.exact
    mem.zone_since = since(in_zone, mem.zone_since)
    if signals.here:
        mem.here_at = ts
    if signals.position_at is not None and (signals.distance_m is not None or signals.outside):
        mem.position_at = max(mem.position_at or 0.0, signals.position_at)
    elif signals.distance_m is not None and mem.position_at is None:
        mem.position_at = ts  # known since before the start, nobody knows how old it is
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
    lasts = far and ts - (mem.far_since or ts) >= (
        ZONE_SECONDS if signals.outside or signals.zone else JUMP_SECONDS
    )
    where = _where(signals)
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
    if signals.distance_m is None and not signals.outside:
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
    """The phone is not in our WLAN: what do all the other signs say?"""
    gone = mem.state == GONE
    far = is_far(signals, rules)
    # Who goes out of the door is seen there too. That is neither staying nor coming back.
    new = (mem.here_since or ts) > (mem.since or 0.0) if gone else not signals.car
    if signals.here and not far and new:
        return Verdict(AT_HOUSE, f"an der Tür erkannt ({signals.here})")
    if far:
        return _far_away(mem, signals, rules, ts)

    here_now = (
        at_house(signals, rules)
        and signals.position_at is not None
        and signals.position_at >= (mem.wifi_lost_at or 0.0)
    )
    if not gone and not here_now:
        if why := _left_by_car(person_id, mem, signals, around, ts):
            mem.left_by_car_at = ts
            return Verdict(FAR, why)
    if signals.distance_m is None:
        return _no_position(mem, signals, rules, ts)
    if gone:
        return _coming_back(mem, signals, signals.distance_m, rules, around, ts)
    return _still_there(mem, signals, signals.distance_m, here_now, rules)


def _far_away(mem: PersonMemory, signals: PersonSignals, rules: Rules, ts: float) -> Verdict:
    where = _where(signals)
    away = f"laut Handy {where}" if signals.outside else f"{where} entfernt"
    if mem.state == GONE:
        return Verdict(FAR, away)
    if signals.car:
        wait = 0.0
    elif mem.net == "out" and (_nearest(signals) or 0.0) > CLEARLY_FAR_M:
        wait = min(CLEARLY_FAR_SECONDS, rules.away_minutes * 60)
    else:
        wait = rules.away_minutes * 60
    if ts - (mem.far_since or ts) >= wait:
        return Verdict(FAR, away + (", im Auto" if signals.car else ""))
    return Verdict(None, f"{away}, wird noch geprüft")


def _no_position(mem: PersonMemory, signals: PersonSignals, rules: Rules, ts: float) -> Verdict:
    lost = mem.wifi_lost_at
    # A phone that never told a position is like one without the app.
    blind = not signals.has_position or mem.position_at is None
    if blind and mem.net == "out" and lost is not None:
        if ts - lost >= rules.network_minutes * 60:
            return Verdict(FAR, "nicht mehr im WLAN")
        if mem.state != PRESENT:
            return Verdict(None, "gerade nicht im WLAN")
        # Phones sleep. Without this somebody reads "not in the WLAN" next to "da".
        return Verdict(
            None,
            f"Handy gerade nicht im WLAN, gilt erst nach {rules.network_minutes:g} Min. als weg",
        )
    if mem.state == GONE:
        return Verdict(None, mem.why)
    if mem.net == "out":
        return Verdict(None, "WLAN ist weg, der Ort fehlt noch")
    return Verdict(None, "das Handy meldet gerade nichts")


def _coming_back(
    mem: PersonMemory,
    signals: PersonSignals,
    distance: float,
    rules: Rules,
    around: Around,
    ts: float,
) -> Verdict:
    """Somebody who was away is near the house, but not in our WLAN yet."""
    where = _where(signals)
    # Right after leaving the position is still the one at home.
    if signals.position_at is None or signals.position_at <= (mem.since or 0.0):
        return Verdict(None, mem.why)
    if mem.near_since is not None and not signals.car and ts - mem.near_since >= STAY_SECONDS:
        return Verdict(AT_HOUSE, f"am Haus angekommen ({where}), noch ohne WLAN")
    # Without coordinates the zone is all there is. It may be large, and who just left is
    # still in it for a while.
    wait = STAY_SECONDS if mem.net != "out" else rules.network_minutes * 60
    if (
        mem.zone_since is not None
        and not signals.car
        and ts - max(mem.zone_since, mem.since or 0.0) >= wait
    ):
        return Verdict(AT_HOUSE, "laut Handy wieder zu Hause, noch ohne WLAN")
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


def _still_there(
    mem: PersonMemory, signals: PersonSignals, distance: float, here_now: bool, rules: Rules
) -> Verdict:
    """Somebody who is at home lost the WLAN, and nothing says that they left."""
    where = _where(signals)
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



def _silent(mem: PersonMemory, rules: Rules, ts: float) -> tuple[float, str]:
    """The WLAN is gone and nothing new is heard: which part of the patience is used up, and why.

    A lost WLAN alone never means "gone". But a phone that says nothing any more must not
    keep somebody at home for days either.
    """
    if mem.net != "out" or mem.wifi_lost_at is None:
        return 0.0, ""
    news = (mem.wifi_lost_at, mem.position_at, mem.here_at, mem.since, mem.place_since)
    heard = max(at or 0.0 for at in news)
    used = (ts - heard) / (rules.silent_hours * 3600)
    why = f"seit {rules.silent_hours:g} Std. kein WLAN und kein neuer Standort"
    foreign = mem.foreign_since
    if foreign is not None and (mem.position_at or 0.0) < foreign:
        in_foreign = (ts - max(heard, foreign)) / FOREIGN_SECONDS
        if in_foreign > used:
            return in_foreign, "in einem anderen WLAN und seit 2 Std. kein neuer Standort"
    return used, why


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
    if mem.state != GONE and verdict.place != FAR:
        used, why = _silent(mem, rules, ts)
        if used >= 1:
            verdict = Verdict(FAR, why)
        elif used >= 0.5:
            verdict.odd = "Unsicher, denn das Handy meldet schon lange keinen neuen Standort"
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
    if signals.distance_m is not None or signals.outside:
        text = _where(signals) if signals.distance_m is None else distance_text(signals.distance_m)
        if signals.distance_m == 0 and not signals.exact:
            text = "in der Zone"
        if signals.accuracy_m >= 30:
            text += f" (auf {distance_text(signals.accuracy_m)} genau)"
        if signals.position_at is not None and ts - signals.position_at >= 600:
            minutes = round((ts - signals.position_at) / 60)
            text += f", vor {minutes} Min." if minutes < 120 else f", vor {minutes // 60} Std."
        near = signals.distance_m is not None and signals.distance_m <= 100
        add("position", text, True if near else False if signals.outside else None)
    elif signals.has_position:
        add("position", "kein Ort")
    if signals.car:
        add("car", _in_car(signals.car), False)
    if signals.here:
        add("here", signals.here, True)
    return out

