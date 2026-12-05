import { ref, watchEffect } from "vue";

export type Theme = "dark" | "light" | "auto";
const ORDER: Theme[] = ["dark", "light", "auto"];
const KEY = "theme";

const stored = localStorage.getItem(KEY);
// Dark is the dashboard's own look, so it's the default.
const theme = ref<Theme>(ORDER.includes(stored as Theme) ? (stored as Theme) : "dark");
const prefersLight = window.matchMedia("(prefers-color-scheme: light)");
const deviceLight = ref(prefersLight.matches);
prefersLight.addEventListener("change", (e) => (deviceLight.value = e.matches));

watchEffect(() => {
  const root = document.documentElement;
  const resolved = theme.value === "auto" ? (deviceLight.value ? "light" : "dark") : theme.value;
  root.dataset.theme = resolved;
  localStorage.setItem(KEY, theme.value);
  const chrome = getComputedStyle(root).getPropertyValue("--color-chrome").trim();
  document.querySelector('meta[name="theme-color"]')?.setAttribute("content", chrome || "#14111e");
});

/** Dark, light or automatic (the device's setting), remembered on this device. */
export function useTheme() {
  const cycle = () => {
    theme.value = ORDER[(ORDER.indexOf(theme.value) + 1) % ORDER.length] ?? "dark";
  };
  return { theme, cycle };
}
