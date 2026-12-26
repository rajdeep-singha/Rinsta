import { useCallback, useEffect, useState } from "react";
import * as api from "../api";
import { saveFile } from "../lib/download";
import type { Clip, Coverage, HighlightEvent, Project } from "../types";
import { usePolling } from "./usePolling";

const same = (a: number, b: number) => Math.abs(a - b) < 0.01;

/** One match: its project, the moments found in it, and the reel being built. */
export function useMatch(id: string, fail: (err: unknown, fallback: string) => void) {
  const [project, setProject] = useState<Project | null>(null);
  const [events, setEvents] = useState<HighlightEvent[]>([]);
  const [coverage, setCoverage] = useState<Coverage[]>([]);
  const [busy, setBusy] = useState("");
  const [reelStamp, setReelStamp] = useState(0);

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

  const waiting = project?.status === "downloading" || project?.highlights_status === "running";
  usePolling(!!waiting, 2000, () => {
    api
      .getProject(id)
      .then((next) => {
        const finished = project?.highlights_status === "running" && next.highlights_status === "ready";
        setProject(next);
        if (finished) loadEvents().catch((err) => fail(err, "Could not load the moments."));
      })
      .catch((err) => fail(err, "Could not check the match."));
  });

  async function act(label: string, fallback: string, work: () => Promise<void>) {
    setBusy(label);
    try {
      await work();
    } catch (err) {
      fail(err, fallback);
    } finally {
      setBusy("");
    }
  }

  const clipFor = (event: HighlightEvent): Clip | undefined =>
    project?.clips.find((clip) => same(clip.start, event.start) && same(clip.end, event.end));
  return {
    project, events, coverage, busy, clipFor, reelStamp,

    scan: () => act("Starting the scan", "Could not start the scan.", async () => setProject(await api.detectHighlights(id))),

    attachScorecard: (source: string | File) =>
      act("Reading the scorecard", "Could not read that scorecard.", async () => {
        setProject(typeof source === "string" ? await api.scorecardFromLink(id, source) : await api.scorecardFromFile(id, source));
      }),

    /** Make sure a moment has a clip, for opening it in the editor. */
    ensureClip: async (event: HighlightEvent): Promise<Clip | undefined> => {
      try {
        return clipFor(event) ?? (await api.acceptHighlight(id, event.id));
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

    /** Cut the chosen moments, join them in match order, and download the reel. */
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
        saveFile(api.mergeVideoUrl(id, Date.now()), "cricreel-reel.mp4");
      }),
  };
}
