from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import models as m

MASTERY_THRESHOLD = 0.8


def _mastery_map(db: Session, user_id: int) -> dict[int, float]:
    rows = db.scalars(select(m.Mastery).where(m.Mastery.user_id == user_id)).all()
    return {row.concept_id: row.mastery for row in rows}


def _blind_spots(db: Session, user_id: int) -> set[int]:
    rows = db.scalars(select(m.Mastery).where(m.Mastery.user_id == user_id, m.Mastery.blind_spot.is_(True))).all()
    return {row.concept_id for row in rows}


def colour_chunks(db: Session, document_id: int, user_id: int) -> dict:
    chunks = db.scalars(select(m.Chunk).where(m.Chunk.document_id == document_id).order_by(m.Chunk.id)).all()
    if not chunks:
        return {"chunks": [], "shrink": {"original_pages": 0, "effective_pages": 0.0, "percentage_reduction": 0}}

    document = db.get(m.Document, document_id)
    tags = {tag.chunk_id: tag for tag in db.scalars(
        select(m.ChunkTag).where(m.ChunkTag.chunk_id.in_([chunk.id for chunk in chunks]))
    )}
    mastery = _mastery_map(db, user_id)
    blind_spots = _blind_spots(db, user_id)

    links = db.scalars(select(m.ConceptLink)).all()
    neighbours: dict[int, set[int]] = {}
    for link in links:
        neighbours.setdefault(link.concept_a_id, set()).add(link.concept_b_id)
        neighbours.setdefault(link.concept_b_id, set()).add(link.concept_a_id)

    out = []
    page_weights: dict[int, float] = {}
    for chunk in chunks:
        tag = tags.get(chunk.id)
        notation_changes = list(tag.notation_changes or []) if tag is not None else []
        if tag is None:
            colour, reason, concept_ids = "GREY", "This paragraph has no concept tags.", []
        else:
            concept_ids = list(tag.concept_ids or [])
            if not tag.in_syllabus or not concept_ids:
                colour, reason = "GREY", "Outside the syllabus or not associated with a taught concept."
            elif any(cid in blind_spots for cid in concept_ids):
                colour, reason = "PURPLE", "A detected mastery blind spot applies to this concept."
            else:
                levels = [mastery.get(cid, 0.0) for cid in concept_ids]
                if levels and all(level >= MASTERY_THRESHOLD for level in levels):
                    colour, reason = "GREEN", "All concepts taught in this paragraph are mastered."
                else:
                    mastered_links = set()
                    for cid in concept_ids:
                        mastered_links.update(
                            other for other in neighbours.get(cid, set())
                            if mastery.get(other, 0.0) >= MASTERY_THRESHOLD
                        )
                    if mastered_links:
                        colour, reason = "YELLOW", "This is unmastered, but it has a mastered cross-subject connection."
                    else:
                        colour, reason = "RED", "This is a new or unmastered concept without a mastered bridge."

        bboxes = []
        pages = set()
        for raw in chunk.bboxes or []:
            try:
                box = {
                    "x0": float(raw["x0"]), "y0": float(raw["y0"]),
                    "x1": float(raw["x1"]), "y1": float(raw["y1"]),
                    "page": int(raw.get("page", chunk.page)),
                }
                bboxes.append(box)
                pages.add(box["page"])
            except (KeyError, TypeError, ValueError):
                continue
        if not pages:
            pages = {chunk.page}
        weight = {"RED": 1.0, "PURPLE": 1.0, "YELLOW": 0.5, "GREEN": 0.0, "GREY": 0.0}[colour]
        for page in pages:
            page_weights[page] = max(page_weights.get(page, 0.0), weight)

        out.append({
            "chunk_id": chunk.id,
            "page": chunk.page,
            "colour": colour,
            "reason": reason,
            "bboxes": bboxes,
            "concept_ids": concept_ids,
            "text": chunk.text,
            "notation_changes": notation_changes,
        })

    effective = round(sum(page_weights.values()), 2)
    original = document.pages if document and document.pages else max(pages for pages in ([chunk.page for chunk in chunks] or [0]))
    reduction = 0 if original <= 0 else round((1 - effective / original) * 100)
    return {
        "chunks": out,
        "shrink": {
            "original_pages": original,
            "effective_pages": effective,
            "percentage_reduction": max(0, reduction),
        },
    }
