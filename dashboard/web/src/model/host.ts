// The host's figures as the page shows them: what the server card's rings
// and the stat tiles read, worked out once from /api/state.
import { bytes, level, percent, type Level } from "../format";
import type { Host, Point, State, Unit } from "../types";
import type { Tone } from "./status";

export const asPercent = (v: number): string => percent(v, 1);
export const asLoad = (v: number): string => v.toFixed(2);

/** Bytes of memory in use, or null when the collector hasn't said. */
export function memoryUsed(h: Partial<Host>): number | null {
  return h.memory_total && h.memory_available != null ? h.memory_total - h.memory_available : null;
}

export interface Ring {
  label: string;
  /** Share of the ring drawn, 0 to 1. */
  ratio: number | null;
  value: string;
  /** "high" or "very high" past a threshold, else the label in lower case. */
  caption: string;
  detail: string;
  level: Level;
  trend?: Point[];
  format: (v: number) => string;
  max?: number;
}

const LEVEL_WORD: Record<Level, string> = { "": "", warning: "high", critical: "very high" };

function ring(r: Omit<Ring, "caption">): Ring {
  return { ...r, caption: LEVEL_WORD[r.level] || r.label.toLowerCase() };
}

/** Memory, disk, load (per CPU) and swap. */
export function hostRings(state: State): Ring[] {
  const h = state.host;
  const cpus = state.server.cpus;
  const memUsed = memoryUsed(h);
  const memRatio = memUsed != null && h.memory_total ? memUsed / h.memory_total : null;
  const loadPerCpu = cpus && h.load1 != null ? h.load1 / cpus : null;
  const swapRatio = h.swap_total ? (h.swap_used ?? 0) / h.swap_total : null;
  return [
    ring({
      label: "Memory",
      ratio: memRatio,
      value: percent(memRatio),
      detail: memUsed != null ? `${bytes(memUsed)} of ${bytes(h.memory_total)}` : "",
      level: level(memRatio),
      trend: h.memory_24h,
      format: asPercent,
      max: 1,
    }),
    ring({
      label: "Disk",
      ratio: h.disk_used_ratio ?? null,
      value: percent(h.disk_used_ratio),
      detail: h.disk_total && h.disk_used_ratio != null ? `${bytes(h.disk_total * h.disk_used_ratio)} of ${bytes(h.disk_total)}` : "",
      level: level(h.disk_used_ratio),
      trend: h.disk_24h,
      format: asPercent,
      max: 1,
    }),
    ring({
      label: "Load",
      // The ring fills at one process per CPU; past that only the color grows.
      ratio: loadPerCpu == null ? null : Math.min(1, loadPerCpu),
      value: h.load1 != null ? asLoad(h.load1) : "–",
      detail: `${cpus ? `${cpus} CPUs · ` : ""}5 min ${(h.load5 ?? 0).toFixed(2)}`,
      level: level(loadPerCpu, 1, 2),
      trend: h.load_24h,
      format: asLoad,
    }),
    ring({
      label: "Swap",
      ratio: swapRatio,
      value: swapRatio != null ? percent(swapRatio) : "none",
      detail: h.swap_total ? `${bytes(h.swap_used)} of ${bytes(h.swap_total)}` : "no swap set up",
      level: level(swapRatio),
      format: asPercent,
    }),
  ];
}

export type TileKey = "apps" | "containers" | "memory" | "disk";

export interface Tile {
  key: TileKey;
  label: string;
  value: string;
  /** "/ 3" after the value, smaller. */
  unit?: string;
  sub: string;
  trend?: Point[];
}

/** The four headline figures under the status card. */
export function statTiles(s: State): Tile[] {
  const h = s.host;
  const used = memoryUsed(h);
  const down = s.apps.filter((a) => !a.up).map((a) => a.app);
  const unhealthy = s.containers.filter((c) => c.health === "unhealthy").length;
  return [
    {
      key: "apps",
      label: "Apps up",
      value: `${s.apps.length - down.length}`,
      unit: `/ ${s.apps.length}`,
      sub: down.length ? `down: ${down.join(", ")}` : "every probe passing",
    },
    {
      key: "containers",
      label: "Containers",
      value: `${s.containers.filter((c) => c.state === "running").length}`,
      unit: `/ ${s.containers.length}`,
      sub: unhealthy ? `${unhealthy} unhealthy` : "running",
    },
    {
      key: "memory",
      label: "Memory used",
      value: percent(used != null && h.memory_total ? used / h.memory_total : null),
      sub: used != null ? `${bytes(used)} of ${bytes(h.memory_total)}` : "",
      trend: h.memory_24h,
    },
    {
      key: "disk",
      label: "Disk used",
      value: percent(h.disk_used_ratio),
      sub: h.disk_total && h.disk_used_ratio != null ? `${bytes(h.disk_total * (1 - h.disk_used_ratio))} free` : "",
      trend: h.disk_24h,
    },
  ];
}

/** The watched systemd units, plus any other unit systemd reports as failed. */
export function serviceChips(units: Unit[], failed: string[]): Unit[] {
  const watched = new Set(units.map((u) => u.unit));
  return [...units, ...failed.filter((u) => !watched.has(u)).map((unit) => ({ unit, active: "failed" }))];
}

export const unitTone = (active: string): Tone => (active === "active" ? "good" : active === "failed" ? "critical" : "warning");

export const unitLabel = (u: Unit): string => (u.active === "active" ? u.unit : `${u.unit} · ${u.active}`);
