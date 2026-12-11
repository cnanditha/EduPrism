from __future__ import annotations

import math
import random
import json
from collections import defaultdict

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session
from sympy.parsing.sympy_parser import parse_expr
import sympy

from app.colouring.service import MASTERY_THRESHOLD, colour_chunks
from app.db import models as m
from app.db.session import get_db
from app.learning.fog import fog_of_war

router = APIRouter(prefix="/api")


@router.get("/fog-of-war")
def get_fog_of_war(student_id: int, db: Session = Depends(get_db)):
    try:
        return fog_of_war(db, student_id)
    except ValueError as exc:
        raise HTTPException(404, str(exc))


def _demo_user(db: Session) -> m.User:
    user = db.scalar(select(m.User).where(m.User.name == "Demo Student").order_by(m.User.id))
    if user is None:
        raise HTTPException(404, "Demo student is not seeded")
    return user


@router.get("/students/demo")
def demo_student(db: Session = Depends(get_db)):
    user = _demo_user(db)
    rows = db.scalars(select(m.Mastery).where(m.Mastery.user_id == user.id)).all()
    concepts = {c.id: c for c in db.scalars(select(m.Concept))}
    return {
        "id": user.id,
        "name": user.name,
        "mastery": [
            {"concept_key": concepts[r.concept_id].key, "concept_name": concepts[r.concept_id].name,
             "mastery": r.mastery, "blind_spot": r.blind_spot}
            for r in rows if r.concept_id in concepts
        ],
    }


@router.get("/blind-spots")
def get_blind_spots(student_id: int, db: Session = Depends(get_db)):
    user = db.get(m.User, student_id)
    if user is None:
        raise HTTPException(404, "Student not found")

    attempts = db.scalars(
        select(m.Attempt)
        .where(m.Attempt.user_id == student_id)
        .order_by(m.Attempt.created_at, m.Attempt.id)
    ).all()
    questions = {q.id: q for q in db.scalars(select(m.Question))}
    patterns = {p.id: p for p in db.scalars(select(m.Pattern))}
    misconceptions = {mc.key: mc for mc in db.scalars(select(m.Misconception))}
    concepts = {c.id: c for c in db.scalars(select(m.Concept))}

    sure_wrong_by_misconception = defaultdict(list)
    successful_by_concept = defaultdict(list)
    for attempt in attempts:
        question = questions.get(attempt.question_id)
        if question is None:
            continue
        pattern = patterns.get(question.pattern_id)
        pattern_concepts = (pattern.skeleton or {}).get("concepts", []) if pattern else []
        question_concepts = (question.params or {}).get("concepts") or pattern_concepts
        if not attempt.correct and attempt.confidence == "sure":
            misconception_key = (question.option_misconceptions or {}).get(attempt.option_chosen)
            if misconception_key in misconceptions:
                sure_wrong_by_misconception[misconception_key].append(attempt)
        elif attempt.correct and attempt.confidence != "guessing":
            for key in question_concepts:
                successful_by_concept[key].append(attempt)

    detected = []
    detected_concept_ids = set()
    for misconception_key, wrong_attempts in sure_wrong_by_misconception.items():
        distinct_questions = {attempt.question_id for attempt in wrong_attempts}
        if len(distinct_questions) < 2:
            continue
        misconception = misconceptions[misconception_key]
        concept = concepts.get(misconception.concept_id)
        if concept is None:
            continue
        latest_wrong = max(wrong_attempts, key=lambda attempt: (attempt.created_at, attempt.id))
        resolved = any(
            attempt.created_at > latest_wrong.created_at
            for attempt in successful_by_concept.get(concept.key, [])
        )
        if resolved:
            continue
        detected_concept_ids.add(concept.id)
        detected.append({
            "misconception_key": misconception_key,
            "description": misconception.description,
            "explanation": misconception.explanation,
            "concept_key": concept.key,
            "concept_name": concept.name,
            "incorrect_sure_attempts": len(distinct_questions),
        })

    mastery_rows = {
        row.concept_id: row
        for row in db.scalars(select(m.Mastery).where(m.Mastery.user_id == student_id))
    }
    for row in mastery_rows.values():
        row.blind_spot = row.concept_id in detected_concept_ids
    for concept_id in detected_concept_ids - set(mastery_rows):
        db.add(m.Mastery(user_id=student_id, concept_id=concept_id, mastery=0.0, blind_spot=True))
    db.commit()
    return {"student_id": student_id, "blind_spots": detected}


