import type { Clip, Coverage, HighlightEvent, Project } from "../types";
import { get, send, upload } from "./client";

export const detectHighlights = (projectId: string) => send<Project>("POST", `/projects/${projectId}/highlights`);
export const getHighlights = (projectId: string) => get<HighlightEvent[]>(`/projects/${projectId}/highlights`);
export const getCoverage = (projectId: string) => get<Coverage[]>(`/projects/${projectId}/coverage`);
export const acceptHighlight = (projectId: string, eventId: string) =>
  send<Clip>("POST", `/projects/${projectId}/highlights/${eventId}/accept`);
export const scorecardFromLink = (projectId: string, url: string) =>
  send<Project>("POST", `/projects/${projectId}/scorecard`, { url });
export const scorecardFromFile = (projectId: string, file: File) =>
  upload<Project>(`/projects/${projectId}/scorecard/upload`, file);
