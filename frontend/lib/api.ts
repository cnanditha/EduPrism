// One place for every call to the backend.
const BASE = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

async function get<T>(path: string): Promise<T> {
  const res = await fetch(`${BASE}${path}`, { cache: "no-store" });
  if (!res.ok) throw new Error(`${path} failed with ${res.status}`);
  return res.json() as Promise<T>;
}

export type Health = { status: string; database: string; tables: number };
export type LlmPing = { ok: boolean; model: string; reply?: string; error?: string };

export const api = {
  health: () => get<Health>("/api/health"),
  llmPing: () => get<LlmPing>("/api/llm/ping"),
};
