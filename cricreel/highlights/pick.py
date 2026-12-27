"""Choose a player's moments for a reel made in one go."""

TIER = {"S": 0, "A": 1, "B": 2}
KINDS = ("wicket", "six", "four")
FEWEST = 2  # a reel is two moments or more when there are that many


def _same(a, b):
    return " ".join(str(a or "").casefold().split()) == " ".join(str(b or "").casefold().split())


def of_player(rows, player, role="both"):
    """A player's moments: batting is the sixes and fours they hit, bowling the wickets they took."""
    bat, bowl = role in ("batting", "both"), role in ("bowling", "both")
    return [
        row for row in rows
        if (bat and row.get("kind") in ("six", "four") and _same(row.get("player"), player))
        or (bowl and row.get("kind") == "wicket" and _same(row.get("bowler"), player))
    ]


def _turns(rows):
    """Best first, the kinds taking turns: the best out, the best six, the best four, then the next best of each.

    By tier alone a short reel of someone with wickets and boundaries is outs
    and nothing else. Taking turns, it has the best of each.
    """
    best = sorted(rows, key=lambda row: (TIER.get(row.get("tier"), len(TIER)), -float(row.get("score") or 0), row["t"]))
    lines = [[row for row in best if row.get("kind") == kind] for kind in KINDS]
    lines.append([row for row in best if row.get("kind") not in KINDS])
    return [line[i] for i in range(max(map(len, lines), default=0)) for line in lines if i < len(line)]


def pick(rows, seconds=0, player="", role="both"):
    """The moments for a reel, in match order: a player's when one is named, the best that fit in `seconds`. 0 takes every one.

    A moment timed only to a window is half a minute of guessing, so it is left
    out unless nothing else was found. One too long for what is left is passed
    over, and a shorter one further down may still go in. If fewer than two
    fit, the best two are the reel all the same.
    """
    if player:
        rows = of_player(rows, player, role)
    sure = [row for row in rows if row.get("confidence") != "window"]
    best = _turns(sure or list(rows))
    if seconds and seconds > 0:
        kept, total = [], 0.0
        for row in best:
            length = row["end"] - row["start"]
            if total + length <= seconds:
                kept.append(row)
                total += length
        for row in best:
            if len(kept) >= FEWEST:
                break
            if row not in kept:
                kept.append(row)
        best = kept
    return sorted(best, key=lambda row: row["t"])
