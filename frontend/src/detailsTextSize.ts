export const DETAILS_TEXT_SIZES = [12, 14, 16, 18, 20, 24] as const;
export const DETAILS_TEXT_SIZE_DEFAULT = 14;
export const DETAILS_TEXT_SIZE_STORAGE_KEY = "framepilot.detailsTextSize";
export const DETAILS_TEXT_LINE_HEIGHT = 1.45;
const COLLAPSED_LINE_COUNT = 7;
const COLLAPSED_PADDING_PX = 16;

export type DetailsTextSize = (typeof DETAILS_TEXT_SIZES)[number];

export function isDetailsTextSize(value: number): value is DetailsTextSize {
  return (DETAILS_TEXT_SIZES as readonly number[]).includes(value);
}

export function clampDetailsTextSize(size: number): DetailsTextSize {
  if (!Number.isFinite(size)) return DETAILS_TEXT_SIZE_DEFAULT;
  let nearest: DetailsTextSize = DETAILS_TEXT_SIZES[0];
  let best = Math.abs(size - nearest);
  for (const option of DETAILS_TEXT_SIZES) {
    const distance = Math.abs(size - option);
    if (distance < best) {
      nearest = option;
      best = distance;
    }
  }
  return nearest;
}

export function readStoredDetailsTextSize(): DetailsTextSize {
  try {
    const raw = localStorage.getItem(DETAILS_TEXT_SIZE_STORAGE_KEY);
    if (!raw) return DETAILS_TEXT_SIZE_DEFAULT;
    return clampDetailsTextSize(Number(raw));
  } catch {
    return DETAILS_TEXT_SIZE_DEFAULT;
  }
}

export function persistDetailsTextSize(size: number): void {
  try {
    localStorage.setItem(DETAILS_TEXT_SIZE_STORAGE_KEY, String(clampDetailsTextSize(size)));
  } catch {
    // Ignore storage failures; the current size still applies.
  }
}

export function stepDetailsTextSize(current: number, direction: -1 | 1): DetailsTextSize {
  const size = clampDetailsTextSize(current);
  const index = DETAILS_TEXT_SIZES.indexOf(size);
  const next = Math.min(DETAILS_TEXT_SIZES.length - 1, Math.max(0, index + direction));
  return DETAILS_TEXT_SIZES[next];
}

export function collapsedDetailsMaxHeight(fontSizePx: number): number {
  const size = clampDetailsTextSize(fontSizePx);
  return Math.round(size * DETAILS_TEXT_LINE_HEIGHT * COLLAPSED_LINE_COUNT + COLLAPSED_PADDING_PX);
}
