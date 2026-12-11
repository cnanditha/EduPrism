"""Find the concepts a piece of text is probably about (step 4a of the Prism Pass).
Hackathon build: plain TF-IDF cosine similarity in memory, so nothing extra to install.
(The design doc plans embeddings later; only this file would change.)"""
import math
import re
from collections import Counter

STOP = set("a an the of in on at to is are was were be been it its this that these those and or but for from by with as into "
           "than then so such can may we you they their there here which who what when how not no any each every one two "
           "some more most also only very if else all per has have had do does did our your his her them i s t "
           "worked example examples extension".split())
_GREEK = {"λ": " lambda ", "μ": " mu ", "τ": " tau ", "Δ": " delta ", "γ": " gamma ", "α": " alpha ", "β": " beta "}


def _stem(w: str) -> str:
    for suf in ("ing", "ed", "es", "s"):
        if w.endswith(suf) and len(w) - len(suf) >= 4:
            return w[: -len(suf)]
    return w


def tokenize(text: str) -> list[str]:
    for g, name in _GREEK.items():
        text = text.replace(g, name)
    text = text.replace("½", " half ")
    words = re.findall(r"[a-z]+", text.lower())
    return [_stem(w) for w in words if w not in STOP and len(w) > 1]


class ConceptIndex:
    def __init__(self, concepts: dict):
        self.keys, self.vecs, df = [], [], Counter()
        docs = {}
        for key, c in concepts.items():
            toks = tokenize(c.name) * 4 + tokenize(key.replace("_", " ")) * 2 + tokenize(c.definition) + tokenize(" ".join(c.equations))
            docs[key] = Counter(toks)
            df.update(set(toks))
        n = len(docs)
        self.idf = {t: math.log((1 + n) / (1 + d)) + 1 for t, d in df.items()}
        for key, tf in docs.items():
            v = {t: (1 + math.log(f)) * self.idf[t] for t, f in tf.items()}
            self.keys.append(key); self.vecs.append((v, math.sqrt(sum(x * x for x in v.values()))))

    def top_k(self, text: str, k: int = 10) -> list[tuple[str, float]]:
        tf = Counter(t for t in tokenize(text) if t in self.idf)
        q = {t: (1 + math.log(f)) * self.idf[t] for t, f in tf.items()}
        qn = math.sqrt(sum(x * x for x in q.values())) or 1.0
        scored = []
        for key, (v, vn) in zip(self.keys, self.vecs):
            dot = sum(w * v.get(t, 0.0) for t, w in q.items())
            scored.append((key, dot / (qn * (vn or 1.0))))
        scored.sort(key=lambda x: -x[1])
        return [(key, round(s, 4)) for key, s in scored[:k] if s > 0]
