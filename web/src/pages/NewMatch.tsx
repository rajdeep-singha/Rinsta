import { useRef, useState, type FormEvent } from "react";
import { useNavigate } from "react-router-dom";
import * as api from "../api";
import { Field, PageHeader, Panel, Spinner } from "../components/ui";

/** The first page: a match link and its scorecard go in, the moments come out. */
export default function NewMatch() {
  const navigate = useNavigate();
  const fileRef = useRef<HTMLInputElement>(null);
  const [link, setLink] = useState("");
  const [card, setCard] = useState("");
  const [page, setPage] = useState<File | null>(null);
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");

  async function start(event: FormEvent) {
    event.preventDefault();
    if (!link.trim() || busy) return;
    setError("");
    setBusy("Opening the match");
    try {
      const project = await api.createFromUrl(link.trim());
      let warn = "";
      if (page || card.trim()) {
        setBusy("Reading the scorecard");
        try {
          if (page) await api.scorecardFromFile(project.id, page);
          else await api.scorecardFromLink(project.id, card.trim());
        } catch (err) {
          warn = err instanceof Error ? err.message : "Could not read that scorecard.";
        }
      }
      navigate(`/app/match/${project.id}?scan=1`, { state: { warn } });
    } catch (err) {
      setError(err instanceof Error && err.message ? err.message : "Could not open that link.");
      setBusy("");
    }
  }

  return (
    <>
      <PageHeader
        title="New match"
        description="Paste the YouTube link of a match scored on CricHeroes. Every out, six and four is found and checked against the scorecard, then you pick the ones for the reel."
      />
      <Panel>
        <form className="stack" onSubmit={start}>
          <Field
            label="YouTube link"
            type="url"
            required
            autoFocus
            placeholder="https://www.youtube.com/watch?v=…"
            value={link}
            onChange={(e) => setLink(e.target.value)}
          />
          <Field
            label="CricHeroes scorecard link (optional)"
            type="url"
            placeholder="Left empty, the link under the video is used"
            value={card}
            disabled={!!page}
            onChange={(e) => setCard(e.target.value)}
          />
          <div className="row">
            <button type="button" className="link" onClick={() => fileRef.current?.click()}>
              {page ? `Scorecard page: ${page.name}` : "Or upload a saved scorecard page"}
            </button>
            {page ? (
              <button type="button" className="link" onClick={() => setPage(null)}>
                Remove
              </button>
            ) : null}
            <input ref={fileRef} type="file" accept=".html,.htm,text/html" hidden onChange={(e) => setPage(e.target.files?.[0] ?? null)} />
          </div>
          {error ? <p className="note err" role="alert">{error}</p> : null}
          <div className="row">
            <button type="submit" className="btn" disabled={!!busy || !link.trim()}>
              {busy ? (<><Spinner />{busy}</>) : "Find the moments"}
            </button>
            <span className="soft">The match downloads first, then the scan takes about five minutes.</span>
          </div>
        </form>
      </Panel>
    </>
  );
}
