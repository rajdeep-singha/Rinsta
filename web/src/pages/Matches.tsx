import { useEffect, useState } from "react";
import { Link, useOutletContext } from "react-router-dom";
import * as api from "../api";
import { Chevron, PageHeader, Panel, Spinner } from "../components/ui";
import { isBad, STAGE_LABEL, stageOf } from "../lib/status";
import type { Project } from "../types";

function about(project: Project, admin: boolean): string {
  const parts = [project.scorecard ? "Scorecard attached" : "No scorecard"];
  if (admin && project.user_name) parts.unshift(project.user_name);
  if (project.clips.length) parts.push(`${project.clips.length} ${project.clips.length === 1 ? "clip" : "clips"}`);
  if (project.merged) parts.push("Reel built");
  return parts.join(" · ");
}

export default function Matches() {
  const { admin } = useOutletContext<{ email: string; admin: boolean }>();
  const [projects, setProjects] = useState<Project[] | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    api.listProjects().then(setProjects).catch((err: Error) => {
      setProjects([]);
      setError(err.message || "Could not load the matches.");
    });
  }, []);

  return (
    <>
      <PageHeader
        title={admin ? "All matches" : "Your matches"}
        description={admin ? "Every match anyone on the team has opened, with who opened it." : "Every match you have opened, with its moments and reel."}
        action={<Link to="/app" className="btn sm">New match</Link>}
      />
      {error ? <p className="note err" role="alert">{error}</p> : null}
      <Panel>
        {!projects ? (
          <p className="soft"><Spinner />Loading</p>
        ) : !projects.length ? (
          <div className="empty-state">
            <strong>Nothing here yet</strong>
            <p>A match shows up here once you open one.</p>
            <Link to="/app" className="btn sm">New match</Link>
          </div>
        ) : (
          <ul className="rows">
            {projects.map((project) => {
              const stage = stageOf(project);
              return (
                <li key={project.id}>
                  <Link to={`/app/match/${project.id}`} className="rowlink">
                    <div className="grow">
                      <strong>{project.title}</strong>
                      <small>{about(project, admin)}</small>
                    </div>
                    <span className={isBad(stage) ? "badge-pill err" : "badge-pill"}>{STAGE_LABEL[stage]}</span>
                    <Chevron />
                  </Link>
                </li>
              );
            })}
          </ul>
        )}
      </Panel>
    </>
  );
}
