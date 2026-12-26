import type { Project, Share } from "../types";
import { apiUrl, get, send } from "./client";

export const publishMatch = (projectId: string) => send<Project>("POST", `/projects/${projectId}/share`);
export const listShares = () => get<Share[]>("/shares");
export const removeShare = (shareId: string) => send<{ ok: boolean }>("DELETE", `/shares/${shareId}`);

/** These need no sign-in: they are what a visitor's browser loads. */
export const getPublicPage = (shareId: string) => get<Share>(`/public/${shareId}`);
export const publicVideoUrl = (shareId: string, name: string, download = false, stamp = "") => {
  const query = new URLSearchParams();
  if (download) query.set("download", "1");
  if (stamp) query.set("v", stamp);
  const text = query.toString();
  return apiUrl(`/public/${shareId}/${name}`) + (text ? `?${text}` : "");
};
/** The address to hand out. */
export const shareLink = (shareId: string) => `${window.location.origin}/watch/${shareId}`;
