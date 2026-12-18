"""The files the stages hand to each other.

Numbers and names that end up on a reel come from these, not from a model.
"""
from dataclasses import asdict, dataclass, field


def over_label(value, balls=0):
    """A cricket over as text. 8.2 stays 8.2. A bare 4 becomes 4.0."""
    if isinstance(value, str):
        text = value.strip()
        return text if "." in text else f"{text}.{int(balls or 0)}"
    balls = int(balls or 0)
    if isinstance(value, float) and not value.is_integer():
        return str(value)
    return f"{int(value)}.{balls}"


@dataclass
class Dismissal:
    kind: str
    bowler: str = ""
    fielder: str = ""
    raw: str = ""


@dataclass
class Batter:
    player_id: int
    name: str
    runs: int
    balls: int
    fours: int
    sixes: int
    how_out: str
    dismissal: Dismissal
    keeper: bool = False
    captain: bool = False


@dataclass
class Bowler:
    player_id: int
    name: str
    overs: str
    runs: int
    wickets: int
    maidens: int = 0


@dataclass
class Wicket:
    runs: int
    wicket: int
    over: str
    player_id: int
    name: str


@dataclass
class Person:
    player_id: int | None
    name: str
    team: str = ""
    keeper: bool = False
    captain: bool = False


@dataclass
class Innings:
    number: int
    team_id: int
    team: str
    runs: int
    wickets: int
    overs: str
    extras: int
    extras_summary: str
    batters: list[Batter] = field(default_factory=list)
    bowlers: list[Bowler] = field(default_factory=list)
    fall: list[Wicket] = field(default_factory=list)
    did_not_bat: list[Person] = field(default_factory=list)


@dataclass
class Match:
    match_id: int | None
    youtube_id: str | None
    url: str
    innings: list[Innings]

    def people(self):
        """Everyone named on the card, so a truncated bar name can be matched."""
        found = {}
        for inn in self.innings:
            for batter in inn.batters:
                found.setdefault(batter.player_id, Person(
                    batter.player_id, batter.name, inn.team, batter.keeper, batter.captain))
            for person in inn.did_not_bat:
                found.setdefault(person.player_id or person.name, person)
            for bowler in inn.bowlers:
                found.setdefault(bowler.player_id, Person(bowler.player_id, bowler.name, ""))
        return list(found.values())

    def to_dict(self):
        return asdict(self)

    @classmethod
    def from_dict(cls, data):
        """Rebuild a Match from the JSON that to_dict wrote, for a cached card."""
        innings = []
        for inn in data.get("innings") or []:
            batters = [
                Batter(**{**b, "dismissal": Dismissal(**(b.get("dismissal") or {"kind": "other"}))})
                for b in inn.get("batters") or []
            ]
            bowlers = [Bowler(**b) for b in inn.get("bowlers") or []]
            fall = [Wicket(**w) for w in inn.get("fall") or []]
            dnb = [Person(**p) for p in inn.get("did_not_bat") or []]
            innings.append(Innings(**{
                **inn, "batters": batters, "bowlers": bowlers, "fall": fall, "did_not_bat": dnb,
            }))
        return cls(
            match_id=data.get("match_id"),
            youtube_id=data.get("youtube_id"),
            url=data.get("url") or "",
            innings=innings,
        )
