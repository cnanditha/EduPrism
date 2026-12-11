"""Upload a PDF and look at what Prism found in it."""
from collections import Counter
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from app.config import settings
from app.db import models as m
from app.db.session import SessionLocal, get_db
from app.prism_pass.pipeline import process_document, register_pdf, upload_path

router = APIRouter(prefix="/api")


def _run_in_background(doc_id: int) -> None:
    with SessionLocal() as db:  # its own session: the request's session is closed by then
        process_document(db, doc_id)


def _summary(db: Session, doc: m.Document) -> dict:
    rows = db.execute(select(m.Chunk.chunk_type, func.count()).where(m.Chunk.document_id == doc.id).group_by(m.Chunk.chunk_type)).all()
    by_type = {t: n for t, n in rows}
    return {"id": doc.id, "filename": doc.filename, "status": doc.status, "pages": doc.pages,
            "error": doc.error, "chunks": sum(by_type.values()), "by_type": by_type}


@router.post("/documents")
async def upload_document(file: UploadFile, background: BackgroundTasks, db: Session = Depends(get_db)):
    data = await file.read()
    if len(data) > settings.max_upload_mb * 1024 * 1024:
        raise HTTPException(413, f"File is larger than {settings.max_upload_mb} MB")
    if not data.startswith(b"%PDF"):
        raise HTTPException(400, "That does not look like a PDF file")
    doc, duplicate = register_pdf(db, file.filename or "document.pdf", data)
    if not duplicate:
        background.add_task(_run_in_background, doc.id)
    return {"id": doc.id, "status": doc.status, "duplicate": duplicate}


@router.get("/documents")
def list_documents(db: Session = Depends(get_db)):
    return [_summary(db, d) for d in db.scalars(select(m.Document).order_by(m.Document.id.desc()))]


@router.get("/documents/{doc_id}")
def get_document(doc_id: int, db: Session = Depends(get_db)):
    doc = db.get(m.Document, doc_id)
    if doc is None:
        raise HTTPException(404, "Document not found")
    return _summary(db, doc)


@router.get("/documents/{doc_id}/chunks")
def get_chunks(doc_id: int, db: Session = Depends(get_db)):
    if db.get(m.Document, doc_id) is None:
        raise HTTPException(404, "Document not found")
    chunks = db.scalars(select(m.Chunk).where(m.Chunk.document_id == doc_id).order_by(m.Chunk.id)).all()
    return [{"id": c.id, "page": c.page, "type": c.chunk_type, "text": c.text, "bbox": c.bboxes[0] if c.bboxes else None} for c in chunks]


@router.get("/documents/{doc_id}/file")
def get_file(doc_id: int, db: Session = Depends(get_db)):
    doc = db.get(m.Document, doc_id)
    if doc is None:
        raise HTTPException(404, "Document not found")
    return FileResponse(upload_path(doc.sha256), media_type="application/pdf", filename=doc.filename)
