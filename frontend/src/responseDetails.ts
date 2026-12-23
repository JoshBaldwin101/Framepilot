export type ResponseDetails = {
  summary: string;
  message: string;
};

function asText(value: unknown): string {
  return typeof value === "string" ? value : "";
}

export function responseDetails(details: Record<string, unknown> | null | undefined): ResponseDetails {
  return {
    summary: asText(details?.reasoning_summary),
    message: asText(details?.response),
  };
}
