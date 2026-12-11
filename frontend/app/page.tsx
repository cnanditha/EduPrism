"use client";

import { useEffect, useRef, useState } from "react";
import type { PDFDocumentProxy, PDFPageProxy } from "pdfjs-dist";
import { api, Bridge, ColouredChunk, ColourResult, DocSummary, Mcq, McqSubmission } from "@/lib/api";

const COLOURS: Record<string, { bg: string; border: string; label: string }> = {
  GREY: { bg: "rgba(128,128,128,.28)", border: "#6b7280", label: "Outside syllabus" },
  PURPLE: { bg: "rgba(126,87,194,.32)", border: "#7e57c2", label: "Blind spot" },
  GREEN: { bg: "rgba(46,125,50,.28)", border: "#2e7d32", label: "Mastered" },
  YELLOW: { bg: "rgba(251,192,45,.34)", border: "#e0a800", label: "Known bridge" },
  RED: { bg: "rgba(211,47,47,.28)", border: "#d32f2f", label: "New / unmastered" },
};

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

  async function refreshColours(docId: number) {
    setColours(await api.colours(docId));
  }

  async function selectDocument(item: DocSummary) {
    setDoc(item); setBridge(null); setSelectedChunk(null); setMcq(null); setSubmission(null); setPdf(null);
    if (item.status === "ready") {
      await refreshColours(item.id);
    }
  }

  useEffect(() => {
    api.documentsWithDetails().then(async (items) => {
      setDocuments(items);
      const ready = items.find((item) => item.status === "ready");
      if (ready) await selectDocument(ready);
    }).catch(() => setDocuments([]));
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

  async function practice() {
    setSubmission(null); setChoice(""); setConfidence("");
    try { setMcq(await api.mcq("radioactive_decay_law")); } catch { setMcq(null); }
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
    } catch {
      setSubmission(null);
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
        </section>

        <aside className="overflow-y-auto border-l border-slate-300 bg-white p-4">
          <button onClick={practice} className="w-full rounded-lg bg-emerald-800 px-4 py-3 font-semibold text-white hover:bg-emerald-900">
            Practice: Radioactive decay
          </button>

          {selectedChunk && (
            <div className="mt-4">
              <div className="flex items-center gap-2">
                <span className="h-3 w-3 rounded-full" style={{ background: COLOURS[selectedChunk.colour].border }} />
                <b>{selectedChunk.colour}</b>
              </div>
              <p className="mt-2 text-sm text-slate-600">{selectedChunk.reason}</p>
              <p className="mt-3 rounded bg-slate-50 p-3 text-xs leading-5 text-slate-700">{selectedChunk.text}</p>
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
              <div className="text-xs text-slate-500">{mcq.pattern.name}</div>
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
              <button disabled={!choice || !confidence} onClick={submit}
                className="mt-3 w-full rounded bg-slate-900 py-2 text-sm font-semibold text-white disabled:opacity-40">Submit answer</button>
            </div>
          )}

          {submission && (
            <div className={`mt-4 rounded-lg border p-3 text-sm ${submission.correct ? "border-emerald-300 bg-emerald-50" : "border-red-300 bg-red-50"}`}>
              <b>{submission.correct ? "Correct" : "Incorrect"}</b>{submission.duplicate ? " · duplicate submission" : ""}
              <p className="mt-1">{submission.explanation}</p>
              {!submission.correct && <p className="mt-1 font-semibold">Correct option: {submission.correct_option}</p>}
            </div>
          )}

          <div className="mt-5 border-t pt-4">
            <div className="text-xs font-semibold uppercase tracking-wide text-slate-500">Colour legend</div>
            {Object.entries(COLOURS).map(([key, value]) => (
              <div key={key} className="mt-2 flex items-center gap-2 text-xs"><span className="h-3 w-3 rounded" style={{ background: value.bg, border: `1px solid ${value.border}` }} />{value.label}</div>
            ))}
          </div>
        </aside>
      </div>
    </main>
  );
}
