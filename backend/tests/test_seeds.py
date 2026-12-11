import copy
from pathlib import Path

from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session

from app.course_brain.loader import load_into_db, read_seed_files, validate_seeds
from app.db import models as m
from app.db.session import Base

SEEDS = Path(__file__).resolve().parents[2] / "data" / "seeds" / "demo"


def test_seed_files_are_valid():
    errors, _ = validate_seeds(read_seed_files(SEEDS))
    assert errors == []


def test_load_is_repeatable():
    data = read_seed_files(SEEDS)
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        first = load_into_db(db, data)
        second = load_into_db(db, data)   # loading twice must not duplicate anything
        assert first == second
        assert db.scalar(select(func.count()).select_from(m.Concept)) == first["concepts"] == 35
        assert db.scalar(select(func.count()).select_from(m.Pattern)) == first["patterns"] == 10
        assert db.scalar(select(func.count()).select_from(m.Course)) == 1
        grey = db.scalars(select(m.SyllabusTopic).where(m.SyllabusTopic.in_scope.is_(False))).all()
        assert len(grey) == 5


def test_validator_catches_colliding_options():
    data = copy.deepcopy(read_seed_files(SEEDS))
    p = next(x for x in data["patterns"]["patterns"] if x["id"] == "P-DECAY-REMAINING")
    p["parameters"]["n"]["choices"] = [1, 2, 3]       # n = 1, 2: the wrong answer 1/(2n) equals the right one
    errors, _ = validate_seeds(data)
    assert any("options too close" in e for e in errors)


def test_validator_catches_unknown_concept():
    data = copy.deepcopy(read_seed_files(SEEDS))
    data["misconceptions"]["misconceptions"][0]["concept"] = "no_such_concept"
    errors, _ = validate_seeds(data)
    assert any("no_such_concept" in e for e in errors)
