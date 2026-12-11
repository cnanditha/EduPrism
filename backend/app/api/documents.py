"""Upload a PDF and look at what Prism found in it."""
from collections import Counter
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from app.config import settings
from app.db import models as m
from app.db.session import SessionLocal, get_db
from app.prism_pass.pipeline import process_document, register_pdf, tag_document, upload_path

router = APIRouter(prefix="/api")


async def _run_in_background(doc_id: int) -> None:
    with SessionLocal() as db:  # its own session: the request's session is closed by then
        process_document(db, doc_id)
        doc = db.get(m.Document, doc_id)
        if doc.status == "ready":
            await _tag_safely(db, doc_id)


async def _tag_safely(db: Session, doc_id: int) -> None:
    try:
        await tag_document(db, doc_id)
    except Exception as e:  # noqa: BLE001  (tagging problems must never lose the parsed document)
        db.rollback()
        doc = db.get(m.Document, doc_id)
        doc.error = f"Tagging failed: {str(e)[:400]}"
        db.commit()


def _summary(db: Session, doc: m.Document) -> dict:
    rows = db.execute(select(m.Chunk.chunk_type, func.count()).where(m.Chunk.document_id == doc.id).group_by(m.Chunk.chunk_type)).all()
    by_type = {t: n for t, n in rows}
    tagged = db.scalar(select(func.count()).select_from(m.ChunkTag).join(m.Chunk, m.Chunk.id == m.ChunkTag.chunk_id).where(m.Chunk.document_id == doc.id)) or 0
    return {"id": doc.id, "filename": doc.filename, "status": doc.status, "pages": doc.pages,
            "error": doc.error, "chunks": sum(by_type.values()), "by_type": by_type, "tagged_chunks": tagged}


async def _retag_in_background(doc_id: int) -> None:
    with SessionLocal() as db:
        await _tag_safely(db, doc_id)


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
    elif doc.status == "ready" and not _summary(db, doc)["tagged_chunks"]:
        background.add_task(_retag_in_background, doc.id)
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


@router.post("/documents/{doc_id}/tag")
async def retag(doc_id: int, use_llm: bool = True, db: Session = Depends(get_db)):
    """Build the tag layer again (use_llm=false forces the quick rule-based tagger)."""
    if db.get(m.Document, doc_id) is None:
        raise HTTPException(404, "Document not found")
    try:
        return await tag_document(db, doc_id, use_llm=use_llm)
    except ValueError as e:
        raise HTTPException(400, str(e))


@router.get("/documents/{doc_id}/chunks")
def get_chunks(doc_id: int, db: Session = Depends(get_db)):
    if db.get(m.Document, doc_id) is None:
        raise HTTPException(404, "Document not found")
    chunks = db.scalars(select(m.Chunk).where(m.Chunk.document_id == doc_id).order_by(m.Chunk.id)).all()
    tags = {t.chunk_id: t for t in db.scalars(select(m.ChunkTag).where(m.ChunkTag.chunk_id.in_([c.id for c in chunks])))}
    names = {c.id: {"key": c.key, "name": c.name} for c in db.scalars(select(m.Concept))}
    def concept_list(ids): return [names[i] for i in ids or [] if i in names]
    out = []
    for c in chunks:
        t = tags.get(c.id)
        first_bbox = c.bboxes[0] if c.bboxes else None
        bbox = None if first_bbox is None else {key: first_bbox[key] for key in ("x0", "y0", "x1", "y1")}
        bboxes = [{"page": box.get("page", c.page), **{key: box[key] for key in ("x0", "y0", "x1", "y1")}}
                  for box in c.bboxes]
        out.append({"id": c.id, "page": c.page, "type": c.chunk_type, "text": c.text, "bbox": bbox, "bboxes": bboxes,
                    "tag": None if t is None else {"teaches": concept_list(t.concept_ids), "mentions": concept_list(t.mentioned_concept_ids),
                                                   "in_syllabus": t.in_syllabus, "notation_changes": t.notation_changes,
                                                   "exam_heat": t.exam_heat, "source": t.tag_source}})
    return out


@router.get("/documents/{doc_id}/file")
def get_file(doc_id: int, db: Session = Depends(get_db)):
    doc = db.get(m.Document, doc_id)
    if doc is None:
        raise HTTPException(404, "Document not found")
    return FileResponse(upload_path(doc.sha256), media_type="application/pdf", filename=doc.filename)
