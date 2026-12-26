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
before the full-screen OUT / 4 / 6 card when the stream shows one.
"""
from dataclasses import dataclass

from cricreel.highlights.timeline import balls_of
from cricreel.names import _edit, match_player, norm

# Raise this whenever the way moments are found or timed changes. Moments and
# clips made by an older number are treated as out of date.
DETECTOR = 4

PRE = 4.0        # seconds of run-up kept before the shot
WICKET_PRE = 7.0 # a wicket keeps more: the run-up, and the scorer is slower to enter it
POST = 5.0       # seconds kept after the bar settles, for the celebration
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


def event_key(event):
    """What a moment is, apart from when: the same ball gives the same key on every scan."""
    get = event.get if isinstance(event, dict) else lambda name, default=None: getattr(event, name, default)
    return f"{get('innings', 0)}:{get('kind', '')}:{get('over', '')}:{norm(get('player', '') or '')}"


def ball_time(event):
    """The match second the ball was played, or None when the time was only worked out.

    A moment's clip starts a fixed lead before the ball, so the ball is that far in.
    """
    get = event.get if isinstance(event, dict) else lambda name, default=None: getattr(event, name, default)
    if get("confidence", "exact") == "window":
        return None
    return round(get("start", 0.0) + (WICKET_PRE if get("kind") == "wicket" else PRE), 2)


def over_num(over):
    try:
        return float(str(over))
    except (TypeError, ValueError):
        return None


def _ball_time(peaks, t, after=None, max_lag=MAX_LAG):
    """When the ball was actually played, ahead of the bar change at t.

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
    card = [pk for pk in peaks if t - CARD_LEAD <= pk["t"] <= t + 1 and pk["motion"] >= CARD]
    if card:
        shown = card[0]["t"]
        low = shown - CARD_LAG
        if after is not None and shown - after > 4:
            low = max(low, after)
        before = [pk for pk in peaks if low <= pk["t"] <= shown - 2]
        if before:
            strongest = max(pk["motion"] for pk in before)
            for pk in before:
                if pk["motion"] >= CARD_SHARE * strongest:
                    return pk["t"], pk["motion"]
        return round(max(low, shown - 6), 2), 0.0
    low = t - max_lag
    if after is not None and t - after > MIN_LAG + 2:
        low = max(low, after)
    window = [pk for pk in peaks if low <= pk["t"] <= t - MIN_LAG]
    if not window:
        return round(max(low, t - FALLBACK), 2), 0.0
    strongest = max(pk["motion"] for pk in window)
    for pk in window:
        if pk["motion"] >= PEAK_SHARE * strongest:
            return pk["t"], pk["motion"]
    return round(max(low, t - FALLBACK), 2), 0.0


def _span(peaks, t, after, confidence, max_lag=MAX_LAG, pre=PRE):
    """Clip start, clip end and the movement found, for an event at t."""
    if confidence == "window":
        return max(0.0, round(t - FALLBACK - PRE - LOOSE, 2)), round(t + POST + LOOSE, 2), 0.0
    ball_t, motion = _ball_time(peaks, t, after, max_lag)
    return max(0.0, round(ball_t - pre, 2)), round(t + POST, 2), motion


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
            start, end, motion = _span(peaks, cur["t"], prev["t"], confidence)
            player = _person_name(bat["name"], people)
            events.append(Event(
                kind=kind, t=cur["t"], start=start, end=end,
                over=cur["over"], runs=cur["runs"], wickets=cur["wickets"],
                player=player, player_runs=bat["runs"], bowler=bowler,
                detail=f"{kind.upper()} {player}".strip(), d_runs=6 if kind == "six" else 4,
                motion=motion, innings=number, confidence=confidence, after=prev["t"],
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
                start, end, motion = _span(peaks, cur["t"], prev["t"], "window")
                added.append(Event(
                    kind=kind, t=cur["t"], start=start, end=end,
                    over=cur["over"], runs=cur["runs"], wickets=cur["wickets"],
                    player=batter.name, player_runs=bat["runs"],
                    bowler=_person_name((cur.get("bowler") or {}).get("name") or "", people),
                    detail=f"{kind.upper()} {batter.name}", d_runs=worth, motion=motion,
                    innings=inn.number, confidence="window", after=prev["t"],
                ))
    return added


def _wicket(peaks, t, after, confidence, state, number, player, player_runs, bowler, how, over=""):
    start, end, motion = _span(peaks, t, after, confidence, WICKET_LAG, WICKET_PRE)
    tail = how or (f"b {bowler}" if bowler else "out")
    return Event(
        kind="wicket", t=round(t, 2), start=start, end=end,
        over=over or state["over"], runs=state["runs"], wickets=state["wickets"],
        player=player, player_runs=player_runs, bowler=bowler,
        detail=f"{player} {tail}".strip(), d_runs=0, motion=motion,
        innings=number, confidence=confidence, after=after,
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
