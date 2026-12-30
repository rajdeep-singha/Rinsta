import { useEffect, useRef } from "react";
import { Link } from "react-router-dom";
import { enter, runStrip } from "../components/landing/strip";
import { useTheme } from "../hooks/useTheme";
import "../styles/landing.css";

// Shots from a real match, cut the way a reel's clips are: close on the batter, with 4, 6 or OUT on them.
// To change them, put other files in web/public/reel under these names.
const SHOTS = Array.from({ length: 10 }, (_, i) => {
  const n = String(i + 1).padStart(2, "0");
  return { src: `/reel/shot-${n}.mp4`, poster: `/reel/shot-${n}.jpg` };
});

const WAYS = [
  {
    title: "Every moment is found",
    body: "The score bar is read on every second of the match, and each out, six and four is checked against the CricHeroes scorecard.",
    points: ["A YouTube link is all it needs", "What the card has and the video does not is named", "Each ball is looked at before its clip is cut"],
  },
  {
    title: "A player's reel",
    body: "Choose a player, then their batting, their bowling, their fielding or all of it. Their clips are cut tall, joined and given a song.",
    points: ["Cut round the stumps, so the batter is in the frame", "4, 6 or OUT on each clip", "30, 60 or 90 seconds, or every moment"],
  },
  {
    title: "Cut the way you say",
    body: "Type how you want it in your own words. The plan is read back to you, and nothing is cut until you say so.",
    points: ["“Only his wickets, the best first”", "“Make it a crazy edit”", "“Fix the clips, the run-up is too long”"],
  },
];

const GETS = [
  { name: "Plain", detail: "The cricket, tall, with 4, 6 or OUT coming on as the ball is played." },
  { name: "Crazy", detail: "An opening card, short clips, a flash and SIX! on each ball, and the best four again at the end." },
  { name: "Music", detail: "Pick a song. Its hook is put on a shot, and you move it until it lands right." },
  { name: "A public page", detail: "One link anyone can open on a phone, to watch and download the reel and its clips." },
];

const STEPS = [
  { n: "1", title: "Paste the match", body: "The YouTube link of a match scored on CricHeroes. Reading it takes about five minutes." },
  { n: "2", title: "Pick a player, or tick moments", body: "Make one player's reel in one go, or tick the moments you want and build your own." },
  { n: "3", title: "Edit, then download", body: "Move the clips, start or end one earlier or later, put the song under it, then download." },
];

