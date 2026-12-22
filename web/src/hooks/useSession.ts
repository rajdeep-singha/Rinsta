import { useCallback, useEffect, useState } from "react";
import * as api from "../api";
import { session, whenSignedOut } from "../api/client";

type State = "checking" | "in" | "out";

/** Whether this browser may use the app. With sign-in off on the server, everyone is in. */
export function useSession() {
  const [state, setState] = useState<State>("checking");
  const [clientId, setClientId] = useState("");
  const [email, setEmail] = useState("");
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
        if (!session.token()) return setState("out");
        const who = await api.me();
        session.setTicket(who.ticket);
        if (live) {
          setEmail(who.email);
          setState("in");
        }
      } catch (err) {
        if (!live) return;
        if (session.token()) setError(err instanceof Error ? err.message : "Could not reach the server.");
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
      setState("in");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not sign in.");
    }
  }, []);

  const signOut = useCallback(() => {
    session.clear();
    setEmail("");
    setState("out");
  }, []);

  return { state, clientId, email, error, signIn, signOut };
}
