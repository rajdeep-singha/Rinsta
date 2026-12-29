/** Shapes the API returns. Keep these in step with api/schemas.py. */

export type ProjectStatus = "downloading" | "ready" | "failed";
export type HighlightsStatus = "idle" | "running" | "ready" | "failed";
export type Tier = "S" | "A" | "B";
export type EventKind = "wicket" | "six" | "four" | "other";
export type CaptionPosition = "top" | "center" | "bottom";
export type CaptionStyle = "classic" | "boxed" | "outline" | "highlight" | "bar" | "tag";
export type ClipEffect = "none" | "fade";

export type Clip = {
  id: string;
  project_id: string;
  start: number;
  end: number;
  caption: string;
  person: string;
  caption_position: CaptionPosition;
  caption_style: CaptionStyle;
  effect: ClipEffect;
  song: string;
  /** What the clip is, for the page. Not burned into the video. */
  label: string;
  exported: boolean;
};

export type Project = {
  id: string;
  title: string;
  source: string;
  url: string;
  status: ProjectStatus;
  error: string;
  duration: number;
  width: number;
  height: number;
  clips: Clip[];
  merge_ids: string[];
  merged: boolean;
  /** Where each clip sits in the built reel. Empty until the reel is built. */
  reel: ReelClip[];
  reel_seconds: number;
  music: Music | null;
  /** True when the reel on file has the music in it. */
  scored: boolean;
  highlights_status: HighlightsStatus;
  highlights_error: string;
  highlights_progress: number;
  user_name: string;
  share: string;
  scorecard: string;
  /** The player's reel being made in one go, or the last one that was. */
  auto: AutoReel | null;
};

/** batting is the sixes and fours a player hit, bowling the wickets they took, fielding the catches, stumpings and run outs that were theirs. */
export type ReelRole = "batting" | "bowling" | "fielding" | "both";
export type Dismissal = "caught" | "bowled" | "lbw" | "stumped" | "run_out" | "caught_and_bowled";

/** How a reel is cut, beyond whose it is. Set by telling the editor in words. As cricreel/highlights/plan.py. */
export type ReelCut = {
  kinds: EventKind[];        // empty is every kind
  dismissals: Dismissal[];   // empty is every wicket
  drop: string[];            // ids of moments left out
  rectify: string[];         // ids of moments whose clip is looked at again and cut again, or "all"
  trim: Record<string, [number, number]>; // a moment's id to seconds its start and its end move, later being more
  order: "match" | "best_first" | "best_last";
  catches: "wide" | "pitch"; // wide: an outfield catch cuts to the whole picture, to show the fielder
  captions: "tag" | "none"; // tag: 4, 6 or OUT on each clip. Nobody's name is written.
  fade: boolean;
  pace: "normal" | "tight";
  sound: "both" | "music" | "match";
  /** crazy: an opening card, a line across each clip, a flash and a burst on each ball, the best again at the end. */
  edit: "plain" | "crazy";
};

/** A player's reel, made in one go. seconds is how long it may be, 0 for every moment; song is one from the library, or "". */
export type ReelPlan = { player: string; role: ReelRole; seconds: number; song: string } & ReelCut;

/** What the editor made of someone's words: the plan, the plan read back, and what was asked that a reel cannot do. */
export type EditAnswer = { plan: ReelPlan; said: string; cannot: string[] };

/** A player's reel being made in one go. step says how far the work has got. */
export type AutoReel = {
  status: "running" | "done" | "failed";
  step: "" | "checking" | "cutting" | "music";
  error: string;
  plan: ReelPlan;
};

export type Confidence = "exact" | "window" | "unsure";
export type Count = { found: number; card: number };
export type Coverage = {
  innings: number;
  team: string;
  wickets: Count;
  sixes: Count;
  fours: Count;
  missing: string[];
};

export type HighlightEvent = {
  id: string;
  kind: EventKind;
  tier: Tier;
  score: number;
  t: number;
  start: number;
  end: number;
  over: string;
  player: string;
  bowler: string;
  how: Dismissal | "";   // a wicket: how it fell
  fielder: string;       // who caught it, stumped it or ran them out
  checked: "" | "seen" | "unseen"; // seen: the ball was found in the picture; unseen: looked for and not found
  caption: string;
  innings: number;
  confidence: Confidence;
};

export type ClipDraft = {
  start: number;
  end: number;
  caption: string;
  person: string;
};

export type ClipPatch = {
  start?: number;
  end?: number;
  caption?: string;
  person?: string;
  caption_position?: CaptionPosition;
  caption_style?: CaptionStyle;
  effect?: ClipEffect;
  song?: string;
};

export type DeskTab = "cut" | "highlights" | "merge";

/** The caption fields of a clip while they are being edited. */
export type ClipLook = {
  caption: string;
  person: string;
  caption_position: CaptionPosition;
  caption_style: CaptionStyle;
  effect: ClipEffect;
};

/** A public page: a match's finished reel and clips, open to anyone with the link. */
export type Share = {
  id: string;
  project_id: string;
  title: string;
  user_name: string;
  created_at: string;
  updated_at: string;
  reel: boolean;
  clips: { id: string; caption: string; seconds: number }[];
};

/** A place a song kicks in. strength is 1 for the song's strongest. */
export type Hook = { t: number; strength: number };

export type Song = {
  id: string;
  name: string;
  duration: number;
  /** Strongest first. Empty for a song that stays level. */
  hooks: Hook[];
  /** The song's loudness in a few hundred bars, each 0 to 1. */
  shape: number[];
};

/** A song under the reel. offset is where in the song the reel begins; below zero, the song comes in late. */
export type Music = {
  song: string;
  offset: number;
  volume: number;
  match_volume: number;
  /** The clip whose shot the hook was put on. A rebuilt reel keeps the two together. */
  pin: string;
};

export type ReelClip = {
  id: string;
  at: number;
  seconds: number;
  /** Where in the reel this clip's ball is played, when that is known. */
  shot: number | null;
};
