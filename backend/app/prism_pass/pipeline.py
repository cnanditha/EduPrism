"""The Prism Pass, run once per PDF.  Phase 2a covers: hash check, parse, segment, save chunks.
(Phase 2b adds: tagging with concepts, notation changes, exam heat.)"""
import hashlib
from pathlib import Path
from sqlalchemy import delete, select
from sqlalchemy.orm import Session
from app.config import settings
from app.db import models as m
from app.prism_pass.parse import page_count, parse_pdf


def sha256_of(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def upload_path(sha: str) -> Path:
    d = Path(settings.upload_dir); d.mkdir(parents=True, exist_ok=True)
    return d / f"{sha}.pdf"


def register_pdf(db: Session, filename: str, data: bytes, owner_id: int | None = None) -> tuple[m.Document, bool]:
    """Hash check: if this exact file was seen before, reuse it. Returns (document, is_duplicate)."""
    sha = sha256_of(data)
    existing = db.scalar(select(m.Document).where(m.Document.sha256 == sha))
    if existing is not None and existing.status != "failed":
        return existing, True
    upload_path(sha).write_bytes(data)
    if existing is not None:  # a failed attempt: try again
        existing.status = "pending"; existing.error = None
        db.commit(); return existing, False
    doc = m.Document(owner_id=owner_id, filename=filename, sha256=sha, status="pending")
    db.add(doc); db.commit(); db.refresh(doc)
    return doc, False


def process_document(db: Session, doc_id: int) -> None:
    """Parse + segment, then save the chunks. Never raises: failures are recorded on the document."""
    doc = db.get(m.Document, doc_id)
    if doc is None:
        return
    doc.status = "processing"; doc.error = None; db.commit()
    try:
        path = upload_path(doc.sha256)
        blocks = parse_pdf(path)
        if not blocks:
            raise ValueError("No readable text found. This looks like a scanned PDF; OCR support comes with Docling later.")
        old = db.scalars(select(m.Chunk.id).where(m.Chunk.document_id == doc.id)).all()
        if old:
            db.execute(delete(m.ChunkTag).where(m.ChunkTag.chunk_id.in_(old)))
            db.execute(delete(m.Chunk).where(m.Chunk.document_id == doc.id))
        for b in blocks:
            db.add(m.Chunk(
                document_id=doc.id, page=b.page, chunk_type=b.chunk_type, text=b.text,
                bboxes=[{"x0": round(b.x0, 4), "y0": round(b.y0, 4), "x1": round(b.x1, 4), "y1": round(b.y1, 4)}],
            ))
        doc.pages = page_count(path)
        doc.status = "ready"
        db.commit()
    except Exception as e:  # noqa: BLE001
        db.rollback()
        doc = db.get(m.Document, doc_id)
        doc.status = "failed"; doc.error = str(e)[:500]
        db.commit()
