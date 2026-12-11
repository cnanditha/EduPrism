from collections import defaultdict

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import models as m


def _variant_key(question: m.Question) -> str:
    params = question.params or {}
    variant = params.get("variant")
    if variant:
        return str(variant)
    return f"question:{question.id}"


def fog_of_war(db: Session, student_id: int) -> dict:
    student = db.get(m.User, student_id)
    if student is None:
        raise ValueError("Student not found")

    subject_ids = db.scalars(
        select(m.Subject.id).where(m.Subject.course_id == student.course_id)
    ).all()
    concepts = db.scalars(
        select(m.Concept).where(m.Concept.subject_id.in_(subject_ids)).order_by(m.Concept.id)
    ).all()
    if not concepts:
        return {
            "student_id": student_id,
            "patterns": [],
            "groups": [],
            "statistics": {
                "total": 0, "attempted": 0, "fog": 0, "explored": 0,
                "cleared": 0, "purple": 0, "cleared_percentage": 0,
            },
        }

    concept_ids = [concept.id for concept in concepts]
    patterns = db.scalars(
        select(m.Pattern).where(m.Pattern.concept_id.in_(concept_ids)).order_by(m.Pattern.id)
    ).all()
    attempts = db.scalars(
        select(m.Attempt)
        .join(m.Question, m.Question.id == m.Attempt.question_id)
        .where(m.Attempt.user_id == student_id, m.Question.pattern_id.in_([pattern.id for pattern in patterns]))
        .order_by(m.Attempt.created_at, m.Attempt.id)
    ).all()
    questions = {question.id: question for question in db.scalars(
        select(m.Question).where(m.Question.pattern_id.in_([pattern.id for pattern in patterns]))
    )}
    attempts_by_pattern = defaultdict(list)
    for attempt in attempts:
        question = questions.get(attempt.question_id)
        if question is not None:
            attempts_by_pattern[question.pattern_id].append((attempt, question))

    subjects = {subject.id: subject.name for subject in db.scalars(
        select(m.Subject).where(m.Subject.id.in_(subject_ids))
    )}
    concept_by_id = {concept.id: concept for concept in concepts}
    rows = []
    progress_rows = {
        row.pattern_id: row
        for row in db.scalars(
            select(m.PatternProgress).where(
                m.PatternProgress.user_id == student_id,
                m.PatternProgress.pattern_id.in_([pattern.id for pattern in patterns]),
            )
        )
    }

    for pattern in patterns:
        concept = concept_by_id[pattern.concept_id]
        pattern_attempts = attempts_by_pattern.get(pattern.id, [])
        correct_attempts = sum(1 for attempt, _ in pattern_attempts if attempt.correct)
        confident_incorrect = any(
            not attempt.correct and attempt.confidence in {"sure", "fairly"}
            for attempt, _ in pattern_attempts
        )
        correct_variants = set()
        axes = set()
        for attempt, question in pattern_attempts:
            if attempt.correct and attempt.confidence != "guessing":
                correct_variants.add(_variant_key(question))
                axes.add(question.axis or "unknown")

        if not pattern_attempts:
            status = "FOG"
        elif confident_incorrect:
            status = "PURPLE"
        elif len(correct_variants) >= 3 and len(axes) >= 2:
            status = "CLEARED"
        else:
            status = "EXPLORED"

        row = progress_rows.get(pattern.id)
        if row is None:
            row = m.PatternProgress(user_id=student_id, pattern_id=pattern.id)
            db.add(row)
        row.variants_correct = len(correct_variants)
        row.axes_covered = sorted(axes)
        row.status = status.lower()

        rows.append({
            "pattern_id": pattern.id,
            "pattern_key": pattern.key,
            "pattern_name": pattern.name,
            "concept_key": concept.key,
            "concept_name": concept.name,
            "subject": subjects[concept.subject_id],
            "status": status,
            "correct_attempts": correct_attempts,
            "total_attempts": len(pattern_attempts),
            "correct_variants": len(correct_variants),
            "axes_covered": sorted(axes),
            "difficulty": pattern.difficulty,
        })

    db.commit()

    groups = []
    subject_order = ["Physics", "Chemistry"]
    for subject_name in subject_order:
        subject_patterns = [row for row in rows if row["subject"] == subject_name]
        if not subject_patterns:
            continue
        concept_groups = []
        for concept_key in sorted({row["concept_key"] for row in subject_patterns}):
            concept_patterns = [row for row in subject_patterns if row["concept_key"] == concept_key]
            concept_groups.append({
                "concept_key": concept_key,
                "concept_name": concept_patterns[0]["concept_name"],
                "patterns": concept_patterns,
            })
        groups.append({"subject": subject_name, "concepts": concept_groups})

    statistics = {
        "total": len(rows),
        "attempted": sum(row["total_attempts"] > 0 for row in rows),
        "fog": sum(row["status"] == "FOG" for row in rows),
        "explored": sum(row["status"] == "EXPLORED" for row in rows),
        "cleared": sum(row["status"] == "CLEARED" for row in rows),
        "purple": sum(row["status"] == "PURPLE" for row in rows),
    }
    statistics["cleared_percentage"] = (
        round(statistics["cleared"] / statistics["total"] * 100) if statistics["total"] else 0
    )
    return {
        "student_id": student_id,
        "patterns": rows,
        "groups": groups,
        "statistics": statistics,
    }
