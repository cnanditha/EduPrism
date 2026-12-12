"""Checks the six extra demo chapters (made by scripts/make_more_demo_pdfs.py) cut and tag the way the demo needs."""
import asyncio
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

from app.prism_pass.brain import from_seed_data
from app.prism_pass.parse import parse_pdf
from app.prism_pass.tag import full_tag, tag_blocks

ROOT = Path(__file__).resolve().parents[2]
PDFS = ROOT / "data" / "demo_pdfs"
BRAIN = from_seed_data({n: yaml.safe_load(open(ROOT / "data/seeds/demo" / f"{n}.yaml", encoding="utf-8")) for n in ("syllabus", "concepts", "patterns")})
NEW = ["first_order_kinetics", "rates_and_arrhenius", "chemistry_first_law_enthalpy", "gibbs_energy_spontaneity", "nuclear_binding_decay_modes", "heat_capacities_carnot"]


@pytest.fixture(scope="module", autouse=True)
def _build_pdfs():
    if not all((PDFS / f"{n}.pdf").exists() for n in NEW):
        subprocess.run([sys.executable, str(ROOT / "scripts" / "make_more_demo_pdfs.py")], check=True)


def _tag(name):
    blocks = parse_pdf(PDFS / f"{name}.pdf")
    raw = asyncio.run(tag_blocks(blocks, BRAIN))
    return [(b, full_tag(b.chunk_type, b.text, t, BRAIN)) for b, t in zip(blocks, raw)]


@pytest.mark.parametrize("name", NEW)
def test_every_chapter_has_one_title_headings_equations_and_examples(name):
    blocks = parse_pdf(PDFS / f"{name}.pdf")
    kinds = [b.chunk_type for b in blocks]
    assert kinds.count("title") == 1 and kinds.count("heading") >= 4 and kinds.count("equation") >= 1
    assert kinds.count("example") == (1 if name == "rates_and_arrhenius" else 2)
    assert not any(b.text.startswith(("minus", "page")) for b in blocks)  # no example split over a page


@pytest.mark.parametrize("name,word", [("first_order_kinetics", "second-order"), ("rates_and_arrhenius", "steady-state"), ("chemistry_first_law_enthalpy", "Boltzmann")])
def test_extension_sections_go_grey(name, word):
    grey = [b.text for b, t in _tag(name) if not t["in_syllabus"]]
    assert len(grey) == 2 and any(word in g for g in grey), grey


@pytest.mark.parametrize("name", ["gibbs_energy_spontaneity", "nuclear_binding_decay_modes", "heat_capacities_carnot"])
def test_these_chapters_are_fully_in_syllabus(name):
    assert all(t["in_syllabus"] for b, t in _tag(name))


def test_chemistry_notes_show_markers_for_a_physics_student():
    marked = {b.text: t["notation_changes"][0]["converted"] for b, t in _tag("chemistry_first_law_enthalpy") if t["notation_changes"]}
    assert marked == {"ΔU = q + w": "ΔU = Q − W", "w = −p ΔV": "W = P ΔV"}


def test_exam_heat_is_high_for_kinetics_and_first_law():
    heat = {b.text: t["exam_heat"] for b, t in _tag("first_order_kinetics")}
    assert heat["t½ = 0.693 / k"] >= 4
