import "@fontsource/ibm-plex-sans/latin-400.css";
import "@fontsource/ibm-plex-sans/latin-600.css";
import "@fontsource/ibm-plex-mono/latin-400.css";
import "./app.css";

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

export function Layout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en-GB">
      <head>
        <meta charSet="utf-8" />
        <meta name="viewport" content="width=device-width, initial-scale=1" />
        <link rel="icon" href="/favicon.svg" type="image/svg+xml" />
        <Meta />
        <Links />
      </head>
      <body>
        <a className="skip" href="#main">
          Skip to content
        </a>
        <header className="top">
          <Link to="/" className="brand">
            Gridline
          </Link>
          <nav aria-label="Main">
            <NavLink to="/" end>
              Queue
            </NavLink>
            <NavLink to="/method">Data and method</NavLink>
          </nav>
        </header>
        <main id="main">{children}</main>
        <footer className="foot">
          <p>
            Contains data from the National Energy System Operator (NESO), published under
            the NESO Open Data Licence. Regional data from SSEN Distribution (CC BY 4.0) and
            Northern Powergrid Open Data. <NavLink to="/method">Full credits</NavLink>.
          </p>
          <p>
            Open source on <a href="https://github.com/anwaroodin/gridline">GitHub</a>. Code
            under Apache-2.0.
          </p>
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
    <>
      <h1>{missing ? "Page not found" : "Something went wrong"}</h1>
      <p>
        {missing
          ? "There is no page at this address."
          : "This page failed to load. Try again, or start from the queue."}{" "}
        <NavLink to="/">Back to the queue</NavLink>
      </p>
    </>
  );
}
