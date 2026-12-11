# Prism build progress

| Phase | Work | Status |
|---|---|---|
| 0. Setup | Repo, FastAPI + Next.js skeletons, SQLite tables, Ollama link | Done (checked on your laptop) |
| 1. Data | Six seed files + load_seeds.py + courses API | Done (checked on your laptop: 2 subjects, 35 concepts, 9 links, 47 misconceptions, 10 patterns) |
| 2a. Read the PDF | Upload, hash check, parse, split into chunks, save | Code done and tested here (13 tests). Waiting for your check |
| 2b. Understand the PDF | Tag chunks with concepts, mark out-of-syllabus, notation changes, exam heat | Not started |
| 3. Core experience | PDF viewer, colours, Chapter Shrink, refresher, MCQ engine, re-colouring | Not started |
| 4. Should-haves | Ask Prism, Fog of War, notation markers, blind spots | Not started |
| 5. Polish | Fill MCQ buffer, rehearse, backup video | Not started |

## Notes
- Phase 2a uses pdfplumber (small install, works on normal digital PDFs). Docling (big install, also reads scans and complex layouts) is planned as an optional upgrade; the rest of the pipeline does not care which parser is used.
- New database columns are now added automatically at startup, so you no longer need to delete prism.db after updates.
- The AI client now uses Ollama's native chat API with `think: false` (fixes the echoed "/no_think").
