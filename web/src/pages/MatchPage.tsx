import { useEffect, useMemo, useRef, useState } from "react";
import { useLocation, useNavigate, useParams, useSearchParams } from "react-router-dom";
import * as api from "../api";
import SharePanel from "../components/SharePanel";
import { Field, PageHeader, Panel, Progress, Spinner } from "../components/ui";
import { useMatch } from "../hooks/useMatch";
import { isBad, STAGE_LABEL, stageOf } from "../lib/status";
import { KIND } from "../lib/text";
import { clockShort } from "../lib/time";
import type { HighlightEvent } from "../types";

const FILTERS = [
  { id: "all", label: "All" },
  { id: "S", label: "Top tier" },
  { id: "wicket", label: "Outs" },
  { id: "six", label: "Sixes" },
  { id: "four", label: "Fours" },
] as const;
type Filter = (typeof FILTERS)[number]["id"];

const DOUBT: Record<string, string> = { window: "time approximate", unsure: "check this one" };

/** Plays one stretch of the match on a loop. */
function Preview({ src, start, end }: { src: string; start: number; end: number }) {
  const ref = useRef<HTMLVideoElement>(null);
  useEffect(() => {
    const video = ref.current;
    if (!video) return;
    const seek = () => {
      video.currentTime = start;
      video.play().catch(() => undefined);
    };
    if (video.readyState >= 1) seek();
    else video.addEventListener("loadedmetadata", seek, { once: true });
  }, [start, src]);
  return (
    <video
      ref={ref}
      src={src}
      controls
      muted
      playsInline
      preload="metadata"
      onTimeUpdate={(e) => {
        if (e.currentTarget.currentTime >= end) e.currentTarget.currentTime = start;
      }}
    />
  );
}

