"use client";

import { Fragment, useEffect, useRef, useState } from "react";
import type { PDFDocumentProxy, PDFPageProxy } from "pdfjs-dist";
import {
  api, BlindSpot, Bridge, ChatMessage, ColouredChunk, ColourResult, DocSummary, FogData, FogPattern,
  Mcq, McqSubmission,
} from "@/lib/api";

const COLOURS: Record<string, { bg: string; border: string; label: string }> = {
  GREY: { bg: "rgba(128,128,128,.28)", border: "#6b7280", label: "Outside syllabus" },
  PURPLE: { bg: "rgba(126,87,194,.32)", border: "#7e57c2", label: "Blind spot" },
  GREEN: { bg: "rgba(46,125,50,.28)", border: "#2e7d32", label: "Mastered" },
  YELLOW: { bg: "rgba(251,192,45,.34)", border: "#e0a800", label: "Known bridge" },
  RED: { bg: "rgba(211,47,47,.28)", border: "#d32f2f", label: "New / unmastered" },
};

// Exam heat: 5 small bars, filled according to 0-5. Hotter = asked more often in exams.
function ExamHeat({ heat, compact = false }: { heat: number; compact?: boolean }) {
  const level = Math.max(0, Math.min(5, Math.round(heat)));
  const w = compact ? 5 : 9, h = compact ? 9 : 14;
  return (
    <span className="inline-flex items-end gap-[2px]" role="img" aria-label={`Exam heat ${level} out of 5`}>
      {[1, 2, 3, 4, 5].map((i) => (
        <span key={i} style={{
          width: w, height: h * (0.55 + 0.09 * i), borderRadius: 1,
          background: i <= level ? (level >= 4 ? "#dc2626" : level >= 2 ? "#f97316" : "#fbbf24") : "#d1d5db",
        }} />
      ))}
    </span>
  );
}

const FOG_STYLES = {
  FOG: { card: "border-slate-300 bg-slate-50", badge: "bg-slate-200 text-slate-700", label: "Fog" },
  EXPLORED: { card: "border-amber-300 bg-amber-50", badge: "bg-amber-200 text-amber-900", label: "Explored" },
  CLEARED: { card: "border-emerald-400 bg-emerald-50", badge: "bg-emerald-700 text-white", label: "Cleared" },
  PURPLE: { card: "border-purple-400 bg-purple-50", badge: "bg-purple-700 text-white", label: "Possible misconception" },
};

function FogDashboard({
  data, filter, onFilter, onPractice,
}: {
  data: FogData;
  filter: "All" | "Physics" | "Chemistry";
  onFilter: (value: "All" | "Physics" | "Chemistry") => void;
  onPractice: (conceptKey: string, patternKey: string) => void;
}) {
  const groups = data.groups.filter((group) => filter === "All" || group.subject === filter);
  return (
    <div className="h-full overflow-y-auto p-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h2 className="text-2xl font-bold">Fog of War</h2>
          <p className="mt-1 text-sm text-slate-600">Question-pattern progress from your stored attempts.</p>
        </div>
        <div className="flex gap-2">
          {(["All", "Physics", "Chemistry"] as const).map((value) => (
            <button
              key={value}
              onClick={() => onFilter(value)}
              className={`rounded-full px-3 py-1 text-sm ${filter === value ? "bg-slate-900 text-white" : "border border-slate-300 bg-white"}`}
            >
              {value}
            </button>
          ))}
        </div>
      </div>

      <div className="mt-5 grid grid-cols-2 gap-3 sm:grid-cols-4">
        {[
          ["Patterns", data.statistics.total],
          ["Attempted", data.statistics.attempted],
          ["Cleared", data.statistics.cleared],
          ["Purple", data.statistics.purple],
        ].map(([label, value]) => (
          <div key={String(label)} className="rounded-xl border border-slate-300 bg-white p-3 shadow-sm">
            <div className="text-xs uppercase tracking-wide text-slate-500">{label}</div>
            <div className="mt-1 text-2xl font-bold">{value}</div>
          </div>
        ))}
      </div>
      <div className="mt-3 rounded-lg border border-emerald-200 bg-emerald-50 p-3 text-sm">
        <b>{data.statistics.cleared_percentage}% cleared</b>
        {" · "}
        {data.statistics.explored} explored
        {" · "}
        {data.statistics.fog} still in fog
      </div>

      {groups.map((group) => (
        <section key={group.subject} className="mt-7">
          <h3 className="text-lg font-bold">{group.subject}</h3>
          {group.concepts.map((concept) => (
            <div key={concept.concept_key} className="mt-3">
              <div className="mb-2 text-sm font-semibold text-slate-600">{concept.concept_name}</div>
              <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
                {concept.patterns.map((pattern: FogPattern) => {
                  const style = FOG_STYLES[pattern.status];
                  return (
                    <button
                      key={pattern.pattern_id}
                      onClick={() => onPractice(pattern.concept_key, pattern.pattern_key)}
                      className={`rounded-xl border p-4 text-left shadow-sm transition hover:-translate-y-0.5 hover:shadow ${style.card}`}
                    >
                      <div className="flex items-start justify-between gap-2">
                        <b className="text-sm leading-5">{pattern.pattern_name}</b>
                        <span className={`shrink-0 rounded-full px-2 py-1 text-[10px] font-bold ${style.badge}`}>{style.label}</span>
                      </div>
                      <div className="mt-3 text-xs text-slate-600">
                        {pattern.correct_attempts} correct / {pattern.total_attempts} attempts
                      </div>
                      <div className="mt-1 text-xs text-slate-500">
                        {pattern.correct_variants} distinct correct variants · {pattern.axes_covered.length} axes
                      </div>
                    </button>
                  );
                })}
              </div>
            </div>
          ))}
        </section>
      ))}
    </div>
  );
}