class MasteryUpdate(BaseModel):
    mastery: float
    blind_spot: bool = False


@router.put("/students/demo/mastery/{concept_key}")
def update_mastery(concept_key: str, payload: MasteryUpdate, db: Session = Depends(get_db)):
    user = _demo_user(db)
    concept = db.scalar(select(m.Concept).where(m.Concept.key == concept_key))
    if concept is None:
        raise HTTPException(404, "Concept not found")
    value = max(0.0, min(1.0, payload.mastery))
    row = db.scalar(select(m.Mastery).where(m.Mastery.user_id == user.id, m.Mastery.concept_id == concept.id))
    if row is None:
        row = m.Mastery(user_id=user.id, concept_id=concept.id)
        db.add(row)
    row.mastery = value
    row.blind_spot = payload.blind_spot
    db.commit()
    return {"concept_key": concept_key, "mastery": row.mastery, "blind_spot": row.blind_spot}


@router.get("/documents/{doc_id}/colours")
def get_colours(doc_id: int, db: Session = Depends(get_db)):
    user = _demo_user(db)
    return colour_chunks(db, doc_id, user.id)


@router.get("/documents/{doc_id}/shrink")
def get_shrink(doc_id: int, db: Session = Depends(get_db)):
    user = _demo_user(db)
    result = colour_chunks(db, doc_id, user.id)
    return result["shrink"]


@router.get("/chunks/{chunk_id}/bridge")
def get_bridge(chunk_id: int, db: Session = Depends(get_db)):
    user = _demo_user(db)
    chunk = db.get(m.Chunk, chunk_id)
    if chunk is None:
        raise HTTPException(404, "Chunk not found")
    tag = db.scalar(select(m.ChunkTag).where(m.ChunkTag.chunk_id == chunk_id))
    if tag is None:
        raise HTTPException(404, "This chunk has no concept tags")

    concepts = {c.id: c for c in db.scalars(select(m.Concept))}
    mastery = {r.concept_id: r.mastery for r in db.scalars(select(m.Mastery).where(m.Mastery.user_id == user.id))}
    for concept_id in tag.concept_ids or []:
        if mastery.get(concept_id, 0.0) >= MASTERY_THRESHOLD:
            continue
        links = db.scalars(
            select(m.ConceptLink).where(
                (m.ConceptLink.concept_a_id == concept_id) | (m.ConceptLink.concept_b_id == concept_id)
            )
        ).all()
        for link in links:
            other_id = link.concept_b_id if link.concept_a_id == concept_id else link.concept_a_id
            if mastery.get(other_id, 0.0) >= MASTERY_THRESHOLD:
                source = concepts.get(concept_id)
                familiar = concepts.get(other_id)
                if source is None or familiar is None:
                    continue
                return {
                    "selected_concept": {"key": source.key, "name": source.name, "equations": source.equations_latex or []},
                    "familiar_concept": {"key": familiar.key, "name": familiar.name, "equations": familiar.equations_latex or []},
                    "link_type": link.link_type,
                    "variable_mapping": link.variable_mapping or {},
                    "relationship": f"{source.name} and {familiar.name} share the same underlying pattern ({link.link_type}).",
                    "breaks": link.breaks_note,
                }
    raise HTTPException(404, "No mastered cross-subject connection is available for this chunk")


def _eval_expr(expr: str, values: dict) -> float:
    names = {name: sympy.Symbol(name) for name in values}
    expr_obj = parse_expr(expr, local_dict=names)
    result = expr_obj.subs({names[name]: value for name, value in values.items()})
    return float(result.evalf())


def _format_option(value: float, unit: str) -> str:
    if not math.isfinite(value):
        return ""
    if abs(value) >= 100:
        text = f"{value:.2f}".rstrip("0").rstrip(".")
    elif abs(value) >= 1:
        text = f"{value:.3f}".rstrip("0").rstrip(".")
    else:
        text = f"{value:.6f}".rstrip("0").rstrip(".")
    return text if not unit or unit in {"fraction", "same unit as t_half"} else f"{text} {unit}"


