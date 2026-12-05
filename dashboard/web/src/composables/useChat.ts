import { computed, ref } from "vue";
import { fetchChat } from "../api";
import { merge, ordered } from "../model/chat";
import type { ChatItem } from "../types";
import { usePolling } from "./usePolling";

// Fern answers in a second or two: a look every 5 s keeps the stream live
// for the price of one small query (only what changed comes back).
const EVERY_MS = 5_000;

/** The chat stream: the newest page, then only changes; older pages on demand. */
export function useChat() {
  const known = ref<Record<string, ChatItem>>({});
  const showAlerts = ref(true);
  const older = ref<number | null>(null);
  const loaded = ref(false);
  const failed = ref(false);
  let cursors: { seq: number; alert: number } | null = null;

  const items = computed(() => ordered(known.value, showAlerts.value));

  async function refresh(): Promise<void> {
    try {
      const page = await fetchChat(cursors ? { seq: String(cursors.seq), alert: String(cursors.alert) } : {});
      if (!cursors) older.value = page.older;
      known.value = merge(known.value, page.items);
      cursors = { seq: page.seq, alert: page.alert };
      loaded.value = true;
      failed.value = false;
    } catch {
      failed.value = true;
    }
  }

  async function loadOlder(): Promise<void> {
    if (older.value === null) return;
    const page = await fetchChat({ before: String(older.value) });
    known.value = merge(known.value, page.items);
    older.value = page.older;
  }

  usePolling(refresh, EVERY_MS);
  return { items, showAlerts, older, loaded, failed, loadOlder };
}
