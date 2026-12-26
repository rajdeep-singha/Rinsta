/** Shapes the API returns. Keep these in step with api/schemas.py. */

export type ProjectStatus = "downloading" | "ready" | "failed";
export type HighlightsStatus = "idle" | "running" | "ready" | "failed";
export type Tier = "S" | "A" | "B";
export type EventKind = "wicket" | "six" | "four" | "other";
export type CaptionPosition = "top" | "center" | "bottom";
export type CaptionStyle = "classic" | "boxed" | "outline" | "highlight" | "bar";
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
  highlights_status: HighlightsStatus;
  highlights_error: string;
  highlights_progress: number;
  user_name: string;
  share: string;
  scorecard: string;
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
