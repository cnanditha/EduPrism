# Prism build progress

| Phase | Work | Status |
|---|---|---|
| 0. Setup | Repo, FastAPI + Next.js skeletons, SQLite tables, Ollama link | Done (checked on your laptop) |
| 1. Data | Six seed files + load_seeds.py + courses API | Done (checked on your laptop: 2 subjects, 35 concepts, 9 links, 47 misconceptions, 10 patterns) |
| 2a. Read the PDF | Upload, hash check, parse, split into chunks, save | Done (verified: Unicode equations preserved; radioactivity parses to 29 chunks; page-spanning paragraph keeps both page boxes) |
| 2b. Understand the PDF | Tag chunks with concepts, mark out-of-syllabus, notation changes, exam heat | Done (verified: complete backend suite passes, including tagging, notation and database paths) |
| 3. Core experience | PDF viewer, colours, Chapter Shrink, cross-subject bridge, MCQ engine, re-colouring | Implemented; backend suite and frontend build verified |
| 4. Should-haves | Ask Prism, Fog of War, notation markers, blind spots | Not started |
| 5. Polish | Fill MCQ buffer, rehearse, backup video | Not started |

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
