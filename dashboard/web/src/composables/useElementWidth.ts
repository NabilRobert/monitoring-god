import { onMounted, onUnmounted, ref, type Ref } from "vue";

/** The element's width in CSS pixels, kept current as it resizes. */
export function useElementWidth(target: Ref<HTMLElement | null>, fallback = 300): Ref<number> {
  const width = ref(fallback);
  const observer = new ResizeObserver(([entry]) => {
    if (entry) width.value = Math.max(1, Math.round(entry.contentRect.width));
  });
  onMounted(() => target.value && observer.observe(target.value));
  onUnmounted(() => observer.disconnect());
  return width;
}
