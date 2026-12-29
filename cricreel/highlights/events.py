"""Find every out, six and four from the score states and the scorecard.

The scorecard says what happened; the bar says when. A wicket is taken from the
card's fall of wickets and placed at the first second the bar showed that many
wickets. A boundary is a batter's own figures going up by 4 or 6 off one ball,
which keeps byes, wides and two quick singles out. Each event says how sure
its time is:

  exact   the bar moved by one ball and the figures confirm the event
  window  the bar skipped past it, so the time is worked out from the overs
  unsure  only the team total says so; the batters could not be read

The ball itself is the pitch-movement peak shortly before the bar moved, and
before the full-screen OUT / 4 / 6 card when the stream shows one. A clip is
that ball from the bowler's run-up to a few seconds after it and stops before
the card, so a reel is the cricket and nothing else. With the video to hand, cricreel.highlights.card then looks
for the card in the picture itself and cricreel.highlights.sound listens for
the bat, and each clip is moved onto what they find. Last,
cricreel.highlights.check shows each ball to the editor's model, which says
which frame it reaches the batter in, and the clip is cut round that.
"""
from dataclasses import dataclass

from cricreel.highlights.timeline import balls_of
from cricreel.names import _edit, match_player, norm

# Raise this whenever the way moments are found or timed changes. Moments and
# clips made by an older number are treated as out of date.
DETECTOR = 9

# A clip is the whole ball: the bowler running in, the ball, what came of it,
# and a few seconds of that before the card would come up.
LEAD = 4.0         # seconds kept before the bat meets the ball: the run-up and the delivery
FOLLOW = 4.0       # seconds kept after it: the ball on its way to the rope, and the batters seeing it go
WICKET_LEAD = 5.0   # a wicket is timed by the shout that follows it, a second or so less surely than a boundary by its bat
WICKET_FOLLOW = 6.0  # a wicket keeps more after it: the appeal, the finger, the huddle
# A stumping or a run out is given by the square-leg umpire, so the shout can come seconds after the ball.
GIVEN_LATE = {"stumped": 3.0, "run_out": 3.0}
# A catch comes down seconds after the bat, and then whoever took it comes in to the bowler.
HELD_ON = {"caught": 2.0}
# A clip looked at closely starts just before the bowler is seen to set off, not a fixed time before the ball.
RUN_UP = 0.75      # this long before the first frame the bowler is running in
LEAD_LEAST = 2.0   # and never less than this before the ball, nor more than the usual lead, whatever was seen
SHORTEST = 1.0     # a clip runs at least this long past the ball, card or no card
SWING = 0.7        # the pitch moves most a little after the bat meets the ball
UNHEARD = 1.0      # timed by movement alone, the ball is more often earlier than later: the clip leans that way
GUESS = 5.0        # kept each side of a ball that was neither seen moving nor heard
MAX_LAG = 13.0   # the scorer can be this slow to move the bar after a ball
WICKET_LAG = 30.0  # a wicket takes longer to enter: how out, who caught it
MIN_LAG = 1.5    # movement this close to the update is the aftermath, not the ball
FALLBACK = 9.0   # assumed lag when no clear movement is found
PEAK_SHARE = 0.65  # a peak this strong, next to the window's best, counts as the ball
LOOSE = 8.0      # extra seconds each side when the time is only worked out
CARD = 35.0      # the full-screen OUT / 4 / 6 card moves the pitch view at least this much
CARD_LEAD = 8.0  # the card comes up within this long before the bar changes
CARD_LAG = 10.0  # and the ball was bowled within this long before the card
CARD_SHARE = 0.55
CARD_RISE = 3.0  # the card wipes in for up to this long before it fills the screen
CARD_FIRST = 25.0  # and that first movement is at least this big
CARD_CLEAR = 0.75  # a clip ends this long before the card comes up
# A card seen in the picture came up as the scorer entered the ball. The ball
# was played between these many seconds before it: a boundary is entered once
# the ball is back, a wicket once the scorer has said how and who.
ENTERED = {"four": (26.0, 5.0), "six": (26.0, 5.0), "wicket": (60.0, 6.0)}
EARLY = 2.0        # a ball can be bowled this long before the scorer has entered the one before
SEEN_LAG = 10.0    # assumed wait from ball to card when the ball was neither seen nor heard


