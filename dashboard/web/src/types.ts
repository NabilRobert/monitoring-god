// The API's shapes: /api/state is built by dashboard/state.py, /api/feed by
// dashboard/server.py. Keep the two in step.

export type Overall = "ok" | "warning" | "critical";
export type Point = [time: number, value: number];

export interface Alert {
  fingerprint: string;
  labels: Record<string, string>;
  summary: string;
  runbook: string;
  startsAt: string;
  muted: boolean;
}

export interface AppProbe {
  app: string;
  instance: string;
  up: boolean;
  status_code: number | null;
  latency_s: number | null;
  cert_days: number | null;
  uptime_24h: number | null;
  availability_28d: number | null;
  budget_left: number | null;
  commits_behind: number | null;
  version_unknown: string | null;
  latency_24h: Point[];
  outages_24h: number[];
}

export interface Host {
  memory_total: number | null;
  memory_available: number | null;
  swap_total: number | null;
  swap_used: number | null;
  disk_total: number | null;
  disk_used_ratio: number | null;
  load1: number | null;
  load5: number | null;
  load15: number | null;
  oom_kills_24h: number | null;
  metrics_age_s: number | null;
  memory_24h: Point[];
  disk_24h: Point[];
  load_24h: Point[];
}

export interface Container {
  id: string;
  name: string;
  image?: string;
  project?: string;
  state: string;
  health?: string | null;
  restarts?: number;
  restart_policy?: string;
  exit_code?: number | null;
  /** Unhealthy, or stopped when it should run (dashboard/state.py). */
  attention: boolean;
  memory_limit?: number | null;
  memory?: number;
  cpu?: number;
}

export interface Unit {
  unit: string;
  active: string;
}

export interface PipelineCheck {
  name: string;
  ok: boolean;
  detail: string;
}

export interface State {
  generated_at: number;
  host_label: string;
  overall: Overall;
  firing: Alert[];
  events: Alert[];
  notes: string[];
  apps: AppProbe[];
  host: Partial<Host>;
  server: { cpus: number | null; uptime_s: number | null; reboot_required: boolean | null };
  containers: Container[];
  units: Unit[];
  failed_units: string[];
  pipeline: PipelineCheck[];
  errors: Record<string, string>;
}

export interface FeedAlert {
  status: string;
  labels: Record<string, string>;
  annotations: Record<string, string>;
  startsAt: string;
  endsAt: string;
}

export interface FeedMessage {
  id: number;
  received_at: number;
  status: string;
  receiver: string;
  commonLabels: Record<string, string>;
  alerts: FeedAlert[];
  truncated: number;
}

export interface FeedBucket {
  bucket: number;
  page: number;
  ticket: number;
  resolved: number;
}

export interface FeedPage {
  items: FeedMessage[];
  next: number | null;
  // Only on the first page:
  buckets?: FeedBucket[];
  since?: number;
  bucket_s?: number;
  n_buckets?: number;
}

export type FeedRange = "24h" | "7d" | "30d";
export type FeedKind = "" | "page" | "ticket" | "resolved";

export interface FeedFilters {
  range: FeedRange;
  kind: FeedKind;
  q: string;
}

/** /api/traffic: the front Caddy's requests, counted per site (ADR-015). */
export interface TrafficSite {
  site: string;
  /** Pages people opened in the range: not bots, not probes. */
  views: number;
  visitors_per_day: number;
  requests: number;
  error_ratio: number | null;
  bot_ratio: number | null;
  p95_s: number | null;
  bytes: number;
  scanner_hits: number;
  /** Page views per step (an hour, or a day), the last ending now. */
  bars: Point[];
}

export interface TrafficPage {
  site: string;
  path: string;
  views: number;
}

export interface TrafficCountry {
  country: string;
  views: number;
}

export interface Traffic {
  range: FeedRange;
  window_s?: number;
  step_s?: number;
  sites: TrafficSite[];
  top_pages: TrafficPage[];
  countries: TrafficCountry[];
  last_request_age_s?: number | null;
  error?: string;
}

/** /api/chat: the chat's copy and the alerts as one stream (ADR-017).
 * Fern's messages come as blocks of styled spans, never as HTML. */
export interface ChatSpan {
  t: string;
  b?: boolean;
  i?: boolean;
  u?: boolean;
  s?: boolean;
  code?: boolean;
  spoiler?: boolean;
  /** Only ever an https:// address (dashboard/chat.py). */
  href?: string;
}

export interface ChatBlock {
  kind: "text" | "quote" | "pre";
  spans: ChatSpan[];
}

interface ChatBase {
  /** "c12" for the chat's copy, "a34" for an alert: unique in the stream. */
  key: string;
  at: number;
}

export interface ChatLine extends ChatBase {
  /** arthur: typed; tap: a button he tapped; fern: her message; note: an event. */
  type: "arthur" | "tap" | "fern" | "note";
  edited: boolean;
  deleted: boolean;
  text?: string;
  blocks?: ChatBlock[];
  buttons?: string[][];
  level?: "info" | "warning";
}

export interface ChatAlert extends ChatBase {
  type: "alert";
  alert: FeedMessage;
}

export type ChatItem = ChatLine | ChatAlert;

export interface ChatPage {
  items: ChatItem[];
  /** Pass as `before` for the page before this one; null when there's none. */
  older: number | null;
  /** Where the next look for changes starts. */
  seq: number;
  alert: number;
}
