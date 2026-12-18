"""Commands for the first slice: the scorecard, one frame, and a lag sample."""
import argparse
import json
import sys

from cricreel.overlay.bar import parse_bar
from cricreel.overlay.vision import read_frames
from cricreel.scorecard.cricheroes import ScorecardError, fetch, from_html
from cricreel.workspace import key_for, open_workspace, write_json


def _scorecard(args):
    if args.html:
        match = from_html(open(args.html, encoding="utf-8", errors="replace").read(), args.html)
    else:
        match = fetch(args.url)
    key = args.name or key_for(args.url or "", match.match_id, match.youtube_id)
    path = write_json(open_workspace(key) / "match.json", match.to_dict())
    teams = [f"{inn.team} {inn.runs}/{inn.wickets}" for inn in match.innings]
    print(f"Wrote {path}")
    print("  " + "  |  ".join(teams))


def _bar(args):
    frames = read_frames(args.images)
    for frame in frames:
        bar = parse_bar(frame["lines"])
        print(f"{frame['file']}  {frame['width']}x{frame['height']}")
        data = bar.to_dict()
        data.pop("raw", None)
        print(json.dumps(data, indent=2))


def _lag(args):
    from cricreel.overlay.lag import clock, download_section, sample

    start, end = clock(args.start), clock(args.end)
    if end - start < 5 or end - start > 300:
        raise SystemExit("A lag sample has to be between 5 seconds and 5 minutes.")
    key = args.name or key_for(args.url)
    folder = open_workspace(key)
    video = folder / "media" / f"lag-{int(start)}-{int(end)}.mp4"
    print(f"Downloading {args.start} to {args.end}")
    download_section(args.url, start, end, video)
    print("Reading the score bar")
    report = sample(video, start)
    path = write_json(folder / "overlay" / "lag.json", report)
    print(f"Wrote {path}  ({report['frames']} frames, {len(report['states'])} score changes)")
    for row in report["states"]:
        batters = "  ".join(f"{b['name']} {b['runs']}({b['balls']})" for b in row["batters"])
        bowler = ""
        if row["bowler"]:
            b = row["bowler"]
            bowler = f"  {b['name']} {b['wickets']}-{b['runs']}({b['overs']})"
        print(f"  {row['t']:8}  {row['runs']}-{row['wickets']}  {row['over']:>5}  {batters}{bowler}")


def _hms(seconds):
    seconds = max(0, int(seconds))
    h, rem = divmod(seconds, 3600)
    m, s = divmod(rem, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def _highlights(args):
    from dataclasses import asdict

    from api.media import download
    from cricreel import highlights

    key = args.name or key_for(args.url)
    folder = open_workspace(key)
    source = folder / "media" / "source.mp4"
    if not source.exists():
        print("Downloading the match")
        download(args.url, source)
    match = None
    try:
        match = fetch(args.url)
    except Exception as exc:
        print(f"No scorecard, reading names off the bar only: {exc}")
    scan_file = folder / "scan.json"
    scan = json.loads(scan_file.read_text()) if scan_file.exists() else None
    if not highlights.usable(scan):
        print("Reading the score bar across the match")
        scan = highlights.scan_source(source, window=args.window)
        write_json(scan_file, scan)
    events, report = highlights.find(scan, match)
    path = write_json(folder / "events.json", [asdict(event) for event in events])
    counts = {tier: sum(e.tier == tier for e in events) for tier in "SAB"}
    print(f"Wrote {path}  (" + "  ".join(f"{t}:{counts[t]}" for t in "SAB") + ")")
    for row in report:
        print(f"  {row['team']}: wickets {row['wickets']['found']}/{row['wickets']['card']}"
              f"  sixes {row['sixes']['found']}/{row['sixes']['card']}"
              f"  fours {row['fours']['found']}/{row['fours']['card']}")
        for line in row["missing"]:
            print(f"    not found: {line}")
    for event in events:
        mark = "" if event.confidence == "exact" else f"  [{event.confidence}]"
        print(f"  {event.tier}  {_hms(event.start):>9}  {event.kind:<6} {event.score:5.1f}  {event.caption}{mark}")


def main(argv=None):
    parser = argparse.ArgumentParser(prog="cricreel")
    sub = parser.add_subparsers(dest="cmd", required=True)

    score = sub.add_parser("scorecard", help="read a CricHeroes scorecard into match.json")
    score.add_argument("url", nargs="?", help="YouTube link or CricHeroes link")
    score.add_argument("--html", help="a scorecard page saved from the browser")
    score.add_argument("--name", help="workspace folder name")
    score.set_defaults(func=_scorecard)

    bar = sub.add_parser("bar", help="read the score bar on a frame")
    bar.add_argument("images", nargs="+")
    bar.set_defaults(func=_bar)

    lag = sub.add_parser("lag", help="see when the score bar updates during a short stretch")
    lag.add_argument("url")
    lag.add_argument("--start", required=True, help="1:39:30 or seconds")
    lag.add_argument("--end", required=True)
    lag.add_argument("--name", help="workspace folder name")
    lag.set_defaults(func=_lag)

    highlights = sub.add_parser("highlights", help="find the out/six/four moments and rank them S/A/B")
    highlights.add_argument("url", help="YouTube match link")
    highlights.add_argument("--name", help="workspace folder name")
    highlights.add_argument("--window", type=int, default=600, help="seconds per scan window")
    highlights.set_defaults(func=_highlights)

    args = parser.parse_args(argv)
    if args.cmd == "scorecard" and not args.url and not args.html:
        parser.error("give a link or --html")
    try:
        args.func(args)
    except ScorecardError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    except RuntimeError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