/** The front door: what Rinsta does, a strip of shots it cut, and one way in. */
export default function Landing() {
  const { dark, toggle } = useTheme();
  const rootRef = useRef<HTMLDivElement>(null);
  const stageRef = useRef<HTMLDivElement>(null);
  const hitRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const root = rootRef.current;
    const stage = stageRef.current;
    const hit = hitRef.current;
    if (!root || !stage || !hit) return;
    const stop = runStrip(stage, hit, SHOTS);
    enter(root);
    return stop;
  }, []);

  return (
    <div className="lp">
      <div className="lp-hero" ref={rootRef}>
        <div className="lp-frame">
          <header className="lp-bar">
            <Link to="/" className="lp-logo">
              <img src="/logo.png" alt="" />
              Rinsta
            </Link>
            <nav className="lp-nav">
              <a href="#how">How it works</a>
              <a href="#gets">What you get</a>
            </nav>
            <button type="button" className="lp-mode" onClick={toggle} aria-pressed={dark} aria-label={dark ? "Switch to light mode" : "Switch to dark mode"}>
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                {dark ? (
                  <>
                    <circle cx="12" cy="12" r="4" />
                    <path d="M12 3v1.5M12 19.5V21M3 12h1.5M19.5 12H21M5.6 5.6l1.1 1.1M17.3 17.3l1.1 1.1M18.4 5.6l-1.1 1.1M6.7 17.3l-1.1 1.1" />
                  </>
                ) : (
                  <path d="M21 14.5A8.5 8.5 0 0 1 9.5 3 7 7 0 1 0 21 14.5z" />
                )}
              </svg>
            </button>
            <Link to="/app" className="lp-go">Launch app</Link>
          </header>

          <p className="lp-badge">Cricket matches scored on CricHeroes</p>
          <h1 className="lp-headline">
            <span className="lp-line"><span className="lp-line-a">Every six, four and wicket</span></span>
            <span className="lp-line"><span className="lp-line-b">Cut into a reel you can post</span></span>
          </h1>
          <p className="lp-sub">
            Paste the YouTube link of a match. Every moment is found and checked against the scorecard, and a player's best is cut into one
            tall reel with a song under it.
          </p>

          <p className="lp-note lp-note-a">4, 6<br />or OUT</p>
          <svg className="lp-doodles" viewBox="0 0 1440 1080" aria-hidden="true">
            <path className="lp-draw" pathLength={1} d="M248 360 L270 396 M276 352 L298 388" />
            <path className="lp-draw" pathLength={1} d="M1252 436 C 1348 500, 1316 558, 1136 608" />
            <path className="lp-draw" pathLength={1} d="M1122 598 L1136 608 L1118 616" />
            <path className="lp-draw" pathLength={1} d="M600 978 C 632 956, 646 942, 668 930" />
            <path className="lp-draw" pathLength={1} d="M654 922 L668 930 L654 940" />
          </svg>

          <div className="lp-stage" ref={stageRef}>
            <div className="lp-hit" ref={hitRef} />
          </div>

          <p className="lp-note lp-note-b">Just a link</p>
          <div className="lp-cta-slot">
            <div className="lp-cta">
              <Link to="/app">Launch app</Link>
            </div>
          </div>
        </div>
      </div>

      <section id="how" className="lp-section">
        <div className="lp-head">
          <p className="lp-eyebrow">How it works</p>
          <h2>One match in, a reel out</h2>
          <p>The scorecard says what happened. The score bar on the video says when.</p>
        </div>
        <div className="lp-grid three">
          {WAYS.map((way) => (
            <article key={way.title} className="lp-box">
              <h3>{way.title}</h3>
              <p>{way.body}</p>
              <ul>
                {way.points.map((point) => (
                  <li key={point}><span aria-hidden="true">→</span><span>{point}</span></li>
                ))}
              </ul>
            </article>
          ))}
        </div>
      </section>

      <section id="gets" className="lp-section tight">
        <div className="lp-head">
          <p className="lp-eyebrow">What you get</p>
          <h2>Two ways to cut it</h2>
          <p>Plain keeps to the cricket. Crazy is cut for someone scrolling.</p>
        </div>
        <div className="lp-grid two">
          {GETS.map((row, index) => (
            <article key={row.name} className="lp-box lp-row">
              <span className="lp-num">{index + 1}</span>
              <div>
                <h3>{row.name}</h3>
                <p>{row.detail}</p>
              </div>
            </article>
          ))}
        </div>
      </section>

      <section className="lp-section tight">
        <div className="lp-steps">
          <p className="lp-eyebrow">On the match page</p>
          <h2>You choose what goes in</h2>
          <div className="lp-grid three">
            {STEPS.map((step) => (
              <article key={step.n} className="lp-step">
                <span className="lp-num">{step.n}</span>
                <h3>{step.title}</h3>
                <p>{step.body}</p>
              </article>
            ))}
          </div>
          <p className="lp-aside">A reel carries on being made if you close the page, and opens when it is ready. It ends on the Rinsta card.</p>
        </div>
      </section>

      <section className="lp-section tight last">
        <div className="lp-close">
          <h2>Open Rinsta</h2>
          <p>Paste a match link, pick a player, and download the reel when it is cut.</p>
          <Link to="/app">Launch app</Link>
        </div>
      </section>

      <footer className="lp-foot">
        <div>
          <span>Every out, six and four from a cricket match, cut into a reel.</span>
          <span>© 2026 Rinsta</span>
        </div>
      </footer>
    </div>
  );
}
