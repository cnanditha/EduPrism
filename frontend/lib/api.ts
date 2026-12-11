// One place for every call to the backend.
const BASE = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

async function get<T>(path: string): Promise<T> {
  const res = await fetch(`${BASE}${path}`, { cache: "no-store" });
  if (!res.ok) throw new Error(`${path} failed with ${res.status}`);
  return res.json() as Promise<T>;
}

export type Health = { status: string; database: string; tables: number };
export type LlmPing = { ok: boolean; model: string; reply?: string; error?: string };

export type Course = { id: number; name: string; subjects: number; concepts: number; links: number; patterns: number; misconceptions: number };

export const api = {
  courses: () => get<Course[]>("/api/courses"),
  health: () => get<Health>("/api/health"),
  llmPing: () => get<LlmPing>("/api/llm/ping"),
};
