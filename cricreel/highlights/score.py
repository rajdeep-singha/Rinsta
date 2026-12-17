"""Weigh each event and sort it into an S, A or B tier.

A clip is worth more for a bigger event (a wicket over a four), a batter who
matters (a top scorer), the moment in the match (a milestone, the death overs,
an early wicket) and how much happened on the pitch (the shot and the cheer).
The weights are plain constants here so they are easy to tune.
"""
from cricreel.highlights.events import over_num
from cricreel.names import norm

BASE = {"wicket": 60, "six": 40, "four": 20, "other": 5}
S_CUT = 85.0
A_CUT = 50.0


def _batter_total(match, name):
    """A batter's final innings score from the card, for 'is this a top scorer'."""
    if not match or not name:
        return 0
    key = norm(name)
    best = 0
    for inn in match.innings:
        for bat in inn.batters:
            if norm(bat.name) == key:
                best = max(best, bat.runs)
    return best


def _format_overs(match):
    if not match:
        return 20.0
    lengths = [over_num(inn.overs) for inn in match.innings]
    lengths = [v for v in lengths if v]
    return max(lengths) if lengths else 20.0


def _crossed(after, delta, marks):
    before = after - delta
    return any(before < mark <= after for mark in marks)


def _context(event, match):
    pts = 0.0
    over = over_num(event.over)
    if over is not None and over >= 0.8 * _format_overs(match):
        pts += 10          # death overs
    if event.kind in ("six", "four"):
        if _crossed(event.player_runs, event.d_runs, (100,)):
            pts += 18      # raised the bat for a hundred
        elif _crossed(event.player_runs, event.d_runs, (50,)):
            pts += 12      # reached a fifty
        if _crossed(event.runs, event.d_runs, (50, 100, 150, 200)):
            pts += 8       # team milestone off the same ball
    if event.kind == "wicket":
        if event.wickets >= 10:
            pts += 15      # the last wicket
        elif event.player_runs >= 50:
            pts += 15      # a set batter gone
        elif event.wickets <= 3:
            pts += 12      # an early top-order strike
        elif event.player_runs >= 30:
            pts += 8
    return pts


def _caption(event):
    if event.kind == "wicket":
        tail = f" ({event.over})" if event.over else ""
        return f"OUT — {event.detail}{tail}"
    if event.kind == "six":
        return f"SIX — {event.player}"
    if event.kind == "four":
        return f"FOUR — {event.player}"
    return event.player or event.detail


def score_event(event, match):
    base = BASE.get(event.kind, 5)
    batter = min(_batter_total(match, event.player), 100) * 0.3
    motion = min(event.motion, 40.0) * 0.5
    return round(base + batter + _context(event, match) + motion, 1)


def tier_for(score):
    if score >= S_CUT:
        return "S"
    if score >= A_CUT:
        return "A"
    return "B"


_RANK = {"S": 0, "A": 1, "B": 2}


def tier_events(events, match=None):
    """Score, caption and tier every event, best first."""
    for event in events:
        event.score = score_event(event, match)
        event.tier = tier_for(event.score)
        event.caption = _caption(event)
    events.sort(key=lambda e: (_RANK.get(e.tier, 3), -e.score, e.t))
    return events
