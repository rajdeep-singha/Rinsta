import { useCallback, useEffect, useState } from "react";
import * as api from "../api";
import { session, whenSignedOut } from "../api/client";

type State = "checking" | "in" | "out";

/** Whether this browser may use the app. With sign-in off on the server, everyone is in. */
export function useSession() {
  const [state, setState] = useState<State>("checking");
  const [clientId, setClientId] = useState("");
  const [codes, setCodes] = useState(false);
  const [email, setEmail] = useState("");
  const [admin, setAdmin] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    let live = true;
    whenSignedOut(() => live && setState("out"));
    (async () => {
      try {
        const site = await api.siteConfig();
        if (!live) return;
        if (!site.sign_in) return setState("in");
        setClientId(site.google_client_id);
        setCodes(Boolean(site.access_code));
        if (!session.token()) return setState("out");
        const who = await api.me();
        session.setTicket(who.ticket);
        if (live) {
          setEmail(who.email);
          setAdmin(who.admin);
          setState("in");
        }
      } catch (err) {
        if (!live) return;
        setError(
          session.token() && err instanceof Error
            ? err.message
            : "Could not reach the server. It may be waking up: wait a minute and reload.",
        );
        setState((now) => (now === "checking" ? "out" : now));
      }
    })();
    return () => {
      live = false;
    };
  }, []);

  const signIn = useCallback(async (credential: string) => {
    setError("");
    try {
      const row = await api.signInWithGoogle(credential);
      setEmail(row.email);
      setAdmin(row.admin);
      setState("in");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not sign in.");
    }
  }, []);

  /** True when the code let them in. A wrong code leaves the reason in error. */
  const signInCode = useCallback(async (code: string) => {
    setError("");
    try {
      const row = await api.signInWithCode(code);
      setEmail(row.email);
      setAdmin(row.admin);
      setState("in");
      return true;
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not sign in.");
      return false;
    }
  }, []);

  const signOut = useCallback(() => {
    session.clear();
    setEmail("");
    setAdmin(false);
    setState("out");
  }, []);

  return { state, clientId, codes, email, admin, error, signIn, signInCode, signOut };
}
