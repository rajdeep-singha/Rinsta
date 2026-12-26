import { useState, type RefObject } from "react";
import { videoUrl } from "../api";
import { clock, parseTime } from "../lib/time";
import type { Clip, Project } from "../types";

type CutDeskProps = {
  project: Project;
  videoRef: RefObject<HTMLVideoElement | null>;
  activeClipId: string;
  startText: string;
  endText: string;
  busy: boolean;
  pendingDelete: string;
  onStartText: (text: string) => void;
  onEndText: (text: string) => void;
  onMark: (which: "start" | "end") => void;
  onAdd: () => void;
  onOpen: (clip: Clip) => void;
  onRemove: (clip: Clip) => void;
};

export default function CutDesk(props: CutDeskProps) {
  const { project, videoRef, activeClipId, startText, endText, busy, pendingDelete } = props;
  // The playhead lives here so that a playing video only redraws this desk.
  const [now, setNow] = useState(0);
  const start = parseTime(startText);
  const end = parseTime(endText);
  const canAdd = start != null && end != null && end > start;

  return (
    <div className="fade-in">
      <div className="player">
        <video
          ref={videoRef}
          key={project.id}
          src={videoUrl(project.id)}
          controls
          preload="metadata"
          onTimeUpdate={(event) => setNow(event.currentTarget.currentTime)}
        />
      </div>

      <div className="cutbar">
        <label>
          Start
          <input
            value={startText}
            onChange={(event) => props.onStartText(event.target.value)}
            placeholder="1:39:30"
            aria-label="Clip start"
          />
        </label>
        <label>
          End
          <input
            value={endText}
            onChange={(event) => props.onEndText(event.target.value)}
            placeholder="1:40:10"
            aria-label="Clip end"
          />
        </label>
        <button type="button" className="secondary" onClick={() => props.onMark("start")}>
          Use {clock(now)} as start
        </button>
        <button type="button" className="secondary" onClick={() => props.onMark("end")}>
          Use {clock(now)} as end
        </button>
        <button type="button" onClick={props.onAdd} disabled={!canAdd || busy}>
          Add clip
        </button>
      </div>

      <section className="clips">
        <div className="clips-head">
          <h2>Clips</h2>
          <p>{project.clips.length ? `${project.clips.length} in this project` : "None yet"}</p>
        </div>
        {!project.clips.length ? (
          <p className="muted">Add a clip from the times above. It will open in the editor.</p>
        ) : (
          <ul>
            {project.clips.map((row, index) => (
              <li key={row.id} className="clip-row">
                <button
                  type="button"
                  className={activeClipId === row.id ? "clip active" : "clip"}
                  onClick={() => props.onOpen(row)}
                >
                  <span>Clip {index + 1}</span>
                  <strong>
                    {clock(row.start)} – {clock(row.end)}
                  </strong>
                  <em>{(row.end - row.start).toFixed(1)}s</em>
                  <i>{row.caption || row.label || "No caption"}</i>
                </button>
                <button
                  type="button"
                  className={pendingDelete === row.id ? "danger confirm" : "danger"}
                  onClick={() => props.onRemove(row)}
                  disabled={busy}
                >
                  {pendingDelete === row.id ? "Confirm delete" : "Delete"}
                </button>
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}
