import type { Project } from "../types";
import { get, mediaUrl, send, upload } from "./client";

export const listProjects = () => get<Project[]>("/projects");
export const getProject = (id: string) => get<Project>(`/projects/${id}`);
export const createFromUrl = (url: string) => send<Project>("POST", "/projects", { url });
export const createFromUpload = (file: File) => upload<Project>("/projects/upload", file);
export const videoUrl = (id: string) => mediaUrl(`/projects/${id}/video`);
export const frameUrl = (id: string, t: number) => mediaUrl(`/projects/${id}/frame`, { t: t.toFixed(1) });
