"""Course Brain loader (hackathon build): reads the six YAML seed files, checks them, and writes them to the database.

Run it with:  python ../scripts/load_seeds.py --course demo
Check only:   python ../scripts/load_seeds.py --course demo --check-only
"""
from __future__ import annotations

import itertools
import math
from pathlib import Path

import sympy
import yaml
from sqlalchemy import delete, select
from sqlalchemy.orm import Session
from sympy.parsing.sympy_parser import parse_expr

from app.db import models as m

SEED_FILES = ["syllabus", "concepts", "concept_links", "conventions", "misconceptions", "patterns"]
LINK_TYPES = {"twin", "false_friend", "true_friend"}
MIN_OPTION_GAP = 0.05          # numeric options must differ by at least 5% (relative)
MAX_COMBINATIONS = 5000


# ------------------------------------------------------------------ reading
def read_seed_files(seed_dir: Path) -> dict:
    """Read the six YAML files into one dict. Files are read as UTF-8 (important on Windows)."""
    data = {}
    for name in SEED_FILES:
        path = Path(seed_dir) / f"{name}.yaml"
        if not path.exists():
            raise FileNotFoundError(f"Missing seed file: {path}")
        with open(path, encoding="utf-8") as f:
            data[name] = yaml.safe_load(f) or {}
    return data


def _walk_topics(topics, depth=0):
    for t in topics or []:
        yield t, depth
        yield from _walk_topics(t.get("children"), depth + 1)


# ------------------------------------------------------------------ validation
def _evaluate(expr_text: str, names: dict[str, sympy.Symbol], values: dict[str, float]) -> float:
    expr = parse_expr(expr_text, local_dict=dict(names))
    stray = {s.name for s in expr.free_symbols} - set(names)
    if stray:
        raise ValueError(f"unknown name(s) {sorted(stray)} in '{expr_text}'")
    return float(expr.subs({names[k]: v for k, v in values.items()}))


def _check_pattern(p: dict, concept_keys: set, miscon_concept: dict, errors: list):
    pid = p.get("id", "<no id>")
    for c in p.get("concepts", []):
        if c not in concept_keys:
            errors.append(f"{pid}: unknown concept '{c}'")
    params = p.get("parameters") or {}
    if not params:
        errors.append(f"{pid}: no parameters")
        return
    for pname, spec in params.items():
        if not spec.get("choices"):
            errors.append(f"{pid}: parameter '{pname}' has no choices")
            return
    derived = p.get("derived") or {}
    names = {n: sympy.Symbol(n) for n in list(params) + list(derived)}
    misc = p.get("misconceptions") or {}
    if len(misc) < 3:
        errors.append(f"{pid}: needs at least 3 misconceptions (has {len(misc)})")

    allowed = set(p.get("concepts", []))
    for key in misc:
        if key not in miscon_concept:
            errors.append(f"{pid}: misconception '{key}' is not defined in misconceptions.yaml")
        elif miscon_concept[key] not in allowed:
            errors.append(f"{pid}: misconception '{key}' belongs to concept '{miscon_concept[key]}', which is not one of this pattern's concepts")

    combos = list(itertools.product(*[spec["choices"] for spec in params.values()]))
    if len(combos) > MAX_COMBINATIONS:
        errors.append(f"{pid}: {len(combos)} parameter combinations is too many to check (limit {MAX_COMBINATIONS})")
        return

    bad = {}
    for combo in combos:
        values = dict(zip(params, combo))
        try:
            for dname, dexpr in derived.items():
                values[dname] = _evaluate(dexpr, names, values)
            options = {"CORRECT": _evaluate(p["answer"], names, values)}
            for key, expr in misc.items():
                options[key] = _evaluate(expr, names, values)
        except Exception as e:  # bad expression or division by zero
            errors.append(f"{pid}: cannot evaluate for {values}: {e}")
            return
        for (a, va), (b, vb) in itertools.combinations(options.items(), 2):
            if not (math.isfinite(va) and math.isfinite(vb)):
                bad.setdefault(f"{a} vs {b}", []).append(values)
                continue
            gap = abs(va - vb) / max(abs(va), abs(vb), 1e-12)
            if gap < MIN_OPTION_GAP:
                bad.setdefault(f"{a} vs {b}", []).append(values)
    for pair, cases in bad.items():
        errors.append(f"{pid}: options too close ({pair}) in {len(cases)} of {len(combos)} combinations, e.g. {cases[0]}")

    for item in p.get("conceptual") or []:
        wrong = item.get("wrong") or []
        q = item.get("question", "<no question>")[:50]
        if not item.get("correct"):
            errors.append(f"{pid}: conceptual question '{q}' has no correct option")
        if len(wrong) < 3:
            errors.append(f"{pid}: conceptual question '{q}' needs 3 wrong options")
        texts = [item.get("correct")] + [w.get("text") for w in wrong]
        if len(set(texts)) != len(texts):
            errors.append(f"{pid}: conceptual question '{q}' has duplicate options")
        for w in wrong:
            if w.get("misconception") not in miscon_concept:
                errors.append(f"{pid}: conceptual option '{w.get('text')}' uses unknown misconception '{w.get('misconception')}'")
        for c in item.get("concepts", []):
            if c not in concept_keys:
                errors.append(f"{pid}: conceptual question uses unknown concept '{c}'")


