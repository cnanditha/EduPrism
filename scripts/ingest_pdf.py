"""Run the Prism Pass on a PDF without the website.  From the backend folder:
    python ../scripts/ingest_pdf.py ../data/demo_pdfs/radioactivity.pdf [--no-llm]
(Load the course first: python ../scripts/load_seeds.py --course demo)"""
import asyncio
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from app.db.session import SessionLocal, init_db
from app.prism_pass.pipeline import process_document, register_pdf, tag_document
from app.db import models as m
from sqlalchemy import select

init_db()
path = Path(sys.argv[1]); use_llm = "--no-llm" not in sys.argv
with SessionLocal() as db:
    doc, dup = register_pdf(db, path.name, path.read_bytes())
    if dup:
        print(f"Already processed (same file fingerprint): document {doc.id}")
    else:
        process_document(db, doc.id)
        db.refresh(doc)
    print(f"{doc.filename}: {doc.status}, {doc.pages} pages")
    if doc.error: print("ERROR:", doc.error)
    if doc.status == "ready":
        print("Tagging (the first AI call can take a minute while the model loads)...")
        print(asyncio.run(tag_document(db, doc.id, use_llm=use_llm)))
    names = {c.id: c.key for c in db.scalars(select(m.Concept))}
    for c in db.scalars(select(m.Chunk).where(m.Chunk.document_id == doc.id).order_by(m.Chunk.id)):
        t = db.scalar(select(m.ChunkTag).where(m.ChunkTag.chunk_id == c.id))
        info = "" if t is None else f"{'GREY ' if not t.in_syllabus else ''}heat{t.exam_heat} {[names[i] for i in t.concept_ids]}" + (f" NOTATION x{len(t.notation_changes)}" if t.notation_changes else "")
        print(f"  p{c.page}  {c.chunk_type:<9} {c.text[:40]:<40} {info}")
