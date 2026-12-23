/** Degraded-state message from an AI-backed API response, or null when the reply was fully AI-generated. */
export function degradedNotice(data: { degraded?: boolean; message?: string } | null | undefined): string | null {
  if (!data || !data.degraded || !data.message) return null;
  return data.message;
}