@dataclass
class Event:
    kind: str          # wicket | six | four
    t: float           # match time the bar showed it, in seconds
    start: float
    end: float
    over: str
    runs: int
    wickets: int
    player: str        # the batter who hit it, or the dismissed batter
    player_runs: int   # that batter's score here, for milestone weighting
    bowler: str
    detail: str
    d_runs: int
    motion: float
    caption: str = ""
    score: float = 0.0
    tier: str = ""
    innings: int = 0
    confidence: str = "exact"   # exact | window | unsure
    after: float = 0.0          # the bar's previous update; the ball came after it
    ball: float | None = None   # when the bat met the ball, or None when the time was only worked out
    card: float | None = None   # when the full-screen OUT / 4 / 6 card came up, if the stream showed one
    heard: bool = False         # the ball time is the sound of the bat, or for a wicket the fielders' shout, not only the movement
    card_seen: bool = False     # the card time was seen in the picture, not worked out from the movement
    how: str = ""               # a wicket's kind from the card: caught, bowled, lbw, stumped, run_out, caught_and_bowled
    fielder: str = ""           # who caught it, stumped it or ran them out, when the card says
    # seen: the ball was looked for in the picture and found. close: looked at again, closely, and cut from the
    # run-up. unseen: looked for, not found. "": not looked at
    checked: str = ""
    runup: float | None = None  # when the bowler was seen to set off for this ball, from a close look
    # Where across the picture the tall cut for this moment is centred, 0 to 1: on its stumps, as the editor's model
    # saw them (cricreel.highlights.framing). None until it has looked; the cut then goes where things move.
    across: float | None = None
    striker: list | None = None  # where the batter on strike stood in the picture, [across, down], when it was seen


def event_key(event):
    """What a moment is, apart from when: the same ball gives the same key on every scan."""
    get = event.get if isinstance(event, dict) else lambda name, default=None: getattr(event, name, default)
    return f"{get('innings', 0)}:{get('kind', '')}:{get('over', '')}:{norm(get('player', '') or '')}"


def ball_time(event):
    """The match second the ball was played, or None when the time was only worked out."""
    get = event.get if isinstance(event, dict) else lambda name, default=None: getattr(event, name, default)
    if get("confidence", "exact") == "window":
        return None
    if not isinstance(event, dict) or "ball" in event:
        return get("ball")
    # A moment saved before the ball had a field of its own: its clip began a fixed lead before it.
    return round(get("start", 0.0) + (7.0 if get("kind") == "wicket" else 4.0), 2)


def cut(kind, ball, card=None, heard=False, seen=True, how="", sure=False, runup=None):
    """Where a clip starts and ends for a ball played at `ball`: the run-up to a few seconds after, and none of the card.

    heard: the time is the sound of the bat. seen: the pitch was seen to move for this ball.
    how: a wicket's kind, when the card gives it.
    sure: the ball was found in the picture itself, so the run-up needs no slack for a time that may be out.
    runup: when the bowler was seen to set off. The clip starts just before that, and not a fixed time before the ball.
    """
    lead, follow = (LEAD, FOLLOW)
    if kind == "wicket":
        lead = LEAD if sure else WICKET_LEAD + GIVEN_LATE.get(how, 0.0)
        follow = WICKET_FOLLOW + HELD_ON.get(how, 0.0)
    elif not heard and not sure:
        lead, follow = (lead + UNHEARD, follow - UNHEARD) if seen else (GUESS, GUESS)
    if runup is not None:
        lead = min(LEAD, max(LEAD_LEAST, ball - runup + RUN_UP))
    end = ball + follow
    if card is not None and card > ball:  # a card that came up before the ball is another ball's, and ends nothing
        end = max(ball + SHORTEST, min(end, card - CARD_CLEAR))
    return max(0.0, round(ball - lead, 2)), round(end, 2)


def over_num(over):
    try:
        return float(str(over))
    except (TypeError, ValueError):
        return None


def _card(peaks, t):
    """(when the full-screen card came up, when it filled the screen) near the bar change at t, or None."""
    big = [pk for pk in peaks if t - CARD_LEAD <= pk["t"] <= t + 1 and pk["motion"] >= CARD]
    if not big:
        return None
    full = big[0]["t"]
    # The card wipes in before it fills the screen. That first, smaller movement
    # is the card too: taken for the ball, the clip would be the card and no shot.
    rise = [pk["t"] for pk in peaks if full - CARD_RISE <= pk["t"] < full and pk["motion"] >= CARD_FIRST]
    return (min(rise) if rise else full), full


def entered(kind, card, after=None):
    """(from, to): the stretch the ball was played in, for a card seen to come up at `card`."""
    far, near = ENTERED.get(kind, ENTERED["four"])
    low = card - far
    if after and card - after > near:
        low = max(low, after - EARLY)  # one ball to a bar change: this one came after the last
    return max(0.0, round(low, 2)), round(card - near, 2)


