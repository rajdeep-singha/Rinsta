from pathlib import Path

from cricreel.highlights.events import FALLBACK, FOLLOW, LEAD, SWING, UNHEARD, Event, classify, coverage, cut
from cricreel.highlights.timeline import balls_of
from cricreel.highlights.score import score_event, tier_events, tier_for
from cricreel.models import Batter, Dismissal, Innings, Match
from cricreel.scorecard.cricheroes import from_flight

FIXTURE = Path(__file__).parent / "fixtures" / "flight_28929383.txt"


def fixture_match():
    return from_flight(FIXTURE.read_text(), "x")


def bat(name, runs, balls):
    return {"name": name, "runs": runs, "balls": balls, "striker": False}


def state(t, runs, wickets, over="10.1", batters=None, bowler="BOWLER", team="India", innings=1):
    return {
        "t": t, "t_last": t, "n": 5, "innings": innings, "team": team,
        "runs": runs, "wickets": wickets, "over": over, "balls": balls_of(over),
        "batters": batters if batters is not None else [bat("Khan", 20, 15), bat("Sharma", 12, 9)],
        "bowler": {"name": bowler, "wickets": 1, "runs": 20, "overs": "3.1"},
    }


def make_match():
    star = Batter(1, "Rohit Sharma", 82, 50, 6, 4, "c X b Y",
                  Dismissal("caught", bowler="Y", fielder="X", raw="c X b Y"))
    tail = Batter(2, "Jasprit Bumrah", 4, 6, 0, 0, "b Z",
                  Dismissal("bowled", bowler="Z", raw="b Z"))
    inn = Innings(1, 1, "India", 180, 6, "20.0", 5, "", [star, tail], [], [], [])
    return Match(1, None, "", [inn])


def test_a_boundary_is_the_batters_own_figures_going_up():
    states = [
        state(10, 50, 2, "10.0", [bat("Khan", 20, 15), bat("Sharma", 12, 9)]),
        state(20, 56, 2, "10.1", [bat("Khan", 26, 16), bat("Sharma", 12, 9)]),   # six
        state(30, 60, 2, "10.2", [bat("Khan", 30, 17), bat("Sharma", 12, 9)]),   # four
        state(40, 64, 2, "10.3", [bat("Khan", 30, 18), bat("Sharma", 12, 9)]),   # four byes
        state(50, 68, 2, "10.5", [bat("Khan", 32, 19), bat("Sharma", 14, 10)]),  # two twos
        state(60, 75, 2, "10.5", [bat("Khan", 38, 20), bat("Sharma", 14, 10)]),  # six off a no-ball
        state(70, 76, 3, "11.0", [bat("Khan", 38, 20), bat("Sharma", 14, 11)]),  # wicket
    ]
    got = classify(states, [], match=None)
    assert [(e.kind, e.t) for e in got] == [("six", 20), ("four", 30), ("six", 60), ("wicket", 70)]
    assert all(e.confidence == "exact" for e in got)


def test_a_new_batter_hitting_his_first_ball_counts():
    states = [
        state(10, 50, 3, "10.0", [bat("Sharma", 12, 9)]),
        state(20, 56, 3, "10.1", [bat("Patel", 6, 1), bat("Sharma", 12, 9)]),
    ]
    [six] = classify(states, [], match=None)
    assert (six.kind, six.player) == ("six", "Patel")


def test_boundaries_the_bar_skipped_past_are_marked_as_a_window():
    states = [
        state(10, 50, 2, "10.0", [bat("Khan", 20, 15), bat("Sharma", 12, 9)]),
        state(90, 62, 2, "10.2", [bat("Khan", 32, 17), bat("Sharma", 12, 9)]),
    ]
    got = classify(states, [], match=None)
    assert [(e.kind, e.confidence) for e in got] == [("six", "window"), ("six", "window")]


def test_ball_time_uses_the_peak_before_the_bar_change():
    peaks = [{"t": 90, "motion": 12}, {"t": 96, "motion": 30}, {"t": 120, "motion": 20}]
    states = [state(80, 50, 2, "10.0"), state(100, 56, 2, "10.1", [bat("Khan", 26, 16), bat("Sharma", 12, 9)])]
    [six] = classify(states, peaks, match=None)
    assert six.motion == 30
    # the pitch moves a little after the bat meets the ball
    assert six.ball == round(96 - SWING, 2)
    assert (six.start, six.end) == cut("six", six.ball)
    assert six.end - six.start == LEAD + FOLLOW == 8.0


