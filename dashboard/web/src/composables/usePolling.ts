import { onMounted, onUnmounted } from "vue";

/** Runs `task` now and every `intervalMs` while the tab is visible; when the
 * tab comes back, runs it at once so the page is never stale on return. */
export function usePolling(task: () => Promise<void> | void, intervalMs: number): void {
  let timer: ReturnType<typeof setInterval> | undefined;
  const start = () => {
    stop();
    void task();
    timer = setInterval(() => void task(), intervalMs);
  };
  const stop = () => clearInterval(timer);
  const onVisibility = () => (document.hidden ? stop() : start());

  onMounted(() => {
    start();
    document.addEventListener("visibilitychange", onVisibility);
  });
  onUnmounted(() => {
    stop();
    document.removeEventListener("visibilitychange", onVisibility);
  });
}
