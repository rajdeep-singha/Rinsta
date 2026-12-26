"""Turn the text read off a score bar into a score, two batters and a bowler.

The reader returns each word with a position. The upper band of the bar is the
score and the over. The lower band is the two batters and the bowler. A name
and its figures sometimes come back as one word and sometimes as two.

CricHeroes has two bars. The older one writes "162-4", "17.1" and gives the
bowler his overs, "0-5(1.1)". The newer one writes "184/8", "(16.2)" and gives
the bowler only "2-37". Both are read here.
"""
from dataclasses import asdict, dataclass, field
import re

# One reader drops the stroke of the newer bar: "184 8".
SCORE = re.compile(r"(\d{1,3})[-/ ](\d{1,2})")
OVER = re.compile(r"\(?(\d{1,2}\.\d)\)?")
SKIP = re.compile(r"^(OV\.?|CRR:?|RRR:?|PROJECTED|SCORE:?|NEED|TARGET|VS|IN)$", re.I)


@dataclass
class Line:
    text: str
    x: float
    y: float
    conf: float = 1.0


@dataclass
class BatterLine:
    name: str
    runs: int
    balls: int
    striker: bool = False


@dataclass
class BowlerLine:
    name: str
    wickets: int
    runs: int
    overs: str


@dataclass
class Bar:
    team: str = ""
    runs: int | None = None
    wickets: int | None = None
    over: str = ""
    batters: list[BatterLine] = field(default_factory=list)
    bowler: BowlerLine | None = None
    raw: list[str] = field(default_factory=list)

    def to_dict(self):
        return asdict(self)


def _rows(lines):
    if not lines:
        return [], []
    ys = sorted(line.y for line in lines)
    gaps = [(ys[i + 1] - ys[i], i) for i in range(len(ys) - 1)]
    if not gaps or max(gaps)[0] < 0.12:
        return lines, []
    cut = ys[max(gaps)[1]] + max(gaps)[0] / 2
    top = [line for line in lines if line.y >= cut]
    bottom = [line for line in lines if line.y < cut]
    return top, bottom


def _explode(lines):
    """The reader sometimes glues the team and the score: 'Mount_...|87-2'."""
    out = []
    for line in lines:
        parts = [part.strip() for part in line.text.split("|") if part.strip()]
        # ...or with only a space: 'Mount_... 87-2'.
        glued = re.fullmatch(r"(.*[^\d\s/-])\s+(\d{1,3}[-/]\d{1,2})", parts[0]) if len(parts) == 1 else None
        if glued:
            parts = [glued.group(1).strip(), glued.group(2)]
        if len(parts) == 1:
            out.append(line)
            continue
        for i, part in enumerate(parts):
            out.append(Line(part, line.x + i * 0.01, line.y, line.conf))
    return out


def _piece(text):
    text = text.strip().strip('"').strip()
    # This font's 0 is often read as the letter O, as in "0(O)".
    text = re.sub(r"(?<=[\d(])O(?=[\d)*])", "0", text)
    # The closing bracket is sometimes missed, as in "0(0".
    bowl = re.search(r"(\d+)-(\d+)\(([\d.]+)\)?(\*?)$", text)
    if bowl and (bowl.start() == 0 or text[bowl.start() - 1] == " "):
        return "bowl", text[:bowl.start()].strip(" ."), bowl
    bat = re.search(r"(\d+)\((\d+)\)?(\*?)$", text)
    if bat and (bat.start() == 0 or text[bat.start() - 1] == " "):
        return "bat", text[:bat.start()].strip(" ."), bat
    # The newer bar gives the bowler no overs: "Deepak sharma 2-37".
    bare = re.search(r"(\d{1,2})-(\d{1,3})()$", text)
    if bare and (bare.start() == 0 or text[bare.start() - 1] == " "):
        return "bowl", text[:bare.start()].strip(" ."), bare
    return "word", text, None


def _bottom(lines):
    batters, bowler = [], None
    pending = []
    for line in sorted(lines, key=lambda item: item.x):
        kind, name, match = _piece(line.text)
        if kind == "word":
            if line.text.strip().upper() not in ("OV.", "OV"):
                pending.append(line.text.strip().strip('"'))
            continue
        full = " ".join(part for part in [*pending, name] if part).strip(" .")
        pending = []
        if kind == "bat":
            runs, balls, star = int(match.group(1)), int(match.group(2)), bool(match.group(3))
            # The same figures are often read twice, once inside the name and once alone.
            if not full and batters and (batters[-1].runs, batters[-1].balls) == (runs, balls):
                batters[-1].striker = batters[-1].striker or star
                continue
            batters.append(BatterLine(full, runs, balls, star))
        else:
            bowler = BowlerLine(full, int(match.group(1)), int(match.group(2)), match.group(3))
    return batters, bowler


def _top(lines):
    team, runs, wickets, over = [], None, None, ""
    ordered = sorted(lines, key=lambda item: item.x)
    score_x = None
    for line in ordered:
        found = SCORE.fullmatch(line.text.strip())
        if found:
            runs, wickets = int(found.group(1)), int(found.group(2))
            score_x = line.x
            break
    for line in ordered:
        text = line.text.strip()
        if SCORE.fullmatch(text) or text.upper().startswith(("CRR", "RRR", "PROJECTED", "NEED", "TARGET", "VS")):
            continue
        if OVER.fullmatch(text) and not over:
            over = OVER.fullmatch(text).group(1)
            continue
        if score_x is not None and line.x < score_x and not SKIP.match(text):
            team.append(text)
    return " ".join(team), runs, wickets, over


def parse_bar(lines):
    """lines are dicts or Line values with text, x and y. y grows upward."""
    rows = _explode([
        line if isinstance(line, Line) else Line(line["text"], float(line["x"]), float(line["y"]), float(line.get("conf", 1)))
        for line in lines
    ])
    top, bottom = _rows(rows)
    team, runs, wickets, over = _top(top)
    batters, bowler = _bottom(bottom)
    return Bar(team, runs, wickets, over, batters, bowler, [line.text for line in rows])
