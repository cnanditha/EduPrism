"""Run the Prism Pass on a PDF without the website.  From the backend folder:
    python ../scripts/ingest_pdf.py ../data/demo_pdfs/radioactivity.pdf"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from app.db.session import SessionLocal, init_db
from app.prism_pass.pipeline import process_document, register_pdf
from app.db import models as m
from sqlalchemy import select

init_db()
path = Path(sys.argv[1])
with SessionLocal() as db:
    doc, dup = register_pdf(db, path.name, path.read_bytes())
    if dup:
        print(f"Already processed (same file fingerprint): document {doc.id}")
    else:
        process_document(db, doc.id)
        db.refresh(doc)
    print(f"{doc.filename}: {doc.status}, {doc.pages} pages")
    if doc.error: print("ERROR:", doc.error)
    for c in db.scalars(select(m.Chunk).where(m.Chunk.document_id == doc.id).order_by(m.Chunk.id)):
        print(f"  p{c.page}  {c.chunk_type:<9} {c.text[:70]}")
