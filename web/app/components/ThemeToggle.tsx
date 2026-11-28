// Light or dark: the toggle, and the script that applies the saved choice before first paint.
import { useEffect, useState } from "react";

// Runs before first paint, so a saved or system dark theme never flashes light
export const THEME_SCRIPT = `try{var t=localStorage.getItem("theme");if(t!=="light"&&t!=="dark")t=matchMedia("(prefers-color-scheme: dark)").matches?"dark":"light";document.documentElement.dataset.theme=t}catch(e){}`;

export function ThemeToggle() {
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
