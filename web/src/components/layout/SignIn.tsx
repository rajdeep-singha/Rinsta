import { useEffect, useRef, useState } from "react";
import { PageHeader, Panel } from "../ui";

type Google = {
  accounts: {
    id: {
      initialize(options: { client_id: string; callback: (response: { credential: string }) => void }): void;
      renderButton(el: HTMLElement, options: Record<string, string | number>): void;
    };
  };
};
declare global {
  interface Window {
    google?: Google;
  }
}

const SCRIPT = "https://accounts.google.com/gsi/client";

/** The Google button. Only emails on the server's list get past it. */
export default function SignIn({
  clientId,
  error,
  onCredential,
}: {
  clientId: string;
  error: string;
  onCredential: (credential: string) => void;
}) {
  const slot = useRef<HTMLDivElement>(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    if (!clientId) return;
    const draw = () => {
      if (!window.google || !slot.current) return;
      window.google.accounts.id.initialize({ client_id: clientId, callback: (res) => onCredential(res.credential) });
      window.google.accounts.id.renderButton(slot.current, { theme: "outline", size: "large", shape: "pill", width: 280 });
    };
    if (window.google) return draw();
    let tag = document.querySelector<HTMLScriptElement>(`script[src="${SCRIPT}"]`);
    if (!tag) {
      tag = document.createElement("script");
      tag.src = SCRIPT;
      tag.async = true;
      document.head.appendChild(tag);
    }
    const bad = () => setFailed(true);
    tag.addEventListener("load", draw);
    tag.addEventListener("error", bad);
    return () => {
      tag.removeEventListener("load", draw);
      tag.removeEventListener("error", bad);
    };
  }, [clientId, onCredential]);

  return (
    <>
      <PageHeader title="Sign in" description="Cricreel is open to the team only. Use the Google account that was given access." />
      <Panel>
        {error ? <p className="note err" role="alert" style={{ marginBottom: 16 }}>{error}</p> : null}
        {failed ? (
          <p className="note err" role="alert">
            Google sign-in could not load. If the browser blocks Google sign-in buttons, allow them for this site and reload.
          </p>
        ) : !clientId ? null : (
          <div ref={slot} />
        )}
      </Panel>
    </>
  );
}
