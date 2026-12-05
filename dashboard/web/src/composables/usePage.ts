import { ref } from "vue";

// One page per section, picked by the address's hash (#apps), so the back
// button, a bookmark and a shared link all land on the same page.
export const PAGES = [
  { id: "now", label: "Now", title: "Overview" },
  { id: "apps", label: "Apps", title: "Apps" },
  { id: "traffic", label: "Traffic", title: "Traffic" },
  { id: "server", label: "Server", title: "Server" },
  { id: "chat", label: "Chat", title: "Chat with Fern" },
  { id: "feed", label: "Feed", title: "Alerts feed" },
] as const;

export type Page = (typeof PAGES)[number]["id"];

function fromHash(): Page {
  const id = location.hash.replace(/^#\/?/, "");
  return PAGES.find((p) => p.id === id)?.id ?? "now";
}

const page = ref<Page>(fromHash());

window.addEventListener("hashchange", () => {
  page.value = fromHash();
  // A new page starts at its top, not where the last one was scrolled to.
  window.scrollTo({ top: 0, behavior: "instant" });
});

/** The page's name, as the header and the tab show it. */
export const pageTitle = (id: Page): string => PAGES.find((p) => p.id === id)?.title ?? "";

/** The page on screen. */
export function usePage() {
  return { page };
}
