import { reactive } from "vue";

export interface TipRow {
  text: string;
  /** A short colored stroke before the row, keying a series. */
  color?: string;
}

/** One tooltip for the whole page (TooltipLayer.vue draws it). Values lead,
 * labels follow: `value` is the strong line. */
export const tooltip = reactive({
  visible: false,
  x: 0,
  y: 0,
  value: "",
  rows: [] as TipRow[],
});

export function showTooltip(x: number, y: number, value: string, rows: TipRow[]): void {
  Object.assign(tooltip, { visible: true, x, y, value, rows });
}

export function hideTooltip(): void {
  tooltip.visible = false;
}
