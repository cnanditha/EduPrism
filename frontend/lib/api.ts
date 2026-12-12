// One place for every call to the backend.
const BASE = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

async function get<T>(path: string): Promise<T> {
  const res = await fetch(`${BASE}${path}`, { cache: "no-store" });
  if (!res.ok) throw new Error(`${path} failed with ${res.status}`);
  return res.json() as Promise<T>;
}

export type Health = { status: string; database: string; tables: number };
export type LlmPing = { ok: boolean; model: string; reply?: string; error?: string };

export type DocSummary = {
  id: number;
  filename: string;
  status: string;
  pages: number;
  error: string | null;
  chunks: number;
  tagged_chunks: number;
  by_type: Record<string, number>;
};
export type Chunk = { id: number; page: number; type: string; text: string; bbox: { x0: number; y0: number; x1: number; y1: number } | null };
export type ColouredChunk = {
  chunk_id: number; page: number; colour: "GREY" | "PURPLE" | "GREEN" | "YELLOW" | "RED";
  reason: string; bboxes: { page: number; x0: number; y0: number; x1: number; y1: number }[];
  concept_ids: number[]; text: string;
  chunk_type?: string; // title | heading | paragraph | equation | example
  exam_heat?: number; // 0-5, how often this idea is asked in exams (placeholder data for now)
  notation_changes: {
    rule_key: string;
    from_subject: string;
    to_subject: string;
    original: string;
    converted: string;
    explanation: string;
  }[];
};
export type ColourResult = {
  chunks: ColouredChunk[];
  shrink: { original_pages: number; effective_pages: number; percentage_reduction: number };
};
export type Bridge = {
  selected_concept: { key: string; name: string; equations: string[] };
  familiar_concept: { key: string; name: string; equations: string[] };
  link_type: string; variable_mapping: Record<string, string>; relationship: string; breaks: string;
};
export type Mcq = {
  id: number; pattern: { key: string; name: string }; concept?: { key: string; name: string }; variants_left?: number; stem: string;
  options: { label: string; text: string }[]; confidence_required: boolean;
};
export type McqSubmission = {
  attempt_id: number; correct: boolean; duplicate: boolean; correct_option: string;
  explanation: string; mastery: { concept_key: string; mastery: number; blind_spot: boolean }[];
};
export type Student = { id: number; name: string };
export type ChatMessage = {
  id?: number;
  role: "user" | "assistant";
  content: string;
  source_pages?: number[];
};
export type ChatResponse = { answer: string; source_pages: number[] };
export type BlindSpot = {
  misconception_key: string;
  description: string;
  explanation: string;
  concept_key: string;
  concept_name: string;
  incorrect_sure_attempts: number;
};
export type FogPattern = {
  pattern_id: number;
  pattern_key: string;
  pattern_name: string;
  concept_key: string;
  concept_name: string;
  subject: "Physics" | "Chemistry";
  status: "FOG" | "EXPLORED" | "CLEARED" | "PURPLE";
  correct_attempts: number;
  total_attempts: number;
  correct_variants: number;
  axes_covered: string[];
  difficulty: number;
};
export type FogConcept = {
  concept_key: string;
  concept_name: string;
  patterns: FogPattern[];
};
export type FogGroup = { subject: "Physics" | "Chemistry"; concepts: FogConcept[] };
export type FogData = {
  student_id: number;
  patterns: FogPattern[];
  groups: FogGroup[];
  statistics: {
    total: number;
    attempted: number;
    fog: number;
    explored: number;
    cleared: number;
    purple: number;
    cleared_percentage: number;
  };
};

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
  documentsWithDetails: () => get<DocSummary[]>("/api/documents"),
  colours: (id: number) => get<ColourResult>(`/api/documents/${id}/colours`),
  bridge: (chunkId: number) => get<Bridge>(`/api/chunks/${chunkId}/bridge`),
  mcq: async (target: { concept?: string; pattern?: string; chunkId?: number; documentId?: number }): Promise<Mcq> => {
    const q = new URLSearchParams();
    if (target.concept) q.set("concept", target.concept);
    if (target.pattern) q.set("pattern", target.pattern);
    if (target.chunkId) q.set("chunk_id", String(target.chunkId));
    if (target.documentId) q.set("document_id", String(target.documentId));
    const res = await fetch(`${BASE}/api/mcq?${q.toString()}`, { cache: "no-store" });
    if (!res.ok) throw new Error((await res.json().catch(() => null))?.detail ?? "No question available");
    return res.json();
  },
  demoStudent: () => get<Student>("/api/students/demo"),
  blindSpots: (studentId: number) =>
    get<{ student_id: number; blind_spots: BlindSpot[] }>(`/api/blind-spots?student_id=${studentId}`),
  fogOfWar: (studentId: number) => get<FogData>(`/api/fog-of-war?student_id=${studentId}`),
  chatHistory: (studentId: number, documentId: number) =>
    get<{ messages: ChatMessage[] }>(`/api/chat/history?student_id=${studentId}&document_id=${documentId}`),
  chat: async (body: { student_id: number; document_id: number; message: string; chunk_id?: number }): Promise<ChatResponse> => {
    const res = await fetch(`${BASE}/api/chat`, {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
    });
    if (!res.ok) throw new Error((await res.json().catch(() => null))?.detail ?? "Ask Prism failed");
    return res.json();
  },
  submitMcq: async (body: { question_id: number; option_chosen: string; confidence: string; time_taken: number }): Promise<McqSubmission> => {
    const res = await fetch(`${BASE}/api/mcq/submit`, {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
    });
    if (!res.ok) throw new Error((await res.json().catch(() => null))?.detail ?? "Submission failed");
    return res.json();
  },
};
