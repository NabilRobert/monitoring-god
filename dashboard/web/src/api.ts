import type { ChatPage, FeedFilters, FeedPage, FeedRange, State, Traffic } from "./types";

export class SignedOut extends Error {}

const RELOAD_KEY = "reloadedAt";

async function getJSON<T>(url: string): Promise<T> {
  const resp = await fetch(url, { credentials: "same-origin", headers: { Accept: "application/json" } });
  if (resp.status === 401) {
    // The login rotated: reload, and the gate shows its sign-in page. Once
    // per 30 s at most, so a gate outage can't cause a reload loop.
    const last = Number(sessionStorage.getItem(RELOAD_KEY) ?? 0);
    if (Date.now() - last > 30_000) {
      sessionStorage.setItem(RELOAD_KEY, String(Date.now()));
      location.reload();
    }
    throw new SignedOut();
  }
  if (!resp.ok) throw new Error(`${url}: HTTP ${resp.status}`);
  return (await resp.json()) as T;
}

export const fetchState = () => getJSON<State>("/api/state");

export const fetchTraffic = (range: FeedRange) => getJSON<Traffic>(`/api/traffic?range=${range}`);

export function fetchFeed(filters: FeedFilters, before?: number): Promise<FeedPage> {
  const params = new URLSearchParams({ range: filters.range, kind: filters.kind, q: filters.q.trim() });
  if (before) params.set("before", String(before));
  return getJSON<FeedPage>(`/api/feed?${params}`);
}

/** The newest page, the page `before` a time, or what changed since `seq` and `alert`. */
export const fetchChat = (params: Record<string, string>) =>
  getJSON<ChatPage>(`/api/chat?${new URLSearchParams(params)}`);
