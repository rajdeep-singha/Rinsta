import { useEffect, useMemo, useRef, useState } from "react";
import type { PointerEvent as ReactPointerEvent } from "react";
import * as api from "../api";
import { clock } from "../lib/time";
import type { Hook, Music, Project, Song } from "../types";
import { Panel, Spinner } from "./ui";

const DEFAULT_VOLUME = 0.8;
const NUDGES = [-0.5, -0.1, 0.1, 0.5];

/** The song's loudness as a filled outline, mirrored about the middle. */
function wavePath(shape: number[]): string {
  if (!shape.length) return "";
  const top = shape.map((value, i) => `${i === 0 ? "M" : "L"}${i} ${(50 - 2 - value * 46).toFixed(1)}`);
  const bottom = shape.map((value, i) => `L${i} ${(50 + 2 + value * 46).toFixed(1)}`).reverse();
  return `${top.join("")}${bottom.join("")}Z`;
}

/**
 * Music under the built reel. Pick a song, and its strongest hook is put on the
 * first shot; choose another hook or shot, drag the song, or nudge it by a
 * tenth of a second. The preview plays the reel and the song together in the
 * browser, so nothing is rendered until it sounds right.
 */
export default function MusicPanel({
  project,
  busy,
  stamp,
  onSave,
  onClear,
  fail,
}: {
  project: Project;
  busy: string;
  stamp: number;
  onSave: (music: Music) => void;
  onClear: () => void;
  fail: (err: unknown, fallback: string) => void;
}) {
  const saved = project.music;
  const reel = project.reel;
  const length = project.reel_seconds || 1;
  const [songs, setSongs] = useState<Song[] | null>(null);
  const [songId, setSongId] = useState(saved?.song ?? "");
  const [offset, setOffset] = useState(saved?.offset ?? 0);
  const [volume, setVolume] = useState(Math.min(1, saved?.volume ?? DEFAULT_VOLUME));
  const [matchVolume, setMatchVolume] = useState(saved?.match_volume ?? 1);
  const [pin, setPin] = useState(saved?.pin ?? "");
  const [hookAt, setHookAt] = useState<number | null>(null);
  const [now, setNow] = useState(0);
  const [adding, setAdding] = useState(false);
  const [sure, setSure] = useState(false);

  const videoRef = useRef<HTMLVideoElement>(null);
  const audioRef = useRef<HTMLAudioElement>(null);
  const trackRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    api.listSongs().then(setSongs).catch((err) => { setSongs([]); fail(err, "Could not load the songs."); });
  }, [fail]);

  // What the server holds wins when it changes: after a save, or a rebuild that moved the song with its shot.
  const savedKey = JSON.stringify(saved);
  useEffect(() => {
    if (!saved) return;
    setSongId(saved.song);
    setOffset(saved.offset);
    setVolume(Math.min(1, saved.volume));
    setMatchVolume(saved.match_volume);
    setPin(saved.pin);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [savedKey]);

  const song = songs?.find((row) => row.id === songId) ?? null;
  const hooks = useMemo(() => [...(song?.hooks ?? [])].sort((a, b) => a.t - b.t), [song]);
  const shots = reel.filter((row) => row.shot !== null);
  const captionOf = (clipId: string) => {
    const clip = project.clips.find((row) => row.id === clipId);
    return clip?.caption || clip?.label || "Moment";
  };
  const numberOf = (clipId: string) => reel.findIndex((row) => row.id === clipId) + 1;

  // The hook being placed: the one picked, else the one nearest the pinned shot, else the strongest.
  const pinned = shots.find((row) => row.id === pin);
  const hook: Hook | null =
    hooks.find((row) => row.t === hookAt) ??
    (pinned ? [...hooks].sort((a, b) => Math.abs(a.t - offset - pinned.shot!) - Math.abs(b.t - offset - pinned.shot!))[0] : null) ??
    song?.hooks[0] ??
    null;
  const lands = hook ? hook.t - offset : null;
  const inReel = lands !== null && lands >= 0 && lands <= length;

  const clamp = (value: number) => Math.min((song?.duration ?? 1) - 0.5, Math.max(0.5 - length, value));
  const place = (value: number) => setOffset(Math.round(clamp(value) * 100) / 100);

  function pick(next: Song) {
    setSongId(next.id);
    setSure(false);
    if (saved?.song === next.id) {
      setOffset(saved.offset);
      setPin(saved.pin);
      setHookAt(null);
      return;
    }
    const best = next.hooks[0];
    const first = shots[0];
    setHookAt(best ? best.t : null);
    if (best && first) {
      setOffset(Math.round((best.t - first.shot!) * 100) / 100);
      setPin(first.id);
    } else {
      setOffset(0);
      setPin("");
    }
  }

  function landOn(clipId: string, shot: number, withHook = hook) {
    if (!withHook) return;
    place(withHook.t - shot);
    setPin(clipId);
  }

  // ---- hearing it: the reel's own video, and the song kept in step beside it ----
  const live = useRef({ offset, volume, matchVolume, length, duration: song?.duration ?? 0 });
  live.current = { offset, volume, matchVolume, length, duration: song?.duration ?? 0 };

  function sync() {
    const video = videoRef.current;
    const audio = audioRef.current;
    if (!video) return;
    setNow(video.currentTime);
    // After the last clip comes the end card: its voice is heard as it is, and no song plays under it.
    const card = video.currentTime >= live.current.length;
    video.volume = card ? 1 : live.current.matchVolume;
    if (!audio || !live.current.duration) return;
    audio.volume = Math.min(1, live.current.volume);
    const want = live.current.offset + video.currentTime;
    const target = want >= 0 ? want % live.current.duration : 0;
    const playing = !video.paused && !video.ended && want >= 0 && !card;
    if (Math.abs(audio.currentTime - target) > (playing ? 0.2 : 0.03)) audio.currentTime = target;
    if (playing && audio.paused) audio.play().catch(() => undefined);
    if (!playing && !audio.paused) audio.pause();
  }

  // While it plays, check many times a second so the song comes in on time and the playhead glides.
  useEffect(() => {
    let frame = 0;
    const tick = () => {
      if (videoRef.current && !videoRef.current.paused) sync();
      frame = requestAnimationFrame(tick);
    };
    frame = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(frame);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
  useEffect(sync, [offset, volume, matchVolume, songId, songs]);

  function playFrom(t: number) {
    const video = videoRef.current;
    if (!video) return;
    video.currentTime = Math.max(0, Math.min(length - 0.1, t));
    video.play().catch(() => undefined);
  }

  // ---- sliding the song under the reel ----
  const drag = useRef<{ x: number; offset: number; moved: boolean } | null>(null);
  function dragStart(event: ReactPointerEvent<HTMLDivElement>) {
    if (!song || (event.target as HTMLElement).closest("button")) return;
    event.currentTarget.setPointerCapture(event.pointerId);
    drag.current = { x: event.clientX, offset, moved: false };
  }
  function dragMove(event: ReactPointerEvent<HTMLDivElement>) {
    const from = drag.current;
    const width = trackRef.current?.clientWidth;
    if (!from || !width) return;
    const dx = event.clientX - from.x;
    if (Math.abs(dx) < 3 && !from.moved) return;
    from.moved = true;
    setPin("");
    place(from.offset - (dx / width) * length);
  }

  async function addSong(file: File) {
    setAdding(true);
    try {
      const added = await api.addSong(file);
      setSongs((current) => [...(current ?? []).filter((row) => row.id !== added.id), added].sort((a, b) => a.name.localeCompare(b.name)));
      pick(added);
    } catch (err) {
      fail(err, "Could not read that song.");
    } finally {
      setAdding(false);
    }
  }

  async function removeSong() {
    if (!song) return;
    if (!sure) return setSure(true);
    try {
      await api.removeSong(song.id);
      setSongs((current) => (current ?? []).filter((row) => row.id !== song.id));
      setSongId("");
      setSure(false);
    } catch (err) {
      fail(err, "Could not delete that song.");
    }
  }

  const pct = (seconds: number) => `${(seconds / length) * 100}%`;
  const locked = !!busy;
  const dirty =
    !!song &&
    (!saved || saved.song !== songId || Math.abs(saved.offset - offset) > 0.005 || saved.pin !== pin ||
      Math.abs(Math.min(1, saved.volume) - volume) > 0.005 || Math.abs(saved.match_volume - matchVolume) > 0.005);
  const done = project.scored && !dirty;

  return (
    <Panel>
      <div className="row between">
        <div>
          <h2>Music</h2>
          <p className="soft" style={{ margin: "4px 0 0" }}>
            Pick a song. Its hook is put on the shot; move it until it lands right, then put it in the reel.
          </p>
        </div>
        {saved ? <span className="badge-pill">{project.scored ? "In the reel" : "Not in the reel yet"}</span> : null}
      </div>

      <div className="row" style={{ marginTop: 16 }}>
        <div className="chips" role="group" aria-label="Song">
          {(songs ?? []).map((row) => (
            <button key={row.id} type="button" className={row.id === songId ? "on" : ""} aria-pressed={row.id === songId} onClick={() => pick(row)}>
              {row.name} · {clock(row.duration).split(".")[0]}
            </button>
          ))}
        </div>
        <label className="link">
          {adding ? (<><Spinner />Listening for its hooks</>) : "Add a song"}
          <input
            type="file"
            accept="audio/*,.mp3,.m4a,.aac,.wav,.ogg,.flac"
            hidden
            disabled={adding}
            onChange={(e) => {
              const file = e.target.files?.[0];
              if (file) addSong(file);
              e.target.value = "";
            }}
          />
        </label>
        {song ? (
          <button type="button" className="link bad" onClick={removeSong} onBlur={() => setSure(false)}>
            {sure ? "Delete it for everyone?" : "Delete this song"}
          </button>
        ) : null}
      </div>
      {songs === null ? <p className="soft"><Spinner />Loading the songs</p> : null}
      {songs && !songs.length ? <p className="soft">No songs yet. Add an mp3 here, or drop files in the songs folder of the repo.</p> : null}

      {song ? (
        <div className="music-desk">
          <div>
            <video
              ref={videoRef}
              className="reel-out"
              key={stamp}
              src={api.mergeVideoUrl(project.id, stamp, true)}
              controls
              playsInline
              preload="metadata"
              onPlay={sync}
              onPause={sync}
              onSeeking={sync}
              onSeeked={sync}
              onTimeUpdate={sync}
              onEnded={sync}
            />
            <audio ref={audioRef} key={song.id} src={api.songAudioUrl(song.id)} preload="auto" onLoadedMetadata={sync} />
          </div>

          <div className="music-tools">
            <div className="tl" ref={trackRef}>
              <div
                className="tl-reel"
                onClick={(e) => {
                  const box = e.currentTarget.getBoundingClientRect();
                  const video = videoRef.current;
                  if (video) video.currentTime = ((e.clientX - box.left) / box.width) * length;
                }}
                title="The reel. Click to move the playhead."
              >
                {reel.map((row, index) => (
                  <div key={row.id} className="tl-clip" style={{ left: pct(row.at), width: pct(row.seconds) }} title={captionOf(row.id)}>
                    <span>{index + 1}</span>
                  </div>
                ))}
                {shots.map((row) => (
                  <i key={row.id} className={row.id === pin ? "tl-shot on" : "tl-shot"} style={{ left: pct(row.shot!) }} title={`Shot: ${captionOf(row.id)}`} />
                ))}
              </div>
              <div
                className="tl-song"
                onPointerDown={dragStart}
                onPointerMove={dragMove}
                onPointerUp={() => (drag.current = null)}
                onPointerCancel={() => (drag.current = null)}
                title="The song. Drag it left or right."
              >
                <div className="tl-wave" style={{ left: pct(-offset), width: pct(song.duration) }}>
                  <svg viewBox={`0 0 ${Math.max(1, song.shape.length - 1)} 100`} preserveAspectRatio="none" aria-hidden="true">
                    <path d={wavePath(song.shape)} />
                  </svg>
                  {hooks.map((row) => (
                    <button
                      key={row.t}
                      type="button"
                      className={row.t === hook?.t ? "tl-hook on" : "tl-hook"}
                      style={{ left: `${(row.t / song.duration) * 100}%` }}
                      onClick={() => setHookAt(row.t)}
                      aria-label={`Hook at ${clock(row.t)}`}
                      title={`Hook at ${clock(row.t)}`}
                    />
                  ))}
                </div>
              </div>
              <i className="tl-now" style={{ left: pct(Math.min(now, length)) }} />
            </div>
            <p className="soft tl-key">
              <span><i className="key-shot" />shot</span>
              <span><i className="key-hook" />hook</span>
              {offset >= 0 ? `The reel starts ${clock(offset)} into the song.` : `The song comes in ${(-offset).toFixed(1)}s into the reel.`}
            </p>

            {hooks.length ? (
              <>
                <div className="music-row">
                  <span>Hook</span>
                  <div className="chips">
                    {hooks.map((row) => (
                      <button
                        key={row.t}
                        type="button"
                        className={row.t === hook?.t ? "on" : ""}
                        onClick={() => {
                          setHookAt(row.t);
                          // Keep it on the shot it was aimed at; with none, keep it where the last hook landed.
                          if (pinned) landOn(pinned.id, pinned.shot!, row);
                          else if (lands !== null) place(row.t - lands);
                        }}
                      >
                        {clock(row.t)}{row.strength === 1 ? " · strongest" : ""}
                      </button>
                    ))}
                  </div>
                </div>
                <div className="music-row">
                  <span>Lands on</span>
                  <div className="chips">
                    {shots.map((row) => (
                      <button key={row.id} type="button" className={row.id === pin ? "on" : ""} onClick={() => landOn(row.id, row.shot!)}>
                        {numberOf(row.id)}. {captionOf(row.id)}
                      </button>
                    ))}
                    <button type="button" onClick={() => { if (hook) { place(hook.t - now); setPin(""); } }}>
                      The playhead ({clock(now)})
                    </button>
                  </div>
                </div>
                {shots.length ? null : (
                  <p className="soft">These clips were cut by hand, so the shot is not marked. Pause the reel on the shot and choose the playhead.</p>
                )}
              </>
            ) : (
              <p className="soft">This song stays level all the way through, so it has no hook to land. Drag it to where you want it.</p>
            )}

            <div className="music-row">
              <span>Adjust</span>
              <div className="chips">
                {NUDGES.map((by) => (
                  // A song that comes later starts from an earlier place in the song.
                  <button key={by} type="button" onClick={() => place(offset - by)}>
                    {by < 0 ? `${-by}s earlier` : `${by}s later`}
                  </button>
                ))}
              </div>
              {inReel ? (
                <button type="button" className="link" onClick={() => playFrom(lands! - 3)}>Hear it land</button>
              ) : null}
            </div>
            {hook ? (
              <p className="soft">
                {inReel
                  ? `The hook at ${clock(hook.t)} lands ${clock(lands!)} into the reel${pinned && Math.abs(lands! - pinned.shot!) < 0.005 ? `, on the shot of ${captionOf(pinned.id)}` : pinned ? `, ${Math.abs(lands! - pinned.shot!).toFixed(1)}s ${lands! > pinned.shot! ? "after" : "before"} the shot of ${captionOf(pinned.id)}` : ""}.`
                  : `The hook at ${clock(hook.t)} falls outside the reel.`}
              </p>
            ) : null}

            <div className="music-row">
              <span>Music</span>
              <input type="range" min={0} max={1} step={0.05} value={volume} onChange={(e) => setVolume(Number(e.target.value))} aria-label="Music volume" />
              <small>{Math.round(volume * 100)}%</small>
            </div>
            <div className="music-row">
              <span>Match sound</span>
              <input type="range" min={0} max={1} step={0.05} value={matchVolume} onChange={(e) => setMatchVolume(Number(e.target.value))} aria-label="Match sound volume" />
              <small>{Math.round(matchVolume * 100)}%</small>
            </div>

            <div className="row" style={{ marginTop: 8 }}>
              <button
                type="button"
                className="btn"
                disabled={locked || done}
                onClick={() => onSave({ song: song.id, offset, volume, match_volume: matchVolume, pin })}
              >
                {busy === "Adding the music" ? (<><Spinner />Adding the music</>) : done ? "The music is in the reel" : saved ? "Update the reel's music" : "Put the music in the reel"}
              </button>
              {saved ? <button type="button" className="link" disabled={locked} onClick={onClear}>Take the music out</button> : null}
            </div>
          </div>
        </div>
      ) : null}
    </Panel>
  );
}
