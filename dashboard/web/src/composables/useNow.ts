import { onUnmounted, ref, type Ref } from "vue";

/** The current time in seconds, updated every `everyMs`. */
export function useNow(everyMs = 5000): Ref<number> {
  const now = ref(Date.now() / 1000);
  const timer = setInterval(() => (now.value = Date.now() / 1000), everyMs);
  onUnmounted(() => clearInterval(timer));
  return now;
}
