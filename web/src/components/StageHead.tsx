import type { DeskTab, Project } from "../types";

const TABS: { id: DeskTab; label: string; blurb: string }[] = [
  { id: "cut", label: "Cut clips", blurb: "Play the video, set a start and end, then add a clip." },
  {
    id: "highlights",
    label: "Highlights",
    blurb: "Scan the whole match for outs, sixes and fours, ranked S, A and B, then accept the ones you want.",
  },
  { id: "merge", label: "Merge", blurb: "Add the edited clips, put them in any order, then merge them into one video." },
];

type StageHeadProps = {
  project: Project | null;
  projects: Project[];
  tab: DeskTab;
  onTab: (tab: DeskTab) => void;
  onProject: (id: string) => void;
};

export default function StageHead({ project, projects, tab, onTab, onProject }: StageHeadProps) {
  const blurb = project
    ? TABS.find((row) => row.id === tab)?.blurb
    : "Upload a file or open a YouTube link. Then mark the moment you want to post.";

  return (
    <div className="stage-head">
      <div>
        <h1>{project ? project.title : "Start with a video"}</h1>
        <p>{blurb}</p>
      </div>
      <div className="stage-tools">
        {project ? (
          <div className="desk-tabs" role="tablist" aria-label="Desk">
            {TABS.map((row) => (
              <button
                key={row.id}
                type="button"
                role="tab"
                aria-selected={tab === row.id}
                className={tab === row.id ? "chip active" : "chip"}
                onClick={() => onTab(row.id)}
              >
                {row.label}
              </button>
            ))}
          </div>
        ) : null}
        {projects.length ? (
          <label className="project-pick">
            Project
            <select value={project?.id ?? ""} onChange={(event) => onProject(event.target.value)}>
              <option value="" disabled>
                Choose a project
              </option>
              {projects.map((row) => (
                <option key={row.id} value={row.id}>
                  {row.title}
                </option>
              ))}
            </select>
          </label>
        ) : null}
      </div>
    </div>
  );
}
