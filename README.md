# Prism

Read any chapter through what you already know.

## Run it (Phase 0)

1. Install: Python 3.11+, Node.js 20+, Ollama.
2. Model:      `ollama pull qwen3:8b`
3. Backend:    `cd backend && python -m venv .venv && source .venv/bin/activate` (Windows: `.venv\Scripts\activate`)
               `pip install -r requirements.txt && uvicorn app.main:app --port 8000 --reload`
4. Frontend:   `cd frontend && npm install && npm run dev`
5. Open http://localhost:3000 and click **Test the AI**.

Copy `.env.example` to `.env` first (`cp .env.example .env`).
See PROGRESS.md for the build status.

## Phase 1: load the course data

From the `backend` folder (venv active): `pip install -r requirements.txt`, then
`python ../scripts/load_seeds.py --course demo --check-only` (checks the seed files only), then
`python ../scripts/load_seeds.py --course demo` (loads them). Seed files live in `data/seeds/<course>/`;
a new course is a new folder with the same six files.

## Phase 2a: try the PDF reader
- Website: upload `data/demo_pdfs/radioactivity.pdf` in the "Phase 2" card.
- Or from the backend folder: `python ../scripts/ingest_pdf.py ../data/demo_pdfs/radioactivity.pdf`
