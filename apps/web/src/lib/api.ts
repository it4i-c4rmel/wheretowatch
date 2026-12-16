const API_INTERNAL_URL = process.env.API_INTERNAL_URL ?? "http://localhost:8000";

export type ApiHealth = { ok: true; version: string; environment: string } | { ok: false };

/** Server-side check that the FastAPI service is reachable. Never throws. */
export async function getApiHealth(): Promise<ApiHealth> {
  try {
    const res = await fetch(`${API_INTERNAL_URL}/health`, {
      cache: "no-store",
      signal: AbortSignal.timeout(2000),
    });
    if (!res.ok) return { ok: false };
    const body = (await res.json()) as { version: string; environment: string };
    return { ok: true, version: body.version, environment: body.environment };
  } catch {
    return { ok: false };
  }
}
