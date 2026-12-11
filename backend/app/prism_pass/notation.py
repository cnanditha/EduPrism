"""Step 6: notation check. Rule-based, for the seeded conventions only (first-law sign, moles symbol, work formula).
Each change is stored with the ORIGINAL text, the CONVERTED text, which subject's convention the source uses, which
subject it was converted for, and a one-line reason. It holds no student data: the website decides later whether to show
the arrow-both-ways marker, based on the student's subject."""
import re

_MINUS = str.maketrans({"−": "-", "–": "-", "—": "-"})


def _norm(s: str) -> str:
    return re.sub(r"\s+", "", s.translate(_MINUS))


# (rule_key, source subject, target subject, normalised pattern for the WHOLE equation, converted text, reason)
EQUATION_RULES = [
    ("first_law_sign", "Physics", "Chemistry", r"ΔU=Q-W", "ΔU = q + w",
     "Physics writes W for work done BY the gas, so ΔU = Q − W. Chemistry writes w for work done ON the gas, so ΔU = q + w."),
    ("first_law_sign", "Physics", "Chemistry", r"dQ=dU\+dW", "dU = q + w",
     "Physics: heat supplied goes into dU plus work done BY the gas. Chemistry measures work done ON the gas, so w = −W."),
    ("first_law_sign", "Physics", "Chemistry", r"ΔU=-W", "ΔU = w",
     "In an adiabatic process q = 0. Physics has ΔU = −W (W = work by the gas); Chemistry has ΔU = w (w = work on the gas)."),
    ("pressure_symbol", "Physics", "Chemistry", r"W=PΔV", "w = −p ΔV",
     "Physics gives the work done BY the gas, W = PΔV, with capital P. Chemistry gives the work done ON the gas, w = −pΔV, with small p."),
    ("moles_symbol", "Physics", "Chemistry", r"PV=μRT", "pV = nRT",
     "Physics writes the number of moles as μ (and pressure as P); Chemistry writes n (and p)."),
    ("moles_symbol", "Physics", "Chemistry", r"W=μRTln\(V₂/V₁\)", "w = −nRT ln(V₂/V₁)",
     "Same change of symbol (μ to n), and the sign flips because Chemistry's w is the work done ON the gas."),
    ("first_law_sign", "Chemistry", "Physics", r"ΔU=q\+w", "ΔU = Q − W",
     "Chemistry's w is work done ON the gas; Physics' W is work done BY the gas, so w = −W."),
    ("first_law_sign", "Chemistry", "Physics", r"w=-pΔV", "W = P ΔV",
     "Chemistry gives the work done ON the gas (negative when it expands); Physics gives the work done BY the gas."),
]


def check_equation(text: str) -> list[dict]:
    n = _norm(text)
    out = []
    for rule, src, dst, pat, converted, why in EQUATION_RULES:
        if re.fullmatch(pat, n):
            out.append({"rule_key": rule, "from_subject": src, "to_subject": dst,
                        "original": text, "converted": converted, "explanation": why})
    return out


def check_paragraph(text: str) -> list[dict]:
    """Paragraphs are not rewritten; we only flag the symbol that changes."""
    out = []
    if re.search(r"moles.{0,40}symbol\s*μ|symbol\s*μ", text):
        out.append({"rule_key": "moles_symbol", "from_subject": "Physics", "to_subject": "Chemistry", "original": "μ",
                    "converted": "n", "explanation": "Physics writes the number of moles as μ; Chemistry writes n."})
    if re.search(r"work done by the (gas|system)", text, re.I) and re.search(r"\bW\b", text):
        out.append({"rule_key": "first_law_sign", "from_subject": "Physics", "to_subject": "Chemistry", "original": "W (work done by the gas)",
                    "converted": "w (work done on the gas)", "explanation": "Chemistry counts work done ON the system, so w = −W."})
    return out


def check_chunk(chunk_type: str, text: str) -> list[dict]:
    if chunk_type == "equation":
        return check_equation(text)
    if chunk_type in ("paragraph", "example"):
        return check_paragraph(text)
    return []
