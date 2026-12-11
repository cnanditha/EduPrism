// One place for every call to the backend.
const BASE = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

async function get<T>(path: string): Promise<T> {
  const res = await fetch(`${BASE}${path}`, { cache: "no-store" });
  if (!res.ok) throw new Error(`${path} failed with ${res.status}`);
  return res.json() as Promise<T>;
}

export type Health = { status: string; database: string; tables: number };
export type LlmPing = { ok: boolean; model: string; reply?: string; error?: string };

export type DocSummary = { id: number; filename: string; status: string; pages: number; error: string | null; chunks: number; by_type: Record<string, number> };
export type Chunk = { id: number; page: number; type: string; text: string; bbox: { x0: number; y0: number; x1: number; y1: number } | null };

async function upload(file: File): Promise<{ id: number; status: string; duplicate: boolean }> {
  const form = new FormData();
  form.append("file", file);
  const res = await fetch(`${BASE}/api/documents`, { method: "POST", body: form });
  if (!res.ok) throw new Error((await res.json().catch(() => null))?.detail ?? `Upload failed (${res.status})`);
  return res.json();
}

export type Course = { id: number; name: string; subjects: number; concepts: number; links: number; patterns: number; misconceptions: number };

export const api = {
  courses: () => get<Course[]>("/api/courses"),
  health: () => get<Health>("/api/health"),
  llmPing: () => get<LlmPing>("/api/llm/ping"),
  upload,
  document: (id: number) => get<DocSummary>(`/api/documents/${id}`),
  documents: () => get<DocSummary[]>("/api/documents"),
  chunks: (id: number) => get<Chunk[]>(`/api/documents/${id}/chunks`),
};
