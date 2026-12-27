import { useCallback, useEffect, useState } from "react";
import * as api from "../api";
import type { Clip, ClipPatch, Coverage, HighlightEvent, Music, Project, ReelPlan } from "../types";
import { usePolling } from "./usePolling";

const same = (a: number, b: number) => Math.abs(a - b) < 0.01;

/** One match: its project, the moments found in it, and the reel being built. */
export function useMatch(id: string, fail: (err: unknown, fallback: string) => void) {
  const [project, setProject] = useState<Project | null>(null);
  const [events, setEvents] = useState<HighlightEvent[]>([]);
  const [coverage, setCoverage] = useState<Coverage[]>([]);
  const [busy, setBusy] = useState("");
  // Changes when the reel on file changes, so the browser loads the new one.
  const [reelStamp, setReelStamp] = useState(() => Date.now());

  const loadEvents = useCallback(async () => {
    const [found, report] = await Promise.all([api.getHighlights(id), api.getCoverage(id)]);
    setEvents(found);
    setCoverage(report);
  }, [id]);

  useEffect(() => {
    setProject(null);
    setEvents([]);
    setCoverage([]);
    api.getProject(id).then(setProject).catch((err) => fail(err, "Could not open that match."));
    loadEvents().catch(() => undefined);
  }, [id, fail, loadEvents]);

  const making = project?.auto?.status === "running";
  const waiting = project?.status === "downloading" || project?.highlights_status === "running" || making;
  usePolling(!!waiting, 2000, () => {
    api
      .getProject(id)
      .then((next) => {
        const finished = project?.highlights_status === "running" && next.highlights_status === "ready";
        const made = making && next.auto?.status === "done";
        setProject(next);
        if (finished || made) loadEvents().catch((err) => fail(err, "Could not load the moments."));
        if (made) setReelStamp(Date.now());
      })
      .catch((err) => fail(err, "Could not check the match."));
  });

  /** Resolves to true when the work went through. */
  async function act(label: string, fallback: string, work: () => Promise<void>): Promise<boolean> {
    setBusy(label);
    try {
      await work();
      return true;
    } catch (err) {
      fail(err, fallback);
      return false;
    } finally {
      setBusy("");
    }
  }

  const clipFor = (event: HighlightEvent): Clip | undefined =>
    project?.clips.find((clip) => same(clip.start, event.start) && same(clip.end, event.end));
  return {
    project, events, coverage, busy, clipFor, reelStamp,

    /** True while a player's reel is being made in one go. */
    making: !!making,

    scan: () => act("Starting the scan", "Could not start the scan.", async () => setProject(await api.detectHighlights(id))),

    /** One player's reel in one go. It is made on the server; the page watches it get there. */
    makeReel: (plan: ReelPlan) =>
      act("Starting the reel", "Could not start the reel.", async () => setProject(await api.makeReel(id, plan))),

    attachScorecard: (source: string | File) =>
      act("Reading the scorecard", "Could not read that scorecard.", async () => {
        setProject(typeof source === "string" ? await api.scorecardFromLink(id, source) : await api.scorecardFromFile(id, source));
      }),

    /** Make sure a moment has a clip, for opening it in the editor. */
    ensureClip: async (event: HighlightEvent): Promise<Clip | undefined> => {
      try {
        const clip = clipFor(event) ?? (await api.acceptHighlight(id, event.id));
        setProject((current) =>
          current && !current.clips.some((row) => row.id === clip.id) ? { ...current, clips: [...current.clips, clip] } : current,
        );
        return clip;
      } catch (err) {
        fail(err, "Could not open that moment.");
        return undefined;
      }
    },

    /** Put the reel and its clips on a public page, or refresh the page with the latest ones. */
    publish: () =>
      act("Publishing", "Could not make the match public.", async () => setProject(await api.publishMatch(id))),

    /** Take the public page down. */
    unpublish: () =>
      act("Making private", "Could not make the match private.", async () => {
        if (!project?.share) return;
        await api.removeShare(project.share);
        setProject({ ...project, share: "" });
      }),

    /** Build the reel again after an edit: clips re-timed or re-worded, moved or taken out. */
    rebuildReel: (order: string[], patches: Record<string, ClipPatch>) =>
      act("Rebuilding the reel", "Could not rebuild the reel.", async () => {
        for (const [clipId, patch] of Object.entries(patches)) {
          if (order.includes(clipId)) await api.updateClip(id, clipId, patch);
        }
        await api.saveMergeOrder(id, order);
        setProject(await api.exportMerge(id));
        setReelStamp(Date.now());
      }),

    /** Lay a song under the reel where the page has put it. */
    setMusic: (music: Music) =>
      act("Adding the music", "Could not add the music.", async () => {
        setProject(await api.setMusic(id, music));
        setReelStamp(Date.now());
      }),

    clearMusic: () =>
      act("Removing the music", "Could not remove the music.", async () => {
        setProject(await api.clearMusic(id));
        setReelStamp(Date.now());
      }),

    /** Cut the chosen moments and join them in match order. The reel has its own page, where it is edited, given music and downloaded. */
    buildReel: (chosen: HighlightEvent[]) =>
      act("Building the reel", "Could not build the reel.", async () => {
        let clips = project?.clips ?? [];
        const ids: string[] = [];
        for (const event of [...chosen].sort((x, y) => x.t - y.t)) {
          const clip =
            clips.find((row) => same(row.start, event.start) && same(row.end, event.end)) ??
            (await api.acceptHighlight(id, event.id));
          clips = [...clips, clip];
          ids.push(clip.id);
        }
        await api.saveMergeOrder(id, ids);
        setProject(await api.exportMerge(id));
        setReelStamp(Date.now());
      }),
  };
}
