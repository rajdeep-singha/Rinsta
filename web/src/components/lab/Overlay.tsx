import { useEffect, useMemo, type ReactNode } from "react";

type OverlayProps = { single?: boolean; onClose: () => void; children: ReactNode };

/** A full-screen sheet that opens from the middle. Esc closes it. */
export default function Overlay({ single, onClose, children }: OverlayProps) {
  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  return (
    <div className={single ? "lab-over single" : "lab-over"} role="dialog" aria-modal="true">
      <button type="button" className="lab-link lab-close" onClick={onClose}>
        Close
      </button>
      {children}
    </div>
  );
}

/** The 5 by 7 dark blocks that fall away at random to uncover what is under them. */
export function Blocks() {
  const delays = useMemo(() => Array.from({ length: 35 }, () => 300 + Math.random() * 700), []);
  return (
    <div className="lab-blocks" aria-hidden="true">
      {delays.map((delay, i) => (
        <i key={i} style={{ animationDelay: `${delay}ms` }} />
      ))}
    </div>
  );
}
