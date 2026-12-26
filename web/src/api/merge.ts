import type { Project } from "../types";
import { mediaUrl, send } from "./client";

export const saveMergeOrder = (projectId: string, clipIds: string[]) =>
  send<Project>("PUT", `/projects/${projectId}/merge`, { clip_ids: clipIds });
export const exportMerge = (projectId: string) => send<Project>("POST", `/projects/${projectId}/merge/export`);
/** The built reel, with its music if it has some. clean is the reel before the music. */
export const mergeVideoUrl = (projectId: string, stamp = 0, clean = false) =>
  mediaUrl(`/projects/${projectId}/merge/video`, { t: stamp, clean: clean ? 1 : 0 });
