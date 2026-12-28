"""What can be asked of a reel made in one go, and what each choice does to a clip.

A plan is the reel in words the builder understands: whose moments, which of
them, in what order, and how each is cut. It is made by ticking the page, or by
telling the editor in a sentence, which cricreel.editor turns into the same
plan. Either way the builder does only what is here.
"""
from cricreel.highlights.events import ball_time

ROLES = ("batting", "bowling", "fielding", "both")
KINDS = ("wicket", "six", "four")
DISMISSALS = ("caught", "bowled", "lbw", "stumped", "run_out", "caught_and_bowled")
ORDERS = ("match", "best_first", "best_last")
CATCHES = ("wide", "pitch")
CAPTIONS = ("tag", "card", "none")
PACES = ("normal", "tight")
SOUNDS = ("both", "music", "match")

# What each field may be, and what it is when nobody says.
CHOICES = {
    "role": (ROLES, "both"), "order": (ORDERS, "match"), "catches": (CATCHES, "wide"),
    "captions": (CAPTIONS, "tag"), "pace": (PACES, "normal"),
    "sound": (SOUNDS, "both"),
}
LISTS = {"kinds": KINDS, "dismissals": DISMISSALS}
LONGEST = 600.0
ALL = "all"          # in "rectify": every clip in the reel
TRIM_MOST = 5.0      # the most either end of a clip is moved when someone asks for it by name
TRIM_KEEP = 1.0      # and this much is always kept each side of the ball

WIDE_AFTER = 1.2     # a catch is shown whole from this long after the bat: by then the ball is in the air
WIDE_LEAST = 1.5     # and only if this much of the clip is left to show it
TIGHT = {"wicket": (3.0, 4.5), "six": (2.0, 3.0), "four": (2.0, 3.0)}  # a tight clip: seconds before and after the ball
# What is written on a clip when its plan says tag: one short word for what happened.
TAGS = {"wicket": "OUT", "six": "6", "four": "4"}
TAG_AFTER = 0.4      # the word comes on this long after the ball, so it follows what it names. See api/store.py.


def clean(plan):
    """A whole plan from whatever was sent: every field present and one of its choices. A wrong value is a ValueError."""
    plan = dict(plan or {})
    out = {"player": str(plan.get("player") or "").strip(), "song": str(plan.get("song") or "").strip()}
    try:
        out["seconds"] = min(LONGEST, max(0.0, float(plan.get("seconds") or 0)))
    except (TypeError, ValueError):
        raise ValueError("A reel's length is a number of seconds.")
    for name, (choices, usual) in CHOICES.items():
        value = str(plan.get(name) or usual)
        if value not in choices:
            raise ValueError(f"{name} is one of: {', '.join(choices)}.")
        out[name] = value
    for name, choices in LISTS.items():
        values = [str(value) for value in plan.get(name) or []]
        wrong = [value for value in values if value not in choices]
        if wrong:
            raise ValueError(f"{name} holds any of: {', '.join(choices)}.")
        out[name] = [value for value in choices if value in values]
    out["drop"] = sorted({str(value) for value in plan.get("drop") or []})
    out["rectify"] = sorted({str(value) for value in plan.get("rectify") or []})
    out["trim"] = _trims(plan.get("trim"))
    out["fade"] = bool(plan.get("fade"))
    return out


def _trims(trim):
    """{moment id: [seconds the start moves, seconds the end moves]}, later being more. Ones that move nothing are dropped."""
    out = {}
    for name, by in (trim or {}).items() if isinstance(trim, dict) else ():
        try:
            start, end = (round(min(TRIM_MOST, max(-TRIM_MOST, float(value))), 2) for value in by)
        except (TypeError, ValueError):
            raise ValueError("trim is a moment's id with two numbers: seconds to move its start, and its end.")
        if start or end:
            out[str(name)] = [start, end]
    return out


def to_rectify(plan, rows):
    """The ids, among these moments, of the clips a plan asks to have looked at again."""
    asked = set(plan.get("rectify") or ())
    return {row["id"] for row in rows if ALL in asked or row.get("id") in asked}


def outfield(row):
    """True for a catch taken away from the stumps: not the keeper's, not the bowler's own."""
    return row.get("kind") == "wicket" and row.get("how") == "caught" and "†" not in (row.get("detail") or "")


