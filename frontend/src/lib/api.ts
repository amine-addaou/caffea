export interface BackendLiveness {
  status: "ok";
  service: string;
  version: string;
  timestamp: string;
}

const API_BASE =
  process.env.NEXT_PUBLIC_API_BASE_URL?.replace(/\/$/, "") ??
  "http://localhost:8000/api/v1";

export async function fetchBackendLiveness(
  signal?: AbortSignal
): Promise<BackendLiveness | null> {
  try {
    const response = await fetch(`${API_BASE}/health/live`, {
      method: "GET",
      headers: { Accept: "application/json" },
      cache: "no-store",
      signal,
    });
    if (!response.ok) {
      return null;
    }
    return (await response.json()) as BackendLiveness;
  } catch {
    return null;
  }
}
