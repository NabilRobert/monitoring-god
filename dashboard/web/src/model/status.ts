// What's wrong right now, from /api/state: the headline, the counts in the
// header and the tab title, and each alert's line of context.
import { plural, wibIso } from "../format";
import type { Alert, Overall, State } from "../types";

/** A status mark: a circle for good, a triangle for warning, a diamond for critical. */
export type Tone = "good" | "warning" | "critical" | "muted";

export type AlertKind = "page" | "ticket" | "event";

/** Firing alerts that are neither silenced nor inhibited. */
export const liveAlerts = (s: State): Alert[] => s.firing.filter((a) => !a.muted);

export const alertKind = (a: Alert): AlertKind => (a.labels.severity === "page" ? "page" : "ticket");

/** Counted the way Telegram sorts them: paging, then the rest (tickets and
 * what only the dashboard sees), then muted. */
export function alertCounts(s: State): { paging: number; look: number; muted: number } {
  const live = liveAlerts(s);
  const paging = live.filter((a) => alertKind(a) === "page").length;
  return { paging, look: live.length - paging + s.notes.length, muted: s.firing.length - live.length };
}

/** Everything that needs a look, for the tab title: muted alerts left out. */
export const needsLook = (s: State): number => liveAlerts(s).length + s.notes.length;

/** "2 live, 1 muted" beside "Firing now". */
export function firingHint(s: State): string {
  const all = s.firing.length;
  const live = liveAlerts(s).length;
  return all ? `${live} live${all > live ? `, ${all - live} muted` : ""}` : "";
}

/** The one headline: is anything wrong, and what. */
export function headline(s: State): string {
  const live = liveAlerts(s);
  const pages = live.filter((a) => alertKind(a) === "page").length;
  if (s.overall === "critical") {
    if (pages) return `${plural(pages, "alert")} paging`;
    return `Monitoring problem: ${s.pipeline.filter((p) => !p.ok).map((p) => p.name).join(", ")}`;
  }
  if (s.overall === "warning") return `${plural(live.length + s.notes.length, "thing")} to look at`;
  return "All systems normal";
}

/** The line under the headline. */
export function headlineFacts(s: State): string[] {
  const down = s.pipeline.filter((p) => !p.ok).length;
  return [
    `${s.containers.filter((c) => c.state === "running").length} of ${s.containers.length} containers running`,
    down ? `${plural(down, "monitoring part")} down` : "monitoring healthy",
  ];
}

export const OVERALL_WORD: Record<Overall, string> = { ok: "Healthy", warning: "Needs a look", critical: "Urgent" };

export const appsUp = (s: State): number => s.apps.filter((a) => a.up).length;

/** "shop · user ana · since Dec 5 08:30" after an alert's name. */
export function alertMeta(a: Alert, kind: AlertKind): string {
  const l = a.labels;
  const when = `${kind === "event" ? "at" : "since"} ${wibIso(a.startsAt)}`;
  return [l.app, l.user && `user ${l.user}`, l.source && `from ${l.source}`, when].filter(Boolean).join(" · ");
}
