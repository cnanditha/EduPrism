"""The Prism Pass, run once per PDF.  2a: hash check, parse, segment, save chunks.
2b (tag_document below): tag concepts, syllabus filter, notation changes, exam heat -> the saved tag layer."""
import hashlib
from pathlib import Path
from sqlalchemy import delete, select
from sqlalchemy.orm import Session
from app.config import settings
from app.db import models as m
from app.llm.client import LLMError, chat
from app.prism_pass import brain as brain_mod
from app.prism_pass.parse import page_count, parse_pdf
from app.prism_pass.tag import full_tag, tag_blocks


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
                bboxes=[
                    {"page": box["page"], "x0": round(box["x0"], 4), "y0": round(box["y0"], 4),
                     "x1": round(box["x1"], 4), "y1": round(box["y1"], 4)}
                    for box in b.bboxes
                ],
            ))
        doc.pages = page_count(path)
        doc.status = "ready"
        db.commit()
    except Exception as e:  # noqa: BLE001
        db.rollback()
        doc = db.get(m.Document, doc_id)
        doc.status = "failed"; doc.error = str(e)[:500]
        db.commit()


async def tag_document(db: Session, doc_id: int, course_id: int | None = None, use_llm: bool = True) -> dict:
    """Phase 2b: build (or rebuild) the tag layer for a parsed document. Safe to run again.
    If Ollama is not running, the rule-based tagger is used instead and the run still succeeds."""
    chunks = db.scalars(select(m.Chunk).where(m.Chunk.document_id == doc_id).order_by(m.Chunk.id)).all()
    if not chunks:
        raise ValueError("This document has no chunks yet (parse it first).")
    brain = brain_mod.from_db(db, course_id)
    raw = await tag_blocks(chunks, brain, chat=chat if use_llm else None, llm_errors=(LLMError,))
    ids = {k: c.id for k, c in brain.concepts.items()}
    db.execute(delete(m.ChunkTag).where(m.ChunkTag.chunk_id.in_([c.id for c in chunks])))
    out_of_syllabus = 0
    for c, t in zip(chunks, raw):
        r = full_tag(c.chunk_type, c.text, t, brain)
        out_of_syllabus += (not r["in_syllabus"])
        db.add(m.ChunkTag(chunk_id=c.id, concept_ids=[ids[k] for k in r["teaches"]], mentioned_concept_ids=[ids[k] for k in r["mentions"]],
                          in_syllabus=r["in_syllabus"], notation_changes=r["notation_changes"], exam_heat=r["exam_heat"], tag_source=r["source"]))
    db.commit()
    return {"chunks": len(chunks), "out_of_syllabus": out_of_syllabus, "llm_used": sum(t["source"] == "llm" for t in raw)}