def validate_seeds(data: dict) -> tuple[list[str], list[str]]:
    """Return (errors, warnings). Errors must be fixed before loading."""
    errors: list[str] = []
    warnings: list[str] = []

    # syllabus
    syl = data["syllabus"]
    if not syl.get("course", {}).get("name"):
        errors.append("syllabus.yaml: course.name is missing")
    subjects = {s["name"] for s in syl.get("subjects", [])}
    if not subjects:
        errors.append("syllabus.yaml: no subjects")

    # concepts
    concept_keys, concept_subject = set(), {}
    for c in data["concepts"].get("concepts", []):
        k = c.get("key")
        if not k:
            errors.append("concepts.yaml: a concept has no key")
            continue
        if k in concept_keys:
            errors.append(f"concepts.yaml: duplicate concept key '{k}'")
        concept_keys.add(k)
        concept_subject[k] = c.get("subject")
        if c.get("subject") not in subjects:
            errors.append(f"concepts.yaml: '{k}' has unknown subject '{c.get('subject')}'")
        if not c.get("definition"):
            errors.append(f"concepts.yaml: '{k}' has no definition")
    for c in data["concepts"].get("concepts", []):
        for pre in c.get("prerequisites", []) or []:
            if pre not in concept_keys:
                errors.append(f"concepts.yaml: '{c['key']}' has unknown prerequisite '{pre}'")
            elif concept_subject[pre] != c.get("subject"):
                errors.append(f"concepts.yaml: prerequisite '{pre}' of '{c['key']}' is in a different subject")
    if not 25 <= len(concept_keys) <= 40:
        warnings.append(f"concepts.yaml has {len(concept_keys)} concepts (the plan says 25-40)")

    # syllabus topics reference concepts
    covered = set()
    for subj in syl.get("subjects", []):
        for t, _ in _walk_topics(subj.get("topics")):
            for ck in t.get("concepts", []) or []:
                if ck not in concept_keys:
                    errors.append(f"syllabus.yaml: topic '{t['name']}' lists unknown concept '{ck}'")
                covered.add(ck)
    for ck in sorted(concept_keys - covered):
        warnings.append(f"concept '{ck}' is not listed under any syllabus topic")

    # links
    pairs = set()
    for ln in data["concept_links"].get("links", []):
        for side in ("a", "b"):
            if ln.get(side) not in concept_keys:
                errors.append(f"concept_links.yaml: unknown concept '{ln.get(side)}'")
        if ln.get("type") not in LINK_TYPES:
            errors.append(f"concept_links.yaml: bad type '{ln.get('type')}' (use {sorted(LINK_TYPES)})")
        if ln.get("a") and ln.get("a") == ln.get("b"):
            errors.append(f"concept_links.yaml: '{ln.get('a')}' linked to itself")
        elif concept_subject.get(ln.get("a")) == concept_subject.get(ln.get("b")):
            errors.append(f"concept_links.yaml: {ln.get('a')} and {ln.get('b')} are in the same subject (links are cross-subject)")
        if not ln.get("breaks"):
            errors.append(f"concept_links.yaml: link {ln.get('a')} - {ln.get('b')} has no 'breaks' note")
        key = frozenset([ln.get("a"), ln.get("b")])
        if key in pairs:
            errors.append(f"concept_links.yaml: duplicate link {ln.get('a')} - {ln.get('b')}")
        pairs.add(key)

    # conventions
    for cv in data["conventions"].get("conventions", []):
        if cv.get("subject") not in subjects:
            errors.append(f"conventions.yaml: unknown subject '{cv.get('subject')}'")
        if not cv.get("rule_key"):
            errors.append("conventions.yaml: a rule has no rule_key")

    # misconceptions
    miscon_concept = {}
    for mc in data["misconceptions"].get("misconceptions", []):
        k = mc.get("key")
        if k in miscon_concept:
            errors.append(f"misconceptions.yaml: duplicate key '{k}'")
        if mc.get("concept") not in concept_keys:
            errors.append(f"misconceptions.yaml: '{k}' has unknown concept '{mc.get('concept')}'")
        if not mc.get("explanation"):
            errors.append(f"misconceptions.yaml: '{k}' has no explanation")
        miscon_concept[k] = mc.get("concept")

    # patterns
    seen_ids = set()
    used_misc = set()
    patterns = data["patterns"].get("patterns", [])
    for p in patterns:
        if p.get("id") in seen_ids:
            errors.append(f"patterns.yaml: duplicate id '{p.get('id')}'")
        seen_ids.add(p.get("id"))
        _check_pattern(p, concept_keys, miscon_concept, errors)
        used_misc |= set((p.get("misconceptions") or {}).keys())
        for item in p.get("conceptual") or []:
            used_misc |= {w.get("misconception") for w in item.get("wrong", [])}
    if not 8 <= len(patterns) <= 10:
        warnings.append(f"patterns.yaml has {len(patterns)} patterns (the plan says 8-10)")
    for k in sorted(set(miscon_concept) - used_misc):
        warnings.append(f"misconception '{k}' is not used by any pattern yet")
    return errors, warnings


