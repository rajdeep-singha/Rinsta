"""The match that first showed the wrong moments, kept so they cannot come back.

Mount Ville XI v Mount United, CricHeroes match 28929383. The old scan read the
bar only when it looked different, missed it for minutes around wickets, and
put three of the twelve wickets on the wrong ball or lost them. These tests
run the real readings through the detector and hold it to the scorecard.
"""
import json
from pathlib import Path

from cricreel.highlights.events import classify, coverage
from cricreel.highlights.timeline import build
from cricreel.scorecard.cricheroes import from_flight

FIXTURES = Path(__file__).parent / "fixtures"


def card():
    return from_flight((FIXTURES / "flight_28929383.txt").read_text(), "x")


def states():
    return json.loads((FIXTURES / "states_28929383.json").read_text())


def test_every_wicket_six_and_four_on_the_card_is_found():
    match = card()
    report = coverage(classify(states(), [], match), match)
    for row in report:
        assert row["missing"] == []
        for column in ("wickets", "sixes", "fours"):
            assert row[column]["found"] == row[column]["card"]
    assert [row["wickets"]["card"] for row in report] == [4, 8]
    assert sum(row["sixes"]["card"] for row in report) == 20
    assert sum(row["fours"]["card"] for row in report) == 25


def test_each_wicket_sits_on_the_ball_the_card_gives():
    match = card()
    wickets = [e for e in classify(states(), [], match) if e.kind == "wicket"]
    assert len(wickets) == 12
    for event in wickets:
        inn = next(i for i in match.innings if i.number == event.innings)
        fall = next(f for f in inn.fall if f.wicket == event.wickets)
        assert (event.player, event.over, event.runs) == (fall.name, fall.over, fall.runs)
        assert event.confidence == "exact"


def test_no_moment_is_found_that_the_card_does_not_have():
    match = card()
    events = classify(states(), [], match)
    for inn in match.innings:
        mine = [e for e in events if e.innings == inn.number]
        for kind, column in (("six", "sixes"), ("four", "fours")):
            assert sum(e.kind == kind for e in mine) == sum(getattr(b, column) for b in inn.batters)


def test_the_wicket_the_old_scan_missed_is_read_when_the_bar_shows_it():
    # 86-1 at 8.2 came up at 0:53:47. The old scan first saw the wicket at 0:57:14, on 88-1 at 8.4.
    readings = json.loads((FIXTURES / "readings_wicket_8_2.json").read_text())
    found = [(s["runs"], s["wickets"], s["over"], s["t"]) for s in build(readings)]
    assert (86, 1, "8.2", 3227.0) in found
    assert [over for _, _, over, _ in found] == ["8.0", "8.1", "8.2", "8.3", "8.4", "8.5"]
