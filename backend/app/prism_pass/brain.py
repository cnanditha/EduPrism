"""A plain-Python view of the Course Brain that the Prism Pass needs (no database required).
Built either from the seed files (offline / tests) or from the database (the real app)."""
from dataclasses import dataclass, field


@dataclass
class BrainConcept:
    key: str
    subject: str
    name: str
    definition: str = ""
    equations: list = field(default_factory=list)
    id: int | None = None        # database id (None when built from seed files)


@dataclass
class CourseBrain:
    concepts: dict                # key -> BrainConcept
    out_of_scope: set             # concept keys that only appear in out-of-syllabus topics
    heat: dict                    # concept key -> exam heat 0..5

    def by_id(self) -> dict:
        return {c.id: c for c in self.concepts.values() if c.id is not None}


def _walk(topics):
    for t in topics or []:
        yield t
        yield from _walk(t.get("children"))


def heat_from_frequency(freq: float) -> int:
    """exam_frequency (0..1) -> 0..5 bars."""
    return max(0, min(5, round(float(freq) * 5)))


def from_seed_data(data: dict) -> CourseBrain:
    concepts = {}
    for c in data["concepts"]["concepts"]:
        concepts[c["key"]] = BrainConcept(c["key"], c["subject"], c["name"], c.get("definition", ""), list(c.get("equations") or []))
    in_scope, out_scope = set(), set()
    for subj in data["syllabus"]["subjects"]:
        for t in _walk(subj.get("topics")):
            (in_scope if t.get("in_scope", True) else out_scope).update(t.get("concepts") or [])
    heat = {}
    for p in data["patterns"]["patterns"]:
        h = heat_from_frequency(p.get("exam_frequency", 0))
        for k in p.get("concepts") or []:
            heat[k] = max(heat.get(k, 0), h)
    return CourseBrain(concepts, out_scope - in_scope, heat)


def from_db(db, course_id: int | None = None) -> CourseBrain:
    from sqlalchemy import select
    from app.db import models as m
    course = db.get(m.Course, course_id) if course_id else db.scalar(select(m.Course).order_by(m.Course.id))
    if course is None:
        raise ValueError("No course is loaded yet. Run: python ../scripts/load_seeds.py --course demo")
    subjects = {s.id: s.name for s in db.scalars(select(m.Subject).where(m.Subject.course_id == course.id))}
    rows = db.scalars(select(m.Concept).where(m.Concept.subject_id.in_(subjects.keys()))).all()
    concepts = {c.key: BrainConcept(c.key, subjects[c.subject_id], c.name, c.definition or "", list(c.equations_latex or []), c.id) for c in rows}
    id_key = {c.id: c.key for c in rows}
    in_scope, out_scope = set(), set()
    topics = db.scalars(select(m.SyllabusTopic).where(m.SyllabusTopic.subject_id.in_(subjects.keys()))).all()
    topic_scope = {t.id: t.in_scope for t in topics}
    for tc in db.scalars(select(m.TopicConcept).where(m.TopicConcept.topic_id.in_(topic_scope.keys()))):
        if tc.concept_id in id_key:
            (in_scope if topic_scope[tc.topic_id] else out_scope).add(id_key[tc.concept_id])
    heat = {}
    for p in db.scalars(select(m.Pattern)):
        h = heat_from_frequency(p.exam_frequency or 0)
        for k in (p.skeleton or {}).get("concepts") or ([id_key.get(p.concept_id)] if p.concept_id in id_key else []):
            if k:
                heat[k] = max(heat.get(k, 0), h)
    return CourseBrain(concepts, out_scope - in_scope, heat)
