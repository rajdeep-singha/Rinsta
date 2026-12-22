import type { HighlightEvent, Project } from "../types";

/** "Mount Ville XI vs Mount_United | Live - Gurugram" becomes "MOUNT VILLE XI VS MOUNT UNITED". */
export function matchTitle(project: Project): string {
  const head = project.title.split("|")[0].replace(/_/g, " ").replace(/\s+/g, " ").trim();
  return (head || "Untitled match").toUpperCase();
}

export const KIND: Record<string, string> = { wicket: "OUT", six: "SIX", four: "FOUR" };

export function momentTitle(event: HighlightEvent): string {
  const who = (event.player || "").replace(/_/g, " ").toUpperCase();
  return `${KIND[event.kind] ?? event.kind.toUpperCase()} ${who}`.trim();
}