def test_ball_time_prefers_the_shot_over_the_aftermath():
    peaks = [{"t": 88, "motion": 34}, {"t": 95, "motion": 12}, {"t": 99, "motion": 10}]
    states = [state(60, 50, 2, "10.0"), state(100, 56, 2, "10.1", [bat("Khan", 26, 16), bat("Sharma", 12, 9)])]
    [six] = classify(states, peaks, match=None)
    assert six.motion == 34
    assert six.ball == round(88 - SWING, 2)


def test_ball_time_does_not_reach_back_past_the_previous_update():
    peaks = [{"t": 91, "motion": 40}, {"t": 96, "motion": 20}]
    states = [state(93, 50, 2, "10.0"), state(100, 56, 2, "10.1", [bat("Khan", 26, 16), bat("Sharma", 12, 9)])]
    [six] = classify(states, peaks, match=None)
    assert six.motion == 20


def test_ball_time_looks_before_the_full_screen_card():
    # the delivery, the shot, then the big 6 card three seconds before the bar moves
    peaks = [{"t": 86, "motion": 9}, {"t": 88, "motion": 21}, {"t": 96, "motion": 35}, {"t": 97.5, "motion": 43}]
    states = [state(60, 50, 2, "10.0"), state(100, 56, 2, "10.1", [bat("Khan", 26, 16), bat("Sharma", 12, 9)])]
    [six] = classify(states, peaks, match=None)
    assert six.ball == round(88 - SWING, 2)
    assert six.motion == 21
    assert six.card == 96


def test_a_clip_is_the_ball_from_the_run_up_and_stops_before_the_card():
    # shot at 93, the 6 card wipes in at 96 and fills the screen at 97.5
    peaks = [{"t": 93, "motion": 21}, {"t": 96, "motion": 28}, {"t": 97.5, "motion": 60}]
    states = [state(60, 50, 2, "10.0"), state(100, 56, 2, "10.1", [bat("Khan", 26, 16), bat("Sharma", 12, 9)])]
    [six] = classify(states, peaks, match=None)
    assert six.card == 96
    assert six.ball == round(93 - SWING, 2)
    assert six.end <= 96 - 0.75
    assert six.start <= six.ball - LEAD  # the bowler running in is in it
    assert six.end - six.start <= LEAD + UNHEARD + FOLLOW


def test_the_card_wiping_in_is_not_taken_for_the_ball():
    # nothing moved for the shot; the card's own first movement is the only peak before it fills the screen
    peaks = [{"t": 95, "motion": 29}, {"t": 97.5, "motion": 42}, {"t": 99, "motion": 38}]
    states = [state(60, 50, 2, "10.0"), state(100, 56, 2, "10.1", [bat("Khan", 26, 16), bat("Sharma", 12, 9)])]
    [six] = classify(states, peaks, match=None)
    assert six.card == 95
    assert six.motion == 0.0
    assert six.ball < 95 - 2


def test_a_ball_that_was_heard_is_cut_evenly_and_one_that_was_not_leans_early():
    assert cut("four", 100.0, heard=True) == (96.0, 104.0)
    assert cut("four", 100.0) == (100.0 - LEAD - UNHEARD, 100.0 + FOLLOW - UNHEARD)
    assert cut("wicket", 100.0) == (95.0, 106.0)
    # a stumping or run out is given late, so its clip starts earlier; a catch is held, so its clip runs on
    assert cut("wicket", 100.0, how="stumped") == (92.0, 106.0) and cut("wicket", 100.0, how="run_out") == (92.0, 106.0)
    assert cut("wicket", 100.0, how="caught") == (95.0, 108.0) and cut("wicket", 100.0, how="bowled") == (95.0, 106.0)
    # neither seen nor heard, the time is a guess and the clip is wider
    assert cut("four", 100.0, seen=False) == (95.0, 105.0)
    # close to the card, the clip still runs a second past the ball
    assert cut("six", 100.0, card=101.0, heard=True) == (96.0, 101.0)
    # a ball found in the picture itself needs no slack: every kind starts the same four seconds before it
    assert cut("wicket", 100.0, how="stumped", sure=True) == (96.0, 106.0)
    assert cut("wicket", 100.0, how="caught", sure=True) == (96.0, 108.0)
    assert cut("four", 100.0, sure=True) == (96.0, 104.0) and cut("six", 100.0, seen=False, sure=True) == (96.0, 104.0)


