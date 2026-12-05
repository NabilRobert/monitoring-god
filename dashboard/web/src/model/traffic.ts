// The front Caddy's traffic, from /api/traffic (ADR-015): the lists beside
// the map, the total, and each site's tones.
import { ago, countryName, type PillTone } from "../format";
import type { Traffic, TrafficSite } from "../types";

export interface TopRow {
  key: string;
  label: string;
  sub?: string;
  value: number;
}

/** Countries named in the list; the map shows them all. */
export const COUNTRIES_LISTED = 8;

/** "🇮🇩 Indonesia" from a country code; Cloudflare's unknowns as a globe. */
export function flagged(code: string): string {
  if (!/^[A-Z]{2}$/.test(code) || code === "XX" || code === "T1") return `🌐 ${countryName(code)}`;
  const flag = String.fromCodePoint(...[...code].map((c) => 0x1f1e6 + c.charCodeAt(0) - 65));
  return `${flag} ${countryName(code)}`;
}

export const topPages = (t: Traffic): TopRow[] =>
  t.top_pages.map((p) => ({ key: `${p.site}${p.path}`, sub: p.site, label: p.path, value: p.views }));

export const topCountries = (t: Traffic): TopRow[] =>
  t.countries.slice(0, COUNTRIES_LISTED).map((c) => ({ key: c.country, label: flagged(c.country), value: c.views }));

export const totalViews = (t: Traffic): number => t.sites.reduce((n, s) => n + s.views, 0);

/** "5,498 page views on 2 sites" without the number. */
export function totalCaption(t: Traffic): string {
  const views = totalViews(t);
  const sites = t.sites.length;
  return `page ${views === 1 ? "view" : "views"} on ${sites} ${sites === 1 ? "site" : "sites"}`;
}

export function trafficHint(t: Traffic | null): string {
  const age = t?.last_request_age_s;
  return age == null ? "people only" : `people only · last request ${ago(age)}`;
}

/** Server errors: 1% is worth a look, 5% is a problem. */
export function errorTone(site: TrafficSite): PillTone {
  const r = site.error_ratio ?? 0;
  return r >= 0.05 ? "bad" : r >= 0.01 ? "warn" : "";
}
