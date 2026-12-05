// One probed app's facts, from /api/state's apps.
import { percent, type Level, type PillTone } from "../format";
import type { AppProbe, TrafficSite } from "../types";

/** "shop.example.org/path" from the probed URL, or the URL as given. */
export function appHost(instance: string): string {
  try {
    const u = new URL(instance);
    return u.host + (u.pathname === "/" ? "" : u.pathname);
  } catch {
    return instance;
  }
}

/** The host a probe asks, lower case: "framed.example.org". */
function probedHost(instance: string): string {
  try {
    return new URL(instance).hostname.toLowerCase();
  } catch {
    return "";
  }
}

/** The website the front Caddy serves for this app: the one named as the
 * host its probe asks. An app probed on an internal address has none. */
export const siteFor = (app: AppProbe, sites: TrafficSite[]): TrafficSite | undefined =>
  sites.find((s) => s.site.toLowerCase() === probedHost(app.instance));

/** The websites no probed app stands for: traffic, but no uptime check. */
export function otherSites(apps: AppProbe[], sites: TrafficSite[]): TrafficSite[] {
  const probed = new Set(apps.map((a) => probedHost(a.instance)));
  return sites.filter((s) => !probed.has(s.site.toLowerCase()));
}

export interface Budget {
  /** Share of the 28-day error budget left; below 0 once spent. */
  left: number;
  tone: PillTone;
  meter: Level;
  text: string;
}

/** The error budget: a quarter left is worth a look, none is a problem. */
export function errorBudget(app: AppProbe): Budget | null {
  const left = app.budget_left;
  if (left == null) return null;
  const tone: PillTone = left < 0 ? "bad" : left < 0.25 ? "warn" : "";
  return {
    left,
    tone,
    meter: tone === "bad" ? "critical" : tone === "warn" ? "warning" : "",
    text: left < 0 ? "budget spent" : `${percent(left)} budget left`,
  };
}

/** Days until the TLS certificate expires: two weeks is worth a look, three days a problem. */
export function certFact(app: AppProbe): { text: string; tone: PillTone } | null {
  const d = app.cert_days;
  return d == null ? null : { text: `${Math.floor(d)} d`, tone: d < 3 ? "bad" : d < 14 ? "warn" : "" };
}

/** Under 99.5% in 24 h is worth a look. */
export const uptimeTone = (ratio: number): PillTone => (ratio < 0.995 ? "warn" : "");
