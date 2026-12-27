import { useEffect, useRef, useState, type FormEvent } from "react";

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

/** The Google button, and a box for an access code. Only emails on the server's list, or a code it knows, get past. */
export default function SignIn({
  clientId,
  codes,
  error,
  onCredential,
  onCode,
}: {
  clientId: string;
  codes: boolean;
  error: string;
  onCredential: (credential: string) => void;
  onCode: (code: string) => Promise<boolean>;
}) {
  const slot = useRef<HTMLDivElement>(null);
  const [failed, setFailed] = useState(false);
  const [code, setCode] = useState("");
  const [checking, setChecking] = useState(false);

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    if (!code.trim() || checking) return;
    setChecking(true);
    // A code that works takes this page away, so there is nothing left to tidy.
    if (!(await onCode(code.trim()))) setChecking(false);
  };

  useEffect(() => {
    if (!clientId) return;
    const draw = () => {
      if (!window.google || !slot.current) return;
      window.google.accounts.id.initialize({ client_id: clientId, callback: (res) => onCredential(res.credential) });
      window.google.accounts.id.renderButton(slot.current, {
        theme: document.documentElement.classList.contains("dark") ? "filled_black" : "outline",
        size: "large",
        shape: "pill",
        text: "continue_with",
        logo_alignment: "center",
        width: 300,
      });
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
    <div className="signin">
      <section className="signin-card">
        <i className="signin-mark" aria-hidden="true">
          <svg viewBox="0 0 24 24" fill="currentColor">
            <path d="M8.5 6.8v10.4c0 .8.9 1.3 1.6.9l8.2-5.2c.6-.4.6-1.4 0-1.8L10.1 5.9c-.7-.4-1.6.1-1.6.9z" />
          </svg>
        </i>
        <h1>Sign in to Cricreel</h1>
        <p>Every out, six and four from a match, checked against the scorecard and cut into a reel.</p>
        {error ? <p className="note err" role="alert">{error}</p> : null}
        {failed ? (
          <p className="note err" role="alert">
            Google sign-in could not load. If the browser blocks Google sign-in buttons, allow them for this site and reload.
          </p>
        ) : !clientId ? null : (
          <div className="signin-google" ref={slot} />
        )}
        {codes ? (
          <form className="signin-code" onSubmit={submit}>
            {clientId ? <span className="signin-or">or</span> : null}
            <label className="field">
              <span>Access code</span>
              <input
                value={code}
                onChange={(event) => setCode(event.target.value.toUpperCase())}
                placeholder="Type your code"
                autoComplete="off"
                autoCapitalize="characters"
                spellCheck={false}
                maxLength={40}
              />
            </label>
            <button type="submit" disabled={!code.trim() || checking}>
              {checking ? "Checking…" : "Open with code"}
            </button>
          </form>
        ) : null}
        <small>
          {codes && clientId
            ? "Open to the team only. Use the Google account that was given access, or your access code."
            : codes
              ? "Open to the team only. Use the access code you were given."
              : "Open to the team only. Use the Google account that was given access."}
        </small>
      </section>
    </div>
  );
}