def before_card(peaks, card, after, kind):
    """(the ball, how big its movement was) for a card seen to come up at `card`.

    The first big pitch movement in the stretch the ball can be in. With none,
    the ball is put a usual wait before the card and the movement is 0.
    """
    low, high = entered(kind, card, after)
    window = [pk for pk in peaks if low <= pk["t"] <= high]
    if window:
        strongest = max(pk["motion"] for pk in window)
        for pk in window:
            if pk["motion"] >= CARD_SHARE * strongest:
                return max(0.0, round(pk["t"] - SWING, 2)), pk["motion"]
    return round(min(high, max(low, card - SEEN_LAG)), 2), 0.0


def _ball_time(peaks, t, after=None, max_lag=MAX_LAG):
    """(the pitch movement of the ball, how big it was, when the card came up or None).

    This is the ball being played, ahead of the bar change at t.

    The bar lags the ball, so this looks back across the lag window and anchors
    on the first big pitch movement in it, the shot or the dismissal, rather
    than the later movement of fielders, celebration or the replay. The window
    does not reach back past the bar's previous update when that was a while
    ago, because this ball came after it.
    """
    # CricHeroes plays a full-screen OUT / 4 / 6 card a few seconds after the
    # ball. It is the biggest movement near the bar change, so left alone it
    # gets taken for the ball. When it is there, the ball is looked for in the
    # seconds before it, and the first real movement in them is the delivery.
    card = _card(peaks, t)
    if card:
        shown, full = card
        low = full - CARD_LAG
        if after is not None and full - after > 4:
            low = max(low, after)
        before = [pk for pk in peaks if low <= pk["t"] <= shown - 2]
        if before:
            strongest = max(pk["motion"] for pk in before)
            for pk in before:
                if pk["motion"] >= CARD_SHARE * strongest:
                    return pk["t"], pk["motion"], shown
        return round(max(low, shown - 6), 2), 0.0, shown
    low = t - max_lag
    if after is not None and t - after > MIN_LAG + 2:
        low = max(low, after)
    window = [pk for pk in peaks if low <= pk["t"] <= t - MIN_LAG]
    if not window:
        return round(max(low, t - FALLBACK), 2), 0.0, None
    strongest = max(pk["motion"] for pk in window)
    for pk in window:
        if pk["motion"] >= PEAK_SHARE * strongest:
            return pk["t"], pk["motion"], None
    return round(max(low, t - FALLBACK), 2), 0.0, None


def _span(peaks, t, after, confidence, kind, max_lag=MAX_LAG, how=""):
    """What is known of when an event at t was played: its clip, the movement, the ball, the card."""
    if confidence == "window":
        # Somewhere in here. The clip is long because the ball could not be placed.
        start, end = max(0.0, round(t - FALLBACK - LOOSE - LEAD, 2)), round(t + LOOSE, 2)
        return {"start": start, "end": end, "motion": 0.0, "ball": None, "card": None}
    moved, motion, card = _ball_time(peaks, t, after, max_lag)
    ball = round(moved - SWING, 2) if motion else moved
    start, end = cut(kind, ball, card, seen=bool(motion), how=how)
    return {"start": start, "end": end, "motion": motion, "ball": ball, "card": card}


def _tag(raw, people):
    """One spelling for a batter across readings: the card name, or the bar text squeezed."""
    person = match_player(raw, people) if people else None
    return norm(person.name) if person else norm(raw).replace(" ", "")


def _person_name(raw, people):
    person = match_player(raw, people) if people else None
    return person.name if person else (raw or "").strip()


def _before(bat, prev, people):
    """This batter's line on the previous state, or 0(0) for one who just came in."""
    tag = _tag(bat["name"], people)
    lines = {_tag(b["name"], people): b for b in prev.get("batters") or []}
    if tag in lines:
        return lines[tag]
    for other, line in lines.items():
        if _edit(tag, other) <= 2:
            return line
    if bat["balls"] <= 2 and len(lines) < 2 or bat["balls"] <= 1:
        return {"name": bat["name"], "runs": 0, "balls": 0}
    return None


def _hits(prev, cur, people):
    """(batter line, kind) for each boundary a batter's own figures show."""
    found = []
    for bat in cur.get("batters") or []:
        was = _before(bat, prev, people)
        if not was:
            continue
        d_runs, d_balls = bat["runs"] - was["runs"], bat["balls"] - was["balls"]
        if d_balls == 1 and d_runs in (4, 6):
            found.append((bat, "six" if d_runs == 6 else "four"))
        elif d_balls == 2 and d_runs in (8, 10, 12):
            kinds = {8: ("four", "four"), 10: ("four", "six"), 12: ("six", "six")}[d_runs]
            found.extend((bat, kind) for kind in kinds)
    return found


