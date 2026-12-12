from collections import Counter
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import models as m
from app.prism_pass.brain import from_db
from app.prism_pass.retrieve import ConceptIndex


@dataclass
class ChatContext:
    prompt: str
    source_pages: list[int]


def _concept_context(brain, concept_keys: list[str]) -> str:
    lines = []
    for key in concept_keys:
        concept = brain.concepts[key]
        equations = "; ".join(concept.equations) if concept.equations else "none"
        lines.append(f"- {key} ({concept.subject}): {concept.name}. {concept.definition} Equations: {equations}")
    return "\n".join(lines)


def _mastery_context(db: Session, student_id: int, relevant_ids: set[int]) -> str:
    rows = db.scalars(select(m.Mastery).where(m.Mastery.user_id == student_id)).all()
    concepts = {c.id: c for c in db.scalars(select(m.Concept))}
    lines = []
    for row in rows:
        concept = concepts.get(row.concept_id)
        if concept is None or row.concept_id not in relevant_ids:
            continue
        status = "mastered" if row.mastery >= 0.8 else "not mastered"
        lines.append(f"- {concept.key}: mastery={row.mastery:.2f} ({status}), blind_spot={row.blind_spot}")
    return "\n".join(lines) if lines else "No mastery record is available for the retrieved concepts."


def build_chat_context(db: Session, student_id: int, document_id: int, message: str,
                       chunk_id: int | None = None) -> ChatContext:
    """Prompt for Ask Prism, grounded in the OPEN document: concepts come from what the document teaches
    (plus their cross-subject twins), never from the whole course."""
    student = db.get(m.User, student_id)
    if student is None:
        raise ValueError("Student not found")
    document = db.get(m.Document, document_id)
    if document is None:
        raise ValueError("Document not found")
    if document.status != "ready":
        raise ValueError("The selected document is not ready")

    brain = from_db(db, student.course_id)
    id_key = {concept.id: key for key, concept in brain.concepts.items() if concept.id is not None}
    chunks = db.scalars(select(m.Chunk).where(m.Chunk.document_id == document_id).order_by(m.Chunk.id)).all()
    tags = {
        tag.chunk_id: tag
        for tag in db.scalars(select(m.ChunkTag).where(m.ChunkTag.chunk_id.in_([chunk.id for chunk in chunks])))
    }

    # what this document teaches, and the twins of those concepts in the other subject
    taught = Counter()
    doc_ids: set[int] = set()
    for tag in tags.values():
        taught.update(tag.concept_ids or [])
        doc_ids |= set(tag.concept_ids or []) | set(tag.mentioned_concept_ids or [])
    twin_links = db.scalars(select(m.ConceptLink).where(
        (m.ConceptLink.concept_a_id.in_(doc_ids)) | (m.ConceptLink.concept_b_id.in_(doc_ids))
    )).all() if doc_ids else []
    allowed = set(doc_ids)
    for link in twin_links:
        allowed.update([link.concept_a_id, link.concept_b_id])

    retrieved = ConceptIndex(brain.concepts).top_k(message, k=20)
    retrieved_keys = [
        key for key, score in retrieved
        if score >= 0.12 and brain.concepts[key].id in allowed
    ][:10]
    off_topic = False
    if not retrieved_keys:
        # the question does not match the document: anchor on what the document teaches instead
        retrieved_keys = [id_key[cid] for cid, _ in taught.most_common(3) if cid in id_key]
        off_topic = True
    if not retrieved_keys:
        return ChatContext(
            prompt=(
                "The uploaded material and Course Brain have no relevant context for this question. "
                "Say that you cannot answer from the available evidence. Do not invent facts."
            ),
            source_pages=[],
        )

    retrieved_ids = {brain.concepts[key].id for key in retrieved_keys if brain.concepts[key].id is not None}
    relevant_ids = set(retrieved_ids)
    links = db.scalars(
        select(m.ConceptLink).where(
            (m.ConceptLink.concept_a_id.in_(retrieved_ids)) |
            (m.ConceptLink.concept_b_id.in_(retrieved_ids))
        )
    ).all()
    for link in links:
        relevant_ids.update([link.concept_a_id, link.concept_b_id])

    scored_chunks = []
    for chunk in chunks:
        tag = tags.get(chunk.id)
        if tag is None:
            continue
        direct = set(tag.concept_ids or [])
        mentioned = set(tag.mentioned_concept_ids or [])
        score = 3 * len(direct & retrieved_ids) + 2 * len(direct & relevant_ids) + len(mentioned & relevant_ids)
        if score:
            scored_chunks.append((score, chunk))
    scored_chunks.sort(key=lambda item: (-item[0], item[1].id))
    selected_chunks = [chunk for _, chunk in scored_chunks[:8]]
    open_chunk = next((c for c in chunks if c.id == chunk_id), None) if chunk_id else None
    if open_chunk is not None and open_chunk not in selected_chunks:
        selected_chunks.insert(0, open_chunk)

    concept_context = _concept_context(brain, retrieved_keys[:5])
    mastery_context = _mastery_context(db, student_id, relevant_ids)
    link_lines = []
    for link in links:
        a, b = id_key.get(link.concept_a_id), id_key.get(link.concept_b_id)
        if a and b:
            mapping = "; ".join(f"{k} -> {v}" for k, v in (link.variable_mapping or {}).items())
            link_lines.append(
                f"- {a} <-> {b} ({link.link_type}). Mapping: {mapping or 'none'}. "
                f"Where the analogy breaks: {link.breaks_note}"
            )

    chunk_lines = [f"- Page {chunk.page}: {chunk.text}" for chunk in selected_chunks]
    source_pages = sorted({chunk.page for chunk in selected_chunks})
    topics = ", ".join(brain.concepts[id_key[cid]].name for cid, _ in taught.most_common(4) if cid in id_key)

    notes = f"DOCUMENT THE STUDENT IS READING\n{document.filename}. Main topics: {topics or 'unknown'}.\n\n"
    if open_chunk is not None:
        notes += f"SECTION THE STUDENT HAS OPEN (page {open_chunk.page})\n{open_chunk.text}\n\n"
    if off_topic:
        notes += (
            "NOTE: the question does not match what this document teaches. Say so in one sentence, then answer "
            "only if the supplied context supports it, anchored on the document's own topics.\n\n"
        )

    prompt = (
        notes +
        "STUDENT QUESTION\n"
        f"{message}\n\n"
        "RELEVANT COURSE BRAIN CONCEPTS\n"
        f"{concept_context}\n\n"
        "STUDENT MASTERY\n"
        f"{mastery_context}\n\n"
        "CROSS-SUBJECT LINKS\n"
        f"{chr(10).join(link_lines) if link_lines else 'No relevant cross-subject link is available.'}\n\n"
        "SELECTED UPLOADED PDF CHUNKS\n"
        f"{chr(10).join(chunk_lines) if chunk_lines else 'No relevant uploaded PDF chunk was retrieved.'}\n\n"
        "GROUNDING RULES\n"
        "Answer only from the supplied Course Brain and uploaded PDF context. If the context does not support "
        "the answer, clearly say that it is not supported by the available material. Do not invent facts. "
        "Use mastered concepts as familiar anchors, and explain the unfamiliar concept through them. "
        "Keep the answer concise and educational. Mention source page numbers only when the uploaded chunks support them."
    )
    return ChatContext(prompt=prompt, source_pages=source_pages)
