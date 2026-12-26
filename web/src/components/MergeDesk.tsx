import { clock } from "../lib/time";
import type { Clip, Project } from "../types";

type MergeDeskProps = {
  project: Project;
  busy: boolean;
  previewUrl: string;
  onOrder: (clipIds: string[]) => void;
  onMerge: () => void;
};

export default function MergeDesk({ project, busy, previewUrl, onOrder, onMerge }: MergeDeskProps) {
  const mergeIds = project.merge_ids ?? [];
  const byId = new Map(project.clips.map((clip) => [clip.id, clip]));
  const sequence = mergeIds.map((id) => byId.get(id)).filter((clip): clip is Clip => !!clip);
  const unused = project.clips.filter((clip) => !mergeIds.includes(clip.id));
  const total = sequence.reduce((sum, clip) => sum + (clip.end - clip.start), 0);
  const numberOf = (clip: Clip) => project.clips.findIndex((row) => row.id === clip.id) + 1;

  function move(clipId: string, direction: -1 | 1) {
    const next = [...mergeIds];
    const index = next.indexOf(clipId);
    const swap = index + direction;
    if (index < 0 || swap < 0 || swap >= next.length) return;
    [next[index], next[swap]] = [next[swap], next[index]];
    onOrder(next);
  }

  return (
    <section className="merge-desk fade-in">
      <div className="merge-col">
        <div className="clips-head">
          <h2>Edited clips</h2>
          <p>{project.clips.length ? `${project.clips.length} ready to add` : "Cut clips first"}</p>
        </div>
        {!project.clips.length ? (
          <p className="muted">Cut and edit clips on the Cut desk, then add them here.</p>
        ) : !unused.length ? (
          <p className="muted">Every clip is already in the merge list.</p>
        ) : (
          <ul>
            {unused.map((clip) => (
              <li key={clip.id} className="merge-row">
                <div>
                  <strong>Clip {numberOf(clip)}</strong>
                  <span>
                    {clock(clip.start)} – {clock(clip.end)}
                  </span>
                  <i>{clip.caption || clip.label || "No caption"}</i>
                  <em>{clip.exported ? "Cut ready" : "Will cut on merge"}</em>
                </div>
                <button type="button" onClick={() => onOrder([...mergeIds, clip.id])} disabled={busy}>
                  Add
                </button>
              </li>
            ))}
          </ul>
        )}
      </div>

      <div className="merge-col">
        <div className="clips-head">
          <h2>Merge order</h2>
          <p>{sequence.length ? `${sequence.length} clips · ${total.toFixed(1)}s` : "Add clips in the order you want"}</p>
        </div>
        {!sequence.length ? (
          <p className="muted">Add clips from the left. Move them until the order looks right.</p>
        ) : (
          <ol className="merge-order">
            {sequence.map((clip, index) => (
              <li key={clip.id} className="merge-row">
                <div>
                  <strong>
                    {index + 1}. Clip {numberOf(clip)}
                  </strong>
                  <span>
                    {clock(clip.start)} – {clock(clip.end)}
                  </span>
                  <i>{clip.caption || clip.label || "No caption"}</i>
                </div>
                <div className="merge-moves">
                  <button type="button" className="secondary" onClick={() => move(clip.id, -1)} disabled={busy || index === 0}>
                    Up
                  </button>
                  <button
                    type="button"
                    className="secondary"
                    onClick={() => move(clip.id, 1)}
                    disabled={busy || index === sequence.length - 1}
                  >
                    Down
                  </button>
                  <button
                    type="button"
                    className="secondary"
                    onClick={() => onOrder(mergeIds.filter((id) => id !== clip.id))}
                    disabled={busy}
                  >
                    Remove
                  </button>
                </div>
              </li>
            ))}
          </ol>
        )}

        <div className="merge-actions">
          <button type="button" onClick={onMerge} disabled={busy || sequence.length < 2}>
            {project.merged ? "Merge again and download" : "Merge and download"}
          </button>
        </div>

        {previewUrl ? (
          <video className="merge-preview" key={previewUrl} src={previewUrl} controls />
        ) : project.merged ? (
          <p className="muted">The last merge is ready. Merge again after you change the order or a clip.</p>
        ) : (
          <p className="muted">Need at least two clips. The merged file keeps each clip’s captions and songs.</p>
        )}
      </div>
    </section>
  );
}
