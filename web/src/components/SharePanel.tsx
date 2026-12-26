import { useState } from "react";
import * as api from "../api";
import type { Project } from "../types";
import { Panel, Spinner } from "./ui";

/** The switch between a private match and one with a public page. */
export default function SharePanel({
  project,
  busy,
  onPublish,
  onUnpublish,
}: {
  project: Project;
  busy: string;
  onPublish: () => void;
  onUnpublish: () => void;
}) {
  const [copied, setCopied] = useState(false);
  const link = project.share ? api.shareLink(project.share) : "";
  const ready = project.merged || project.clips.some((clip) => clip.exported);

  async function copy() {
    try {
      await navigator.clipboard.writeText(link);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      setCopied(false);
    }
  }

  return (
    <Panel>
      <div className="share-head">
        <div>
          <h2>Public page</h2>
          <p>
            {project.share
              ? "Anyone with this link can watch and download the reel and its clips. They cannot see or change anything else."
              : "Private. Make it public to get a link anyone can open without signing in. It shows the reel and its clips, nothing else."}
          </p>
        </div>
        <span className={project.share ? "badge-pill" : "badge-pill muted"}>{project.share ? "Public" : "Private"}</span>
      </div>
      {project.share ? (
        <>
          <div className="share-link">
            <a href={link} target="_blank" rel="noreferrer">{link}</a>
            <button type="button" className="btn sm secondary" onClick={copy}>{copied ? "Copied" : "Copy link"}</button>
          </div>
          <div className="row" style={{ marginTop: 12 }}>
            <button type="button" className="btn sm secondary" disabled={!!busy} onClick={onPublish}>
              {busy === "Publishing" ? (<><Spinner />Updating</>) : "Update with the latest reel"}
            </button>
            <button type="button" className="link" disabled={!!busy} onClick={onUnpublish}>Make private</button>
            <span className="soft">The page stays up after the match is cleared out, until you make it private.</span>
          </div>
        </>
      ) : (
        <div className="row" style={{ marginTop: 16 }}>
          <button type="button" className="btn" disabled={!!busy || !ready} onClick={onPublish}>
            {busy === "Publishing" ? (<><Spinner />Publishing</>) : "Make public"}
          </button>
          {ready ? null : <span className="soft">Build the reel first.</span>}
        </div>
      )}
    </Panel>
  );
}
