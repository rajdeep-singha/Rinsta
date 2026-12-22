import { useState } from "react";

const KEY = "cricreel-theme";

/** Light paper by default, black when asked. The choice is remembered. */
export function useTheme() {
  const [dark, setDark] = useState(() => document.documentElement.classList.contains("dark"));
  function toggle() {
    const next = !dark;
    document.documentElement.classList.toggle("dark", next);
    localStorage.setItem(KEY, next ? "dark" : "light");
    document.querySelector('meta[name="theme-color"]')?.setAttribute("content", next ? "#000000" : "#F5F8EF");
    setDark(next);
  }
  return { dark, toggle };
}
