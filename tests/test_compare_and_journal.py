"""Comparison with the existing automations, and the journal."""

from __future__ import annotations

import json
from datetime import datetime, timedelta

from custom_components.iqhome.compare import Comparison
from custom_components.iqhome.journal import KEEP_DAYS, MAX_ENTRIES, Journal

from .conftest import TZ

START = datetime(2026, 1, 10, 12, 0, tzinfo=TZ)


def play(comparison: Comparison, minutes: int, old, new, start: datetime) -> datetime:
    for minute in range(minutes):
        comparison.update(old, new, "Grund", start + timedelta(minutes=minute))
    return start + timedelta(minutes=minutes)


def test_short_differences_are_normal():
    comparison = Comparison()
    now = play(comparison, 60, "zu_hause", "zu_hause", START)
    now = play(comparison, 4, "zu_hause", "abwesend", now)
    play(comparison, 60, "abwesend", "abwesend", now)
    assert comparison.differences == []
    assert comparison.summary()["same_percent"] > 95


def test_long_differences_are_listed_with_their_end():
    comparison = Comparison()
    now = play(comparison, 10, "zu_hause", "zu_hause", START)
    begin = now
    now = play(comparison, 30, "zu_hause", "abwesend", now)
    summary = comparison.summary()
    assert summary["differences"][0]["end"] is None
    assert summary["same_percent"] is None  # less than an hour says nothing
    play(comparison, 60, "abwesend", "abwesend", now)
    item = comparison.summary()["differences"][0]
    assert (item["old"], item["new"], item["why"]) == ("zu_hause", "abwesend", "Grund")
    assert (item["start"], item["end"]) == (begin.timestamp(), now.timestamp())


def test_a_changed_difference_becomes_a_second_one():
    comparison = Comparison()
    now = play(comparison, 10, "zu_hause", "abwesend", START)
    play(comparison, 10, "zu_hause", "urlaub", now)
    assert [item.new for item in comparison.differences] == ["abwesend", "urlaub"]
    assert comparison.differences[0].end == now.timestamp()


def test_unreadable_and_restart_do_not_count():
    comparison = Comparison()
    now = play(comparison, 10, "zu_hause", "zu_hause", START)
    seconds = comparison.summary()["seconds"]
    now = play(comparison, 60, None, "zu_hause", now)
    assert comparison.summary()["seconds"] == seconds
    now += timedelta(hours=5)
    comparison.update("zu_hause", "zu_hause", "", now)
    now += timedelta(hours=5)
    comparison.update("zu_hause", "zu_hause", "", now)
    assert comparison.summary()["seconds"] == seconds


def test_comparison_survives_saving():
    comparison = Comparison()
    play(comparison, 30, "zu_hause", "abwesend", START)
    data = json.loads(json.dumps(comparison.to_dict()))
    again = Comparison.from_dict(data)
    assert again.days == comparison.days
    assert again.differences[0].end is not None  # nobody saw how it ended
    assert Comparison.from_dict({"differences": [5, {"x": 1}], "days": {"a": 3}}).days == {}


def test_old_comparisons_are_dropped():
    comparison = Comparison()
    play(comparison, 10, "zu_hause", "abwesend", START)
    play(comparison, 10, "zu_hause", "zu_hause", START + timedelta(minutes=10))
    play(comparison, 10, "nacht", "abwesend", START + timedelta(days=40))
    assert [item.old for item in comparison.differences] == ["nacht"]


def test_journal_pages_and_filters():
    journal = Journal()
    for number in range(10):
        journal.add(1000 + number, "person" if number % 2 else "house", f"Eintrag {number}")
    first = journal.latest(4)
    assert [entry["text"] for entry in first] == [f"Eintrag {n}" for n in (9, 8, 7, 6)]
    more = journal.latest(4, before=first[-1]["id"])
    assert [entry["text"] for entry in more] == [f"Eintrag {n}" for n in (5, 4, 3, 2)]
    assert len(journal.latest(100, kinds=["house"])) == 5


def test_journal_forgets_old_entries_and_continues_the_numbers():
    journal = Journal()
    journal.add(1000, "house", "alt")
    journal.add(1000 + KEEP_DAYS * 86400 + 1, "house", "neu")
    assert [entry["text"] for entry in journal.entries] == ["neu"]
    again = Journal()
    again.load([*journal.entries, "unsinn", {"id": "x", "ts": 1}])
    assert again.add(2e9, "house", "danach")["id"] == journal.entries[-1]["id"] + 1
    assert again.entries.maxlen == MAX_ENTRIES
