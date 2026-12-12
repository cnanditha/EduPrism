# Prism build progress

| Phase | Work | Status |
|---|---|---|
| 0. Setup | Repo, FastAPI + Next.js skeletons, SQLite tables, Ollama link | Done (checked on your laptop) |
| 1. Data | Six seed files + load_seeds.py + courses API | Done (checked on your laptop: 2 subjects, 35 concepts, 9 links, 47 misconceptions, 10 patterns) |
| 2a. Read the PDF | Upload, hash check, parse, split into chunks, save | Done (verified: Unicode equations preserved; radioactivity parses to 29 chunks; page-spanning paragraph keeps both page boxes) |
| 2b. Understand the PDF | Tag chunks with concepts, mark out-of-syllabus, notation changes, exam heat | Done (verified: complete backend suite passes, including tagging, notation and database paths) |
| 3. Core experience | PDF viewer, colours, Chapter Shrink, cross-subject bridge, MCQ engine, re-colouring | Implemented; backend suite and frontend build verified |
| 4. Should-haves | Ask Prism, Fog of War | Implemented; backend and frontend checks verified |
| 5. Polish | No-repeat MCQs, document-aware practice and chat, rehearse, backup video | In progress: engine and grounding fixes done (see notes); rehearsal and backup video still to do |

## Notes
- Phase 2a uses pdfplumber (small install, works on normal digital PDFs). Docling (big install, also reads scans and complex layouts) is planned as an optional upgrade; the rest of the pipeline does not care which parser is used.
- New database columns are now added automatically at startup, so you no longer need to delete prism.db after updates.
- The AI client now uses Ollama's native chat API with `think: false` (fixes the echoed "/no_think").
- Phase 2b tagging: TF-IDF finds the 10 closest concepts, then Ollama says "teaches" or "mentions". If Ollama is off, plain rules decide and nothing breaks (each tag records `rules` or `llm`).
- Windows PDF generation prefers the Unicode-complete Segoe UI family; Arial remains a fallback. The parser joins clear paragraph continuations across page breaks and retains a box for each page.
- Backend verification after the PDF parsing fixes: `21 passed`.
- Grey rule: a chunk is grey if its MAIN concept is out of the syllabus (slightly stricter than the design doc, so a "decay chains" paragraph that also uses the decay law still goes grey).
- Notation changes are stored for BOTH directions (Physics to Chemistry and back) with no student data. Phase 3 decides whether to show the marker. Only the seeded rules exist (first-law sign, work formula, mu to n).
- Known gap: the rule-based tagger sometimes picks the Chemistry twin (e.g. heat capacity). The AI pass fixes most of these.
- Exam heat uses the placeholder exam_frequency values from patterns.yaml.
- Phase 3 MVP: idempotent Demo Student and baseline mastery; personalised chunk colours and Chapter Shrink; cross-subject bridge; numerical/conceptual MCQs; attempt submission; mastery updates; duplicate submission protection.
- Verified backend: `24 passed`.
- Verified frontend: `npx tsc --noEmit` and `npm run build` pass.
- Live demonstration PDF: `radioactivity.pdf` ingested with rule tagging (29 chunks, 2 pages); colour, shrink, bridge and duplicate MCQ APIs exercised.
- Ollama-dependent tagging was not used for the live demo because the local model call did not complete within the verification window; rule tagging remained available.
- ASK PRISM: `POST /api/chat` retrieves relevant PDF chunks with the existing ConceptIndex, relevant Course Brain concepts and cross-subject links, and current student mastery. It uses the existing Ollama chat client, stores user/assistant messages in the existing `ChatMessage` model, and returns source page numbers. `GET /api/chat/history` restores document-specific conversations.
- ASK PRISM verification: the actual `radioactivity.pdf` and a first-order chemical kinetics question passed a TestClient test with a mocked Ollama reply; the test asserted retrieved concept context, source pages, and persisted chat history.
- Verified backend after ASK PRISM: `25 passed`.
- Verified frontend after ASK PRISM: `npx tsc --noEmit` passed.
- Fog of War: `GET /api/fog-of-war?student_id=1` derives FOG, EXPLORED, CLEARED and PURPLE from stored attempts. It updates the existing `PatternProgress` records and groups patterns by subject/concept.
- Fog of War automated tests: `5 passed` for all four statuses and subject/concept grouping.
- Fog of War frontend: responsive Physics/Chemistry dashboard, progress statistics, colour-coded cards, and pattern-specific MCQ launch.
- Verified frontend after Fog of War: `npx tsc --noEmit` and `npm run build` passed.
- Live browser verification: the running frontend loaded `radioactivity.pdf`, displayed the Fog of War dashboard, filtered Chemistry, and launched the matching `P-FIRSTORDER-TIME` pattern card.
- Full backend suite result: `30 passed` before the final pattern-specific MCQ endpoint adjustment; that final adjustment was live-verified in the browser rather than rerun through the full suite.
- Phase 5 (polish), done so far: (1) MCQ engine moved to `backend/app/mcq_engine/engine.py`. A student never gets the same question twice: every parameter combination and conceptual question is a "variant", used once per student (answered or merely generated). When all variants for a topic are used, `/api/mcq` returns 409 "You have seen every question variant" and the page shows it. Semantic (embedding) novelty is NOT built. (2) `/api/mcq` takes `chunk_id` / `document_id`, so Practice follows the open section or document (label is now "Practice this section / document"); the Fog map and blind-spot buttons still pass an explicit concept. (3) Ask Prism only retrieves concepts the open document teaches (plus their cross-subject twins), adds the open section and document name to the prompt, and falls back to the document's own topics with a warning note when the question is off-topic. `POST /api/chat` accepts an optional `chunk_id`. (4) `reportlab` added to requirements; `tests/conftest.py` builds the demo PDFs when missing.
- No MCQ buffer is needed: questions are generated instantly by SymPy with no LLM call, so there is nothing to pre-generate.
- Phase 5 verification (sandbox): new tests `test_mcq_engine.py` (4) and a chat grounding test pass; `tsc --noEmit` and `npm run build` pass. In the sandbox 3 PDF-layout tests in `test_pdf_pipeline.py` fail because the sandbox's reportlab lays out the demo PDF differently from Windows (page-spanning paragraph); they passed on the laptop before and are untouched by this work, but re-run them on the laptop.
