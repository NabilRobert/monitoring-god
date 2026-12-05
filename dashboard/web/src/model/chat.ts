// The chat stream, from /api/chat (ADR-017): merging what each look brings,
// and how each piece of a message is drawn. Fern's messages arrive as
// blocks of styled spans (dashboard/chat.py), so nothing here is HTML.
import { day } from "../format";
import type { ChatBlock, ChatItem, ChatSpan } from "../types";

/** Each item by its key: a later copy of the same message (an edit, a deletion) replaces it. */
export function merge(known: Record<string, ChatItem>, incoming: ChatItem[]): Record<string, ChatItem> {
  const next = { ...known };
  for (const item of incoming) next[item.key] = item;
  return next;
}

/** Oldest first, as a chat reads; alerts left out when they're hidden. */
export function ordered(known: Record<string, ChatItem>, showAlerts: boolean): ChatItem[] {
  return Object.values(known)
    .filter((i) => showAlerts || i.type !== "alert")
    .sort((a, b) => a.at - b.at || (a.key < b.key ? -1 : 1));
}

/** The day to print above an item, when it starts a new one ("Dec 5"). */
export function dayBreak(items: ChatItem[], index: number): string {
  const item = items[index];
  if (!item) return "";
  const today = day(item.at * 1000);
  const before = items[index - 1];
  return !before || day(before.at * 1000) !== today ? today : "";
}

export function spanClass(s: ChatSpan): string[] {
  return [
    s.b ? "font-bold" : "",
    s.i ? "italic" : "",
    s.u ? "underline" : "",
    s.s ? "line-through" : "",
    s.code ? "rounded-[5px] bg-surface-3 px-1 font-mono text-[0.9em]" : "",
    s.spoiler ? "rounded-[4px] bg-ink-3 text-transparent hover:bg-transparent hover:text-inherit" : "",
  ].filter(Boolean);
}

export const BLOCK_CLASS: Record<ChatBlock["kind"], string> = {
  text: "whitespace-pre-wrap wrap-anywhere",
  quote: "whitespace-pre-wrap wrap-anywhere border-l-2 border-accent pl-2.5",
  pre: "overflow-x-auto whitespace-pre rounded-lg bg-surface-3 px-2.5 py-2 font-mono text-13",
};
