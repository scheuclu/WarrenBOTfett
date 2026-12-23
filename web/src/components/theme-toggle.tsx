"use client";

import { useLayoutEffect } from "react";
import s from "./header.module.css";

/** A disc split down the middle, like the mascot. */
export function ThemeToggle() {
  // The script in the layout sets the theme before first paint. When React rebuilds the whole
  // document, as it does for a missing thesis, that attribute is lost and the script does not run again.
  useLayoutEffect(() => {
    const root = document.documentElement;
    if (root.dataset.theme) return;
    try {
      const saved = localStorage.getItem("theme");
      if (saved === "light" || saved === "dark") root.dataset.theme = saved;
    } catch {
      // Private mode: follow the system.
    }
  }, []);

  const flip = () => {
    const root = document.documentElement;
    const system = matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
    const next = (root.dataset.theme ?? system) === "dark" ? "light" : "dark";
    const apply = () => {
      root.dataset.theme = next;
      window.dispatchEvent(new Event("themechange"));
    };
    try {
      localStorage.setItem("theme", next);
    } catch {
      // Private mode: the choice just won't be remembered.
    }
    if (document.startViewTransition) document.startViewTransition(apply);
    else apply();
  };

  return (
    <button type="button" className={s.toggle} onClick={flip} aria-label="Switch between light and dark">
      <svg viewBox="0 0 20 20" width="20" height="20" aria-hidden="true">
        <circle cx="10" cy="10" r="8.25" fill="none" stroke="currentColor" strokeWidth="1.5" />
        <path d="M10 1.75a8.25 8.25 0 0 1 0 16.5z" fill="currentColor" />
      </svg>
    </button>
  );
}
