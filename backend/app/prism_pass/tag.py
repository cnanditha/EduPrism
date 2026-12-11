"""Step 4: tag every chunk with the concepts it TEACHES and the ones it only MENTIONS.
1. TF-IDF retrieval proposes the 10 most similar concepts (retrieve.py).
2. The local LLM confirms teaches vs mentions and returns JSON. If Ollama is off or the answer is unusable,
   a rule-based decision is used instead, so the pipeline never stops because of the model."""
import json
import re
from collections import defaultdict
from typing import Awaitable, Callable

from app.prism_pass.brain import CourseBrain
from app.prism_pass.retrieve import ConceptIndex

TEACH_MIN, MENTION_MIN, TEACH_RATIO, SUBJECT_BOOST = 0.14, 0.09, 0.8, 1.4
SKIP_TYPES = {"title"}


def _context_text(blocks, i) -> str:
    """Own text + the section heading (+ the paragraph before, for bare equations, which carry no words)."""
    b = blocks[i]
    heading = next((blocks[j].text for j in range(i - 1, -1, -1) if blocks[j].chunk_type == "heading"), "")
    extra = ""
    if b.chunk_type == "equation":
        extra = next((blocks[j].text for j in range(i - 1, -1, -1) if blocks[j].chunk_type in ("paragraph", "example")), "")
    return f"{b.text} {extra} {heading}" if b.chunk_type != "heading" else b.text


def heuristic_decision(cands: list[tuple[str, float]]) -> tuple[list[str], list[str]]:
    if not cands or cands[0][1] < TEACH_MIN:
        return [], [k for k, s in cands if s >= MENTION_MIN][:3]
    top = cands[0][1]
    teaches = [k for k, s in cands if s >= max(TEACH_MIN, TEACH_RATIO * top)][:2]
    mentions = [k for k, s in cands if k not in teaches and s >= MENTION_MIN][:3]
    return teaches, mentions


def parse_llm_json(reply: str, allowed: set) -> tuple[list[str], list[str]] | None:
    m = re.search(r"\{.*\}", reply, re.S)
    if not m:
        return None
    try:
        obj = json.loads(m.group(0))
    except json.JSONDecodeError:
        return None
    t = [k for k in obj.get("teaches", []) if k in allowed]
    mn = [k for k in obj.get("mentions", []) if k in allowed and k not in t]
    return t, mn


def build_prompt(text: str, heading: str, cands: list[str], brain: CourseBrain) -> str:
    lines = "\n".join(f"- {k}: {brain.concepts[k].name}. {brain.concepts[k].definition[:140]}" for k in cands)
    return (f"A student's textbook passage (section: \"{heading}\"):\n\"\"\"{text[:700]}\"\"\"\n\n"
            f"Candidate concepts:\n{lines}\n\n"
            "Which candidates does this passage TEACH (it explains, defines or derives them) and which does it only MENTION "
            "(uses them without explaining)? Use only keys from the list. If none fit, use empty lists.\n"
            'Reply with JSON only, like {"teaches": ["key"], "mentions": ["key"]}')


async def tag_blocks(blocks, brain: CourseBrain, chat: Callable[..., Awaitable[str]] | None = None, llm_errors: tuple = ()) -> list[dict]:
    """Returns one dict per block: {teaches, mentions, source}. `blocks` need .chunk_type and .text."""
    index = ConceptIndex(brain.concepts)
    queries = [_context_text(blocks, i) for i in range(len(blocks))]
    raw = [([] if b.chunk_type in SKIP_TYPES else index.top_k(q, 10)) for b, q in zip(blocks, queries)]
    # which subject is this document mostly about? Boost its concepts a little (tie-break between twins like internal_energy_phys / _chem)
    votes = defaultdict(float)
    for c in raw:
        if c:
            votes[brain.concepts[c[0][0]].subject] += c[0][1]
    dominant = max(votes, key=votes.get) if votes else None
    out, llm_on = [], chat is not None
    for i, (b, cands) in enumerate(zip(blocks, raw)):
        cands = sorted(((k, s * (SUBJECT_BOOST if brain.concepts[k].subject == dominant else 1)) for k, s in cands), key=lambda x: -x[1])
        teaches, mentions = heuristic_decision(cands)
        source = "rules"
        if llm_on and cands and b.chunk_type not in ("heading",):
            heading = next((blocks[j].text for j in range(i - 1, -1, -1) if blocks[j].chunk_type == "heading"), "")
            keys = [k for k, _ in cands]
            try:
                reply = await chat(build_prompt(queries[i], heading, keys, brain))
                parsed = parse_llm_json(reply, set(keys))
                if parsed is not None:
                    teaches, mentions, source = parsed[0], parsed[1], "llm"
            except llm_errors:
                llm_on = False  # Ollama is not answering: stop trying for the rest of this document
        out.append({"teaches": teaches, "mentions": mentions, "source": source})
    return out


def full_tag(chunk_type: str, text: str, tag: dict, brain: CourseBrain) -> dict:
    """Combine tagging + syllabus filter + notation + exam heat into the saved tag layer for one chunk."""
    from app.prism_pass.notation import check_chunk
    from app.prism_pass.syllabus_filter import in_syllabus
    heat = max([brain.heat.get(k, 0) for k in tag["teaches"]] or [0])
    return {"teaches": tag["teaches"], "mentions": tag["mentions"], "in_syllabus": in_syllabus(tag["teaches"], brain.out_of_scope),
            "notation_changes": check_chunk(chunk_type, text), "exam_heat": heat, "source": tag["source"]}