# ------------------------------------------------------------------ writing to the database
def load_into_db(db: Session, data: dict) -> dict:
    """Write validated seed data to the database. Safe to run again: concepts, misconceptions and patterns are
    updated by key (so student data pointing at them survives); topics, links, prerequisites and conventions are rebuilt."""
    syl = data["syllabus"]
    course = db.scalar(select(m.Course).where(m.Course.name == syl["course"]["name"]))
    if course is None:
        course = m.Course(name=syl["course"]["name"])
        db.add(course); db.flush()

    # subjects
    subject_id = {}
    for s in syl["subjects"]:
        subj = db.scalar(select(m.Subject).where(m.Subject.course_id == course.id, m.Subject.name == s["name"]))
        if subj is None:
            subj = m.Subject(course_id=course.id, name=s["name"]); db.add(subj); db.flush()
        subject_id[s["name"]] = subj.id

    # clear the parts that are rebuilt
    old_topics = db.scalars(select(m.SyllabusTopic.id).where(m.SyllabusTopic.subject_id.in_(subject_id.values()))).all()
    if old_topics:
        db.execute(delete(m.TopicConcept).where(m.TopicConcept.topic_id.in_(old_topics)))
        db.execute(delete(m.SyllabusTopic).where(m.SyllabusTopic.id.in_(old_topics)))
    db.execute(delete(m.Convention).where(m.Convention.subject_id.in_(subject_id.values())))
    course_concepts = db.scalars(select(m.Concept.id).where(m.Concept.subject_id.in_(subject_id.values()))).all()
    if course_concepts:
        db.execute(delete(m.ConceptLink).where(m.ConceptLink.concept_a_id.in_(course_concepts)))
        db.execute(delete(m.ConceptLink).where(m.ConceptLink.concept_b_id.in_(course_concepts)))
        db.execute(delete(m.ConceptPrerequisite).where(m.ConceptPrerequisite.concept_id.in_(course_concepts)))

    # concepts (upsert by key)
    concept_id = {}
    for c in data["concepts"]["concepts"]:
        row = db.scalar(select(m.Concept).where(m.Concept.key == c["key"]))
        if row is None:
            row = m.Concept(key=c["key"]); db.add(row)
        row.subject_id = subject_id[c["subject"]]
        row.name = c["name"]; row.definition = c["definition"]
        row.equations_latex = c.get("equations") or []
        row.canonical_form = c.get("canonical_form")
        db.flush(); concept_id[c["key"]] = row.id
    for c in data["concepts"]["concepts"]:
        for pre in c.get("prerequisites", []) or []:
            db.add(m.ConceptPrerequisite(concept_id=concept_id[c["key"]], prerequisite_id=concept_id[pre]))

    # syllabus topics
    n_topics = 0
    def add_topics(subj_id, topics, parent_id=None):
        nonlocal n_topics
        for t in topics or []:
            row = m.SyllabusTopic(subject_id=subj_id, parent_id=parent_id, name=t["name"], in_scope=t.get("in_scope", True))
            db.add(row); db.flush(); n_topics += 1
            for ck in t.get("concepts", []) or []:
                db.add(m.TopicConcept(topic_id=row.id, concept_id=concept_id[ck]))
            add_topics(subj_id, t.get("children"), row.id)
    for s in syl["subjects"]:
        add_topics(subject_id[s["name"]], s.get("topics"))

    # links, conventions
    for ln in data["concept_links"]["links"]:
        db.add(m.ConceptLink(concept_a_id=concept_id[ln["a"]], concept_b_id=concept_id[ln["b"]], link_type=ln["type"],
                             variable_mapping=ln.get("mapping") or {}, breaks_note=ln["breaks"], verified=True))
    for cv in data["conventions"]["conventions"]:
        db.add(m.Convention(subject_id=subject_id[cv["subject"]], rule_key=cv["rule_key"],
                            description=cv.get("description", ""), profile=cv.get("profile") or {}))

    # misconceptions (upsert by key)
    for mc in data["misconceptions"]["misconceptions"]:
        row = db.scalar(select(m.Misconception).where(m.Misconception.key == mc["key"]))
        if row is None:
            row = m.Misconception(key=mc["key"]); db.add(row)
        row.concept_id = concept_id[mc["concept"]]; row.description = mc["description"]; row.explanation = mc["explanation"]
    db.flush()

    # patterns (upsert by key)
    for p in data["patterns"]["patterns"]:
        row = db.scalar(select(m.Pattern).where(m.Pattern.key == p["id"]))
        if row is None:
            row = m.Pattern(key=p["id"]); db.add(row)
        row.concept_id = concept_id[p["concepts"][0]]
        row.name = p["name"]
        row.param_ranges = p["parameters"]
        row.contexts = p.get("contexts") or []
        row.exam_frequency = float(p.get("exam_frequency", 0.0))
        row.difficulty = int(p.get("difficulty", 1))
        row.skeleton = {
            "concepts": p["concepts"], "ask": p.get("ask", ""), "derived": p.get("derived") or {},
            "answer": p["answer"], "answer_unit": p.get("answer_unit", ""), "axes": p.get("axes") or [],
            "misconceptions": p["misconceptions"], "conceptual": p.get("conceptual") or [],
        }
    db.commit()

    return {
        "course": course.name, "subjects": len(subject_id), "topics": n_topics,
        "concepts": len(concept_id), "links": len(data["concept_links"]["links"]),
        "conventions": len(data["conventions"]["conventions"]),
        "misconceptions": len(data["misconceptions"]["misconceptions"]),
        "patterns": len(data["patterns"]["patterns"]),
    }


