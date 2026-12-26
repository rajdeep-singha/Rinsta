import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import * as api from "../api";
import { Logo, Spinner } from "../components/ui";
import { useTheme } from "../hooks/useTheme";
import type { Share } from "../types";
import "../styles/app.css";

/** The public page of a match. No sign-in: the link is the key. */
export default function Watch() {
  const { id = "" } = useParams();
  useTheme();
  const [page, setPage] = useState<Share | null>(null);
  const [gone, setGone] = useState(false);

  useEffect(() => {
    api.getPublicPage(id).then(setPage).catch(() => setGone(true));
  }, [id]);

  const title = page?.title.split("|")[0].trim() || "Match";
  useEffect(() => {
    if (page) document.title = `${title} · Cricreel`;
  }, [page, title]);

  return (
    <div className="shell">
      <header className="shell-head">
        <div>
          <Link to="/" aria-label="Cricreel home"><Logo /></Link>
        </div>
      </header>
      <main className="shell-main">
        {gone ? (
          <div className="empty-state">
            <strong>This page is not public</strong>
            <p>The link may be wrong, or the match was made private again.</p>
          </div>
        ) : !page ? (
          <p className="soft"><Spinner />Loading</p>
        ) : (
          <>
            <div className="page-head">
              <div>
                <h1>{title}</h1>
                <p>{[page.user_name ? `Shared by ${page.user_name}` : "", "Every out, six and four, checked against the scorecard"].filter(Boolean).join(" · ")}</p>
              </div>
            </div>
            {page.reel ? (
              <section className="panel watch-reel">
                <video src={api.publicVideoUrl(id, "reel", false, page.updated_at)} controls playsInline preload="metadata" />
                <div>
                  <h2>The reel</h2>
                  <p>{page.clips.length ? `${page.clips.length} moments, in match order.` : "The match's best moments."}</p>
                  <a className="btn" style={{ marginTop: 16 }} href={api.publicVideoUrl(id, "reel", true)}>Download the reel</a>
                </div>
              </section>
            ) : null}
            {page.clips.length ? (
              <section className="panel">
                <h2>Moments</h2>
                <ul className="watch-clips">
                  {page.clips.map((clip) => (
                    <li key={clip.id}>
                      <video src={api.publicVideoUrl(id, clip.id, false, page.updated_at)} controls playsInline preload="metadata" />
                      <strong>{clip.caption || "Moment"}</strong>
                      <a className="link" href={api.publicVideoUrl(id, clip.id, true)}>Download</a>
                    </li>
                  ))}
                </ul>
              </section>
            ) : null}
          </>
        )}
      </main>
    </div>
  );
}
