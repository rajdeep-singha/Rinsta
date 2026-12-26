import type { Music, Project, Song } from "../types";
import { get, mediaUrl, send, upload } from "./client";

export const listSongs = () => get<Song[]>("/songs");
export const addSong = (file: File) => upload<Song>("/songs", file);
export const removeSong = (songId: string) => send<{ ok: boolean }>("DELETE", `/songs/${songId}`);
export const songAudioUrl = (songId: string) => mediaUrl(`/songs/${songId}/audio`);

/** Lay a song under the built reel, or move the one that is there. */
export const setMusic = (projectId: string, music: Music) => send<Project>("PUT", `/projects/${projectId}/music`, music);
export const clearMusic = (projectId: string) => send<Project>("DELETE", `/projects/${projectId}/music`);
