import type { Project } from "../types";
import { mediaUrl, send } from "./client";

export const saveMergeOrder = (projectId: string, clipIds: string[]) =>
  send<Project>("PUT", `/projects/${projectId}/merge`, { clip_ids: clipIds });
export const exportMerge = (projectId: string) => send<Project>("POST", `/projects/${projectId}/merge/export`);
export const mergeVideoUrl = (projectId: string, stamp = 0) =>
  mediaUrl(`/projects/${projectId}/merge/video`, { t: stamp });
