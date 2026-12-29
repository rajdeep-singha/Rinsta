import { useState } from "react";
import { Link } from "react-router-dom";
import GalleryStage from "../components/GalleryStage";
import Chrome from "../components/lab/Chrome";
import Overlay from "../components/lab/Overlay";
import { useToast } from "../hooks/useToast";
import "../styles/lab.css";

const SHOTS = Array.from({ length: 8 }, (_, i) => {
  const n = String(i + 1).padStart(2, "0");
  return { id: n, label: `SHOT ${n}`, title: `BATTING SHOT ${n}`, video: `/reel/cricket-${n}-shot.mp4` };
});

/** The front door: a strip of sample reels behind glass, and one way in. */
export default function Landing() {
  const { toast, say } = useToast();
  const [index, setIndex] = useState(0);
  const [grid, setGrid] = useState(false);
  const [open, setOpen] = useState(-1);
  const shot = SHOTS[open];

  return (
    <GalleryStage items={SHOTS} grid={grid} index={index} onCenter={setIndex} onOpen={setOpen}>
      <Chrome
        nav={[
          { label: "Rinsta", onClick: () => say("Match link in · reel out") },
          { label: grid ? "Strip" : "List/Grid", onClick: () => setGrid((on) => !on) },
          { label: "How", onClick: () => say("Scorecard says what · score bar says when") },
          { label: "Launch app", to: "/app", mint: true },
        ]}
        foot={["Every out, six and four", "Rinsta", "©2026"]}
      />
      <div className={grid ? "lab-action hidden" : "lab-action"}>
        <Link to="/app" className="lab-btn">
          Launch app
        </Link>
      </div>
      <div className="lab-list" aria-hidden="true">
        <span className="on lab-hide-m">Scroll</span>
        <span className="lab-hide-m">Drag</span>
        <span className="lab-hide-m">← →</span>
        <span className="lab-hide-m">Click a card</span>
        <span className="on lab-only-m">Swipe</span>
        <span className="lab-only-m">Tap a card</span>
      </div>

      {shot ? (
        <Overlay onClose={() => setOpen(-1)}>
          <div className="lab-media tall">
            <video src={shot.video} autoPlay muted loop playsInline />
          </div>
          <div className="lab-copy">
            <p className="eyebrow">Sample {shot.id}</p>
            <h2>{shot.title}</h2>
            <p>
              Paste a YouTube link of a match scored on CricHeroes. Rinsta reads the score bar, checks every out,
              six and four against the scorecard, and cuts the ones you tick into a vertical reel.
            </p>
            <div className="lab-row">
              <Link to="/app" className="lab-btn">
                Launch app
              </Link>
            </div>
          </div>
        </Overlay>
      ) : null}
      {toast ? <div className="lab-toast" role="status">{toast.text}</div> : null}
    </GalleryStage>
  );
}
