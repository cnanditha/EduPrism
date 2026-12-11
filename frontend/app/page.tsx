"use client";
import { useEffect, useState } from "react";
import { api, Course, Health, LlmPing } from "@/lib/api";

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
    </main>
  );
}
