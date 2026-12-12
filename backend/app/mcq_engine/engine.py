"""MCQ engine: builds a question that this student has not seen before.

Novelty (the "never repeats" rule):
  * exact:      a question the student already answered is never offered again;
  * structural: a (pattern, parameter values) or (pattern, conceptual question) combination is used once per student.
Semantic (embedding) novelty is not built yet.

The correct answer always comes from SymPy. Wrong options come from the misconception expressions in the pattern.
"""
from __future__ import annotations

import itertools
import json
import math
import random

import sympy
from sqlalchemy import select
from sqlalchemy.orm import Session
from sympy.parsing.sympy_parser import parse_expr

from app.db import models as m

LABELS = ["A", "B", "C", "D"]
CONCEPTUAL_SHARE = 0.35          # chance of a no-calculation question when both kinds are still unseen


class Exhausted(Exception):
    """Every variant for the requested concept has already been seen by this student."""


def eval_expr(expr: str, values: dict) -> float:
    names = {name: sympy.Symbol(name) for name in values}
    result = parse_expr(expr, local_dict=names).subs({names[n]: v for n, v in values.items()})
    return float(result.evalf())


def format_option(value: float, unit: str) -> str:
    if not math.isfinite(value):
        return ""
    if abs(value) >= 100:
        text = f"{value:.2f}".rstrip("0").rstrip(".")
    elif abs(value) >= 1:
        text = f"{value:.3f}".rstrip("0").rstrip(".")
    else:
        text = f"{value:.6f}".rstrip("0").rstrip(".")
    return text if not unit or unit in {"fraction", "same unit as t_half"} else f"{text} {unit}"


def numeric_key(values: dict) -> str:
    return json.dumps(values, sort_keys=True)


def seen_variants(db: Session, user_id: int, pattern_id: int) -> set[str]:
    """Variant keys already used for this pattern: answered by this student, or generated and never answered."""
    answered = set(db.scalars(select(m.Attempt.question_id).where(m.Attempt.user_id == user_id)))
    attempted_by_anyone = set(db.scalars(select(m.Attempt.question_id)))
    seen = set()
    for q in db.scalars(select(m.Question).where(m.Question.pattern_id == pattern_id)):
        if q.id in answered or q.id not in attempted_by_anyone:
            key = (q.params or {}).get("variant")
            if key:
                seen.add(key)
    return seen


def numeric_variants(pattern: m.Pattern) -> list[dict]:
    """Every parameter combination of a numeric pattern (with derived values), in a stable order."""
    params = pattern.param_ranges or {}
    derived = (pattern.skeleton or {}).get("derived") or {}
    out = []
    for combo in itertools.product(*[spec["choices"] for spec in params.values()]):
        values = dict(zip(params, combo))
        for name, expr in derived.items():
            values[name] = eval_expr(expr, values)
        out.append(values)
    return out


def _numeric_question(pattern: m.Pattern, concept: str, values: dict, rng: random.Random) -> dict | None:
    skeleton = pattern.skeleton or {}
    params = pattern.param_ranges or {}
    unit = skeleton.get("answer_unit", "")
    parts = []
    for name, spec in params.items():
        v = values[name]
        shown = str(int(v)) if float(v).is_integer() else str(v)
        parts.append(f"{name} = {shown}" + (f" {spec['unit']}" if spec.get("unit") else ""))
    stem = f"{skeleton.get('ask', pattern.name)} Given " + ", ".join(parts) + "."

    options = [("CORRECT", eval_expr(skeleton["answer"], values))]
    for key, expr in (skeleton.get("misconceptions") or {}).items():
        try:
            options.append((key, eval_expr(expr, values)))
        except Exception:
            continue
    seen_vals, unique = set(), []
    for key, v in options:
        if math.isfinite(v) and round(v, 8) not in seen_vals:
            seen_vals.add(round(v, 8))
            unique.append((key, v))
    wrong = [o for o in unique if o[0] != "CORRECT"]
    if len(wrong) < 3 or not any(o[0] == "CORRECT" for o in unique):
        return None
    chosen = [next(o for o in unique if o[0] == "CORRECT"), *rng.sample(wrong, 3)]
    rng.shuffle(chosen)
    texts = {lab: format_option(v, unit) for lab, (_, v) in zip(LABELS, chosen)}
    mis = {lab: (None if k == "CORRECT" else k) for lab, (k, _) in zip(LABELS, chosen)}
    correct = next(lab for lab, (k, _) in zip(LABELS, chosen) if k == "CORRECT")
    return {"axis": rng.choice(skeleton.get("axes") or ["numbers"]), "stem": stem, "texts": texts, "mis": mis,
            "correct": correct, "params": {"concept": concept, "stem": stem, "values": values, "variant": numeric_key(values)}}


