import random
from pathlib import Path

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.course_brain.loader import load_into_db, read_seed_files, seed_demo_student
from app.db import models as m
from app.db.session import Base
from app.mcq_engine.engine import Exhausted, make_mcq, patterns_for_concept

SEEDS = Path(__file__).resolve().parents[2] / "data" / "seeds" / "demo"


def _db():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    db = Session(engine)
    load_into_db(db, read_seed_files(SEEDS))
    seed_demo_student(db)
    user = db.scalar(select(m.User).where(m.User.name == "Demo Student"))
    return db, user


def _answer(db, user, q):
    db.add(m.Attempt(user_id=user.id, question_id=q["id"], option_chosen="A", correct=True, confidence="sure"))
    db.commit()


def test_questions_never_repeat_until_exhausted():
    db, user = _db()
    rng = random.Random(1)
    seen = set()
    while True:
        try:
            q = make_mcq(db, user.id, "radioactive_decay_law", rng=rng)
        except Exhausted:
            break
        row = db.get(m.Question, q["id"])
        key = (row.pattern_id, row.params["variant"])
        assert key not in seen, "a variant was served twice"
        seen.add(key)
        _answer(db, user, q)
        assert len(seen) < 500
    assert len(seen) >= 30            # 30 numeric variants of P-DECAY-REMAINING plus conceptual ones


def test_every_question_has_four_distinct_options_and_one_correct():
    db, user = _db()
    rng = random.Random(2)
    for concept in ["first_law_physics", "arrhenius_equation", "spontaneity_gibbs", "mean_life"]:
        q = make_mcq(db, user.id, concept, rng=rng)
        assert len(q["options"]) == 4 and len({o["text"] for o in q["options"]}) == 4
        row = db.get(m.Question, q["id"])
        assert row.correct_option in "ABCD" and row.option_misconceptions[row.correct_option] is None
        assert sum(v is None for v in row.option_misconceptions.values()) == 1


def test_unanswered_question_is_not_served_again():
    db, user = _db()
    rng = random.Random(3)
    first = make_mcq(db, user.id, "mean_life", rng=rng)             # generated, never answered
    keys = {db.get(m.Question, first["id"]).params["variant"]}
    for _ in range(4):
        q = make_mcq(db, user.id, "mean_life", rng=rng)
        keys.add(db.get(m.Question, q["id"]).params["variant"])
    assert len(keys) == 5


def test_unknown_concept_and_concept_without_patterns():
    db, user = _db()
    with pytest.raises(LookupError):
        make_mcq(db, user.id, "no_such_concept")
    assert patterns_for_concept(db, "gamow_tunnelling") == []
    with pytest.raises(LookupError):
        make_mcq(db, user.id, "gamow_tunnelling")
