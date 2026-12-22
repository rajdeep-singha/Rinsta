import { useEffect, useRef, type ReactNode } from "react";
import { Gallery, type GalleryItem } from "../lib/gallery/engine";

type GalleryStageProps = {
  items: GalleryItem[];
  grid: boolean;
  /** Shown in place of the centre card's title, for a status such as READING 42%. */
  status?: string;
  /** Position in the strip, for the tick on the rule. */
  index: number;
  onCenter: (index: number) => void;
  onOpen: (index: number) => void;
  children?: ReactNode;
};

/** The full-screen strip, its labels, the big title and the rule under it. */
export default function GalleryStage({ items, grid, status, index, onCenter, onOpen, children }: GalleryStageProps) {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const labelsRef = useRef<HTMLDivElement>(null);
  const titleRef = useRef<HTMLDivElement>(null);
  const engine = useRef<Gallery | null>(null);
  const hooks = useRef({ onCenter, onOpen });
  hooks.current = { onCenter, onOpen };

  useEffect(() => {
    if (!canvasRef.current || !labelsRef.current) return;
    const gallery = new Gallery(canvasRef.current, labelsRef.current, titleRef.current, {
      onCenter: (i) => hooks.current.onCenter(i),
      onOpen: (i) => hooks.current.onOpen(i),
    });
    engine.current = gallery;
    return () => {
      gallery.destroy();
      engine.current = null;
    };
  }, []);

  // Rebuild the strip only when the set of cards really changes.
  const key = items.map((item) => `${item.id}|${item.image ?? ""}`).join(",");
  useEffect(() => {
    engine.current?.setItems(items);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key]);

  useEffect(() => engine.current?.setGrid(grid), [grid]);

  const longest = Math.max(8, ...items.map((item) => item.title.length), (status ?? "").length);
  const size = Math.min(4.5, 66 / (longest * 0.62));
  const tick = items.length > 1 ? (index / (items.length - 1)) * 100 : 0;

  return (
    <div className="lab">
      <canvas ref={canvasRef} className="lab-canvas" />
      <div ref={labelsRef} className="lab-labels" aria-hidden="true" />
      <div className={grid ? "lab-title hidden" : "lab-title"} style={{ fontSize: `${size}vw` }}>
        <div ref={titleRef} style={{ display: status ? "none" : undefined }} />
        {status ? <div>{status}</div> : null}
      </div>
      <div className={grid || items.length < 2 ? "lab-rule hidden" : "lab-rule"}>
        <i style={{ left: `${tick}%` }} />
      </div>
      {children}
    </div>
  );
}
