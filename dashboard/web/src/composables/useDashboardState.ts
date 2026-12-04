import { ref } from "vue";
import { fetchState } from "../api";
import type { State } from "../types";
import { usePolling } from "./usePolling";

const EVERY_MS = 30_000;

/** /api/state, refreshed every 30 s. A failed refresh keeps the last state. */
export function useDashboardState() {
  const state = ref<State | null>(null);
  const failed = ref(false);
  const loading = ref(false);

  async function refresh(): Promise<void> {
    loading.value = true;
    try {
      state.value = await fetchState();
      failed.value = false;
    } catch {
      failed.value = true;
    } finally {
      loading.value = false;
    }
  }

  usePolling(refresh, EVERY_MS);
  return { state, failed, loading, refresh };
}
