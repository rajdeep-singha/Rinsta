import type { Coverage, HighlightEvent, Project, Tier } from "../../types";
import CoverageReport from "./CoverageReport";
import EventRow from "./EventRow";
import ScorecardPanel from "./ScorecardPanel";

const TIERS: { id: Tier; blurb: string }[] = [
  { id: "S", blurb: "The best — wickets and the big moments" },
  { id: "A", blurb: "Strong — sixes and sharp strikes" },
  { id: "B", blurb: "The rest — fours and smaller plays" },
];

type HighlightsProps = {
  project: Project;
  busy: boolean;
  events: HighlightEvent[];
  coverage: Coverage[];
  onScorecard: (source: string | File) => void;
  onDetect: () => void;
  onJump: (start: number) => void;
  onAccept: (eventId: string) => void;
};

export default function Highlights(props: HighlightsProps) {
  const { project, busy, events, coverage } = props;
  const running = project.highlights_status === "running";
  const percent = Math.round((project.highlights_progress || 0) * 100);

  return (
    <section className="highlights fade-in">
      <div className="highlights-head">
        <div>
          <h2>Auto-detect highlights</h2>
          <p>
            Read the whole match and find every out, six and four, checked against the scorecard and ranked S, A
            and B. Accept a clip to drop it on the Cut desk, ready to edit.
          </p>
        </div>
        <button type="button" onClick={props.onDetect} disabled={busy || running}>
          {running ? "Reading the match…" : events.length ? "Scan again" : "Auto-detect"}
        </button>
      </div>

      <ScorecardPanel line={project.scorecard} busy={busy} onAttach={props.onScorecard} />

      {project.highlights_status === "failed" ? (
        <p className="banner error">{project.highlights_error || "Could not read the match."}</p>
      ) : null}
      {running ? (
        <div className="scan-progress" role="status">
          <div className="meter" aria-hidden="true">
            <span style={{ width: `${percent}%` }} />
          </div>
          <p className="muted">Reading the score bar across the match: {percent}%. The tiers appear here when it is done.</p>
        </div>
      ) : null}

      {!events.length && !running ? <p className="muted">No highlights yet. Run a scan to find them.</p> : null}
      {events.length && !coverage.length && !running ? (
        <p className="banner">
          No scorecard was used, so these come from the score bar alone and cannot be checked against the match.
        </p>
      ) : null}
      {coverage.length && !running ? <CoverageReport coverage={coverage} /> : null}

      {events.length ? (
        <div className="tiers">
          {TIERS.map((tier) => {
            const rows = events.filter((event) => event.tier === tier.id);
            return (
              <div key={tier.id} className={`tier tier-${tier.id}`}>
                <div className="tier-head">
                  <span className={`badge tier-${tier.id}`}>{tier.id}</span>
                  <strong>{rows.length}</strong>
                  <em>{tier.blurb}</em>
                </div>
                {!rows.length ? (
                  <p className="muted">Nothing in this tier.</p>
                ) : (
                  <ul>
                    {rows.map((event) => (
                      <EventRow key={event.id} event={event} busy={busy} onJump={props.onJump} onAccept={props.onAccept} />
                    ))}
                  </ul>
                )}
              </div>
            );
          })}
        </div>
      ) : null}
    </section>
  );
}
