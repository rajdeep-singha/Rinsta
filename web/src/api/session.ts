import { get, send, session } from "./client";

export type SiteConfig = { sign_in: boolean; google_client_id: string; access_code?: boolean };
export type Session = { token: string; ticket: string; email: string; name: string; admin: boolean };

export const siteConfig = () => get<SiteConfig>("/config");
export const me = () => get<{ email: string; ticket: string; admin: boolean }>("/me");
export const signInWithGoogle = (credential: string) =>
  send<Session>("POST", "/login/google", { credential }).then((row) => {
    session.set(row.token, row.ticket);
    return row;
  });
export const signInWithCode = (code: string) =>
  send<Session>("POST", "/login/code", { code }).then((row) => {
    session.set(row.token, row.ticket);
    return row;
  });
