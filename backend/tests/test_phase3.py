from pathlib import Path

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.colouring.service import MASTERY_THRESHOLD, colour_chunks
from app.course_brain.loader import load_into_db, read_seed_files, seed_demo_student
from app.db import models as m
from app.db.session import Base


SEEDS = Path(__file__).resolve().parents[2] / "data" / "seeds" / "demo"


def _loaded_db():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    db = Session(engine)
    load_into_db(db, read_seed_files(SEEDS))
    seed_demo_student(db)
    return db


def test_demo_student_is_seeded_idempotently():
    db = _loaded_db()
    student = db.scalar(select(m.User).where(m.User.name == "Demo Student"))
    assert student is not None
    seed_demo_student(db)
    seed_demo_student(db)
    assert db.scalar(select(m.User).where(m.User.name == "Demo Student")) is not None
    mastery = {r.concept_id: r.mastery for r in db.scalars(select(m.Mastery).where(m.Mastery.user_id == student.id))}
    chemistry = db.scalar(select(m.Concept).where(m.Concept.key == "first_order_integrated"))
    decay = db.scalar(select(m.Concept).where(m.Concept.key == "radioactive_decay_law"))
    assert mastery[chemistry.id] >= MASTERY_THRESHOLD
    assert mastery[decay.id] < MASTERY_THRESHOLD


def test_yellow_chunk_has_mastered_cross_subject_link_and_shrink():
    db = _loaded_db()
    user = db.scalar(select(m.User).where(m.User.name == "Demo Student"))
    doc = m.Document(filename="test.pdf", sha256="a", status="ready", pages=2)
    db.add(doc)
    db.flush()
    decay = db.scalar(select(m.Concept).where(m.Concept.key == "radioactive_decay_law"))
    chunk = m.Chunk(document_id=doc.id, page=1, chunk_type="paragraph", text="N falls exponentially",
                    bboxes=[{"page": 1, "x0": 0.1, "y0": 0.2, "x1": 0.8, "y1": 0.4}])
    db.add(chunk)
    db.flush()
    db.add(m.ChunkTag(chunk_id=chunk.id, concept_ids=[decay.id], mentioned_concept_ids=[],
                      in_syllabus=True, tag_source="rules"))
    db.commit()

    result = colour_chunks(db, doc.id, user.id)
    yellow = result["chunks"][0]
    assert yellow["colour"] == "YELLOW"
    assert yellow["bboxes"][0]["page"] == 1
    assert result["shrink"]["original_pages"] == 2
    assert result["shrink"]["effective_pages"] == 0.5


def test_bridge_uses_seeded_link_formulas():
    db = _loaded_db()
    decay = db.scalar(select(m.Concept).where(m.Concept.key == "radioactive_decay_law"))
    kinetics = db.scalar(select(m.Concept).where(m.Concept.key == "first_order_integrated"))
    link = db.scalar(select(m.ConceptLink).where(
        m.ConceptLink.concept_a_id == decay.id,
        m.ConceptLink.concept_b_id == kinetics.id,
    ))
    assert link is not None
    assert link.variable_mapping["lambda"] == "k"
    assert decay.equations_latex
    assert kinetics.equations_latex
