"""Detector "¿es Jorge?": un clasificador pequeño que corre en tu computador, sin API.

Aprende a distinguir tus mensajes de los de otras personas (los que te escriben a ti y los
borradores del agente que corregiste o descartaste) con Naive Bayes sobre trozos de 2 a 4
letras. Sirve de juez: entre varias versiones, gana la que más suena a ti.
"""

from __future__ import annotations

import math
import random
from collections import Counter

from .humanize import STICKER

MIN_PER_CLASS = 30
MAX_PER_CLASS = 6000


def _grams(text: str) -> Counter:
    t = " " + " ".join(text.lower().split()) + " "
    c: Counter = Counter()
    for n in (2, 3, 4):
        for i in range(len(t) - n + 1):
            c[t[i:i + n]] += 1
    return c


class Detector:
    def __init__(self):
        self.counts = {True: Counter(), False: Counter()}
        self.totals = {True: 0, False: 0}
        self.docs = {True: 0, False: 0}
        self.vocab: set[str] = set()
        self.accuracy: float | None = None

    @property
    def ready(self) -> bool:
        return self.docs[True] >= MIN_PER_CLASS and self.docs[False] >= MIN_PER_CLASS

    def fit(self, positives: list[str], negatives: list[str]) -> "Detector":
        for label, texts in ((True, positives), (False, negatives)):
            for t in texts:
                g = _grams(t)
                self.counts[label].update(g)
                self.totals[label] += sum(g.values())
                self.docs[label] += 1
                self.vocab.update(g)
        return self

    def score(self, text: str) -> float:
        """Probabilidad (0 a 1) de que el texto sea tuyo."""
        if not self.ready or not text.strip():
            return 0.5
        v = len(self.vocab) + 1
        # prior parejo: no queremos que gane la clase con más mensajes
        logp = {True: 0.0, False: 0.0}
        for label in (True, False):
            denom = self.totals[label] + v
            cnt = self.counts[label]
            for gram, k in _grams(text).items():
                logp[label] += k * math.log((cnt.get(gram, 0) + 1) / denom)
        # normaliza por largo para que los textos largos no den probabilidades extremas siempre
        n = max(sum(_grams(text).values()), 1)
        diff = (logp[True] - logp[False]) / math.sqrt(n)
        return round(1 / (1 + math.exp(-max(min(diff * 3, 30), -30))), 3)


def _clean(texts: list[str]) -> list[str]:
    return [t for t in texts if t.strip() and t.strip() != STICKER and len(t.strip()) >= 2]


def _sample(texts: list[str], k: int, seed: int) -> list[str]:
    if len(texts) <= k:
        return list(texts)
    return random.Random(seed).sample(texts, k)


def train(positives: list[str], negatives: list[str], evaluate: bool = True) -> Detector:
    pos = _sample(_clean(positives), MAX_PER_CLASS, 1)
    neg = _sample(_clean(negatives), MAX_PER_CLASS, 2)
    det = Detector().fit(pos, neg)
    if evaluate and det.ready:
        det.accuracy = cross_validate(pos, neg)
    return det


def cross_validate(pos: list[str], neg: list[str], folds: int = 4, max_eval: int = 400) -> float:
    """Qué porcentaje de mensajes que no vio durante el entrenamiento clasifica bien."""
    rng = random.Random(7)
    data = [(t, True) for t in pos] + [(t, False) for t in neg]
    rng.shuffle(data)
    hits = total = 0
    for f in range(folds):
        test = data[f::folds][: max_eval // folds]
        test_ids = set(range(f, len(data), folds))
        tr_pos = [t for i, (t, y) in enumerate(data) if y and i not in test_ids]
        tr_neg = [t for i, (t, y) in enumerate(data) if not y and i not in test_ids]
        d = Detector().fit(tr_pos, tr_neg)
        for t, y in test:
            hits += (d.score(t) >= 0.5) == y
            total += 1
    return round(hits / total, 3) if total else 0.0
