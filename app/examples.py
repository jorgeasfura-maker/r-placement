"""Busca tus respuestas reales a mensajes parecidos (banco de ejemplos).

La v1 usa similitud por palabras (sin dependencias extra). Más adelante se puede
cambiar por búsqueda vectorial sin tocar el resto de la app.
"""

from __future__ import annotations

import math
import re
from collections import Counter

_WORD = re.compile(r"[a-záéíóúüñ0-9]+", re.IGNORECASE)


def _tokens(text: str) -> Counter:
    return Counter(w.lower() for w in _WORD.findall(text) if len(w) > 1)


def _cosine(a: Counter, b: Counter) -> float:
    common = set(a) & set(b)
    num = sum(a[w] * b[w] for w in common)
    den = math.sqrt(sum(v * v for v in a.values())) * math.sqrt(sum(v * v for v in b.values()))
    return num / den if den else 0.0


def most_similar(query: str, pairs: list[dict], contact: str | None = None, k: int = 8) -> list[dict]:
    """Ordena los pares por parecido con el mensaje nuevo; da un pequeño extra al mismo contacto."""
    return [p for _, p in scored(query, pairs, contact)[:k]]


def scored(query: str, pairs: list[dict], contact: str | None = None) -> list[tuple[float, dict]]:
    q = _tokens(query)
    scored = []
    for p in pairs:
        score = _cosine(q, _tokens(p["incoming"]))
        if contact and p.get("contact", "").lower() == contact.lower():
            score += 0.15
        scored.append((score, p))
    scored.sort(key=lambda x: x[0], reverse=True)
    return scored
