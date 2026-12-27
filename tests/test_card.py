"""The 4 / 6 / OUT card is seen in the picture, and a moment that sat on it is moved off."""
import numpy as np

from cricreel.highlights import card
from cricreel.highlights.events import ENTERED, Event, cut

GREY, GRASS, BLUE, RED = (90, 100, 110), (70, 120, 60), (30, 90, 200), (200, 30, 30)


def picture(seconds):
    """A plain ground: sky over grass, and one player in blue standing on it."""
    views = np.zeros((int(seconds * card.FPS), card.H, card.W, 3), dtype=np.uint8)
    views[:, :14] = GREY
    views[:, 14:] = GRASS
    views[:, 16:22, 10:13] = BLUE
    return views


def paint(views, colour, start, seconds, rows=slice(4, 16), cols=slice(30, 44)):
    first = int(start * card.FPS)
    views[first:first + int(seconds * card.FPS), rows, cols] = colour
    return views


def test_the_card_is_where_new_colours_come_up_and_go_away_again():
    views = paint(picture(24), RED, 15.0, 3.4)
    assert card.onset(card.fresh(views)) == 15 * card.FPS


def test_a_player_walking_about_is_not_a_card():
    views = picture(24)
    for step in range(40):  # he crosses the picture, far bigger than he was
        views[30 + step, 8:26, step:step + 8] = BLUE
    assert card.onset(card.fresh(views)) is None


def test_a_small_panel_before_the_card_is_not_taken_for_it():
    # a bowler's profile in one corner, then the card proper
    views = paint(picture(24), RED, 5.0, 5.0, rows=slice(2, 8), cols=slice(2, 8))
    views = paint(views, RED, 15.0, 3.4)
    assert card.onset(card.fresh(views)) == 15 * card.FPS


def test_new_colours_that_never_go_away_are_the_stream_cutting_to_something_else():
    views = paint(picture(24), RED, 15.0, 9.0)
    assert card.onset(card.fresh(views)) is None


def test_a_moment_that_sat_on_its_card_is_moved_back_before_it(monkeypatch):
    monkeypatch.setattr(card, "shown", lambda video, t, after=None: 95.6)
    # the only movement the scan found near the bar change was the card itself, at 96
    start, end = cut("four", 95.3)
    four = Event(kind="four", t=100.0, start=start, end=end, over="1.1", runs=4, wickets=0, player="Khan",
                 player_runs=4, bowler="", detail="", d_runs=4, motion=28.0, ball=95.3, after=60.0)
    peaks = [{"t": 86.0, "motion": 14.0}, {"t": 96.0, "motion": 28.0}]
    assert card.settle("match.mp4", [four], peaks) == 1
    assert four.card == 95.6 and four.card_seen
    assert four.ball == 85.3  # the movement before the card, not the card
    assert four.end <= 95.6 - 0.75
    assert 95.6 - ENTERED["four"][0] <= four.ball <= 95.6 - ENTERED["four"][1]


def test_a_moment_with_no_card_keeps_the_time_the_movement_gave(monkeypatch):
    monkeypatch.setattr(card, "shown", lambda video, t, after=None: None)
    start, end = cut("four", 95.3)
    four = Event(kind="four", t=100.0, start=start, end=end, over="1.1", runs=4, wickets=0, player="Khan",
                 player_runs=4, bowler="", detail="", d_runs=4, motion=28.0, ball=95.3, after=60.0)
    assert card.settle("match.mp4", [four], []) == 0
    assert (four.ball, four.card, four.card_seen, four.start, four.end) == (95.3, None, False, start, end)
