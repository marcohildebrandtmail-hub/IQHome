"""Comparison with the existing automations, and the journal."""

from __future__ import annotations

import json
from datetime import datetime, timedelta

from custom_components.iqhome.compare import HOUSE, Comparison
from custom_components.iqhome.journal import KEEP_DAYS, MAX_ENTRIES, Journal, topics_of

from .conftest import TZ

START = datetime(2026, 1, 10, 12, 0, tzinfo=TZ)


def play(
    comparison: Comparison, minutes: int, old, new, start: datetime, key: str = HOUSE
) -> datetime:
    for minute in range(minutes):
        comparison.update(key, old, new, "Grund", start + timedelta(minutes=minute))
    return start + timedelta(minutes=minutes)


def test_iqhome_was_faster():
    comparison = Comparison()
    begin = play(comparison, 60, "zu_hause", "zu_hause", START)
    now = play(comparison, 5, "zu_hause", "abwesend", begin)
    (record,) = comparison.records
    assert (record.to, record.iq, record.old, record.end) == (
        "abwesend", begin.timestamp(), None, None
    )
    play(comparison, 60, "abwesend", "abwesend", now)
    (record,) = comparison.records
    assert (record.iq, record.old) == (begin.timestamp(), now.timestamp())
    assert (record.end, record.why) == (now.timestamp(), "Grund")
    assert 95 < comparison.percent(HOUSE) < 97


def test_the_old_automations_were_faster():
    comparison = Comparison()
    begin = play(comparison, 10, "zu_hause", "zu_hause", START)
    now = play(comparison, 3, "abwesend", "zu_hause", begin)
    play(comparison, 3, "abwesend", "abwesend", now)
    (record,) = comparison.records
    assert (record.old, record.iq) == (begin.timestamp(), now.timestamp())
    assert record.why == "Grund"


def test_only_one_side_saw_something():
    """The hotspot evening: the old automations came home for three and a half hours."""
    comparison = Comparison()
    now = play(comparison, 10, "abwesend", "abwesend", START)
    begin, now = now, play(comparison, 210, "zu_hause", "abwesend", now)
    play(comparison, 10, "abwesend", "abwesend", now)
    (record,) = comparison.records
    assert (record.to, record.other) == ("zu_hause", "abwesend")
    assert (record.old, record.iq) == (begin.timestamp(), None)
    assert record.end == now.timestamp()


def test_a_second_change_opens_a_second_record():
    comparison = Comparison()
    now = play(comparison, 10, "zu_hause", "zu_hause", START)
    now = play(comparison, 10, "zu_hause", "abwesend", now)
    play(comparison, 10, "zu_hause", "urlaub", now)
    assert [item.to for item in comparison.records] == ["abwesend", "urlaub"]
    assert comparison.records[0].end == now.timestamp()
    assert comparison.records[1].end is None


def test_topics_do_not_mix():
    comparison = Comparison()
    now = play(comparison, 90, "da", "da", START, "person:anna")
    play(comparison, 90, "zu_hause", "zu_hause", START)
    play(comparison, 5, "da", "weg", now, "person:anna")
    assert [item.key for item in comparison.records] == ["person:anna"]
    topics = {item["key"]: item["same_percent"] for item in comparison.summary()["topics"]}
    assert topics[HOUSE] == 100
    assert topics["person:anna"] < 100
    comparison.keep([HOUSE])
    assert list(comparison.tracks) == [HOUSE]
    assert comparison.records[0].end is not None


def test_unreadable_and_restart_do_not_count():
    comparison = Comparison()
    now = play(comparison, 90, "zu_hause", "zu_hause", START)
    days = json.dumps(comparison.days)
    now = play(comparison, 60, None, "zu_hause", now)
    now += timedelta(hours=5)
    comparison.update(HOUSE, "zu_hause", "zu_hause", "", now)
    assert json.dumps(comparison.days) == days
    assert comparison.records == []


def test_comparison_survives_saving():
    comparison = Comparison()
    now = play(comparison, 10, "zu_hause", "zu_hause", START)
    now = play(comparison, 10, "zu_hause", "abwesend", now)
    again = Comparison.from_dict(json.loads(json.dumps(comparison.to_dict())))
    assert again.to_dict() == comparison.to_dict()
    # The old automations follow after the restart: still the same record.
    again.update(HOUSE, "abwesend", "abwesend", "", now)
    assert [item.old for item in again.records] == [now.timestamp()]
    broken = {"records": [5, {"x": 1}], "tracks": {"a": {"b": 1}}, "days": {"a": 3}}
    assert Comparison.from_dict(broken).records == []


def test_days_of_the_first_version_belong_to_the_house():
    old = Comparison.from_dict(
        {"since": 5.0, "days": {"2026-01-09": [7200, 3600]}, "differences": [{"old": "nacht"}]}
    )
    assert old.percent(HOUSE) == 50
    assert old.records == []


def test_old_records_are_dropped():
    comparison = Comparison()
    now = play(comparison, 10, "zu_hause", "zu_hause", START)
    now = play(comparison, 10, "zu_hause", "abwesend", now)
    play(comparison, 10, "abwesend", "abwesend", now)
    later = play(comparison, 10, "abwesend", "abwesend", START + timedelta(days=40))
    play(comparison, 10, "nacht", "abwesend", later)
    assert [item.to for item in comparison.records] == ["nacht"]


def test_journal_pages_and_filters():
    journal = Journal()
    for number in range(10):
        journal.add(1000 + number, "person" if number % 2 else "house", f"Eintrag {number}")
    first = journal.latest(4)
    assert [entry["text"] for entry in first] == [f"Eintrag {n}" for n in (9, 8, 7, 6)]
    more = journal.latest(4, before=first[-1]["id"])
    assert [entry["text"] for entry in more] == [f"Eintrag {n}" for n in (5, 4, 3, 2)]
    assert len(journal.latest(100, topics=["house"])) == 5


def test_an_entry_can_belong_to_two_topics():
    assert topics_of({"kind": "house", "state": "nacht"}) == {"house", "night"}
    assert topics_of({"kind": "house", "state": "abwesend"}) == {"house"}
    assert topics_of({"kind": "old", "state": "urlaub"}) == {"house", "vacation"}
    assert topics_of({"kind": "old", "topic": "persons"}) == {"persons"}


def test_journal_forgets_old_entries_and_continues_the_numbers():
    journal = Journal()
    journal.add(1000, "house", "alt")
    journal.add(1000 + KEEP_DAYS * 86400 + 1, "house", "neu")
    assert [entry["text"] for entry in journal.entries] == ["neu"]
    again = Journal()
    again.load([*journal.entries, "unsinn", {"id": "x", "ts": 1}])
    assert again.add(2e9, "house", "danach")["id"] == journal.entries[-1]["id"] + 1
    assert again.entries.maxlen == MAX_ENTRIES