export default function MatchPage() {
  const { id = "" } = useParams();
  const navigate = useNavigate();
  const location = useLocation();
  const [params, setParams] = useSearchParams();
  const [error, setError] = useState<string>((location.state as { warn?: string } | null)?.warn ?? "");
  const fail = useMemo(
    () => (err: unknown, fallback: string) => setError(err instanceof Error && err.message ? err.message : fallback),
    [],
  );
  const match = useMatch(id, fail);
  const { project, events, coverage } = match;
  const [filter, setFilter] = useState<Filter>("all");
  const [keep, setKeep] = useState<Set<string>>(new Set());
  const [open, setOpen] = useState("");
  const [link, setLink] = useState("");
  const [cardOpen, setCardOpen] = useState(false);

  // A fresh set of moments starts with the top tier ticked.
  const eventKey = events.map((e) => e.id).join(",");
  useEffect(() => {
    setKeep(new Set(events.filter((e) => e.tier === "S").map((e) => e.id)));
    setOpen("");
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [eventKey]);

  // Coming from New match, the scan starts by itself as soon as the video is here.
  const stage = project ? stageOf(project) : null;
  useEffect(() => {
    if (params.get("scan") !== "1" || !project || project.status !== "ready") return;
    setParams({}, { replace: true });
    if (stage === "new") match.scan();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [params, project?.status, stage]);

  const shown = useMemo(
    () =>
      events
        .filter((e) => filter === "all" || (filter === "S" ? e.tier === "S" : e.kind === filter))
        .sort((a, b) => a.t - b.t),
    [events, filter],
  );
  const chosen = events.filter((e) => keep.has(e.id));
  const seconds = chosen.reduce((sum, e) => sum + (e.end - e.start), 0);
  const missing = coverage.flatMap((row) => row.missing);
  const busy = !!match.busy;

  const toggle = (eventId: string) =>
    setKeep((current) => {
      const next = new Set(current);
      if (next.has(eventId)) next.delete(eventId);
      else next.add(eventId);
      return next;
    });
  const setShown = (on: boolean) =>
    setKeep((current) => {
      const next = new Set(current);
      shown.forEach((e) => (on ? next.add(e.id) : next.delete(e.id)));
      return next;
    });

  async function edit(event: HighlightEvent) {
    const clip = await match.ensureClip(event);
    if (clip) navigate(`/app/desk?project=${id}&clip=${clip.id}`);
  }

  if (!project) {
    return error ? <p className="note err" role="alert">{error}</p> : <p className="soft"><Spinner />Loading</p>;
  }

  return (
    <>
      <PageHeader
        title={project.title.split("|")[0].trim() || "Match"}
        description={project.scorecard || "No scorecard attached yet."}
        action={stage ? <span className={isBad(stage) ? "badge-pill err" : "badge-pill"}>{STAGE_LABEL[stage]}</span> : null}
      />
      {error ? <p className="note err" role="alert">{error}</p> : null}

      {stage === "downloading" ? (
        <Panel><p className="soft" style={{ margin: 0 }}><Spinner />Downloading the match. The scan starts when it is here.</p></Panel>
      ) : stage === "failed" ? (
        <Panel><p className="note err">{project.error || "That video could not be downloaded."}</p></Panel>
      ) : stage === "scanning" ? (
        <Panel>
          <Progress
            value={project.highlights_progress || 0}
            label={`Reading the score bar on every second of the match: ${Math.round((project.highlights_progress || 0) * 100)}%`}
          />
        </Panel>
      ) : null}

      <Panel>
        <div className="row between">
          <h2>Scorecard</h2>
          <button type="button" className="link" onClick={() => setCardOpen((on) => !on)}>
            {project.scorecard ? "Change" : "Attach"}
          </button>
        </div>
        {coverage.length ? (
          <div className="tallies" style={{ marginTop: 12 }}>
            {coverage.map((row) => (
              <div key={row.innings}>
                <strong>{row.team.replace(/_/g, " ")}</strong>
                <span className={row.wickets.found < row.wickets.card ? "bad" : ""}>Wickets {row.wickets.found}/{row.wickets.card}</span>
                <span className={row.sixes.found < row.sixes.card ? "bad" : ""}>Sixes {row.sixes.found}/{row.sixes.card}</span>
                <span className={row.fours.found < row.fours.card ? "bad" : ""}>Fours {row.fours.found}/{row.fours.card}</span>
              </div>
            ))}
            <p className={missing.length ? "soft bad" : "soft"} style={{ margin: 0 }}>
              {missing.length ? `Not found: ${missing.join("; ")}` : "Everything on the card was found in the video."}
            </p>
          </div>
        ) : (
          <p>{project.scorecard ? "Attached. The counts appear here after the scan." : "Without one, moments come from the score bar alone and cannot be checked."}</p>
        )}
        {cardOpen ? (
          <form
            className="stack"
            style={{ marginTop: 16 }}
            onSubmit={(e) => {
              e.preventDefault();
              if (link.trim()) match.attachScorecard(link.trim()).then(() => { setLink(""); setCardOpen(false); });
            }}
          >
            <Field label="CricHeroes scorecard link" type="url" value={link} onChange={(e) => setLink(e.target.value)} placeholder="https://cricheroes.com/scorecard/…" />
            <div className="row">
              <button type="submit" className="btn sm" disabled={busy || !link.trim()}>Attach</button>
              <label className="link">
                Upload a saved page
                <input
                  type="file"
                  accept=".html,.htm,text/html"
                  hidden
                  onChange={(e) => {
                    const file = e.target.files?.[0];
                    if (file) match.attachScorecard(file).then(() => setCardOpen(false));
                    e.target.value = "";
                  }}
                />
              </label>
            </div>
          </form>
        ) : null}
      </Panel>

      {stage === "new" || stage === "scan_failed" || (stage === "ready" && !events.length) ? (
        <Panel>
          <h2>Find the moments</h2>
          <p>
            {stage === "scan_failed"
              ? project.highlights_error || "Could not read the match."
              : stage === "ready"
                ? "The scan found nothing. Check that the video shows the CricHeroes score bar."
                : "Reads the score bar across the whole match. It takes about five minutes."}
          </p>
          <div className="row" style={{ marginTop: 16 }}>
            <button type="button" className="btn" onClick={match.scan} disabled={busy}>
              {stage === "new" ? "Find the moments" : "Scan again"}
            </button>
          </div>
        </Panel>
      ) : null}

      {events.length ? (
        <Panel>
          <div className="row between">
            <div>
              <h2>Moments</h2>
              <p className="soft" style={{ margin: "4px 0 0" }}>
                Tick the ones you want in the reel. The top tier starts ticked.
              </p>
            </div>
            <button type="button" className="link" onClick={match.scan} disabled={busy || stage === "scanning"}>Scan again</button>
          </div>
          <div className="row between" style={{ margin: "16px 0" }}>
            <div className="chips" role="group" aria-label="Show">
              {FILTERS.map((row) => (
                <button key={row.id} type="button" className={filter === row.id ? "on" : ""} aria-pressed={filter === row.id} onClick={() => setFilter(row.id)}>
                  {row.label}
                </button>
              ))}
            </div>
            <div className="row">
              <button type="button" className="link" onClick={() => setShown(true)}>Tick these {shown.length}</button>
              <button type="button" className="link" onClick={() => setShown(false)}>Untick</button>
            </div>
          </div>
          <ul className="picks">
            {shown.map((event) => {
              const on = keep.has(event.id);
              return (
                <li key={event.id} className={on ? "pick on" : "pick"}>
                  <div className="pick-main">
                    <input type="checkbox" checked={on} onChange={() => toggle(event.id)} aria-label={`Keep ${event.caption}`} />
                    <img src={api.frameUrl(id, event.start + 4.5)} alt="" loading="lazy" />
                    <div className="pick-text" onClick={() => toggle(event.id)}>
                      <strong>{event.caption}</strong>
                      <small>
                        Over {event.over || "—"} · {clockShort(event.start)} · {(event.end - event.start).toFixed(0)}s
                        {DOUBT[event.confidence] ? <span className="bad"> · {DOUBT[event.confidence]}</span> : null}
                      </small>
                    </div>
                    <div className="pick-tools">
                      <span className={event.kind === "wicket" ? "badge-pill out" : "badge-pill"}>{KIND[event.kind] ?? event.kind}</span>
                      <span className="badge-pill plain">Tier {event.tier}</span>
                      <button type="button" className="link" onClick={() => setOpen(open === event.id ? "" : event.id)}>
                        {open === event.id ? "Hide" : "Preview"}
                      </button>
                      <button type="button" className="link" onClick={() => edit(event)} disabled={busy}>Edit</button>
                    </div>
                  </div>
                  {open === event.id ? <Preview src={api.videoUrl(id)} start={event.start} end={event.end} /> : null}
                </li>
              );
            })}
          </ul>
        </Panel>
      ) : null}

      {events.length ? (
        <div className="build-bar">
          <span className="soft">
            <strong style={{ color: "var(--ink)" }}>{chosen.length} moments</strong> · about {Math.round(seconds)}s, in match order
          </span>
          <div className="row">
            {project.merged ? (
              <a className="btn secondary" href={api.mergeVideoUrl(id, match.reelStamp || 1)} download="cricreel-reel.mp4">Download last reel</a>
            ) : null}
            <button type="button" className="btn" disabled={busy || chosen.length < 2} onClick={() => match.buildReel(chosen)}>
              {match.busy === "Building the reel" ? (<><Spinner />Building the reel</>) : "Build the reel"}
            </button>
          </div>
        </div>
      ) : null}

      {project.merged && match.reelStamp ? (
        <Panel>
          <h2>Your reel</h2>
          <p>Vertical, with each moment's caption burned in. It has downloaded; this is a preview.</p>
          <video className="reel-out" style={{ marginTop: 16 }} src={api.mergeVideoUrl(id, match.reelStamp)} controls playsInline />
        </Panel>
      ) : null}

      {project.status === "ready" && (project.share || project.merged) ? (
        <SharePanel project={project} busy={match.busy} onPublish={match.publish} onUnpublish={match.unpublish} />
      ) : null}
    </>
  );
}