@router.get("/mcq")
def generate_mcq(concept: str, pattern: str | None = None, db: Session = Depends(get_db)):
    target = db.scalar(select(m.Concept).where(m.Concept.key == concept))
    if target is None:
        raise HTTPException(404, "Concept not found")
    patterns = db.scalars(select(m.Pattern)).all()
    relevant = [
        p for p in patterns
        if concept in (p.skeleton or {}).get("concepts", [])
        or any(concept in item.get("concepts", []) for item in (p.skeleton or {}).get("conceptual", []))
    ]
    if not relevant:
        raise HTTPException(404, "No question pattern is available for this concept")
    if pattern:
        selected = next((p for p in relevant if p.key == pattern), None)
        if selected is None:
            raise HTTPException(404, "Pattern is not relevant to this concept")
        pattern_row = selected
    else:
        pattern_row = random.choice(relevant)
    pattern = pattern_row
    skeleton = pattern.skeleton or {}

    conceptual = [
        item for item in (skeleton.get("conceptual") or [])
        if concept in item.get("concepts", [])
    ] or skeleton.get("conceptual") or []
    if conceptual and random.random() < 0.35:
        item = random.choice(conceptual)
        wrong = item["wrong"][:3]
        options = [item["correct"]] + [w["text"] for w in wrong]
        misconception_map = {"A": None}
        labels = ["A", "B", "C", "D"]
        random.shuffle(labels)
        shuffled = {}
        option_data = list(enumerate(options))
        random.shuffle(option_data)
        for label, (_, text) in zip(labels, option_data):
            shuffled[label] = text
            misconception_map[label] = None if text == item["correct"] else next(
                (w["misconception"] for w in wrong if w["text"] == text), None
            )
        correct_label = next(label for label, text in shuffled.items() if text == item["correct"])
        stem = item["question"]
        question_axis = "conceptual"
        question_params = {
            "concept": concept,
            "stem": stem,
            "variant": item["question"],
            "concepts": item.get("concepts", []),
        }
    else:
        params = pattern.param_ranges or {}
        values = {name: random.choice(spec["choices"]) for name, spec in params.items()}
        for name, expr in (skeleton.get("derived") or {}).items():
            values[name] = _eval_expr(expr, values)

        stem = f"{skeleton.get('ask', pattern.name)}"
        unit = skeleton.get("answer_unit", "")
        text_values = []
        for name, spec in params.items():
            value = values[name]
            display = str(int(value)) if float(value).is_integer() else str(value)
            text_values.append(f"{name} = {display}" + (f" {spec.get('unit', '')}" if spec.get("unit") else ""))
        stem = f"{stem} Given " + ", ".join(text_values) + "."
        question_axis = random.choice(skeleton.get("axes") or ["personalized"])

        symbols = {name: sympy.Symbol(name) for name in values}
        derived_names = set(skeleton.get("derived") or {})
        names = set(values) | derived_names
        names = {name: sympy.Symbol(name) for name in names}
        correct = float(parse_expr(skeleton["answer"], local_dict=names).subs(
            {names[name]: value for name, value in values.items()}
        ).evalf())
        misconceptions = skeleton.get("misconceptions") or {}
        option_values = [("CORRECT", correct)]
        for key, expr_text in misconceptions.items():
            try:
                value = float(parse_expr(expr_text, local_dict=names).subs(
                    {names[name]: value for name, value in values.items()}
                ).evalf())
            except Exception:
                continue
            option_values.append((key, value))

        unique = []
        seen = set()
        for key, value in option_values:
            if not math.isfinite(value):
                continue
            structural = round(value, 8)
            if structural not in seen:
                seen.add(structural)
                unique.append((key, value))
        if len(unique) < 4:
            raise HTTPException(500, "Pattern did not produce four validated options")
        shuffled = {}
        random.shuffle(unique)
        selected = [unique[0] if unique[0][0] == "CORRECT" else next(x for x in unique if x[0] == "CORRECT")]
        others = [x for x in unique if x[0] != "CORRECT"][:3]
        if len(others) < 3:
            raise HTTPException(500, "Pattern did not produce three distractors")
        all_options = [selected[0], *others]
        random.shuffle(all_options)
        misconception_map = {}
        for label, (key, value) in zip(["A", "B", "C", "D"], all_options):
            shuffled[label] = _format_option(value, unit)
            misconception_map[label] = None if key == "CORRECT" else key
        correct_label = next(label for label, (key, _value) in zip(["A", "B", "C", "D"], all_options) if key == "CORRECT")
        question_params = {
            "concept": concept,
            "stem": stem,
            "values": values,
            "variant": json.dumps(values, sort_keys=True),
        }

    question = m.Question(
        pattern_id=pattern.id,
        axis=question_axis,
        params=question_params,
        context=random.choice(pattern.contexts or ["exam context"]),
        stem=stem,
        options=[shuffled[l] for l in ["A", "B", "C", "D"]],
        correct_option=correct_label,
        option_misconceptions=misconception_map,
    )
    db.add(question)
    db.commit()
    db.refresh(question)
    return {
        "id": question.id,
        "pattern": {"key": pattern.key, "name": pattern.name},
        "stem": stem,
        "options": [{"label": l, "text": shuffled[l]} for l in ["A", "B", "C", "D"]],
        "confidence_required": True,
    }


