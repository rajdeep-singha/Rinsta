"""Request and response shapes. The React types folder mirrors these."""
from pydantic import BaseModel, Field


class ReelPlan(BaseModel):
    """A player's reel, made in one go from the moments found. cricreel/highlights/plan.py says what each choice does.

    role: batting is the sixes and fours they hit, bowling the wickets they took, fielding the catches that were theirs.
    seconds is how long the reel may be, 0 for every moment; song is one from the library, or none.
    """
    player: str = ""
    role: str = "both"
    seconds: float = Field(default=0, ge=0, le=600)
    song: str = ""
    kinds: list[str] = []        # wicket, six, four. Empty is every kind.
    dismissals: list[str] = []   # caught, bowled, lbw, stumped, run_out, caught_and_bowled. Empty is every wicket.
    drop: list[str] = []         # ids of moments left out
    rectify: list[str] = []      # ids of moments whose clip is looked at again and cut again, or "all"
    trim: dict[str, list[float]] = {}  # a moment's id to [seconds its start moves, seconds its end moves], later being more
    order: str = "match"         # match, best_first, best_last
    catches: str = "wide"        # wide: an outfield catch cuts to the whole picture. pitch: it stays on the pitch.
    captions: str = "tag"        # tag: 4, 6 or OUT on each clip. none: nothing. Nobody's name is written.
    fade: bool = False
    pace: str = "normal"         # normal, tight
    sound: str = "both"          # both, music, match
    edit: str = "plain"          # plain, or crazy: an opening card, a line and a burst on each ball, a replay


class EditAsk(BaseModel):
    """How someone wants the reel cut, in their words, and the plan as the page has it."""
    words: str = Field(min_length=1, max_length=600)
    plan: ReelPlan = ReelPlan()


class EditAnswer(BaseModel):
    """The plan the editor made of the words, the plan read back, and what was asked that a reel cannot do."""
    plan: ReelPlan
    said: str = ""
    cannot: list[str] = []


class AutoReel(BaseModel):
    """A player's reel being made in one go. status: running, done or failed."""
    status: str
    step: str = ""      # checking, cutting or music, while it runs
    error: str = ""
    plan: ReelPlan = ReelPlan()


class ProjectCreateUrl(BaseModel):
    url: str


class ClipCreate(BaseModel):
    start: float = Field(ge=0)
    end: float = Field(gt=0)
    caption: str = ""
    person: str = ""


class ClipUpdate(BaseModel):
    start: float | None = Field(default=None, ge=0)
    end: float | None = Field(default=None, gt=0)
    caption: str | None = None
    person: str | None = None
    caption_position: str | None = None
    caption_style: str | None = None
    effect: str | None = None
    song: str | None = None


class Clip(BaseModel):
    id: str
    project_id: str
    start: float
    end: float
    caption: str
    person: str
    caption_position: str = "bottom"
    caption_style: str = "classic"
    effect: str = "none"
    song: str = ""
    label: str = ""   # what the clip is, for the page. Not burned into the video.
    exported: bool = False


class MergeUpdate(BaseModel):
    clip_ids: list[str] = []


class Hook(BaseModel):
    t: float
    strength: float = 1


class Song(BaseModel):
    id: str
    name: str
    duration: float = 0
    hooks: list[Hook] = []
    shape: list[float] = []


class Music(BaseModel):
    """A song under the reel. offset is where in the song the reel begins; below zero, the song comes in late."""
    song: str
    offset: float = 0
    volume: float = Field(default=0.8, ge=0, le=2)
    match_volume: float = Field(default=1, ge=0, le=1)
    pin: str = ""   # the clip whose shot the hook was put on, so a rebuilt reel keeps them together


class ReelClip(BaseModel):
    id: str
    at: float               # where the clip begins in the reel
    seconds: float
    shot: float | None = None   # where in the reel its ball is played, when that is known


class HighlightEvent(BaseModel):
    id: str
    kind: str
    tier: str
    score: float
    t: float
    start: float
    end: float
    over: str = ""
    player: str = ""
    bowler: str = ""
    how: str = ""       # a wicket: caught, bowled, lbw, stumped, run_out, caught_and_bowled
    fielder: str = ""   # who caught it, stumped it or ran them out
    checked: str = ""   # seen: the ball was found in the picture. unseen: looked for and not found. "": not looked at
    caption: str = ""
    innings: int = 0
    confidence: str = "exact"


class Count(BaseModel):
    found: int
    card: int


class Coverage(BaseModel):
    innings: int
    team: str
    wickets: Count
    sixes: Count
    fours: Count
    missing: list[str] = []


class ScorecardLink(BaseModel):
    url: str


class Project(BaseModel):
    id: str
    title: str
    source: str
    url: str = ""
    status: str
    error: str = ""
    duration: float = 0
    width: int = 0
    height: int = 0
    clips: list[Clip] = []
    merge_ids: list[str] = []
    merged: bool = False
    reel: list[ReelClip] = []
    reel_seconds: float = 0
    music: Music | None = None
    scored: bool = False
    highlights_status: str = "idle"
    highlights_error: str = ""
    highlights_progress: float = 0
    scorecard: str = ""
    user_name: str = ""
    share: str = ""
    auto: AutoReel | None = None
