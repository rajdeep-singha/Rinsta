import type { EditAnswer, Project, ReelPlan } from "../types";
import { get, mediaUrl, send, upload } from "./client";

export const listProjects = () => get<Project[]>("/projects");
export const getProject = (id: string) => get<Project>(`/projects/${id}`);
export const createFromUrl = (url: string) => send<Project>("POST", "/projects", { url });
/** One player's reel in one go: their moments are picked from the ones found, cut and joined, and the song laid. */
export const makeReel = (id: string, plan: ReelPlan) => send<Project>("POST", `/projects/${id}/reel`, plan);
/** How someone wants the reel cut, in words, made into a plan. Nothing is built. */
export const planReel = (id: string, words: string, plan: ReelPlan) =>
  send<EditAnswer>("POST", `/projects/${id}/reel/plan`, { words, plan });
export const createFromUpload = (file: File) => upload<Project>("/projects/upload", file);
export const videoUrl = (id: string) => mediaUrl(`/projects/${id}/video`);
export const frameUrl = (id: string, t: number) => mediaUrl(`/projects/${id}/frame`, { t: t.toFixed(1) });