class SubmitRequest(BaseModel):
    question_id: int
    option_chosen: str
    confidence: str
    time_taken: float = 0.0


@router.post("/mcq/submit")
def submit_mcq(payload: SubmitRequest, db: Session = Depends(get_db)):
    if payload.confidence not in {"sure", "fairly", "guessing"}:
        raise HTTPException(400, "Confidence must be sure, fairly or guessing")
    if payload.option_chosen not in {"A", "B", "C", "D"}:
        raise HTTPException(400, "Invalid option")
    user = _demo_user(db)
    question = db.get(m.Question, payload.question_id)
    if question is None:
        raise HTTPException(404, "Question not found")

    existing = db.scalar(select(m.Attempt).where(
        m.Attempt.user_id == user.id,
        m.Attempt.question_id == question.id,
    ))
    if existing is not None:
        explanation = "This answer was already submitted. Mastery was not changed again."
        return {
            "attempt_id": existing.id,
            "correct": existing.correct,
            "duplicate": True,
            "correct_option": question.correct_option,
            "explanation": explanation,
            "mastery": get_mastery_after_attempt(db, user.id, question),
        }

    correct = payload.option_chosen == question.correct_option
    attempt = m.Attempt(
        user_id=user.id,
        question_id=question.id,
        option_chosen=payload.option_chosen,
        correct=correct,
        confidence=payload.confidence,
        time_taken=payload.time_taken,
    )
    db.add(attempt)

    pattern = db.get(m.Pattern, question.pattern_id)
    concept_keys = (pattern.skeleton or {}).get("concepts", []) if pattern else []
    for key in concept_keys:
        concept = db.scalar(select(m.Concept).where(m.Concept.key == key))
        if concept is None:
            continue
        row = db.scalar(select(m.Mastery).where(m.Mastery.user_id == user.id, m.Mastery.concept_id == concept.id))
        if row is None:
            row = m.Mastery(user_id=user.id, concept_id=concept.id, mastery=0.0)
            db.add(row)
            db.flush()
        if correct:
            delta = {"sure": 0.18, "fairly": 0.12, "guessing": 0.08}[payload.confidence]
            row.mastery = min(1.0, row.mastery + delta)
            if payload.confidence != "guessing":
                row.blind_spot = False
        else:
            row.mastery = max(0.0, row.mastery - 0.05)
    db.commit()
    db.refresh(attempt)

    misconception_key = (question.option_misconceptions or {}).get(payload.option_chosen)
    explanation = "Correct. You applied the pattern successfully."
    if not correct:
        explanation = "Incorrect."
        if misconception_key:
            misconception = db.scalar(select(m.Misconception).where(m.Misconception.key == misconception_key))
            if misconception:
                explanation = misconception.explanation
        else:
            explanation = "Incorrect. Review the selected concept and try the pattern again."

    return {
        "attempt_id": attempt.id,
        "correct": correct,
        "duplicate": False,
        "correct_option": question.correct_option,
        "explanation": explanation,
        "mastery": get_mastery_after_attempt(db, user.id, question),
    }


def get_mastery_after_attempt(db: Session, user_id: int, question: m.Question) -> list[dict]:
    pattern = db.get(m.Pattern, question.pattern_id)
    keys = (pattern.skeleton or {}).get("concepts", []) if pattern else []
    out = []
    for key in keys:
        concept = db.scalar(select(m.Concept).where(m.Concept.key == key))
        if concept is None:
            continue
        row = db.scalar(select(m.Mastery).where(m.Mastery.user_id == user_id, m.Mastery.concept_id == concept.id))
        if row:
            out.append({"concept_key": key, "mastery": row.mastery, "blind_spot": row.blind_spot})
    return out
