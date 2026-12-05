// Geometry and labels for the page's small charts: pure functions of the
// data and the size, so the chart components only draw.
import { clock, day } from "../format";
import type { Point } from "../types";

// ---- Sparkline: one series over 24 h ----

export const SPARK_PAD = 4;

export interface SparkGeometry {
  w: number;
  h: number;
  x: (t: number) => number;
  y: (v: number) => number;
  line: string;
  area: string;
  /** Width of one sample, px: an outage tick's width. */
  step: number;
  t0: number;
  t1: number;
  values: number[];
}

/** `top`: a fixed top for the scale (1 for ratios); otherwise the data's peak. */
export function sparkGeometry(pts: Point[], w: number, h: number, top?: number): SparkGeometry {
  const t0 = pts[0]?.[0] ?? 0;
  const t1 = pts[pts.length - 1]?.[0] ?? 1;
  const values = pts.map((p) => p[1]);
  const scaleTop = top ?? (Math.max(...values) * 1.1 || 1);
  const x = (t: number) => SPARK_PAD + ((t - t0) / Math.max(1, t1 - t0)) * (w - SPARK_PAD * 2);
  const y = (v: number) => h - 2 - (Math.min(v, scaleTop) / scaleTop) * (h - 8);
  // A gap in the data (a reboot, the stack down) breaks the line: drawing
  // across it would show values nobody measured.
  const interval = pts.length > 1 ? pts[1]![0] - pts[0]![0] : 1;
  const runs: Point[][] = [];
  pts.forEach((p, i) => {
    if (i === 0 || p[0] - pts[i - 1]![0] > interval * 1.5) runs.push([]);
    runs[runs.length - 1]!.push(p);
  });
  const xy = (p: Point) => `${x(p[0]).toFixed(1)},${y(p[1]).toFixed(1)}`;
  const line = runs.map((run) => run.map((p, i) => `${i ? "L" : "M"}${xy(p)}`).join("")).join("");
  const area = runs
    .map((run) => {
      const first = run[0]!, last = run[run.length - 1]!;
      return `M${x(first[0]).toFixed(1)},${h - 2}${run.map((p) => `L${xy(p)}`).join("")}L${x(last[0]).toFixed(1)},${h - 2}Z`;
    })
    .join("");
  const step = Math.max(2, x(t0 + interval) - x(t0));
  return { w, h, x, y, line, area, step, t0, t1, values };
}

/** The whole line for a screen reader: now, lowest, highest. */
export function sparkSummary(label: string, values: number[], format: (v: number) => string): string {
  const last = values[values.length - 1] ?? 0;
  return `${label}: now ${format(last)}, lowest ${format(Math.min(...values))}, highest ${format(Math.max(...values))} in 24 h`;
}

/** Index of the point nearest an x offset (px) inside a sparkline `width` wide. */
export function nearestPoint(pts: Point[], offsetX: number, width: number): number {
  const t0 = pts[0]?.[0] ?? 0;
  const t1 = pts[pts.length - 1]?.[0] ?? 1;
  const t = t0 + ((offsetX - SPARK_PAD) / Math.max(1, width - SPARK_PAD * 2)) * (t1 - t0);
  let best = 0;
  pts.forEach((p, i) => {
    if (Math.abs(p[0] - t) < Math.abs(pts[best]![0] - t)) best = i;
  });
  return best;
}

// ---- Ring gauge: one share of a whole ----

/** The stroke-dasharray drawing `ratio` of a ring of radius `r`. A sliver
 * still shows for a tiny share: a rounded cap needs some length. */
export function ringDash(ratio: number | null, r: number, stroke: number): string {
  const circumference = 2 * Math.PI * r;
  const share = Math.min(1, Math.max(0, ratio ?? 0));
  const drawn = share > 0 ? Math.max(share * circumference, stroke * 0.6) : 0;
  return `${drawn} ${circumference}`;
}

// ---- Bar chart: one bar per hour or day, the last ending now ----

/** "Dec 4 13:00–14:00 WIB" for an hour, "24 h to Dec 4 13:42 WIB" for a day. */
export function barSpan(end: number, stepS: number): string {
  const endMs = end * 1000;
  const startMs = endMs - stepS * 1000;
  return stepS === 3600 ? `${day(startMs)} ${clock(startMs)}–${clock(endMs)} WIB` : `24 h to ${day(endMs)} ${clock(endMs)} WIB`;
}

/** The axis label under the first bar: when it starts. */
export function barStart(bars: Point[], stepS: number): string {
  const b = bars[0];
  if (!b) return "";
  const startMs = (b[0] - stepS) * 1000;
  return stepS === 3600 ? clock(startMs) : day(startMs);
}

// ---- World map: page views by country ----

/** How far along the map's ramp a count sits, 15% (one view) to 100% (the
 * busiest country). A log scale, so one busy country doesn't wash the rest out. */
export function rampPercent(views: number, peak: number): number {
  return Math.round(15 + (Math.log1p(views) / Math.log1p(Math.max(1, peak))) * 85);
}