def _conceptual_question(item: dict, concept: str, rng: random.Random) -> dict:
    wrong = item["wrong"][:3]
    entries = [(item["correct"], None)] + [(w["text"], w["misconception"]) for w in wrong]
    rng.shuffle(entries)
    texts = {lab: t for lab, (t, _) in zip(LABELS, entries)}
    mis = {lab: mk for lab, (_, mk) in zip(LABELS, entries)}
    correct = next(lab for lab, (t, _) in zip(LABELS, entries) if t == item["correct"])
    return {"axis": "conceptual", "stem": item["question"], "texts": texts, "mis": mis, "correct": correct,
            "params": {"concept": concept, "stem": item["question"], "variant": "conceptual:" + item["question"],
                       "concepts": item.get("concepts", [])}}


def patterns_for_concept(db: Session, concept: str) -> list[m.Pattern]:
    out = []
    for p in db.scalars(select(m.Pattern)):
        sk = p.skeleton or {}
        if concept in sk.get("concepts", []) or any(concept in c.get("concepts", []) for c in sk.get("conceptual", [])):
            out.append(p)
    return out


def make_mcq(db: Session, user_id: int, concept: str, pattern_key: str | None = None,
             rng: random.Random | None = None) -> dict:
    """Create, save and return one new question. Raises LookupError (nothing for this concept) or Exhausted."""
    rng = rng or random.Random()
    concept_row = db.scalar(select(m.Concept).where(m.Concept.key == concept))
    if concept_row is None:
        raise LookupError("Concept not found")
    relevant = patterns_for_concept(db, concept)
    if pattern_key:
        relevant = [p for p in relevant if p.key == pattern_key]
        if not relevant:
            raise LookupError("Pattern is not relevant to this concept")
    if not relevant:
        raise LookupError("No question pattern is available for this concept")

    numeric, conceptual = [], []
    for p in relevant:
        seen = seen_variants(db, user_id, p.id)
        sk = p.skeleton or {}
        if concept in sk.get("concepts", []):
            numeric += [(p, v) for v in numeric_variants(p) if numeric_key(v) not in seen]
        items = [c for c in sk.get("conceptual", []) if concept in c.get("concepts", [])] or \
                ([] if concept not in sk.get("concepts", []) else sk.get("conceptual", []))
        conceptual += [(p, c) for c in items if ("conceptual:" + c["question"]) not in seen]

    built, pattern = None, None
    for _ in range(50):
        if not numeric and not conceptual:
            break
        use_conceptual = bool(conceptual) and (not numeric or rng.random() < CONCEPTUAL_SHARE)
        pool = conceptual if use_conceptual else numeric
        pick = rng.choice(pool)
        pool.remove(pick)
        pattern = pick[0]
        built = _conceptual_question(pick[1], concept, rng) if use_conceptual else _numeric_question(pick[0], concept, pick[1], rng)
        if built:
            break
    if not built:
        raise Exhausted("You have seen every question variant for this topic.")

    question = m.Question(
        pattern_id=pattern.id, axis=built["axis"], params=built["params"],
        context=rng.choice(pattern.contexts or ["exam context"]), stem=built["stem"],
        options=[built["texts"][l] for l in LABELS], correct_option=built["correct"],
        option_misconceptions=built["mis"],
    )
    db.add(question)
    db.commit()
    db.refresh(question)
    return {
        "id": question.id,
        "pattern": {"key": pattern.key, "name": pattern.name},
        "concept": {"key": concept_row.key, "name": concept_row.name},
        "stem": built["stem"],
        "options": [{"label": l, "text": built["texts"][l]} for l in LABELS],
        "confidence_required": True,
        "variants_left": len(numeric) + len(conceptual),
    }


def concept_for_chunk_or_document(db: Session, chunk_id: int | None, document_id: int | None) -> str | None:
    """Pick the concept to practise: the open section's concept, else the document's most-taught concept.
    Only concepts that have at least one question pattern are considered."""
    def keys_with_patterns(ids):
        rows = db.scalars(select(m.Concept).where(m.Concept.id.in_(ids))).all() if ids else []
        return [c.key for c in rows if patterns_for_concept(db, c.key)]

    if chunk_id:
        tag = db.scalar(select(m.ChunkTag).where(m.ChunkTag.chunk_id == chunk_id))
        if tag:
            ok = keys_with_patterns(tag.concept_ids or [])
            if ok:
                return ok[0]
    if document_id:
        counts: dict[int, int] = {}
        chunk_ids = list(db.scalars(select(m.Chunk.id).where(m.Chunk.document_id == document_id)))
        for tag in db.scalars(select(m.ChunkTag).where(m.ChunkTag.chunk_id.in_(chunk_ids))) if chunk_ids else []:
            for cid in tag.concept_ids or []:
                counts[cid] = counts.get(cid, 0) + 1
        for cid, _ in sorted(counts.items(), key=lambda kv: -kv[1]):
            ok = keys_with_patterns([cid])
            if ok:
                return ok[0]
    return None
