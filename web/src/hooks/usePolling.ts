import { useEffect, useRef } from "react";

/** Call tick every `every` ms while `active` is true. The latest tick is always used. */
export function usePolling(active: boolean, every: number, tick: () => void) {
  const latest = useRef(tick);
  latest.current = tick;
  useEffect(() => {
    if (!active) return;
    const timer = window.setInterval(() => latest.current(), every);
    return () => window.clearInterval(timer);
  }, [active, every]);
}
