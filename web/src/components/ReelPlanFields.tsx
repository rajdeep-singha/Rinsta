import { useEffect, useState } from "react";
import * as api from "../api";
import type { Song } from "../types";

const LENGTHS = [
  { seconds: 0, label: "Every moment" },
  { seconds: 30, label: "30s" },
  { seconds: 60, label: "60s" },
  { seconds: 90, label: "90s" },
];

type Fields = { seconds: number; song: string };

/** How long a reel made in one go may be, and which song goes under it. */
export default function ReelPlanFields({
  plan,
  disabled = false,
  onChange,
}: {
  plan: Fields;
  disabled?: boolean;
  onChange: (plan: Fields) => void;
}) {
  const [songs, setSongs] = useState<Song[]>([]);
  useEffect(() => {
    let live = true;
    api
      .listSongs()
      .then((rows) => live && setSongs(rows))
      .catch(() => undefined); // with no songs to show, the reel is made without one
    return () => {
      live = false;
    };
  }, []);

  return (
    <div className="plan">
      <div className="plan-row">
        <span>Reel length</span>
        <div className="chips" role="group" aria-label="Reel length">
          {LENGTHS.map((row) => (
            <button
              key={row.seconds}
              type="button"
              className={plan.seconds === row.seconds ? "on" : ""}
              aria-pressed={plan.seconds === row.seconds}
              disabled={disabled}
              onClick={() => onChange({ ...plan, seconds: row.seconds })}
            >
              {row.label}
            </button>
          ))}
        </div>
      </div>
      {songs.length ? (
        <div className="plan-row">
          <span>Music</span>
          <div className="chips" role="group" aria-label="Music">
            <button type="button" className={plan.song ? "" : "on"} aria-pressed={!plan.song} disabled={disabled} onClick={() => onChange({ ...plan, song: "" })}>
              No music
            </button>
            {songs.map((song) => (
              <button
                key={song.id}
                type="button"
                className={plan.song === song.id ? "on" : ""}
                aria-pressed={plan.song === song.id}
                disabled={disabled}
                onClick={() => onChange({ ...plan, song: song.id })}
              >
                {song.name}
              </button>
            ))}
          </div>
        </div>
      ) : null}
    </div>
  );
}
