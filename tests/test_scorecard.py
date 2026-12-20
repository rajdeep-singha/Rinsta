from pathlib import Path

from cricreel.models import over_label
from cricreel.names import match_player
from cricreel.scorecard.cricheroes import from_flight
from cricreel.scorecard.dismissals import parse_dismissal

FIXTURE = Path(__file__).parent / "fixtures" / "flight_28929383.txt"


def match():
    return from_flight(FIXTURE.read_text(), "https://cricheroes.com/scorecard/28929383")


def test_rachit_innings_and_both_stumpings():
    card = match()
    assert card.match_id == 28929383
    assert card.youtube_id == "leXem9Cfuhc"
    first, second = card.innings
    assert first.team == "Mount Ville XI"
    assert (first.runs, first.wickets, first.overs) == (200, 4, "20.0")
    rachit = next(b for b in first.batters if b.name == "Rachit Agarwal")
    assert (rachit.runs, rachit.balls, rachit.fours, rachit.sixes) == (21, 12, 2, 1)
    assert rachit.keeper and rachit.dismissal.kind == "not_out"

    stumpings = [b for inn in card.innings for b in inn.batters if b.dismissal.kind == "stumped"]
    credited = {(b.name, b.dismissal.fielder, b.dismissal.bowler) for b in stumpings}
    assert ("Gagan Jadeja", "Rachit Agarwal", "Harish") in credited
    assert ("NAVEEN", "Rachit Agarwal", "Anurag Mathur") in credited
    assert any(w.wicket == 3 and w.over == "8.2" and w.name == "Gagan Jadeja" for w in second.fall)
    assert any(w.wicket == 5 and w.name == "NAVEEN" for w in second.fall)


def test_every_dismissal_line_on_the_fixture():
    kinds = {parse_dismissal(line).kind for line in [
        "not out", "b Manish", "lbw b Anurag Agrawal", "c&b Lakshay Gera",
        "c †Siddharth Aggarwal b Gagan Jadeja", "st †Rachit Agarwal b Harish",
        "run out (Harish)",
    ]}
    assert kinds == {"not_out", "bowled", "lbw", "caught_and_bowled", "caught", "stumped", "run_out"}
    assert parse_dismissal("something new").kind == "other"


def test_truncated_bar_names_match_one_player():
    people = match().people()
    assert match_player("VIJAY C.", people).name == "Vijay Choudhary"
    assert match_player("SIDDHARTHA.", people).name == "Siddharth Aggarwal"
    assert match_player("LOKESH_03", people).name == "Lokesh_03"
    assert match_player("RACHIT AGARWAL", people).name == "Rachit Agarwal"
    assert match_player("ANURAG MATHUR", people).name == "Anurag Mathur"
    assert match_player("ANURAG", people) is None


def test_over_label():
    assert over_label(8.2) == "8.2"
    assert over_label(4, 0) == "4.0"
    assert over_label("20.0") == "20.0"
