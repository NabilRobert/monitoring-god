import { ref, watch } from "vue";
import { fetchTraffic } from "../api";
import type { FeedRange, Traffic } from "../types";
import { usePolling } from "./usePolling";

// The server caches each range for a minute: asking more often gains nothing.
const EVERY_MS = 60_000;

/** The traffic counts for the chosen range, polled: the Traffic page's
 * (7 days to start), and the Apps page's (24 h, beside the probes). */
export function useTraffic(initial: FeedRange = "7d") {
  const range = ref<FeedRange>(initial);
  const traffic = ref<Traffic | null>(null);
  const failed = ref(false);

  async function refresh(): Promise<void> {
    try {
      traffic.value = await fetchTraffic(range.value);
      failed.value = false;
    } catch {
      failed.value = true;
    }
  }

  watch(range, () => void refresh());
  usePolling(refresh, EVERY_MS);
  return { range, traffic, failed };
}
