"""Turn a CricHeroes dismissal line into a kind, a bowler and a fielder.

The lines on the test match are the ones this covers. Anything else is kept
as written, with kind "other", so a new wording is visible rather than dropped.
"""
import re

from cricreel.models import Dismissal


def _clean(name):
    name = name.replace("†", " ")
    name = re.sub(r"\s+", " ", name).strip(" .")
    return name


def parse_dismissal(how):
    raw = re.sub(r"\s+", " ", (how or "").strip())
    low = raw.lower()
    if low in ("", "not out", "notout"):
        return Dismissal("not_out", raw=raw)
    retired = re.match(r"retired(?:\s+out|\s+hurt)?$", low)
    if retired:
        return Dismissal("retired", raw=raw)
    caught_bowled = re.match(r"c&b\s+(.+)$", raw, re.I)
    if caught_bowled:
        name = _clean(caught_bowled.group(1))
        return Dismissal("caught_and_bowled", bowler=name, fielder=name, raw=raw)
    stumped = re.match(r"st\s+(.+?)\s+b\s+(.+)$", raw, re.I)
    if stumped:
        return Dismissal("stumped", bowler=_clean(stumped.group(2)), fielder=_clean(stumped.group(1)), raw=raw)
    caught = re.match(r"c\s+(.+?)\s+b\s+(.+)$", raw, re.I)
    if caught:
        return Dismissal("caught", bowler=_clean(caught.group(2)), fielder=_clean(caught.group(1)), raw=raw)
    lbw = re.match(r"lbw\s+b\s+(.+)$", raw, re.I)
    if lbw:
        return Dismissal("lbw", bowler=_clean(lbw.group(1)), raw=raw)
    bowled = re.match(r"b\s+(.+)$", raw, re.I)
    if bowled:
        return Dismissal("bowled", bowler=_clean(bowled.group(1)), raw=raw)
    run_out = re.match(r"run out\s*\((.+)\)$", raw, re.I)
    if run_out:
        return Dismissal("run_out", fielder=_clean(run_out.group(1)), raw=raw)
    return Dismissal("other", raw=raw)
