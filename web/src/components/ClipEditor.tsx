import { useEffect, useRef, useState } from "react";
import { clipCaptionUrl, clipVideoUrl } from "../api";
import { clock } from "../lib/time";
import type { CaptionPosition, CaptionStyle, Clip, ClipEffect, ClipLook } from "../types";

const STYLES: { id: CaptionStyle; label: string }[] = [
  { id: "classic", label: "Classic" },
  { id: "boxed", label: "Boxed" },
  { id: "outline", label: "Outline" },
  { id: "highlight", label: "Highlight" },
  { id: "bar", label: "Bar" },
  { id: "tag", label: "Badge" },
];
const POSITIONS: CaptionPosition[] = ["top", "center", "bottom"];
const EFFECTS: ClipEffect[] = ["none", "fade"];

function lookOf(clip: Clip): ClipLook {
  return {
    caption: clip.caption,
    person: clip.person,
    caption_position: clip.caption_position,
    caption_style: clip.caption_style ?? "classic",
    effect: clip.effect,
  };
}

type ClipEditorProps = {
  clip: Clip;
  startText: string;
  endText: string;
  exportStamp: number;
  busy: boolean;
  pendingDelete: string;
  onSave: (look: ClipLook) => void;
  onCut: (look: ClipLook) => void;
  onSong: (file: File) => void;
  onRemove: (clip: Clip) => void;
  onClose: () => void;
};

type ChoiceProps<T extends string> = { legend: string; options: readonly T[]; value: T; labels?: Record<string, string>; onPick: (value: T) => void };

function Choice<T extends string>({ legend, options, value, labels, onPick }: ChoiceProps<T>) {
  return (
    <fieldset>
      <legend>{legend}</legend>
      {options.map((option) => (
        <button
          type="button"
          key={option}
          className={value === option ? "chip active" : "chip"}
          onClick={() => onPick(option)}
        >
          {labels?.[option] ?? option}
        </button>
      ))}
    </fieldset>
  );
}

export default function ClipEditor(props: ClipEditorProps) {
  const { clip, startText, endText, exportStamp, busy, pendingDelete } = props;
  const songRef = useRef<HTMLInputElement>(null);
  const [look, setLook] = useState<ClipLook>(() => lookOf(clip));

  // A different clip, or the same one coming back saved, refills the form.
  useEffect(() => setLook(lookOf(clip)), [clip]);

  const saved = lookOf(clip);
  const changed =
    (Object.keys(saved) as (keyof ClipLook)[]).some((key) => look[key] !== saved[key]) ||
    startText !== clock(clip.start) ||
    endText !== clock(clip.end);
  const showCut = clip.exported && !changed;
  const set = (patch: Partial<ClipLook>) => setLook((current) => ({ ...current, ...patch }));

  return (
    <aside className="sidebar" aria-label="Clip editor">
      <div className="sidebar-head">
        <div>
          <p className="eyebrow">Clip editor</p>
          <h2>
            {clock(clip.start)} – {clock(clip.end)}
          </h2>
        </div>
        <button type="button" className="icon" onClick={props.onClose} aria-label="Close clip editor">
          Close
        </button>
      </div>

      <div className={`caption-stage pos-${look.caption_position} style-${look.caption_style}`}>
        <div className="caption-preview">
          {look.caption_style === "bar" && look.person ? <em>{look.person}</em> : null}
          <span>{look.caption || "Caption preview"}</span>
        </div>
      </div>
      {showCut ? (
        <video
          className="last-cut"
          key={`${clip.id}-${exportStamp}`}
          src={clipVideoUrl(clip.project_id, clip.id, exportStamp)}
          controls
        />
      ) : null}
      {clip.exported && changed ? (
        <p className="muted">This cut still has the last caption. Cut again to burn in the new style or position.</p>
      ) : clip.exported ? (
        <p className="muted">Caption options stay here after download. Change the style or position, then cut again.</p>
      ) : null}

      <label>
        Who is on screen
        <input value={look.person} onChange={(event) => set({ person: event.target.value })} placeholder="Speaker or player" />
      </label>
      <label>
        Caption
        <textarea
          value={look.caption}
          onChange={(event) => set({ caption: event.target.value })}
          rows={3}
          placeholder="The line on the clip"
        />
      </label>

      <Choice
        legend="Caption style"
        options={STYLES.map((row) => row.id)}
        labels={Object.fromEntries(STYLES.map((row) => [row.id, row.label]))}
        value={look.caption_style}
        onPick={(caption_style) => set({ caption_style })}
      />
      <Choice
        legend="Caption position"
        options={POSITIONS}
        value={look.caption_position}
        onPick={(caption_position) => set({ caption_position })}
      />
      <Choice legend="Effect" options={EFFECTS} value={look.effect} onPick={(effect) => set({ effect })} />

      <button type="button" className="secondary" onClick={() => songRef.current?.click()} disabled={busy}>
        {clip.song ? `Song: ${clip.song}` : "Add a song"}
      </button>
      <input
        ref={songRef}
        type="file"
        accept="audio/*"
        hidden
        onChange={(event) => {
          const file = event.target.files?.[0];
          if (file) props.onSong(file);
          event.target.value = "";
        }}
      />

      <div className="sidebar-actions">
        <button type="button" className="secondary" onClick={() => props.onSave(look)} disabled={busy}>
          Save
        </button>
        <button type="button" onClick={() => props.onCut(look)} disabled={busy}>
          {showCut ? "Download again" : "Cut and download"}
        </button>
        <button
          type="button"
          className={pendingDelete === clip.id ? "danger confirm" : "danger"}
          onClick={() => props.onRemove(clip)}
          disabled={busy}
        >
          {pendingDelete === clip.id ? "Confirm delete" : "Delete"}
        </button>
        {clip.exported ? <a href={clipCaptionUrl(clip.project_id, clip.id)}>Caption file</a> : null}
      </div>
    </aside>
  );
}
