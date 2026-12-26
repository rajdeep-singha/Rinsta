import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { clock } from "../lib/time";
import type { Clip, ClipPatch, HighlightEvent, Project } from "../types";
import { Spinner } from "./ui";

type Draft = { start: number; end: number; caption: string };
const STEP = 0.5;
const SHORTEST = 1;

/**
 * Change a reel that is already built: move its moments, take one out, add one,
 * start or end one earlier or later, reword a caption. Nothing is cut until
 * Rebuild is pressed.
 */
export default function ReelEditor({
  project,
  events,
  busy,
  stamp,
  ensureClip,
  onRebuild,
}: {
  project: Project;
  events: HighlightEvent[];
  busy: string;
  /** Changes when the reel on file changes. The edits in hand are dropped then. */
  stamp: number;
  ensureClip: (event: HighlightEvent) => Promise<Clip | undefined>;
  onRebuild: (order: string[], patches: Record<string, ClipPatch>) => void;
}) {
  const clips = useMemo(() => new Map(project.clips.map((clip) => [clip.id, clip])), [project.clips]);
  const built = project.merge_ids;
  const [order, setOrder] = useState<string[]>(built);
  const [drafts, setDrafts] = useState<Record<string, Draft>>({});
  const [adding, setAdding] = useState(false);

  const builtKey = built.join(",");
  useEffect(() => {
    setOrder(built);
    setDrafts({});
    setAdding(false);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [builtKey, stamp]);

  const rows = order.map((id) => clips.get(id)).filter((clip): clip is Clip => !!clip);
  const valueOf = (clip: Clip): Draft => drafts[clip.id] ?? { start: clip.start, end: clip.end, caption: clip.caption };
  const edit = (clip: Clip, change: Partial<Draft>) =>
    setDrafts((current) => ({ ...current, [clip.id]: { ...valueOf(clip), ...change } }));

  const patches: Record<string, ClipPatch> = {};
  for (const clip of rows) {
    const value = valueOf(clip);
    const patch: ClipPatch = {};
    if (Math.abs(value.start - clip.start) > 0.001) patch.start = value.start;
    if (Math.abs(value.end - clip.end) > 0.001) patch.end = value.end;
    if (value.caption.trim() !== clip.caption) patch.caption = value.caption.trim();
    if (Object.keys(patch).length) patches[clip.id] = patch;
  }
  const changed = order.join(",") !== builtKey || Object.keys(patches).length > 0;
  const total = rows.reduce((sum, clip) => sum + valueOf(clip).end - valueOf(clip).start, 0);
  const locked = !!busy;

  function move(index: number, by: -1 | 1) {
    const next = [...order];
    [next[index], next[index + by]] = [next[index + by], next[index]];
    setOrder(next);
  }

  // A moment is already in the reel when one of the reel's clips covers part of it.
  const spare = events
    .filter((event) => !rows.some((clip) => clip.start < event.end && clip.end > event.start))
    .sort((a, b) => a.t - b.t);

  async function add(event: HighlightEvent) {
    const clip = await ensureClip(event);
    if (clip) setOrder((current) => (current.includes(clip.id) ? current : [...current, clip.id]));
  }

  return (
    <div className="reel-edit">
      <ol>
        {rows.map((clip, index) => {
          const value = valueOf(clip);
          const canShrink = value.end - value.start - STEP >= SHORTEST;
          return (
            <li key={clip.id}>
              <b>{index + 1}</b>
              <div className="reel-edit-main">
                {clip.label ? <strong>{clip.label}</strong> : null}
                <input
                  value={value.caption}
                  onChange={(e) => edit(clip, { caption: e.target.value })}
                  placeholder="No caption on the video. Type one to add it."
                  aria-label={`Caption of moment ${index + 1}`}
                  disabled={locked}
                />
                <div className="reel-trim">
                  <span>
                    Starts
                    <button type="button" disabled={locked || value.start <= 0} onClick={() => edit(clip, { start: Math.max(0, value.start - STEP) })} aria-label="Start earlier">−</button>
                    <i>{clock(value.start)}</i>
                    <button type="button" disabled={locked || !canShrink} onClick={() => edit(clip, { start: value.start + STEP })} aria-label="Start later">+</button>
                  </span>
                  <span>
                    Ends
                    <button type="button" disabled={locked || !canShrink} onClick={() => edit(clip, { end: value.end - STEP })} aria-label="End earlier">−</button>
                    <i>{clock(value.end)}</i>
                    <button type="button" disabled={locked || value.end >= project.duration} onClick={() => edit(clip, { end: Math.min(project.duration, value.end + STEP) })} aria-label="End later">+</button>
                  </span>
                  <small>{(value.end - value.start).toFixed(1)}s</small>
                </div>
              </div>
              <div className="reel-edit-tools">
                <button type="button" className="link" disabled={locked || index === 0} onClick={() => move(index, -1)}>Up</button>
                <button type="button" className="link" disabled={locked || index === rows.length - 1} onClick={() => move(index, 1)}>Down</button>
                <Link className="link" to={`/app/desk?project=${project.id}&clip=${clip.id}`}>Style</Link>
                <button type="button" className="link bad" disabled={locked || rows.length <= 2} onClick={() => setOrder(order.filter((id) => id !== clip.id))}>Remove</button>
              </div>
            </li>
          );
        })}
      </ol>

      {adding ? (
        <ul className="reel-add">
          {spare.length ? spare.map((event) => (
            <li key={event.id}>
              <span>{event.caption} <small>· over {event.over || "—"}</small></span>
              <button type="button" className="link" disabled={locked} onClick={() => add(event)}>Add</button>
            </li>
          )) : <li><span className="soft">Every moment found is already in the reel.</span></li>}
        </ul>
      ) : null}

      <div className="row between">
        <span className="soft">
          {rows.length} moments · {total.toFixed(1)}s
          {events.length ? (
            <> · <button type="button" className="link" onClick={() => setAdding((on) => !on)}>{adding ? "Hide the others" : "Add a moment"}</button></>
          ) : null}
        </span>
        <div className="row">
          {changed ? (
            <button type="button" className="link" disabled={locked} onClick={() => { setOrder(built); setDrafts({}); }}>Undo edits</button>
          ) : null}
          <button type="button" className="btn sm" disabled={locked || !changed || rows.length < 2} onClick={() => onRebuild(order, patches)}>
            {busy === "Rebuilding the reel" ? (<><Spinner />Rebuilding</>) : "Rebuild the reel"}
          </button>
        </div>
      </div>
    </div>
  );
}
