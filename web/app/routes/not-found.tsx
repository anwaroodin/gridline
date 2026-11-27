import { NavLink } from "react-router";

// Any address that isn't a page. The live site serves this from 404.html, with a 404 status.
export const meta = () => [{ title: "Page not found · Gridline" }];

export default function NotFound() {
  return (
    <div className="page">
      <h1>Page not found</h1>
      <p>
        There is no page at this address. <NavLink to="/">Back to the queue</NavLink>
      </p>
    </div>
  );
}
