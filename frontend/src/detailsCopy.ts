import { responseDetails } from "./responseDetails";
import type { DetailsTab } from "./uiLayout";

export function detailsTabText(
  tab: DetailsTab,
  details: Record<string, unknown> | null | undefined,
): string {
  if (tab === "tool") {
    return JSON.stringify(details?.tool_calls || details?.execution || [], null, 2);
  }
  if (tab === "errors") {
    return JSON.stringify(details?.errors || [], null, 2);
  }
  const { summary, message } = responseDetails(details);
  if (summary && message) return `${summary}\n\n${message}`;
  return summary || message;
}

export function detailsTabHasContent(
  tab: DetailsTab,
  details: Record<string, unknown> | null | undefined,
): boolean {
  return detailsTabText(tab, details).length > 0;
}

export function detailsCopyLabel(tab: DetailsTab): string {
  if (tab === "tool") return "Copy tool call";
  if (tab === "errors") return "Copy errors";
  return "Copy response";
}
