"""Find the out / six / four moments in a match and rank them S, A, B.

scan_source reads the score bar on every second of the video. That is the slow
part and depends only on the video, so callers keep its result. find() turns a
scan into ranked events and a report of how much of the scorecard they cover.
The scorecard is optional: without it wickets come from the bar alone and there
is nothing to check the counts against.
"""
from cricreel.highlights.events import classify, coverage
from cricreel.highlights.scan import VERSION, scan_source
from cricreel.highlights.score import tier_events
from cricreel.highlights.timeline import build


def find(scan, match=None):
    """(events best first, coverage by innings) for a finished scan."""
    events = classify(build(scan["readings"]), scan["peaks"], match)
    report = coverage(events, match)
    return tier_events(events, match), report


def settle(video, events, peaks):
    """Time each moment against the video itself: see its card come up, then hear its ball."""
    from cricreel.highlights import card, sound
    card.settle(video, events, peaks)
    return sound.settle(video, events)


def usable(scan):
    return isinstance(scan, dict) and scan.get("version") == VERSION and "readings" in scan


def detect(video, match=None, window=600, progress=None):
    return find(scan_source(video, window=window, progress=progress), match)
