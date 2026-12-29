import { Link, NavLink, Outlet, useLocation } from "react-router-dom";
import { useSession } from "../../hooks/useSession";
import { useTheme } from "../../hooks/useTheme";
import { Logo, Spinner } from "../ui";
import SignIn from "./SignIn";
import "../../styles/app.css";

/** The header every app page shares: logo, the tabs, and the theme switch. */
export default function Shell() {
  const { pathname } = useLocation();
  const { dark, toggle } = useTheme();
  const gate = useSession();
  const inMatches = pathname.startsWith("/app/match") || pathname.startsWith("/app/desk");
  return (
    <div className="shell">
      <header className="shell-head">
        <div>
          <Link to="/" aria-label="Rinsta home">
            <Logo />
          </Link>
          {gate.state === "in" ? (
            <nav className="tabs">
              <NavLink to="/app" end>New match</NavLink>
              <NavLink to="/app/matches" className={inMatches ? "active" : undefined}>Matches</NavLink>
            </nav>
          ) : null}
          <div className="shell-tools">
            {gate.state === "in" && gate.email ? (
              <>
                <button type="button" className="link shell-out" onClick={gate.signOut} title={gate.email}>Sign out</button>
                {/* On a phone the words do not fit beside the tabs: the same button, as a mark. */}
                <button type="button" className="icon-btn shell-out-mark" onClick={gate.signOut} aria-label="Sign out" title={gate.email}>
                  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                    <path d="M14 4h4a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2h-4M10 16l-4-4 4-4M6 12h10" />
                  </svg>
                </button>
              </>
            ) : null}
            <button type="button" className="icon-btn" onClick={toggle} aria-label={dark ? "Use the light theme" : "Use the dark theme"}>
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" aria-hidden="true">
                {dark ? (
                  <path d="M12 4V2m0 20v-2m8-8h2M2 12h2m13.7-5.7 1.4-1.4M4.9 19.1l1.4-1.4m0-11.4L4.9 4.9m14.2 14.2-1.4-1.4M12 16a4 4 0 1 0 0-8 4 4 0 0 0 0 8Z" />
                ) : (
                  <path d="M20 14.5A8 8 0 0 1 9.5 4a8 8 0 1 0 10.5 10.5Z" />
                )}
              </svg>
            </button>
          </div>
        </div>
      </header>
      <main className={pathname.startsWith("/app/desk") ? "shell-main wide" : "shell-main"}>
        {gate.state === "checking" ? (
          <p className="soft"><Spinner />Loading</p>
        ) : gate.state === "out" ? (
          <SignIn clientId={gate.clientId} codes={gate.codes} error={gate.error} onCredential={gate.signIn} onCode={gate.signInCode} />
        ) : (
          <Outlet context={{ email: gate.email, admin: gate.admin }} />
        )}
      </main>
    </div>
  );
}
