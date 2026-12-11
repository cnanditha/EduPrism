"""Phase 2b tests. The first group needs no database (pure logic); the last one runs the whole saved tag layer."""
import asyncio
from pathlib import Path

import yaml

from app.prism_pass.brain import from_seed_data
from app.prism_pass.notation import check_chunk
from app.prism_pass.parse import parse_pdf
from app.prism_pass.syllabus_filter import in_syllabus
from app.prism_pass.tag import full_tag, parse_llm_json, tag_blocks

ROOT = Path(__file__).resolve().parents[2]
BRAIN = from_seed_data({n: yaml.safe_load(open(ROOT / "data/seeds/demo" / f"{n}.yaml", encoding="utf-8")) for n in ("syllabus", "concepts", "patterns")})


def _tag(pdf):
    blocks = parse_pdf(ROOT / "data/demo_pdfs" / pdf)
    raw = asyncio.run(tag_blocks(blocks, BRAIN))
    return [(b, full_tag(b.chunk_type, b.text, t, BRAIN)) for b, t in zip(blocks, raw)]


def test_out_of_scope_concepts_come_from_the_syllabus():
    assert {"bateman_decay_chains", "gamow_tunnelling", "boltzmann_entropy"} <= BRAIN.out_of_scope
    assert "radioactive_decay_law" not in BRAIN.out_of_scope


def test_syllabus_filter_rules():
    oos = {"a"}
    assert in_syllabus([], oos) and in_syllabus(["b"], oos) and in_syllabus(["b", "a"], oos)
    assert not in_syllabus(["a"], oos) and not in_syllabus(["a", "b"], oos)  # main concept out -> grey


def test_decay_law_equation_is_tagged_and_hot():
    r = dict((b.text, t) for b, t in _tag("radioactivity.pdf"))["N = N₀ e^(−λt)"]
    assert r["teaches"][0] == "radioactive_decay_law" and r["in_syllabus"] and r["exam_heat"] >= 3


def test_extension_sections_are_grey():
    for pdf, word in (("radioactivity.pdf", "decay chains"), ("thermodynamics_first_law_reference.pdf", "Boltzmann")):
        grey = [b.text for b, t in _tag(pdf) if not t["in_syllabus"]]
        assert any(word in g for g in grey), (pdf, grey)
    assert not any(not t["in_syllabus"] for b, t in _tag("radioactivity.pdf")[:25])  # nothing before the extension


def test_notation_changes_for_the_physics_reference_notes():
    assert check_chunk("equation", "ΔU = Q − W")[0]["converted"] == "ΔU = q + w"
    assert check_chunk("equation", "ΔU = −W")[0]["converted"] == "ΔU = w"
    assert check_chunk("equation", "PV = μ R T")[0]["converted"] == "pV = nRT"
    assert check_chunk("equation", "W = P ΔV")[0]["converted"] == "w = −p ΔV"
    assert check_chunk("equation", "Cp − Cv = R") == [] and check_chunk("equation", "N = N₀ e^(−λt)") == []
    n = sum(1 for b, t in _tag("thermodynamics_first_law_reference.pdf") if b.chunk_type == "equation" and t["notation_changes"])
    assert n == 5


def test_bad_llm_answers_fall_back_safely():
    allowed = {"half_life_radioactive", "mean_life"}
    assert parse_llm_json("not json", allowed) is None
    assert parse_llm_json('```json\n{"teaches":["mean_life","made_up"],"mentions":["half_life_radioactive"]}\n```', allowed) == (["mean_life"], ["half_life_radioactive"])


def test_llm_answer_is_used_and_a_dead_llm_is_survived():
    from app.llm.client import LLMError
    blocks = parse_pdf(ROOT / "data/demo_pdfs/radioactivity.pdf")
    async def good(prompt): return '{"teaches": ["mean_life"], "mentions": []}'
    async def dead(prompt): raise LLMError("Ollama is off")
    tags = asyncio.run(tag_blocks(blocks, BRAIN, chat=good, llm_errors=(LLMError,)))
    assert any(t["source"] == "llm" and t["teaches"] == ["mean_life"] for t in tags)
    calls = []
    async def dead_counting(prompt): calls.append(1); raise LLMError("off")
    tags = asyncio.run(tag_blocks(blocks, BRAIN, chat=dead_counting, llm_errors=(LLMError,)))
    assert len(calls) == 1 and all(t["source"] == "rules" for t in tags)  # tried once, then gave up for the document


def test_tag_layer_is_saved_in_the_database(tmp_path, monkeypatch):
    """Whole path with a real (in-memory) database: load the course, parse, tag, read the tag layer back."""
    from sqlalchemy import create_engine, select
    from sqlalchemy.orm import Session
    from app.config import settings
    from app.course_brain.loader import load_into_db, read_seed_files
    from app.db import models as m
    from app.db.session import Base
    from app.prism_pass.pipeline import process_document, register_pdf, tag_document
    monkeypatch.setattr(settings, "upload_dir", str(tmp_path))
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        load_into_db(db, read_seed_files(ROOT / "data/seeds/demo"))
        pdf = ROOT / "data/demo_pdfs/thermodynamics_first_law_reference.pdf"
        doc, _ = register_pdf(db, pdf.name, pdf.read_bytes())
        process_document(db, doc.id)
        result = asyncio.run(tag_document(db, doc.id, use_llm=False))
        assert result["chunks"] > 20 and result["out_of_syllabus"] == 2 and result["llm_used"] == 0
        tags = db.scalars(select(m.ChunkTag)).all()
        assert len(tags) == result["chunks"] and sum(1 for t in tags if t.notation_changes) >= 5
        asyncio.run(tag_document(db, doc.id, use_llm=False))  # running again replaces, never duplicates
        assert len(db.scalars(select(m.ChunkTag)).all()) == result["chunks"]