def _readable(state):
    return len(state.get("batters") or []) == 2


def _card_innings(match, states, order):
    """The card innings a run of states belongs to: by team name, else by order."""
    if not match or not match.innings:
        return None
    teams = [norm(s.get("team") or "") for s in states if s.get("team")]
    want = max(set(teams), key=teams.count) if teams else ""
    if want:
        for inn in match.innings:
            side = norm(inn.team)
            if side and (side == want or side.startswith(want) or want.startswith(side)):
                return inn
    return match.innings[order] if order < len(match.innings) else None


def _boundaries(states, peaks, people, number):
    events = []
    for prev, cur in zip(states, states[1:]):
        d_balls = cur["balls"] - prev["balls"]
        d_runs = cur["runs"] - prev["runs"]
        hits = _hits(prev, cur, people)
        confidence = "exact" if d_balls <= 1 else "window"
        if not hits and d_balls == 1 and d_runs in (4, 6) and cur["wickets"] == prev["wickets"] \
                and not (_readable(prev) and _readable(cur)):
            striker = next((b for b in cur.get("batters") or [] if b.get("striker")), None)
            hits = [(striker or {"name": "", "runs": 0}, "six" if d_runs == 6 else "four")]
            confidence = "unsure"
        bowler = _person_name((cur.get("bowler") or {}).get("name") or "", people)
        for bat, kind in hits:
            player = _person_name(bat["name"], people)
            events.append(Event(
                kind=kind, t=cur["t"], **_span(peaks, cur["t"], prev["t"], confidence, kind),
                over=cur["over"], runs=cur["runs"], wickets=cur["wickets"],
                player=player, player_runs=bat["runs"], bowler=bowler,
                detail=f"{kind.upper()} {player}".strip(), d_runs=6 if kind == "six" else 4,
                innings=number, confidence=confidence, after=prev["t"],
            ))
    return events


def _fill_from_card(states, events, peaks, people, inn):
    """Boundaries the figures alone could not prove, settled by the card's counts.

    When the bar skips a ball, a batter going up 6 off two balls may be a six
    and a dot or a four and a two. If the card says this batter is one six
    short and there is exactly one such gap, that gap is the six.
    """
    added = []
    for kind, column, worth in (("six", "sixes", 6), ("four", "fours", 4)):
        for batter in inn.batters:
            tag = norm(batter.name)
            got = sum(1 for e in events + added if e.kind == kind and norm(e.player) == tag)
            short = getattr(batter, column) - got
            if short <= 0:
                continue
            gaps = []
            for prev, cur in zip(states, states[1:]):
                for bat in cur.get("batters") or []:
                    if _tag(bat["name"], people) != tag:
                        continue
                    was = _before(bat, prev, people)
                    if not was or bat["balls"] - was["balls"] < 2 or bat["runs"] - was["runs"] < worth:
                        continue
                    if any(e.t == cur["t"] and norm(e.player) == tag for e in events + added):
                        continue
                    gaps.append((prev, cur, bat))
            if len(gaps) != short:
                continue
            for prev, cur, bat in gaps:
                added.append(Event(
                    kind=kind, t=cur["t"], **_span(peaks, cur["t"], prev["t"], "window", kind),
                    over=cur["over"], runs=cur["runs"], wickets=cur["wickets"],
                    player=batter.name, player_runs=bat["runs"],
                    bowler=_person_name((cur.get("bowler") or {}).get("name") or "", people),
                    detail=f"{kind.upper()} {batter.name}", d_runs=worth,
                    innings=inn.number, confidence="window", after=prev["t"],
                ))
    return added


def _wicket(peaks, t, after, confidence, state, number, player, player_runs, bowler, how, over="", kind="", fielder=""):
    """how is the card's line, as written. kind and fielder are what it says: caught, and by whom."""
    tail = how or (f"b {bowler}" if bowler else "out")
    return Event(
        kind="wicket", t=round(t, 2), **_span(peaks, t, after, confidence, "wicket", WICKET_LAG, how=kind),
        over=over or state["over"], runs=state["runs"], wickets=state["wickets"],
        player=player, player_runs=player_runs, bowler=bowler,
        detail=f"{player} {tail}".strip(), d_runs=0,
        innings=number, confidence=confidence, after=after, how=kind, fielder=fielder,
    )


