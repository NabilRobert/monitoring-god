// Formatting only: no DOM, no state.

// The Telegram messages show WIB (deploy/alertmanager/templates/), so does this.
const TZ = "Asia/Jakarta";

const dateTime = new Intl.DateTimeFormat("en-US", {
  timeZone: TZ, month: "short", day: "numeric", hour: "2-digit", minute: "2-digit", hourCycle: "h23",
});
const hourMinute = new Intl.DateTimeFormat("en-US", { timeZone: TZ, hour: "2-digit", minute: "2-digit", hourCycle: "h23" });
const monthDay = new Intl.DateTimeFormat("en-US", { timeZone: TZ, month: "short", day: "numeric" });

/** "Dec 4 21:03", like the Telegram messages. */
export const wib = (ms: number): string => dateTime.format(ms).replace(",", "");
export const clock = (ms: number): string => hourMinute.format(ms);
export const day = (ms: number): string => monthDay.format(ms);

export function wibIso(iso: string): string {
  const t = Date.parse(iso);
  return Number.isFinite(t) && t > 0 ? wib(t) : "?";
}

export function ago(seconds: number | null | undefined): string {
  if (seconds == null || !Number.isFinite(seconds)) return "never";
  const s = Math.max(0, Math.round(seconds));
  if (s < 60) return `${s} s ago`;
  if (s < 3600) return `${Math.round(s / 60)} min ago`;
  if (s < 86400) return `${Math.round(s / 3600)} h ago`;
  return `${Math.round(s / 86400)} d ago`;
}

export function duration(seconds: number): string {
  const s = Math.round(seconds);
  const d = Math.floor(s / 86400);
  const h = Math.floor((s % 86400) / 3600);
  const m = Math.floor((s % 3600) / 60);
  if (d) return `${d} d ${h} h`;
  if (h) return `${h} h ${m} min`;
  return `${m} min`;
}

const UNITS = ["B", "KiB", "MiB", "GiB", "TiB"];
export function bytes(n: number | null | undefined): string {
  if (n == null) return "–";
  let i = 0;
  while (n >= 1024 && i < UNITS.length - 1) {
    n /= 1024;
    i++;
  }
  return `${n >= 100 || i === 0 ? Math.round(n) : n.toFixed(1)} ${UNITS[i]}`;
}

export const percent = (ratio: number | null | undefined, digits = 0): string =>
  ratio == null ? "–" : `${(ratio * 100).toFixed(digits)}%`;

export const millis = (seconds: number | null | undefined): string =>
  seconds == null ? "–" : `${Math.round(seconds * 1000)} ms`;

/** "AvailabilityFastBurn" -> "Availability Fast Burn", as the Telegram template does. */
export const spaced = (name: string): string =>
  name.replace(/([A-Z]+)([A-Z][a-z])/g, "$1 $2").replace(/([a-z])([A-Z])/g, "$1 $2");

/** Only https links from alert annotations become links. */
export const safeUrl = (url: string | undefined): string | undefined =>
  url?.startsWith("https://") ? url : undefined;

const regions = new Intl.DisplayNames(["en"], { type: "region" });
/** "ID" -> "Indonesia". Cloudflare's own codes (XX unknown, T1 Tor) and
 * anything else unknown keep a plain word. */
export function countryName(code: string): string {
  if (code === "T1") return "Tor";
  if (!/^[A-Z]{2}$/.test(code) || code === "XX") return "Unknown";
  try {
    return regions.of(code) ?? code;
  } catch {
    return code;
  }
}

export const plural = (n: number, word: string): string => `${n} ${word}${n === 1 ? "" : "s"}`;

export type Level = "" | "warning" | "critical";
export function level(ratio: number | null | undefined, warn = 0.8, crit = 0.95): Level {
  if (ratio == null) return "";
  return ratio >= crit ? "critical" : ratio >= warn ? "warning" : "";
}

/** A fact pill's tone: worth a look, or a problem. */
export type PillTone = "" | "warn" | "bad";
