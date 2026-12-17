"""Turn raw bar readings into the score states of each innings.

A state is one (runs, wickets, over) the bar really showed, timed at the first
second it appeared. Names are left out of that identity on purpose: the reader
spells the same name several ways, and a state must not depend on it. A reading
seen for a single second is treated as a misread. What is left is cut into
innings where the score resets, and within an innings only the readings that
agree with each other (the score, the wickets and the balls never go down) are
kept, favouring the ones the bar showed longest.
"""
import json
import re
from collections import Counter

OVER = re.compile(r"(\d{1,2})\.(\d)")
MIN_SEEN = 2


def balls_of(over):
    """Balls bowled for an over label: 8.2 is 50. None when it is not an over."""
    found = OVER.fullmatch(str(over or "").strip())
    if not found or int(found.group(2)) > 5:
        return None
    return int(found.group(1)) * 6 + int(found.group(2))


def _key(row):
    return (row["runs"], row["wickets"], row["balls"])


def _merge(rows):
    out = []
    for row in rows:
        if out and _key(out[-1]) == _key(row):
            last = out[-1]
            last["t_last"] = row["t_last"]
            last["n"] += row["n"]
            last["seen"].extend(row["seen"])
        else:
            out.append(row)
    return out


def _runs(readings):
    rows = []
    for reading in readings:
        balls = balls_of(reading.get("over"))
        if reading.get("runs") is None or reading.get("wickets") is None or balls is None:
            continue
        rows.append({
            "t": reading["t"], "t_last": reading.get("t_last", reading["t"]),
            "n": reading.get("n", 1), "runs": reading["runs"], "wickets": reading["wickets"],
            "over": reading["over"], "balls": balls, "seen": [reading],
        })
    rows = _merge(rows)
    return _merge([row for row in rows if row["n"] >= MIN_SEEN])


def _split(rows):
    """Cut where the score goes back to the start of an innings and stays there."""
    groups, current, top = [], [], 0
    for index, row in enumerate(rows):
        ahead = rows[index + 1:index + 3]
        reset = (
            current and top >= 18 and row["balls"] <= 6 and row["runs"] <= 36
            and row["balls"] < top - 12
            and all(nxt["balls"] < top - 12 for nxt in ahead)
        )
        if reset:
            groups.append(current)
            current, top = [], 0
        current.append(row)
        top = max(top, row["balls"])
    if current:
        groups.append(current)
    return groups


def _fits(a, b):
    return a["balls"] <= b["balls"] and a["runs"] <= b["runs"] and a["wickets"] <= b["wickets"]


def _consistent(rows):
    """The heaviest chain of readings in which nothing ever goes down."""
    if not rows:
        return []
    best = [row["n"] for row in rows]
    back = [-1] * len(rows)
    for j, row in enumerate(rows):
        for i in range(j):
            if _fits(rows[i], row) and best[i] + row["n"] > best[j]:
                best[j], back[j] = best[i] + row["n"], i
    at = max(range(len(rows)), key=lambda k: best[k])
    chain = []
    while at >= 0:
        chain.append(rows[at])
        at = back[at]
    return _merge(chain[::-1])


def _vote(values):
    counts = Counter(json.dumps(v, sort_keys=True) for v in values if v)
    return json.loads(counts.most_common(1)[0][0]) if counts else None


def _state(row, innings):
    weighted = [r for r in row["seen"] for _ in range(min(r.get("n", 1), 50))]
    pairs = [r["batters"] for r in weighted if len(r.get("batters") or []) == 2]
    batters = _vote(pairs) or _vote([r.get("batters") for r in weighted]) or []
    return {
        "t": row["t"], "t_last": row["t_last"], "n": row["n"], "innings": innings,
        "team": _vote([r.get("team") for r in weighted]) or "",
        "runs": row["runs"], "wickets": row["wickets"], "over": row["over"], "balls": row["balls"],
        "batters": batters, "bowler": _vote([r.get("bowler") for r in weighted]),
    }


def _letters(name):
    return re.sub(r"[^A-Z]", "", (name or "").upper())[:6]


def _corrected(a, b):
    """True when b is the scorer fixing a: the same ball, a batter's runs retyped.

    The scorer enters 1, sees it was a four, and changes it. The ball count and
    the batter's balls faced stay put while the runs move. An extra never looks
    like this, because it does not touch a batter's runs without a ball faced.
    """
    if (a["innings"], a["balls"], a["wickets"]) != (b["innings"], b["balls"], b["wickets"]):
        return False
    if a["runs"] == b["runs"]:
        return False
    before = {_letters(row["name"]): row for row in a["batters"]}
    for row in b["batters"]:
        was = before.get(_letters(row["name"]))
        if was and was["balls"] == row["balls"] and was["runs"] != row["runs"] \
                and row["runs"] - was["runs"] == b["runs"] - a["runs"]:
            return True
    return False


def _settle(states):
    """Drop a score the scorer went on to correct. The fix keeps the time the bar first moved."""
    out = []
    for state in states:
        if out and _corrected(out[-1], state):
            state = {**state, "t": out[-1]["t"]}
            out.pop()
        out.append(state)
    return out


def build(readings):
    """Score states in match order, each tagged with its innings, 1 then 2."""
    states = []
    number = 0
    for group in _split(_runs(readings)):
        chain = _consistent(group)
        if len(chain) < 6:
            continue  # a graphic or a stray card, not an innings
        number += 1
        states.extend(_state(row, number) for row in chain)
    return _settle(states)
