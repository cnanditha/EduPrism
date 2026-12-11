"""Course endpoints. Students pick their course from this list (full version: they can also build their own)."""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from app.db import models as m
from app.db.session import get_db

router = APIRouter(prefix="/api")


def _counts(db: Session, course_id: int) -> dict:
    subject_ids = db.scalars(select(m.Subject.id).where(m.Subject.course_id == course_id)).all()
    concept_ids = db.scalars(select(m.Concept.id).where(m.Concept.subject_id.in_(subject_ids))).all() if subject_ids else []
    n = lambda q: db.scalar(q) or 0
    return {
        "subjects": len(subject_ids),
        "concepts": len(concept_ids),
        "links": n(select(func.count()).select_from(m.ConceptLink).where(m.ConceptLink.concept_a_id.in_(concept_ids))) if concept_ids else 0,
        "patterns": n(select(func.count()).select_from(m.Pattern).where(m.Pattern.concept_id.in_(concept_ids))) if concept_ids else 0,
        "misconceptions": n(select(func.count()).select_from(m.Misconception).where(m.Misconception.concept_id.in_(concept_ids))) if concept_ids else 0,
    }


@router.get("/courses")
def list_courses(db: Session = Depends(get_db)):
    """All courses that have been loaded, with counts of what each contains."""
    return [{"id": c.id, "name": c.name, **_counts(db, c.id)} for c in db.scalars(select(m.Course).order_by(m.Course.id))]


@router.get("/courses/{course_id}/concepts")
def course_concepts(course_id: int, db: Session = Depends(get_db)):
    """Concept list for a course, with its cross-subject links (used to inspect the seed data)."""
    course = db.get(m.Course, course_id)
    if course is None:
        raise HTTPException(404, "Course not found")
    subjects = {s.id: s.name for s in db.scalars(select(m.Subject).where(m.Subject.course_id == course_id))}
    concepts = db.scalars(select(m.Concept).where(m.Concept.subject_id.in_(subjects)).order_by(m.Concept.id)).all()
    by_id = {c.id: c for c in concepts}
    links = db.scalars(select(m.ConceptLink).where(m.ConceptLink.concept_a_id.in_(by_id))).all()
    return {
        "course": course.name,
        "concepts": [{"key": c.key, "name": c.name, "subject": subjects[c.subject_id]} for c in concepts],
        "links": [{"a": by_id[l.concept_a_id].key, "b": by_id[l.concept_b_id].key, "type": l.link_type, "breaks": l.breaks_note} for l in links],
    }
