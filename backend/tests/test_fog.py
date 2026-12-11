from pathlib import Path

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.course_brain.loader import load_into_db, read_seed_files, seed_demo_student
from app.db import models as m
from app.db.session import Base
from app.learning.fog import fog_of_war


SEEDS = Path(__file__).resolve().parents[2] / "data" / "seeds" / "demo"


def _loaded_db():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    db = Session(engine)
    load_into_db(db, read_seed_files(SEEDS))
    seed_demo_student(db)
    return db


def _pattern(db: Session, key: str) -> m.Pattern:
    return db.scalar(select(m.Pattern).where(m.Pattern.key == key))


def _add_attempt(db: Session, user_id: int, pattern: m.Pattern, *, axis: str,
                 variant: str, correct: bool, confidence: str = "sure") -> None:
    question = m.Question(
        pattern_id=pattern.id,
        axis=axis,
        params={"variant": variant},
        stem=f"Test variant {variant}",
        options=["A", "B", "C", "D"],
        correct_option="A",
    )
    db.add(question)
    db.flush()
    db.add(m.Attempt(
        user_id=user_id,
        question_id=question.id,
        option_chosen="A" if correct else "B",
        correct=correct,
        confidence=confidence,
    ))
    db.commit()


def _status(db: Session, pattern_key: str) -> str:
    student = db.scalar(select(m.User).where(m.User.name == "Demo Student"))
    result = fog_of_war(db, student.id)
    return next(row["status"] for row in result["patterns"] if row["pattern_key"] == pattern_key)


def test_fog_status_when_no_attempts():
    db = _loaded_db()
    assert _status(db, "P-DECAY-REMAINING") == "FOG"


def test_explored_status_when_attempted_but_not_cleared():
    db = _loaded_db()
    student = db.scalar(select(m.User).where(m.User.name == "Demo Student"))
    pattern = _pattern(db, "P-DECAY-ACTIVITY")
    _add_attempt(db, student.id, pattern, axis="numbers", variant="one", correct=False, confidence="guessing")
    assert _status(db, "P-DECAY-ACTIVITY") == "EXPLORED"


def test_cleared_status_requires_three_variants_across_two_axes():
    db = _loaded_db()
    student = db.scalar(select(m.User).where(m.User.name == "Demo Student"))
    pattern = _pattern(db, "P-MEAN-LIFE")
    _add_attempt(db, student.id, pattern, axis="numbers", variant="one", correct=True)
    _add_attempt(db, student.id, pattern, axis="numbers", variant="two", correct=True)
    _add_attempt(db, student.id, pattern, axis="unknown", variant="three", correct=True)
    assert _status(db, "P-MEAN-LIFE") == "CLEARED"


def test_purple_status_for_confident_incorrect_answer():
    db = _loaded_db()
    student = db.scalar(select(m.User).where(m.User.name == "Demo Student"))
    pattern = _pattern(db, "P-FIRSTORDER-TIME")
    _add_attempt(db, student.id, pattern, axis="numbers", variant="one", correct=False, confidence="fairly")
    assert _status(db, "P-FIRSTORDER-TIME") == "PURPLE"


def test_fog_of_war_groups_patterns_by_subject_and_concept():
    db = _loaded_db()
    student = db.scalar(select(m.User).where(m.User.name == "Demo Student"))
    result = fog_of_war(db, student.id)
    assert result["statistics"]["total"] == 10
    assert {group["subject"] for group in result["groups"]} == {"Physics", "Chemistry"}
    assert any(
        concept["concept_key"] == "radioactive_decay_law"
        for group in result["groups"]
        for concept in group["concepts"]
    )