def look(plan, row):
    """How one moment is cut under a plan: start, end, wide_from, caption, words, effect. Times are match seconds.

    words says what the caption is: tag (4, 6 or OUT), card (the scorecard's line) or nothing.
    """
    start, end = round(row["start"], 3), round(row["end"], 3)
    ball = ball_time(row)
    inside = ball is not None and start < ball < end
    if plan["pace"] == "tight" and inside:
        before, after = TIGHT.get(row.get("kind"), TIGHT["four"])
        start, end = round(max(start, ball - before), 3), round(min(end, ball + after), 3)
    by = (plan.get("trim") or {}).get(row.get("id"))
    if by:
        # Someone said which end of this clip to move, and which way. The ball stays in it.
        start, end = max(0.0, start + by[0]), end + by[1]
        if inside:
            start, end = min(start, ball - TRIM_KEEP), max(end, ball + TRIM_KEEP)
        start, end = round(start, 3), round(max(end, start + 2 * TRIM_KEEP), 3)
    wide = None
    if plan["catches"] == "wide" and inside and outfield(row) and end - (ball + WIDE_AFTER) >= WIDE_LEAST:
        wide = round(ball + WIDE_AFTER, 3)
    caption, words = "", ""
    if plan["captions"] == "tag" and row.get("kind") in TAGS:
        caption, words = TAGS[row["kind"]], "tag"
    elif plan["captions"] == "card" and row.get("caption"):
        caption, words = row["caption"], "card"
    return {
        "start": start, "end": end, "wide_from": wide, "caption": caption, "words": words,
        "effect": "fade" if plan["fade"] else "none",
    }


def _count(n, one, many):
    return f"{n} {one if n == 1 else many}"


def said(plan, rows, song=""):
    """The plan read back in plain words, with what it comes to. rows are the moments it picks; song is the song's name."""
    wickets = sum(row.get("kind") == "wicket" for row in rows)
    sixes = sum(row.get("kind") == "six" for row in rows)
    fours = sum(row.get("kind") == "four" for row in rows)
    what = [text for n, text in ((wickets, _count(wickets, "wicket", "wickets")), (sixes, _count(sixes, "six", "sixes")),
                                 (fours, _count(fours, "four", "fours"))) if n]
    role = {"batting": "batting", "bowling": "bowling", "fielding": "fielding", "both": "moments"}[plan["role"]]
    lines = [f"{plan['player'] or 'Nobody'}'s {role}: {', '.join(what) or 'no moments'}, "
             + {"match": "in match order", "best_first": "the best first", "best_last": "building to the best"}[plan["order"]] + "."]
    looks = [look(plan, row) for row in rows]
    if plan["dismissals"]:
        lines.append("Only wickets that were " + ", ".join(name.replace("_", " ") for name in plan["dismissals"]) + ".")
    if plan["drop"]:
        lines.append(_count(len(plan["drop"]), "moment", "moments") + " left out by name.")
    again = len(to_rectify(plan, rows))
    if again:
        lines.append(("Every clip is" if again == len(rows) else _count(again, "clip is", "clips are"))
                     + " looked at again, closely, and cut from the bowler's run-up before the reel is made.")
    for row in rows:
        by = plan["trim"].get(row.get("id"))
        if by:
            moves = [f"{end} {abs(move):g}s {'later' if move > 0 else 'earlier'}" for end, move in zip(("starts", "ends"), by) if move]
            lines.append(f"The {row.get('kind')} at {row.get('over') or '?'} {' and '.join(moves)}.")
    wide = sum(1 for cut in looks if cut["wide_from"] is not None)
    if wide:
        lines.append(f"{_count(wide, 'catch cuts', 'catches cut')} to the whole picture after the ball, to show the fielder.")
    if plan["captions"] == "tag":
        lines.append("4, 6 or OUT comes up on each clip.")
    elif plan["captions"] == "card":
        lines.append("The scorecard line is written on each clip.")
    else:
        lines.append("Nothing is written on the clips.")
    if plan["pace"] == "tight":
        lines.append("Clips are cut tight round the ball.")
    if plan["fade"]:
        lines.append("Each clip fades in and out.")
    if song and plan["sound"] != "match":
        lines.append(f"{song} under it" + (", with the match sound off." if plan["sound"] == "music" else "."))
    elif plan["sound"] == "music":
        lines.append("No song is chosen, so the match sound stays.")
    else:
        lines.append("No music.")
    seconds = sum(cut["end"] - cut["start"] for cut in looks)
    lines.append(f"About {round(seconds)}s" + (f", kept to {round(plan['seconds'])}s" if plan["seconds"] else "") + ".")
    return " ".join(lines)
