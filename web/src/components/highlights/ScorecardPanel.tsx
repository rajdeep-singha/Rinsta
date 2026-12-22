import { useState } from "react";

type ScorecardPanelProps = {
  line: string;
  busy: boolean;
  onAttach: (source: string | File) => void;
};

/** Shows the attached CricHeroes card and lets the user attach or replace it. */
export default function ScorecardPanel({ line, busy, onAttach }: ScorecardPanelProps) {
  const [link, setLink] = useState("");

  return (
    <div className="scorecard">
      <strong>CricHeroes scorecard</strong>
      {line ? (
        <p className="card-line">{line}</p>
      ) : (
        <p className="muted">
          None attached. The scan looks for the link under the video; attach one here if it is not there.
        </p>
      )}
      <form
        className="scorecard-form"
        onSubmit={(event) => {
          event.preventDefault();
          if (!link.trim()) return;
          onAttach(link.trim());
          setLink("");
        }}
      >
        <input
          type="url"
          placeholder="CricHeroes scorecard link"
          aria-label="CricHeroes scorecard link"
          value={link}
          onChange={(event) => setLink(event.target.value)}
        />
        <button type="submit" className="secondary" disabled={busy || !link.trim()}>
          {line ? "Replace" : "Attach"}
        </button>
        <label className="file-pick">
          Upload saved page
          <input
            type="file"
            accept=".html,.htm,text/html"
            hidden
            onChange={(event) => {
              const file = event.target.files?.[0];
              if (file) onAttach(file);
              event.target.value = "";
            }}
          />
        </label>
      </form>
    </div>
  );
}