function PdfPage({
  pdf, pageNumber, zoom, chunks, onChunk,
}: {
  pdf: PDFDocumentProxy; pageNumber: number; zoom: number;
  chunks: ColouredChunk[]; onChunk: (chunk: ColouredChunk) => void;
}) {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const [pageSize, setPageSize] = useState({ width: 700, height: 900 });

  useEffect(() => {
    let cancelled = false;
    async function render() {
      const page: PDFPageProxy = await pdf.getPage(pageNumber);
      const viewport = page.getViewport({ scale: zoom });
      if (cancelled) return;
      setPageSize({ width: viewport.width, height: viewport.height });
      const canvas = canvasRef.current;
      if (!canvas) return;
      const context = canvas.getContext("2d");
      if (!context) return;
      const ratio = window.devicePixelRatio || 1;
      canvas.width = Math.floor(viewport.width * ratio);
      canvas.height = Math.floor(viewport.height * ratio);
      canvas.style.width = `${viewport.width}px`;
      canvas.style.height = `${viewport.height}px`;
      context.setTransform(ratio, 0, 0, ratio, 0, 0);
      await page.render({ canvasContext: context, viewport }).promise;
    }
    render();
    return () => { cancelled = true; };
  }, [pdf, pageNumber, zoom]);

  return (
    <div className="relative mx-auto mb-5 shrink-0 bg-white shadow-xl" style={pageSize}>
      <canvas ref={canvasRef} className="absolute left-0 top-0" />
      {chunks.filter((chunk) => chunk.bboxes.some((box) => box.page === pageNumber)).map((chunk) =>
        chunk.bboxes.filter((box) => box.page === pageNumber).map((box, index) => {
          const style = COLOURS[chunk.colour];
          return (
            <Fragment key={`${chunk.chunk_id}-${index}`}>
              <button
                key={`${chunk.chunk_id}-${index}`}
                title={`${chunk.colour}: ${chunk.reason}`}
                aria-label={`${chunk.colour} paragraph`}
                onClick={() => onChunk(chunk)}
                className="absolute z-10 cursor-pointer transition hover:brightness-95"
                style={{
                  left: `${box.x0 * 100}%`, top: `${box.y0 * 100}%`,
                  width: `${(box.x1 - box.x0) * 100}%`, height: `${(box.y1 - box.y0) * 100}%`,
                  background: style.bg, border: `1px solid ${style.border}`, borderRadius: 3,
                }}
              />
              {(chunk.exam_heat ?? 0) > 0 && chunk.colour !== "GREY" && (
                <span
                  key={`${chunk.chunk_id}-${index}-heat`}
                  title={`Exam heat ${chunk.exam_heat}/5: how often this idea is asked in exams`}
                  className="pointer-events-none absolute z-20"
                  style={{ right: `${(1 - box.x0) * 100 + 0.8}%`, top: `${box.y0 * 100}%` }}
                >
                  <ExamHeat heat={chunk.exam_heat ?? 0} compact />
                </span>
              )}
              {chunk.notation_changes.length > 0 && (
                <button
                  key={`${chunk.chunk_id}-${index}-notation`}
                  title="Compare Physics and Chemistry notation"
                  aria-label="Notation marker"
                  onClick={() => onChunk(chunk)}
                  className="absolute z-20 flex h-6 w-6 items-center justify-center rounded-full border border-sky-700 bg-sky-100 text-xs font-bold text-sky-900 shadow"
                  style={{
                    left: `${Math.min(box.x1 * 100 + 0.8, 96)}%`,
                    top: `${box.y0 * 100}%`,
                  }}
                >
                  ↔
                </button>
              )}
            </Fragment>
          );
        })
      )}
    </div>
  );
}