def test_ball_time_falls_back_when_no_peak_is_near():
    states = [state(10, 50, 2, "10.0"), state(100, 54, 2, "10.1", [bat("Khan", 24, 16), bat("Sharma", 12, 9)])]
    [four] = classify(states, [{"t": 10, "motion": 30}], match=None)
    assert four.kind == "four"
    assert four.ball == round(100 - FALLBACK, 2)
    assert four.motion == 0.0


def _event(kind, over, runs, wickets, player, player_runs, d_runs, motion):
    return Event(kind=kind, t=0, start=0, end=0, over=over, runs=runs, wickets=wickets,
                 player=player, player_runs=player_runs, bowler="Y", detail="",
                 d_runs=d_runs, motion=motion)


def test_tiers_follow_the_weighting():
    match = make_match()
    milestone_six = _event("six", "18.2", 150, 5, "Rohit Sharma", 52, 6, 20)
    early_four = _event("four", "2.3", 12, 0, "Jasprit Bumrah", 4, 4, 0)
    top_order_wicket = _event("wicket", "5.2", 40, 2, "Rohit Sharma", 50, 0, 12)
    late_tail_wicket = _event("wicket", "19.4", 178, 8, "Jasprit Bumrah", 4, 0, 6)
    assert tier_for(score_event(milestone_six, match)) == "S"
    assert tier_for(score_event(early_four, match)) == "B"
    assert tier_for(score_event(top_order_wicket, match)) == "S"
    assert tier_for(score_event(late_tail_wicket, match)) == "A"


def chase(t, runs, wickets, over):
    return state(t, runs, wickets, over, batters=[], team="Mount_United_C", innings=2)


def test_wicket_event_reads_the_dismissal_off_the_card():
    match = fixture_match()
    states = [chase(100, 86, 2, "8.1"), chase(130, 87, 3, "8.2")]
    [third] = [e for e in tier_events(classify(states, [], match=match), match) if e.kind == "wicket"]
    assert (third.player, third.innings, third.confidence) == ("Gagan Jadeja", 2, "exact")
    assert third.t == 130
    assert third.caption == "OUT — Gagan Jadeja st †Rachit Agarwal b Harish (8.2)"


def test_wickets_the_bar_skipped_are_placed_by_the_card_overs():
    match = fixture_match()
    # the bar went from 83-1 at 7.3 straight to 87-3 at 8.2: two wickets inside
    states = [chase(100, 83, 1, "7.3"), chase(400, 87, 3, "8.2")]
    got = {e.wickets: e for e in classify(states, [], match=match) if e.kind == "wicket"}
    assert got[2].player == "Rohit Kapoor" and got[2].confidence == "window"
    assert got[2].t == 160      # 7.4 is one ball of the five skipped
    assert got[3].player == "Gagan Jadeja" and got[3].t == 400


def test_coverage_lists_what_the_card_has_and_the_events_lack():
    match = fixture_match()
    states = [chase(100, 83, 1, "7.3"), chase(400, 87, 3, "8.2")]
    report = coverage(classify(states, [], match=match), match)[1]
    assert report["wickets"] == {"found": 2, "card": 8}
    assert "Wicket 4: Siddharth Aggarwal at 11.4" in report["missing"]


def test_boundary_resolves_a_short_bar_name():
    match = fixture_match()
    was = [bat("VIJAY C.", 10, 8), bat("GAGAN JADEJA", 1, 1)]
    now = [bat("VIJAY C.", 16, 9), bat("GAGAN JADEJA", 1, 1)]
    states = [state(10, 20, 0, "1.3", was, team="Mount_United_C", innings=2),
              state(20, 26, 0, "1.4", now, team="Mount_United_C", innings=2)]
    [six] = classify(states, [], match=match)
    assert six.kind == "six"
    assert six.player == "Vijay Choudhary"


def test_a_card_that_came_up_before_the_ball_does_not_cut_the_clip_short():
    # after a wicket the next batter's card comes up, and only then is the four hit: the clip runs its whole length
    assert cut("four", 100.0, card=70.0, heard=True, sure=True) == (96.0, 100.0 + FOLLOW)
    assert cut("four", 100.0, card=102.0, heard=True, sure=True)[1] < 100.0 + FOLLOW   # its own card still ends it
