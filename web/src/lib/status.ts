import type { Project } from "../types";

export type Stage = "downloading" | "failed" | "scanning" | "scan_failed" | "ready" | "new";

export function stageOf(project: Project): Stage {
  if (project.status === "downloading") return "downloading";
  if (project.status === "failed") return "failed";
  if (project.highlights_status === "running") return "scanning";
  if (project.highlights_status === "failed") return "scan_failed";
  if (project.highlights_status === "ready") return "ready";
  return "new";
}

export const STAGE_LABEL: Record<Stage, string> = {
  downloading: "Downloading",
  failed: "Download failed",
  scanning: "Finding moments",
  scan_failed: "Scan failed",
  ready: "Moments ready",
  new: "Not scanned",
};

export const isBad = (stage: Stage) => stage === "failed" || stage === "scan_failed";
