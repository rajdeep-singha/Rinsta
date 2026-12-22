import { useCallback, useEffect, useRef, useState } from "react";
import * as api from "../api";
import { saveFile } from "../lib/download";
import { clock, parseTime } from "../lib/time";
import type { Clip, ClipLook, Coverage, DeskTab, HighlightEvent, Project } from "../types";
import { usePolling } from "./usePolling";

/**
 * Everything the desk knows and can do: the open project, its clips,
 * the highlights scan and the merge list. Components only draw it.
 */
export function useDesk() {
  const videoRef = useRef<HTMLVideoElement>(null);
  const [projects, setProjects] = useState<Project[]>([]);
  const [project, setProject] = useState<Project | null>(null);
  const [clip, setClip] = useState<Clip | null>(null);
  const [editorOpen, setEditorOpen] = useState(false);
  const [tab, setTab] = useState<DeskTab>("cut");
  const [startText, setStartText] = useState("");
  const [endText, setEndText] = useState("");
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  const [pendingDelete, setPendingDelete] = useState("");
  const [exportStamp, setExportStamp] = useState(0);
  const [mergeStamp, setMergeStamp] = useState(0);
  const [events, setEvents] = useState<HighlightEvent[]>([]);
  const [coverage, setCoverage] = useState<Coverage[]>([]);
  const [seekTo, setSeekTo] = useState<number | null>(null);

  const fail = useCallback((err: unknown, fallback: string) => {
    setError(err instanceof Error && err.message ? err.message : fallback);
  }, []);

  /** Run one action with the busy banner up, and show `fallback` if it fails. */
  async function act(label: string, fallback: string, work: () => Promise<void>) {
    setBusy(label);
    setError("");
    try {
      await work();
    } catch (err) {
      fail(err, fallback);
    } finally {
      setBusy("");
    }
  }

  const refreshList = useCallback(
    () => api.listProjects().then(setProjects).catch((err) => fail(err, "Could not load the projects.")),
    [fail],
  );

  const loadEvents = useCallback(
    async (id: string) => {
      try {
        const [found, report] = await Promise.all([api.getHighlights(id), api.getCoverage(id)]);
        setEvents(found);
        setCoverage(report);
      } catch (err) {
        fail(err, "Could not load the highlights.");
      }
    },
    [fail],
  );

  function show(next: Project) {
    setProject(next);
    setClip(null);
    setEditorOpen(false);
    setPendingDelete("");
    setStartText("");
    setEndText("");
    setEvents([]);
    setCoverage([]);
    setMergeStamp(next.merged ? Date.now() : 0);
  }

  async function reload(id: string): Promise<Project> {
    const next = await api.getProject(id);
    setProject(next);
    setMergeStamp((stamp) => (next.merged ? stamp : 0));
    return next;
  }

  useEffect(() => {
    refreshList();
  }, [refreshList]);

  useEffect(() => {
    function onKey(event: KeyboardEvent) {
      if (event.key === "Escape") setEditorOpen(false);
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  usePolling(project?.status === "downloading", 1500, () => {
    if (!project) return;
    api
      .getProject(project.id)
      .then((next) => {
        setProject(next);
        if (next.status !== "downloading") refreshList();
      })
      .catch((err) => fail(err, "Could not check the download."));
  });

  usePolling(project?.highlights_status === "running", 2000, () => {
    if (!project) return;
    api
      .getProject(project.id)
      .then((next) => {
        setProject(next);
        if (next.highlights_status === "ready") loadEvents(next.id);
      })
      .catch((err) => fail(err, "Could not check the scan."));
  });

  useEffect(() => {
    if (seekTo == null || tab !== "cut") return;
    const video = videoRef.current;
    if (!video) return;
    const apply = () => {
      video.currentTime = seekTo;
      setSeekTo(null);
    };
    if (video.readyState >= 1) apply();
    else video.addEventListener("loadedmetadata", apply, { once: true });
  }, [seekTo, tab, project]);

  function openClip(next: Clip) {
    setClip(next);
    setEditorOpen(true);
    setPendingDelete("");
    setStartText(clock(next.start));
    setEndText(clock(next.end));
    if (videoRef.current) videoRef.current.currentTime = next.start;
  }

  const actions = {
    setTab(next: DeskTab) {
      setTab(next);
      if (next !== "cut") setEditorOpen(false);
    },
    setStartText,
    setEndText,
    closeEditor: () => setEditorOpen(false),
    openClip,

    openProject: (id: string, clipId = "") =>
      act("Opening the project", "Could not open that project.", async () => {
        const next = await api.getProject(id);
        show(next);
        loadEvents(next.id);
        const wanted = next.clips.find((row) => row.id === clipId);
        if (wanted) {
          setTab("cut");
          setClip(wanted);
          setEditorOpen(true);
          setStartText(clock(wanted.start));
          setEndText(clock(wanted.end));
          setSeekTo(wanted.start);
        }
      }),

    openLink: (url: string) =>
      act("Opening the link", "Could not open that link.", async () => {
        const next = await api.createFromUrl(url);
        await refreshList();
        show(next);
        setTab("cut");
        loadEvents(next.id);
      }),

    openFile: (file: File) =>
      act("Reading the file", "Could not read that file.", async () => {
        const next = await api.createFromUpload(file);
        await refreshList();
        show(next);
        setTab("cut");
      }),

    markPlayhead(which: "start" | "end") {
      const text = clock(videoRef.current?.currentTime ?? 0);
      if (which === "start") setStartText(text);
      else setEndText(text);
    },

    addClip: () =>
      act("Adding the clip", "Could not add that clip.", async () => {
        const start = parseTime(startText);
        const end = parseTime(endText);
        if (!project || start == null || end == null) return;
        const created = await api.createClip(project.id, { start, end, caption: "", person: "" });
        await reload(project.id);
        setClip(created);
        setEditorOpen(true);
      }),

    saveClip: (look: ClipLook) =>
      act("Saving the clip", "Could not save that clip.", async () => {
        if (!project || !clip) return;
        const saved = await api.updateClip(project.id, clip.id, {
          start: parseTime(startText) ?? clip.start,
          end: parseTime(endText) ?? clip.end,
          ...look,
        });
        await reload(project.id);
        setClip(saved);
      }),

    addSong: (file: File) =>
      act("Adding the song", "Could not add that song.", async () => {
        if (!project || !clip) return;
        const saved = await api.uploadSong(project.id, clip.id, file);
        await reload(project.id);
        setClip(saved);
      }),

    cutClip: (look: ClipLook) =>
      act("Cutting the vertical clip", "Could not cut that clip.", async () => {
        if (!project || !clip) return;
        await api.updateClip(project.id, clip.id, look);
        await api.exportClip(project.id, clip.id);
        const next = await reload(project.id);
        setClip(next.clips.find((row) => row.id === clip.id) ?? clip);
        const stamp = Date.now();
        setExportStamp(stamp);
        saveFile(api.clipVideoUrl(project.id, clip.id, stamp), `${clip.id}.mp4`);
      }),

    removeClip(row: Clip) {
      if (!project) return;
      if (pendingDelete !== row.id) {
        setPendingDelete(row.id);
        return;
      }
      return act("Deleting the clip", "Could not delete that clip.", async () => {
        const next = await api.deleteClip(project.id, row.id);
        setProject(next);
        setPendingDelete("");
        setMergeStamp(next.merged ? Date.now() : 0);
        if (clip?.id === row.id) {
          setClip(null);
          setEditorOpen(false);
        }
      });
    },

    setMergeOrder: (clipIds: string[]) =>
      act("Saving the merge order", "Could not save that merge order.", async () => {
        if (!project) return;
        const next = await api.saveMergeOrder(project.id, clipIds);
        setProject(next);
        setMergeStamp((stamp) => (next.merged ? stamp : 0));
      }),

    mergeClips: () =>
      act("Merging the clips", "Could not merge those clips.", async () => {
        if (!project) return;
        setProject(await api.exportMerge(project.id));
        const stamp = Date.now();
        setMergeStamp(stamp);
        saveFile(api.mergeVideoUrl(project.id, stamp), "cricreel-merge.mp4");
      }),

    attachScorecard: (source: string | File) =>
      act("Reading the scorecard", "Could not read that scorecard.", async () => {
        if (!project) return;
        setProject(
          typeof source === "string"
            ? await api.scorecardFromLink(project.id, source)
            : await api.scorecardFromFile(project.id, source),
        );
      }),

    detect: () =>
      act("Starting the scan", "Could not start the scan.", async () => {
        if (!project) return;
        setProject(await api.detectHighlights(project.id));
      }),

    jumpTo(start: number) {
      setTab("cut");
      setEditorOpen(false);
      setSeekTo(start);
    },

    acceptEvent: (eventId: string) =>
      act("Adding the clip", "Could not accept that highlight.", async () => {
        if (!project) return;
        const created = await api.acceptHighlight(project.id, eventId);
        const next = await reload(project.id);
        setTab("cut");
        const saved = next.clips.find((row) => row.id === created.id) ?? created;
        openClip(saved);
        setSeekTo(saved.start);
      }),
  };

  return {
    videoRef, projects, project, clip, editorOpen, tab, startText, endText, busy, error,
    pendingDelete, exportStamp, mergeStamp, events, coverage, actions,
  };
}

export type Desk = ReturnType<typeof useDesk>;
