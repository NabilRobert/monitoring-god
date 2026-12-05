// The containers, from /api/state: grouped by compose project, each with a
// health word and its usage.
import { bytes, plural } from "../format";
import type { Container } from "../types";
import type { Tone } from "./status";

export interface ContainerGroup {
  name: string;
  items: Container[];
  memory: number;
  problem: boolean;
}

const memory = (cs: Container[]): number => cs.reduce((sum, c) => sum + (c.memory ?? 0), 0);

/** Whatever runs, grouped by compose project: nothing to list by hand.
 * Groups with a problem come first, then the heaviest. */
export function groupContainers(containers: Container[]): ContainerGroup[] {
  const byProject = new Map<string, Container[]>();
  for (const c of containers) {
    const key = c.project || "no project";
    byProject.set(key, [...(byProject.get(key) ?? []), c]);
  }
  return [...byProject.entries()]
    .map(([name, items]) => ({ name, items, memory: memory(items), problem: items.some((c) => c.attention) }))
    .sort((a, b) => Number(b.problem) - Number(a.problem) || b.memory - a.memory);
}

export const containersHint = (containers: Container[], groups: ContainerGroup[]): string =>
  `${plural(containers.length, "container")} in ${plural(groups.length, "project")}`;

/** Inside its project's group, "framed-framed-1" reads as "framed-1". */
export function shortName(c: Container): string {
  return c.project && c.name.startsWith(`${c.project}-`) ? c.name.slice(c.project.length + 1) : c.name;
}

/** A stopped one-off job that exited cleanly is quiet; one that should run is not. */
export function containerHealth(c: Container): { tone: Tone; word: string } {
  if (c.state !== "running") return { tone: c.attention ? "critical" : "muted", word: c.state || "stopped" };
  if (c.health === "unhealthy") return { tone: "critical", word: "unhealthy" };
  if (c.health === "starting") return { tone: "warning", word: "starting" };
  return { tone: "good", word: c.health ?? "running" };
}

/** "/ 954 MiB · 4.0% CPU · 2 restarts" after the memory in use. */
export function containerUsage(c: Container): string {
  const parts = [c.memory_limit ? `/ ${bytes(c.memory_limit)}` : "· no cap"];
  if (c.cpu != null) parts.push(`· ${(c.cpu * 100).toFixed(c.cpu < 0.1 ? 1 : 0)}% CPU`);
  if (c.restarts) parts.push(`· ${c.restarts} restarts`);
  return parts.join(" ");
}
