"""Choose a player's moments for a reel made in one go."""

TIER = {"S": 0, "A": 1, "B": 2}
KINDS = ("wicket", "six", "four")
FEWEST = 2  # a reel is two moments or more when there are that many


def _same(a, b):
    return " ".join(str(a or "").casefold().split()) == " ".join(str(b or "").casefold().split())


def of_player(rows, player, role="both"):
    """A player's moments: batting is the sixes and fours they hit, bowling the wickets they took,
    fielding the catches, stumpings and run outs that were theirs. both is all three."""
    bat, bowl, field = role in ("batting", "both"), role in ("bowling", "both"), role in ("fielding", "both")
    return [
        row for row in rows
        if (bat and row.get("kind") in ("six", "four") and _same(row.get("player"), player))
        or (bowl and row.get("kind") == "wicket" and _same(row.get("bowler"), player))
        or (field and row.get("kind") == "wicket" and row.get("fielder") and _same(row.get("fielder"), player))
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


def pick(rows, seconds=0, player="", role="both", kinds=(), dismissals=(), drop=()):
    """The moments for a reel, in match order: a player's when one is named, the best that fit in `seconds`. 0 takes every one.

    kinds keeps only those kinds of moment, dismissals only wickets that fell that way, and
    drop leaves out the moments with those ids. Empty, each keeps everything.

    A moment timed only to a window is half a minute of guessing, so it is left
    out unless nothing else was found. A moment whose ball the check could not
    find stays in: the check can be wrong, and a wicket missing from a
    bowler's reel is worse than a clip that needs a trim. One too long for what is left is passed
    over, and a shorter one further down may still go in. If fewer than two
    fit, the best two are the reel all the same.
    """
    if player:
        rows = of_player(rows, player, role)
    if kinds:
        rows = [row for row in rows if row.get("kind") in kinds]
    if dismissals:
        rows = [row for row in rows if row.get("kind") != "wicket" or row.get("how") in dismissals]
    if drop:
        rows = [row for row in rows if row.get("id") not in drop]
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


def arrange(rows, order="match"):
    """The reel's moments in the order asked for: as they were played, the best first, or building to the best."""
    if order not in ("best_first", "best_last"):
        return sorted(rows, key=lambda row: row["t"])
    best = sorted(rows, key=lambda row: (TIER.get(row.get("tier"), len(TIER)), -float(row.get("score") or 0), row["t"]))
    return best if order == "best_first" else best[::-1]
