import type { Clip, ClipDraft, ClipPatch, Project } from "../types";
import { mediaUrl, send, upload } from "./client";

const base = (projectId: string) => `/projects/${projectId}/clips`;

export const createClip = (projectId: string, draft: ClipDraft) => send<Clip>("POST", base(projectId), draft);
export const updateClip = (projectId: string, clipId: string, patch: ClipPatch) =>
  send<Clip>("PATCH", `${base(projectId)}/${clipId}`, patch);
export const deleteClip = (projectId: string, clipId: string) =>
  send<Project>("DELETE", `${base(projectId)}/${clipId}`);
export const uploadSong = (projectId: string, clipId: string, file: File) =>
  upload<Clip>(`${base(projectId)}/${clipId}/song`, file);
export const exportClip = (projectId: string, clipId: string) =>
  send<Clip>("POST", `${base(projectId)}/${clipId}/export`);
export const clipVideoUrl = (projectId: string, clipId: string, stamp = 0) =>
  mediaUrl(`${base(projectId)}/${clipId}/video`, { t: stamp });
export const clipCaptionUrl = (projectId: string, clipId: string) =>
  mediaUrl(`${base(projectId)}/${clipId}/caption`);
