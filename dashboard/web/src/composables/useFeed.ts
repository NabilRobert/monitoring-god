import { reactive, ref, watch } from "vue";
import { fetchFeed } from "../api";
import type { FeedFilters, FeedMessage, FeedPage } from "../types";
import { usePolling } from "./usePolling";

const EVERY_MS = 30_000;
const SEARCH_DEBOUNCE_MS = 300;

/** The Telegram copy: the first page and its chart, polled; older pages on demand. */
export function useFeed() {
  const filters = reactive<FeedFilters>({ range: "7d", kind: "", q: "" });
  const items = ref<FeedMessage[]>([]);
  const chart = ref<FeedPage | null>(null);
  const next = ref<number | null>(null);
  const failed = ref(false);
  let olderLoaded = false;

  async function refresh(): Promise<void> {
    try {
      const page = await fetchFeed(filters);
      chart.value = page;
      failed.value = false;
      if (olderLoaded) {
        // Older pages are open below: only add what's new on top.
        const top = items.value[0]?.id ?? 0;
        items.value = [...page.items.filter((m) => m.id > top), ...items.value];
      } else {
        items.value = page.items;
        next.value = page.next;
      }
    } catch {
      failed.value = true;
    }
  }

  async function loadOlder(): Promise<void> {
    if (next.value === null) return;
    const page = await fetchFeed(filters, next.value);
    items.value = [...items.value, ...page.items];
    next.value = page.next;
    olderLoaded = true;
  }

  function reset(): void {
    olderLoaded = false;
    void refresh();
  }

  let typing: ReturnType<typeof setTimeout> | undefined;
  watch(() => [filters.range, filters.kind], reset);
  watch(
    () => filters.q,
    () => {
      clearTimeout(typing);
      typing = setTimeout(reset, SEARCH_DEBOUNCE_MS);
    },
  );

  usePolling(refresh, EVERY_MS);
  return { filters, items, chart, next, failed, refresh: reset, loadOlder };
}
