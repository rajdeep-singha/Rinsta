import { useCallback, useEffect, useState } from "react";

export type Toast = { text: string; bad?: boolean } | null;

/** A short message that clears itself. Errors stay a little longer. */
export function useToast() {
  const [toast, setToast] = useState<Toast>(null);
  useEffect(() => {
    if (!toast) return;
    const timer = window.setTimeout(() => setToast(null), toast.bad ? 4200 : 1800);
    return () => window.clearTimeout(timer);
  }, [toast]);
  const say = useCallback((text: string) => setToast({ text }), []);
  const fail = useCallback(
    (err: unknown, fallback: string) =>
      setToast({ text: err instanceof Error && err.message ? err.message : fallback, bad: true }),
    [],
  );
  return { toast, say, fail };
}
