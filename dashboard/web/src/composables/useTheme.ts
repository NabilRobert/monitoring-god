import { ref, watchEffect } from "vue";

export type Theme = "auto" | "light" | "dark";
const ORDER: Theme[] = ["auto", "light", "dark"];
const KEY = "theme";

const stored = localStorage.getItem(KEY);
const theme = ref<Theme>(ORDER.includes(stored as Theme) ? (stored as Theme) : "auto");

watchEffect(() => {
  const root = document.documentElement;
  if (theme.value === "auto") delete root.dataset.theme;
  else root.dataset.theme = theme.value;
  localStorage.setItem(KEY, theme.value);
  const brand = getComputedStyle(root).getPropertyValue("--brand").trim();
  document.querySelector('meta[name="theme-color"]')?.setAttribute("content", brand || "#3f3163");
});

/** Automatic (the OS setting), light or dark, remembered on this device. */
export function useTheme() {
  const cycle = () => {
    theme.value = ORDER[(ORDER.indexOf(theme.value) + 1) % ORDER.length] ?? "auto";
  };
  return { theme, cycle };
}