def seed_demo_student(db: Session) -> dict:
    """Create the fixed demo student and its repeatable baseline mastery."""
    course = db.scalar(select(m.Course).where(m.Course.name.like("%demo course%")).order_by(m.Course.id))
    if course is None:
        return {"student": 0, "mastery": 0}

    student = db.scalar(select(m.User).where(m.User.name == "Demo Student").order_by(m.User.id))
    if student is None:
        student = m.User(name="Demo Student", course_id=course.id, onboarding_done=True)
        db.add(student)
        db.flush()

    mastered = {
        "first_order_integrated": 0.90,
        "half_life_first_order": 0.90,
        "rate_constant": 0.85,
        "rate_of_reaction": 0.80,
    }
    unmastered = {
        "radioactive_decay_law": 0.20,
        "decay_constant": 0.10,
        "half_life_radioactive": 0.10,
        "mean_life": 0.00,
        "activity": 0.00,
        "radioactivity": 0.30,
    }
    created = 0
    for key, value in {**mastered, **unmastered}.items():
        concept = db.scalar(select(m.Concept).where(m.Concept.key == key))
        if concept is None:
            continue
        row = db.scalar(select(m.Mastery).where(m.Mastery.user_id == student.id, m.Mastery.concept_id == concept.id))
        if row is None:
            db.add(m.Mastery(user_id=student.id, concept_id=concept.id, mastery=value, blind_spot=False))
            created += 1
        else:
            # Never overwrite mastery progress that the student has earned.
            pass
    db.commit()
    return {"student": student.id, "mastery": created}
