"use client";
import { useEffect, useState } from "react";

type Theme = "light" | "dark";

/** The blocking script in layout.tsx has already set data-theme before paint; this only
 *  reads it back so the button label matches, and writes the choice on click. */
export function ThemeToggle() {
  const [theme, setTheme] = useState<Theme | null>(null);
  useEffect(() => {
    setTheme((document.documentElement.dataset.theme as Theme) || "dark");
  }, []);

  const flip = () => {
    const next: Theme = theme === "light" ? "dark" : "light";
    document.documentElement.dataset.theme = next;
    try { localStorage.setItem("ipo-theme", next); } catch {}
    setTheme(next);
  };

  // Render nothing until mounted: the server cannot know the stored choice, and a wrong
  // first label would flicker.
  if (!theme) return <span className="themetoggle" aria-hidden style={{ visibility: "hidden" }} />;

  return (
    <button type="button" className="themetoggle" onClick={flip}
            aria-label={`Switch to ${theme === "light" ? "dark" : "light"} theme`}>
      <span aria-hidden>{theme === "light" ? "◐" : "◑"}</span>
      {theme === "light" ? "Dark" : "Light"}
    </button>
  );
}