export default function Home() {
  const [documents, setDocuments] = useState<DocSummary[]>([]);
  const [doc, setDoc] = useState<DocSummary | null>(null);
  const [colours, setColours] = useState<ColourResult | null>(null);
  const [pdf, setPdf] = useState<PDFDocumentProxy | null>(null);
  const [zoom, setZoom] = useState(1);
  const [bridge, setBridge] = useState<Bridge | null>(null);
  const [selectedChunk, setSelectedChunk] = useState<ColouredChunk | null>(null);
  const [uploading, setUploading] = useState(false);
  const [mcq, setMcq] = useState<Mcq | null>(null);
  const [choice, setChoice] = useState("");
  const [confidence, setConfidence] = useState("");
  const [submission, setSubmission] = useState<McqSubmission | null>(null);
  const [studentId, setStudentId] = useState<number | null>(null);
  const [chatMessages, setChatMessages] = useState<ChatMessage[]>([]);
  const [chatInput, setChatInput] = useState("");
  const [chatLoading, setChatLoading] = useState(false);
  const [chatError, setChatError] = useState<string | null>(null);
  const [blindSpots, setBlindSpots] = useState<BlindSpot[]>([]);
  const [fogData, setFogData] = useState<FogData | null>(null);
  const [fogFilter, setFogFilter] = useState<"All" | "Physics" | "Chemistry">("All");
  const [view, setView] = useState<"pdf" | "fog">("pdf");
  const [lastPractice, setLastPractice] = useState<{ concept?: string; pattern?: string; chunkId?: number }>({});
  const [practiceMessage, setPracticeMessage] = useState<string | null>(null);

  async function refreshColours(docId: number) {
    setColours(await api.colours(docId));
  }

  async function selectDocument(item: DocSummary, sid = studentId) {
    setDoc(item); setBridge(null); setSelectedChunk(null); setMcq(null); setSubmission(null); setPdf(null);
    setChatMessages([]); setChatError(null);
    if (item.status === "ready") {
      await refreshColours(item.id);
      if (sid) {
        try {
          const history = await api.chatHistory(sid, item.id);
          setChatMessages(history.messages);
        } catch {
          setChatError("Conversation history could not be loaded.");
        }
      }
    }
  }

  useEffect(() => {
    let cancelled = false;
    async function loadInitialState() {
      let readyDocumentId: number | null = null;
      let readyDocument: DocSummary | null = null;
      try {
        const items = await api.documentsWithDetails();
        if (cancelled) return;
        setDocuments(items);
        const ready = items.find((item) => item.status === "ready");
        if (ready) {
          readyDocumentId = ready.id;
          readyDocument = ready;
        }
      } catch {
        if (!cancelled) setDocuments([]);
      }

      if (readyDocument) {
        try {
          await selectDocument(readyDocument);
        } catch {
          if (!cancelled) setChatError("The selected document could not be loaded.");
        }
      }

      try {
        const student = await api.demoStudent();
        if (cancelled) return;
        setStudentId(student.id);
        try {
          const blindSpotResult = await api.blindSpots(student.id);
          if (!cancelled) setBlindSpots(blindSpotResult.blind_spots);
          if (readyDocumentId && !cancelled) await refreshColours(readyDocumentId);
        } catch {
          if (!cancelled) setBlindSpots([]);
        }
        try {
          setFogData(await api.fogOfWar(student.id));
        } catch {
          if (!cancelled) setChatError("Fog of War could not be loaded.");
        }
        if (readyDocumentId) {
          const history = await api.chatHistory(student.id, readyDocumentId);
          if (!cancelled) setChatMessages(history.messages);
        }
      } catch {
        if (!cancelled) setChatError("Demo student could not be loaded.");
      }
    }
    loadInitialState();
    return () => { cancelled = true; };
  }, []);

  useEffect(() => {
    if (!doc) return;
    let cancelled = false;
    async function loadPdf() {
      const pdfjs = await import("pdfjs-dist/build/pdf.mjs");
      pdfjs.GlobalWorkerOptions.workerSrc = "/pdf.worker.min.mjs";
      const loaded = await pdfjs.getDocument(`${process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000"}/api/documents/${doc!.id}/file`).promise;
      if (!cancelled) setPdf(loaded);
    }
    loadPdf().catch(() => setPdf(null));
    return () => { cancelled = true; };
  }, [doc]);

  async function upload(file: File | undefined) {
    if (!file) return;
    setUploading(true);
    try {
      const up = await api.upload(file);
      let item = await api.document(up.id);
      for (let i = 0; i < 120 && (item.status === "pending" || item.status === "processing"); i++) {
        await new Promise((resolve) => setTimeout(resolve, 1000));
        item = await api.document(up.id);
      }
      setDocuments(await api.documentsWithDetails());
      await selectDocument(item);
    } finally {
      setUploading(false);
    }
  }

  async function chooseChunk(chunk: ColouredChunk) {
    setSelectedChunk(chunk);
    setBridge(null);
    if (chunk.colour === "YELLOW") {
      try { setBridge(await api.bridge(chunk.chunk_id)); } catch { setBridge(null); }
    }
  }

  // Practice follows what the student is looking at: an explicit concept (blind spot / Fog map tile),
  // else the open section, else the open document's main topic.
  async function practice(target: { concept?: string; pattern?: string; chunkId?: number } = {}) {
    const resolved = target.concept || target.chunkId ? target : { chunkId: selectedChunk?.chunk_id };
    setSubmission(null); setChoice(""); setConfidence(""); setPracticeMessage(null);
    setLastPractice(resolved);
    setView("pdf");
    try {
      setMcq(await api.mcq({ ...resolved, documentId: doc?.id }));
    } catch (error) {
      setMcq(null);
      setPracticeMessage(error instanceof Error ? error.message : "No question is available.");
    }
  }

  async function submit() {
    if (!mcq || !choice || !confidence) return;
    const started = 0;
    try {
      const result = await api.submitMcq({
        question_id: mcq.id, option_chosen: choice, confidence, time_taken: started,
      });
      setSubmission(result);
      if (doc) await refreshColours(doc.id);
      if (studentId) setFogData(await api.fogOfWar(studentId));
      if (studentId) {
        const blindSpotResult = await api.blindSpots(studentId);
        setBlindSpots(blindSpotResult.blind_spots);
        if (doc) await refreshColours(doc.id);
      }
    } catch {
      setSubmission(null);
    }
  }

  async function sendChat() {
    const message = chatInput.trim();
    if (!message || !doc || !studentId || chatLoading) return;
    setChatInput("");
    setChatError(null);
    setChatMessages((messages) => [...messages, { role: "user", content: message }]);
    setChatLoading(true);
    try {
      const response = await api.chat({
        student_id: studentId,
        document_id: doc.id,
        message,
        chunk_id: selectedChunk?.chunk_id,
      });
      setChatMessages((messages) => [
        ...messages,
        {
          role: "assistant",
          content: response.answer,
          source_pages: response.source_pages,
        },
      ]);
    } catch (error) {
      setChatError(error instanceof Error ? error.message : "Ask Prism failed.");
    } finally {
      setChatLoading(false);
    }
  }

  const pages = pdf ? Array.from({ length: pdf.numPages }, (_, index) => index + 1) : [];

  return (
    <main className="h-screen overflow-hidden bg-[#edf0e8] text-slate-900">
      <header className="flex h-16 items-center justify-between border-b border-slate-300 bg-white px-5">
        <div>
          <h1 className="sr-only">Prism</h1>
          <div className="text-xl font-bold tracking-tight">Prism</div>
          <div className="text-xs text-slate-500">Personalised study workspace</div>
        </div>
        <div className="flex items-center gap-2">
          <button
            onClick={() => setView((current) => current === "pdf" ? "fog" : "pdf")}
            className="rounded border border-slate-300 px-3 py-1 text-sm font-semibold"
          >
            {view === "pdf" ? "Fog of War" : "PDF Viewer"}
          </button>
          <button onClick={() => setZoom((z) => Math.max(0.7, z - 0.15))} className="rounded border px-3 py-1">−</button>
          <span className="w-12 text-center text-sm">{Math.round(zoom * 100)}%</span>
          <button onClick={() => setZoom((z) => Math.min(2, z + 0.15))} className="rounded border px-3 py-1">+</button>
        </div>
      </header>

      <div className="grid h-[calc(100vh-4rem)] grid-cols-[220px_minmax(420px,1fr)_340px]">
        <aside className="overflow-y-auto border-r border-slate-300 bg-[#f7f8f3] p-3">
          <div className="mb-3 flex items-center justify-between">
            <h2 className="font-semibold">Library</h2>
            <label className="cursor-pointer rounded bg-slate-900 px-2 py-1 text-xs font-semibold text-white">
              {uploading ? "..." : "+ PDF"}
              <input type="file" accept="application/pdf" className="hidden" onChange={(e) => upload(e.target.files?.[0])} />
            </label>
          </div>
          {documents.map((item) => (
            <button
              key={item.id} onClick={() => selectDocument(item)}
              className={`mb-2 w-full rounded-lg border p-3 text-left ${doc?.id === item.id ? "border-emerald-700 bg-white shadow" : "border-slate-200 bg-white/60"}`}
            >
              <div className="truncate text-sm font-semibold">{item.filename}</div>
              <div className="mt-1 text-xs text-slate-500">{item.status} · {item.pages} pages</div>
            </button>
          ))}
        </aside>

        <section className="relative overflow-hidden">
          {view === "fog" ? (
            fogData ? (
              <FogDashboard
                data={fogData}
                filter={fogFilter}
                onFilter={setFogFilter}
                onPractice={(conceptKey, patternKey) => practice({ concept: conceptKey, pattern: patternKey })}
              />
            ) : (
              <div className="p-6 text-sm text-slate-500">Loading Fog of War...</div>
            )
          ) : (
            <>
          {colours?.shrink && (
            <div className="absolute left-4 top-4 z-20 rounded-lg border border-slate-300 bg-white/95 p-3 shadow">
              <div className="text-xs font-semibold uppercase tracking-wide text-slate-500">Chapter Shrink</div>
              <div className="mt-1 text-sm"><b>{colours.shrink.original_pages}</b> pages → <b>{colours.shrink.effective_pages}</b> effective</div>
              <div className="mt-2 h-2 w-40 overflow-hidden rounded bg-slate-200">
                <div className="h-full bg-emerald-700" style={{ width: `${Math.max(0, 100 - colours.shrink.percentage_reduction)}%` }} />
              </div>
              <div className="mt-1 text-xs text-emerald-800">{colours.shrink.percentage_reduction}% reduction</div>
            </div>
          )}
          <div className="h-full overflow-auto p-16 pt-20">
            {!pdf && <div className="mx-auto mt-20 max-w-md rounded-xl border bg-white p-6 text-center text-slate-500">Select a ready PDF from the library.</div>}
            {pdf && pages.map((pageNumber) => (
              <PdfPage key={pageNumber} pdf={pdf} pageNumber={pageNumber} zoom={zoom}
                chunks={colours?.chunks ?? []} onChunk={chooseChunk} />
            ))}
          </div>
            </>
          )}
        </section>

        <aside className="overflow-y-auto border-l border-slate-300 bg-white p-4">
          <button onClick={() => practice()} className="w-full rounded-lg bg-emerald-800 px-4 py-3 font-semibold text-white hover:bg-emerald-900">
            {selectedChunk ? "Practice this section" : "Practice this document"}
          </button>
          {practiceMessage && <p className="mt-2 rounded bg-amber-50 p-2 text-xs text-amber-800">{practiceMessage}</p>}

          {blindSpots.map((blindSpot) => (
            <div key={blindSpot.misconception_key} className="mt-4 rounded-xl border border-purple-400 bg-purple-50 p-4">
              <div className="text-xs font-semibold uppercase tracking-wide text-purple-800">Detected blind spot</div>
              <h3 className="mt-2 text-sm font-bold">{blindSpot.concept_name}</h3>
              <p className="mt-2 text-xs leading-5 text-slate-700">{blindSpot.description}</p>
              <p className="mt-2 text-xs leading-5 text-slate-700">{blindSpot.explanation}</p>
              <p className="mt-2 text-xs text-purple-800">
                {blindSpot.incorrect_sure_attempts} distinct confident incorrect answers
              </p>
              <button
                onClick={() => practice({ concept: blindSpot.concept_key })}
                className="mt-3 w-full rounded-lg bg-purple-700 px-3 py-2 text-xs font-semibold text-white"
              >
                Targeted practice: {blindSpot.concept_name}
              </button>
            </div>
          ))}

          <div className="mt-5 border-t pt-4">
            <div className="flex items-center justify-between">
              <h2 className="font-semibold">Ask Prism</h2>
              <span className="text-xs text-slate-500">Grounded in this PDF</span>
            </div>
            <div className="mt-3 max-h-52 space-y-2 overflow-y-auto rounded-lg bg-slate-50 p-3">
              {chatMessages.length === 0 && (
                <p className="text-xs text-slate-500">Ask about a concept, formula or link to something you already know.</p>
              )}
              {chatMessages.map((message, index) => (
                <div key={message.id ?? index} className={`rounded p-2 text-xs ${message.role === "user" ? "ml-5 bg-slate-900 text-white" : "mr-5 border bg-white"}`}>
                  <div className="font-semibold">{message.role === "user" ? "You" : "Prism"}</div>
                  <p className="mt-1 whitespace-pre-wrap leading-5">{message.content}</p>
                  {message.source_pages && message.source_pages.length > 0 && (
                    <p className="mt-2 font-semibold text-emerald-800">Sources: pages {message.source_pages.join(", ")}</p>
                  )}
                </div>
              ))}
              {chatLoading && <p className="text-xs text-slate-500">Prism is reading the context...</p>}
            </div>
            {chatError && <p className="mt-2 rounded bg-red-50 p-2 text-xs text-red-700">{chatError}</p>}
            <form
              onSubmit={(event) => { event.preventDefault(); sendChat(); }}
              className="mt-3 flex gap-2"
            >
              <input
                value={chatInput}
                onChange={(event) => setChatInput(event.target.value)}
                placeholder="Ask a question..."
                className="min-w-0 flex-1 rounded border border-slate-300 px-3 py-2 text-sm"
              />
              <button
                type="submit"
                disabled={!chatInput.trim() || chatLoading || !doc || !studentId}
                className="rounded bg-slate-900 px-3 py-2 text-sm font-semibold text-white disabled:opacity-40"
              >
                Ask
              </button>
            </form>
          </div>

          {selectedChunk && (
            <div className="mt-4">
              <div className="flex items-center gap-2">
                <span className="h-3 w-3 rounded-full" style={{ background: COLOURS[selectedChunk.colour].border }} />
                <b>{selectedChunk.colour}</b>
              </div>
              <p className="mt-2 text-sm text-slate-600">{selectedChunk.reason}</p>
              {(selectedChunk.exam_heat ?? 0) > 0 && (
                <div className="mt-2 flex items-center gap-2 text-xs text-slate-600">
                  <ExamHeat heat={selectedChunk.exam_heat ?? 0} /> Exam heat {selectedChunk.exam_heat}/5
                </div>
              )}
              <p className="mt-3 rounded bg-slate-50 p-3 text-xs leading-5 text-slate-700">{selectedChunk.text}</p>
              {selectedChunk.notation_changes.map((change, index) => (
                <div key={`${change.rule_key}-${index}`} className="mt-3 rounded-xl border border-sky-300 bg-sky-50 p-3">
                  <div className="text-xs font-semibold uppercase tracking-wide text-sky-800">Notation marker</div>
                  <div className="mt-2 grid grid-cols-2 gap-2 text-xs">
                    <div className="rounded bg-white p-2">
                      <b>{change.from_subject}</b><br />{change.original}
                    </div>
                    <div className="rounded bg-white p-2">
                      <b>{change.to_subject}</b><br />{change.converted}
                    </div>
                  </div>
                  <p className="mt-2 text-xs leading-5 text-slate-700">{change.explanation}</p>
                </div>
              ))}
            </div>
          )}

          {bridge && (
            <div className="mt-5 rounded-xl border border-amber-300 bg-amber-50 p-4">
              <div className="text-xs font-semibold uppercase tracking-wide text-amber-800">Cross-subject bridge</div>
              <h3 className="mt-2 font-bold">{bridge.familiar_concept.name}</h3>
              <p className="mt-2 text-sm text-slate-700">{bridge.relationship}</p>
              <div className="mt-3 grid grid-cols-2 gap-2 text-xs">
                <div className="rounded bg-white p-2"><b>New</b><br />{bridge.selected_concept.equations.join(" · ") || "No formula seeded"}</div>
                <div className="rounded bg-white p-2"><b>Familiar</b><br />{bridge.familiar_concept.equations.join(" · ") || "No formula seeded"}</div>
              </div>
              {Object.keys(bridge.variable_mapping).length > 0 && (
                <div className="mt-3 text-xs">
                  {Object.entries(bridge.variable_mapping).map(([left, right]) => <div key={left}><b>{left}</b> ↔ {right}</div>)}
                </div>
              )}
              <p className="mt-3 border-t border-amber-200 pt-3 text-xs"><b>Where analogy breaks:</b> {bridge.breaks}</p>
            </div>
          )}

          {mcq && (
            <div className="mt-5 rounded-xl border border-slate-300 p-4">
              <div className="text-xs text-slate-500">
                {mcq.concept ? `${mcq.concept.name} · ` : ""}{mcq.pattern.name}
                {typeof mcq.variants_left === "number" ? ` · ${mcq.variants_left} new variants left` : ""}
              </div>
              <h3 className="mt-2 font-semibold">{mcq.stem}</h3>
              <div className="mt-3 space-y-2">
                {mcq.options.map((option) => (
                  <button key={option.label} onClick={() => setChoice(option.label)}
                    className={`w-full rounded border p-2 text-left text-sm ${choice === option.label ? "border-emerald-700 bg-emerald-50" : "border-slate-200"}`}>
                    <b>{option.label}</b> · {option.text}
                  </button>
                ))}
              </div>
              <div className="mt-3 flex flex-wrap gap-2">
                {["sure", "fairly", "guessing"].map((level) => (
                  <button key={level} onClick={() => setConfidence(level)}
                    className={`rounded px-2 py-1 text-xs ${confidence === level ? "bg-slate-900 text-white" : "border"}`}>
                    {level === "fairly" ? "Fairly sure" : level[0].toUpperCase() + level.slice(1)}
                  </button>
                ))}
              </div>
              <button disabled={!choice || !confidence || !!submission} onClick={submit}
                className="mt-3 w-full rounded bg-slate-900 py-2 text-sm font-semibold text-white disabled:opacity-40">Submit answer</button>
            </div>
          )}

          {submission && (
            <div className={`mt-4 rounded-lg border p-3 text-sm ${submission.correct ? "border-emerald-300 bg-emerald-50" : "border-red-300 bg-red-50"}`}>
              <b>{submission.correct ? "Correct" : "Incorrect"}</b>{submission.duplicate ? " · duplicate submission" : ""}
              <p className="mt-1">{submission.explanation}</p>
              {!submission.correct && <p className="mt-1 font-semibold">Correct option: {submission.correct_option}</p>}
              <button
                onClick={() => practice(lastPractice)}
                className="mt-3 w-full rounded bg-emerald-800 py-2 text-sm font-semibold text-white hover:bg-emerald-900"
              >
                Next question →
              </button>
            </div>
          )}

          <div className="mt-5 border-t pt-4">
            <div className="text-xs font-semibold uppercase tracking-wide text-slate-500">Colour legend</div>
            {Object.entries(COLOURS).map(([key, value]) => (
              <div key={key} className="mt-2 flex items-center gap-2 text-xs"><span className="h-3 w-3 rounded" style={{ background: value.bg, border: `1px solid ${value.border}` }} />{value.label}</div>
            ))}
            <div className="mt-2 flex items-center gap-2 text-xs"><ExamHeat heat={4} compact />Exam heat (bars left of a section)</div>
          </div>
        </aside>
      </div>
    </main>
  );
}