def _wickets_from_card(states, peaks, people, inn):
    """One event for each row of the card's fall of wickets that the bar reached."""
    events = []
    for fall in inn.fall:
        at = next((i for i, s in enumerate(states) if s["wickets"] >= fall.wicket), None)
        if not at:
            continue  # never reached, or already down when the readings begin
        cur, prev = states[at], states[at - 1]
        card_balls = balls_of(fall.over)
        one_ball = cur["balls"] - prev["balls"] <= 1
        on_card = card_balls is None or abs(cur["balls"] - card_balls) <= 1
        t, after = cur["t"], prev["t"]
        if cur["wickets"] == fall.wicket and one_ball and on_card:
            confidence = "exact"
        else:
            confidence = "window"
            if card_balls is not None and cur["balls"] > prev["balls"]:
                share = (card_balls - prev["balls"]) / (cur["balls"] - prev["balls"])
                t = prev["t"] + min(1.0, max(0.0, share)) * (cur["t"] - prev["t"])
        batter = next((b for b in inn.batters if b.player_id == fall.player_id and b.player_id), None) \
            or next((b for b in inn.batters if norm(b.name) == norm(fall.name)), None)
        dismissal = batter.dismissal if batter else None
        bowler = (dismissal.bowler if dismissal else "") \
            or _person_name((cur.get("bowler") or {}).get("name") or "", people)
        state = {**cur, "runs": fall.runs, "wickets": fall.wicket}
        events.append(_wicket(
            peaks, t, after, confidence, state, inn.number, fall.name,
            batter.runs if batter else 0, bowler, dismissal.raw if dismissal else "", fall.over,
            kind=dismissal.kind if dismissal else "",
            fielder=_person_name(dismissal.fielder, people) if dismissal and dismissal.fielder else "",
        ))
    return events


def _wickets_from_bar(states, peaks, people, number):
    """Without a card: a wicket wherever the bar's wicket count went up."""
    events = []
    for prev, cur in zip(states, states[1:]):
        if cur["wickets"] <= prev["wickets"]:
            continue
        now = {_tag(b["name"], people) for b in cur.get("batters") or []}
        gone = next((b for b in prev.get("batters") or [] if _tag(b["name"], people) not in now), None)
        clean = cur["wickets"] - prev["wickets"] == 1 and cur["balls"] - prev["balls"] <= 1
        bowler = _person_name((cur.get("bowler") or {}).get("name") or "", people)
        events.append(_wicket(
            peaks, cur["t"], prev["t"], "exact" if clean else "window", cur, number,
            _person_name(gone["name"], people) if gone else "", gone["runs"] if gone else 0, bowler, "",
        ))
    return events


def classify(states, peaks, match=None):
    """Every out, six and four in match order. states come from timeline.build."""
    peaks = peaks or []
    people = match.people() if match else []
    numbers = sorted({s.get("innings", 1) for s in states})
    events = []
    for order, number in enumerate(numbers):
        group = [s for s in states if s.get("innings", 1) == number]
        inn = _card_innings(match, group, order)
        card_no = inn.number if inn else number
        hits = _boundaries(group, peaks, people, card_no)
        if inn:
            hits.extend(_fill_from_card(group, hits, peaks, people, inn))
        events.extend(hits)
        if inn and inn.fall:
            events.extend(_wickets_from_card(group, peaks, people, inn))
        else:
            events.extend(_wickets_from_bar(group, peaks, people, card_no))
    events.sort(key=lambda e: e.t)
    return events


def coverage(events, match):
    """How much of the scorecard the events account for, innings by innings."""
    if not match:
        return []
    report = []
    for inn in match.innings:
        mine = [e for e in events if e.innings == inn.number]
        missing = []
        outs = {e.wickets for e in mine if e.kind == "wicket"}
        for fall in inn.fall:
            if fall.wicket not in outs:
                missing.append(f"Wicket {fall.wicket}: {fall.name} at {fall.over}")
        found = {"six": 0, "four": 0}
        for kind, column, word in (("six", "sixes", "six"), ("four", "fours", "four")):
            for batter in inn.batters:
                want = getattr(batter, column)
                got = sum(1 for e in mine if e.kind == kind and norm(e.player) == norm(batter.name))
                found[kind] += min(got, want)
                if got < want:
                    short = want - got
                    missing.append(f"{batter.name}: {short} {word}{'' if short == 1 else ('es' if kind == 'six' else 's')}")
        report.append({
            "innings": inn.number, "team": inn.team,
            "wickets": {"found": len(outs & {f.wicket for f in inn.fall}), "card": len(inn.fall)},
            "sixes": {"found": found["six"], "card": sum(b.sixes for b in inn.batters)},
            "fours": {"found": found["four"], "card": sum(b.fours for b in inn.batters)},
            "missing": missing,
        })
    return report
