// The Telegram copy, from /api/feed: the chart's columns and each message's
// parts, laid out like deploy/alertmanager/templates/telegram.tmpl.
import { clock, day, plural } from "../format";
import type { FeedAlert, FeedFilters, FeedMessage, FeedPage } from "../types";

export type MessageKind = "page" | "ticket" | "resolved";

export const MESSAGE_KINDS: readonly { key: MessageKind; label: string }[] = [
  { key: "page", label: "Page" },
  { key: "ticket", label: "Ticket" },
  { key: "resolved", label: "Resolved" },
];

export interface FeedColumn {
  /** Start of the hour or day, ms. */
  start: number;
  counts: Record<MessageKind, number>;
  total: number;
  label: string;
}

export interface FeedChart {
  columns: FeedColumn[];
  peak: number;
  total: number;
  paged: number;
  hourly: boolean;
  n: number;
}

/** Messages per hour (24 h) or per day, stacked by kind. */
export function feedChart(p: FeedPage): FeedChart {
  const n = p.n_buckets ?? 0;
  const size = p.bucket_s ?? 86400;
  const since = p.since ?? 0;
  const byIndex = new Map((p.buckets ?? []).map((b) => [b.bucket, b]));
  const hourly = size === 3600;
  const columns = Array.from({ length: n }, (_, i) => {
    const b = byIndex.get(i) ?? { page: 0, ticket: 0, resolved: 0 };
    const start = (since + i * size) * 1000;
    const counts = { page: b.page, ticket: b.ticket, resolved: b.resolved };
    return { start, counts, total: b.page + b.ticket + b.resolved, label: hourly ? clock(start) : day(start) };
  });
  return {
    columns,
    peak: Math.max(1, ...columns.map((c) => c.total)),
    total: columns.reduce((s, c) => s + c.total, 0),
    paged: columns.reduce((s, c) => s + c.counts.page, 0),
    hourly,
    n,
  };
}

export const feedChartTitle = (c: FeedChart): string =>
  c.hourly ? "Messages per hour, last 24 h" : `Messages per day, last ${c.n} days`;

/** A column for a screen reader. */
export const describeColumn = (c: FeedColumn): string =>
  `${c.label}: ${plural(c.total, "message")}, ${c.counts.page} paged, ${c.counts.ticket} tickets, ${c.counts.resolved} resolved`;

/** "Dec 5 08:00–09:00 WIB" for an hour, "Dec 5 (WIB)" for a day. */
export const columnSpan = (c: FeedColumn, hourly: boolean): string =>
  hourly ? `${day(c.start)} ${c.label}–${clock(c.start + 3_600_000)} WIB` : `${c.label} (WIB)`;

export function feedEmptyText(filters: FeedFilters): string {
  return filters.q || filters.kind
    ? "No messages match these filters."
    : "No messages in this range. Each Telegram message lands here too, once Alertmanager's webhook to the dashboard is on.";
}

export function messageKind(m: FeedMessage): MessageKind {
  if (m.status === "resolved") return "resolved";
  return m.commonLabels.severity === "page" ? "page" : "ticket";
}

/** The context line: host, app, user, and how many alerts. */
export function messageContext(m: FeedMessage): string {
  const l = m.commonLabels;
  const n = m.alerts.length;
  return [l.host, l.app, l.user && `user ${l.user}`, n > 1 && `${n} alerts`].filter(Boolean).join(" · ");
}

export function splitAlerts(m: FeedMessage): { firing: FeedAlert[]; resolved: FeedAlert[] } {
  return {
    firing: m.alerts.filter((a) => a.status === "firing"),
    resolved: m.alerts.filter((a) => a.status === "resolved"),
  };
}

export const sortedLabels = (m: FeedMessage): [string, string][] =>
  Object.entries(m.commonLabels).sort(([a], [b]) => a.localeCompare(b));
