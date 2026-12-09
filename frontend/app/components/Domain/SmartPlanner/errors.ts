interface ApiErrorShape {
  response?: { data?: { detail?: unknown } };
}

/** Pulls the backend validation message (FastAPI 422 detail) out of a failed request, else returns the fallback. */
export function apiErrorMessage(error: unknown, fallback: string): string {
  const detail = (error as ApiErrorShape | null)?.response?.data?.detail;
  if (typeof detail === "string" && detail) return detail;
  if (Array.isArray(detail)) {
    const msgs = detail.map(d => (d as { msg?: unknown })?.msg).filter((m): m is string => typeof m === "string");
    if (msgs.length) return msgs.join("; ");
  }
  return fallback;
}
