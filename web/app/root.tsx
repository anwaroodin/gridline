import "@fontsource/ibm-plex-sans/latin-400.css";
import "@fontsource/ibm-plex-sans/latin-500.css";
import "@fontsource/ibm-plex-sans/latin-600.css";
import "./app.css";

import { useEffect, useState } from "react";
import {
  isRouteErrorResponse,
  Link,
  Links,
  Meta,
  NavLink,
  Outlet,
  Scripts,
} from "react-router";

import type { Route } from "./+types/root";

// Runs before first paint, so a saved or system dark theme never flashes light
const THEME_SCRIPT = `try{var t=localStorage.getItem("theme");if(t!=="light"&&t!=="dark")t=matchMedia("(prefers-color-scheme: dark)").matches?"dark":"light";document.documentElement.dataset.theme=t}catch(e){}`;

function ThemeToggle() {
  const [dark, setDark] = useState<boolean | null>(null); // unknown until hydrated
  useEffect(() => setDark(document.documentElement.dataset.theme === "dark"), []);
  const flip = () => {
    // read the page, not state: right before hydration the state is still unknown
    const next = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
    document.documentElement.dataset.theme = next;
    try {
      localStorage.setItem("theme", next);
    } catch {
      // private mode: the choice lasts for this page only
    }
    setDark(next === "dark");
  };
  return (
    <button
      type="button"
      className="theme"
      onClick={flip}
      aria-pressed={dark ?? undefined}
      aria-label="Dark mode"
      title={dark ? "Switch to light mode" : "Switch to dark mode"}
    >
      <svg viewBox="0 0 20 20" width="18" height="18" aria-hidden="true">
        <path
          d="M10 2.5a7.5 7.5 0 1 0 0 15 7.5 7.5 0 0 0 0-15Zm0 1.5v12a6 6 0 0 1 0-12Z"
          fill="currentColor"
        />
      </svg>
    </button>
  );
}

export function Layout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en-GB" suppressHydrationWarning>
      <head>
        <meta charSet="utf-8" />
        <meta name="viewport" content="width=device-width, initial-scale=1" />
        <link rel="icon" href="/favicon.svg" type="image/svg+xml" />
        <script dangerouslySetInnerHTML={{ __html: THEME_SCRIPT }} />
        <Meta />
        <Links />
      </head>
      <body>
        <a className="skip" href="#main">
          Skip to content
        </a>
        <header className="top">
          <div className="wrap top-inner">
            <Link to="/" className="brand">
              Gridline
            </Link>
            <nav aria-label="Main">
              <NavLink to="/" end>
                The queue
              </NavLink>
              <NavLink to="/method">
                <span className="wide">Data and method</span>
                <span className="narrow">Method</span>
              </NavLink>
              <a
                href="https://github.com/anwaroodin/gridline"
                className="code-link"
                aria-label="Code on GitHub"
              >
                <svg viewBox="0 0 16 16" width="16" height="16" aria-hidden="true">
                  <path
                    fill="currentColor"
                    d="M8 0C3.58 0 0 3.58 0 8c0 3.54 2.29 6.53 5.47 7.59.4.07.55-.17.55-.38 0-.19-.01-.82-.01-1.49-2.01.37-2.53-.49-2.69-.94-.09-.23-.48-.94-.82-1.13-.28-.15-.68-.52-.01-.53.63-.01 1.08.58 1.23.82.72 1.21 1.87.87 2.33.66.07-.52.28-.87.51-1.07-1.78-.2-3.64-.89-3.64-3.95 0-.87.31-1.59.82-2.15-.08-.2-.36-1.02.08-2.12 0 0 .67-.21 2.2.82.64-.18 1.32-.27 2-.27.68 0 1.36.09 2 .27 1.53-1.04 2.2-.82 2.2-.82.44 1.1.16 1.92.08 2.12.51.56.82 1.27.82 2.15 0 3.07-1.87 3.75-3.65 3.95.29.25.54.73.54 1.48 0 1.07-.01 1.93-.01 2.2 0 .21.15.46.55.38A8.013 8.013 0 0 0 16 8c0-4.42-3.58-8-8-8Z"
                  />
                </svg>
                <span className="code-text">Code</span>
              </a>
            </nav>
            <ThemeToggle />
          </div>
        </header>
        <main id="main" className="wrap">
          {children}
        </main>
        <footer className="foot">
          <div className="wrap">
            <p>
              Contains data from the National Energy System Operator (NESO), published under
              the NESO Open Data Licence. Regional data from SSEN Distribution, Northern
              Powergrid, UK Power Networks, SP Energy Networks and SP Electricity North West, each
              under its own licence. <Link to="/method">Full credits</Link>.
            </p>
            <p>
              Open source on <a href="https://github.com/anwaroodin/gridline">GitHub</a>, under
              Apache-2.0.
            </p>
          </div>
        </footer>
        <Scripts />
      </body>
    </html>
  );
}

export default function App() {
  return <Outlet />;
}

export function ErrorBoundary({ error }: Route.ErrorBoundaryProps) {
  const missing = isRouteErrorResponse(error) && error.status === 404;
  return (
    <div className="page">
      <h1>{missing ? "Page not found" : "Something went wrong"}</h1>
      <p>
        {missing
          ? "There is no page at this address."
          : "This page failed to load. Try again, or start from the queue."}{" "}
        <Link to="/">Back to the queue</Link>
      </p>
    </div>
  );
}
