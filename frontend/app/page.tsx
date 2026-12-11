"use client";
import { useEffect, useState } from "react";
import { api, Chunk, Course, DocSummary, Health, LlmPing } from "@/lib/api";

function Dot({ ok }: { ok: boolean | null }) {
  const c = ok === null ? "bg-outside" : ok ? "bg-known" : "bg-fresh";
  return <span className={`inline-block h-3 w-3 rounded-full ${c}`} />;
}

export default function Home() {
  const [health, setHealth] = useState<Health | null>(null);
  const [healthErr, setHealthErr] = useState(false);
  const [ping, setPing] = useState<LlmPing | null>(null);
  const [loading, setLoading] = useState(false);
  const [courses, setCourses] = useState<Course[] | null>(null);
  const [doc, setDoc] = useState<DocSummary | null>(null);
  const [chunks, setChunks] = useState<Chunk[]>([]);
  const [uploadMsg, setUploadMsg] = useState<string | null>(null);

  useEffect(() => {
    api.health().then(setHealth).catch(() => setHealthErr(true));
    api.courses().then(setCourses).catch(() => setCourses([]));
  }, []);

  async function testAI() {
    setLoading(true); setPing(null);
    try { setPing(await api.llmPing()); }
    catch { setPing({ ok: false, model: "?", error: "Backend not reachable" }); }
    setLoading(false);
  }

  async function onFile(file: File | undefined) {
    if (!file) return;
    setDoc(null); setChunks([]); setUploadMsg("Uploading...");
    try {
      const up = await api.upload(file);
      setUploadMsg(up.duplicate ? "This exact file was uploaded before, so Prism reused the earlier result." : "Reading the PDF...");
      let d = await api.document(up.id);
      for (let i = 0; i < 120 && (d.status === "pending" || d.status === "processing"); i++) {
        await new Promise((r) => setTimeout(r, 1000));
        d = await api.document(up.id);
      }
      setDoc(d);
      if (d.status === "ready") setChunks(await api.chunks(up.id));
    } catch (e) {
      setUploadMsg(e instanceof Error ? e.message : "Upload failed");
    }
  }

  return (
    <main className="mx-auto max-w-2xl px-6 py-14">
      <h1 className="font-display text-5xl uppercase tracking-wide">Prism</h1>
      <p className="mt-2 text-lg">Read any chapter through what you already know.</p>

      <section className="mt-10 rounded-xl bg-card p-6 shadow-sm">
        <h2 className="font-semibold">Phase 0: setup check</h2>

        <div className="mt-4 flex items-center gap-3">
          <Dot ok={healthErr ? false : health ? true : null} />
          <span>
            Backend + database:{" "}
            {healthErr ? "not reachable (is uvicorn running?)" : health ? `OK (${health.database}, ${health.tables} tables)` : "checking..."}
          </span>
        </div>

        <div className="mt-4 flex items-center gap-3">
          <Dot ok={ping ? ping.ok : null} />
          <span>
            AI model:{" "}
            {ping ? (ping.ok ? `${ping.model} says: "${ping.reply}"` : ping.error) : "not tested yet"}
          </span>
        </div>

        <button
          onClick={testAI} disabled={loading}
          className="mt-6 rounded-lg bg-ink px-5 py-2 font-semibold text-paper disabled:opacity-50"
        >
          {loading ? "Waiting for the model (first call is slow)..." : "Test the AI"}
        </button>
      </section>

      <section className="mt-6 rounded-xl bg-card p-6 shadow-sm">
        <h2 className="font-semibold">Phase 1: course data</h2>
        {courses === null && <p className="mt-4">checking...</p>}
        {courses !== null && courses.length === 0 && (
          <p className="mt-4">
            No course loaded yet. In the backend window run:{" "}
            <code className="rounded bg-paper px-1">python ../scripts/load_seeds.py --course demo</code>
          </p>
        )}
        {courses?.map((c) => (
          <div key={c.id} className="mt-4 flex items-start gap-3">
            <span className="mt-1.5 inline-block h-3 w-3 shrink-0 rounded-full bg-known" />
            <div>
              <div className="font-medium">{c.name}</div>
              <div className="text-sm">
                {c.subjects} subjects, {c.concepts} concepts, {c.links} cross-subject links,{" "}
                {c.misconceptions} misconceptions, {c.patterns} question patterns
              </div>
            </div>
          </div>
        ))}
      </section>

      <section className="mt-6 rounded-xl bg-card p-6 shadow-sm">
        <h2 className="font-semibold">Phase 2: read a chapter</h2>
        <p className="mt-2 text-sm">Upload a PDF. Prism splits it into headings, paragraphs, equations and worked examples.</p>
        <input
          type="file" accept="application/pdf"
          onChange={(e) => onFile(e.target.files?.[0])}
          className="mt-4 block w-full text-sm file:mr-4 file:rounded-lg file:border-0 file:bg-ink file:px-4 file:py-2 file:font-semibold file:text-paper"
        />
        {uploadMsg && !doc && <p className="mt-3 text-sm">{uploadMsg}</p>}
        {doc && doc.status === "failed" && <p className="mt-3 text-sm text-red-800">Could not read this PDF: {doc.error}</p>}
        {doc && doc.status === "ready" && (
          <div className="mt-4">
            <div className="flex items-start gap-3">
              <span className="mt-1.5 inline-block h-3 w-3 shrink-0 rounded-full bg-known" />
              <div>
                <div className="font-medium">{doc.filename}</div>
                <div className="text-sm">
                  {doc.pages} pages, {doc.chunks} chunks:{" "}
                  {Object.entries(doc.by_type).map(([k, v]) => `${v} ${k}`).join(", ")}
                </div>
              </div>
            </div>
            <ul className="mt-4 max-h-80 overflow-y-auto rounded-lg bg-paper/60 p-3 text-sm">
              {chunks.map((c) => (
                <li key={c.id} className="flex gap-2 border-b border-olive/40 py-1.5 last:border-0">
                  <span className="w-8 shrink-0 text-xs opacity-60">p{c.page}</span>
                  <span className={`w-20 shrink-0 rounded px-1.5 text-center text-xs font-semibold ${c.type === "equation" ? "bg-bridge" : c.type === "example" ? "bg-fresh" : c.type === "heading" || c.type === "title" ? "bg-ink text-paper" : "bg-outside"}`}>{c.type}</span>
                  <span className="truncate">{c.text}</span>
                </li>
              ))}
            </ul>
          </div>
        )}
      </section>
    </main>
  );
}
