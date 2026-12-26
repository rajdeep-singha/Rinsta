import { useMemo, useState } from "react";
import { Link, useParams } from "react-router-dom";
import * as api from "../api";
import MusicPanel from "../components/MusicPanel";
import ReelEditor from "../components/ReelEditor";
import SharePanel from "../components/SharePanel";
import { PageHeader, Panel, Spinner } from "../components/ui";
import { useMatch } from "../hooks/useMatch";

/** A match's built reel: watch it, edit it, put music under it, download it, make it public. */
export default function ReelPage() {
  const { id = "" } = useParams();
  const [error, setError] = useState("");
  const fail = useMemo(
    () => (err: unknown, fallback: string) => setError(err instanceof Error && err.message ? err.message : fallback),
    [],
  );
  const match = useMatch(id, fail);
  const { project, events } = match;
  const back = `/app/match/${id}`;

  if (!project) {
    return error ? <p className="note err" role="alert">{error}</p> : <p className="soft"><Spinner />Loading</p>;
  }

  return (
    <>
      <PageHeader
        title="The reel"
        description={project.title.split("|")[0].trim() || "Match"}
        action={<Link className="btn sm secondary" to={back}>Back to the moments</Link>}
      />
      {error ? <p className="note err" role="alert">{error}</p> : null}

      {project.merged ? (
        <Panel>
          <div className="row between">
            <div>
              <h2>Your reel</h2>
              <p className="soft" style={{ margin: "4px 0 0" }}>
                Vertical, with each moment's caption burned in{project.scored ? " and the music under it" : ""}. Edit it here, then rebuild.
              </p>
            </div>
            <a className="btn sm" href={api.mergeVideoUrl(id, match.reelStamp)} download="cricreel-reel.mp4">Download</a>
          </div>
          <div className="reel-desk">
            <video className="reel-out" key={match.reelStamp} src={api.mergeVideoUrl(id, match.reelStamp)} controls playsInline preload="metadata" />
            <ReelEditor
              project={project}
              events={events}
              busy={match.busy}
              stamp={match.reelStamp}
              ensureClip={match.ensureClip}
              onRebuild={match.rebuildReel}
            />
          </div>
        </Panel>
      ) : (
        <Panel>
          <div className="empty-state">
            <strong>No reel built yet</strong>
            <p>Tick the moments you want on the match page and press Build the reel.</p>
            <Link className="btn" to={back}>Choose the moments</Link>
          </div>
        </Panel>
      )}

      {project.merged && project.reel.length ? (
        <MusicPanel
          project={project}
          busy={match.busy}
          stamp={match.reelStamp}
          onSave={match.setMusic}
          onClear={match.clearMusic}
          fail={fail}
        />
      ) : project.merged ? (
        // A reel built before music existed has no record of where its shots are.
        <Panel>
          <h2>Music</h2>
          <p>This reel was built before music could be added. Build it once more and the songs appear here.</p>
          <div className="row" style={{ marginTop: 16 }}>
            <button type="button" className="btn" disabled={!!match.busy} onClick={() => match.rebuildReel(project.merge_ids, {})}>
              {match.busy === "Rebuilding the reel" ? (<><Spinner />Rebuilding</>) : "Rebuild the reel"}
            </button>
          </div>
        </Panel>
      ) : null}

      {project.status === "ready" && (project.share || project.merged) ? (
        <SharePanel project={project} busy={match.busy} onPublish={match.publish} onUnpublish={match.unpublish} />
      ) : null}
    </>
  );
}
