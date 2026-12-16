"""Técnicas para conocerte mejor sin API.

- Entrenamiento "¿lo dirías tú?": te muestra mensajes en los que el detector duda y tú decides.
- Reglas a partir de tus correcciones: compara lo que propuso la app con lo que enviaste.
- Tus palabras con cada persona: lo que dices con alguien y casi nunca con los demás.
"""

from __future__ import annotations

import difflib
import math
import random
import re
from collections import Counter

from . import redlist, style

_WORD = re.compile(r"[a-záéíóúüñ]+", re.IGNORECASE)


# --- entrenamiento "¿lo dirías tú?" ------------------------------------------------------
def training_item(det, own: list[str], others: list[str], labeled: set[str], rng: random.Random | None = None) -> str | None:
    """Elige un mensaje real (tuyo o de otra persona) en el que el detector duda."""
    rng = rng or random.Random()
    pool = [t for t in own + others
            if 3 <= len(t) <= 160 and t not in labeled and t.strip() not in ("[sticker]", "[audio]")
            and not redlist.detect(t)]
    if not pool:
        return None
    sample = rng.sample(pool, min(len(pool), 300))
    if not det.ready:
        return sample[0]
    return min(sample, key=lambda t: abs(det.score(t) - 0.5))


# --- reglas a partir de tus correcciones --------------------------------------------------
SWAP_RULE = re.compile(r'^Escribir "(?P<new>[^"]+)" en vez de "(?P<old>[^"]+)"')


def _words(t: str) -> list[str]:
    return [w.lower() for w in _WORD.findall(t)]


def mine_edits(edits: list[dict], min_cases: int = 2) -> list[str]:
    """Busca cambios que repites al corregir y los propone como reglas para que las confirmes."""
    swaps: Counter = Counter()
    removed: Counter = Counter()
    stats = Counter()
    for e in edits:
        a, b = (e.get("proposed") or "").strip(), (e.get("sent") or "").strip()
        if not a or not b or a == b:
            continue
        stats["n"] += 1
        if a.endswith(".") and not b.endswith("."):
            stats["drop_period"] += 1
        if a[:1].isupper() and b[:1].islower():
            stats["lower_start"] += 1
        if len(_words(b)) < 0.7 * max(len(_words(a)), 1):
            stats["shorter"] += 1
        if len(_words(b)) > 1.4 * max(len(_words(a)), 1) + 1:
            stats["longer"] += 1
        ea, eb = len(style._EMOJI.findall(a)), len(style._EMOJI.findall(b))
        if ea > eb:
            stats["fewer_emoji"] += 1
        if eb > ea:
            stats["more_emoji"] += 1
        wa, wb = _words(a), _words(b)
        for op, i1, i2, j1, j2 in difflib.SequenceMatcher(a=wa, b=wb).get_opcodes():
            if op == "replace" and i2 - i1 == 1 and j2 - j1 == 1:
                swaps[(wa[i1], wb[j1])] += 1
            elif op == "delete":
                for w in wa[i1:i2]:
                    removed[w] += 1
    out = []
    for (old, new), c in swaps.most_common():
        if c >= min_cases and old != new:
            out.append(f'Escribir "{new}" en vez de "{old}" (lo cambiaste {c} veces)')
    for w, c in removed.most_common(5):
        if c >= min_cases + 1 and len(w) > 2:
            out.append(f'Evitar la palabra "{w}" (la borraste {c} veces)')
    n = stats["n"]
    if n >= 3:
        half = max(min_cases, math.ceil(n * 0.5))
        if stats["drop_period"] >= half:
            out.append("No terminar los mensajes con punto")
        if stats["lower_start"] >= half:
            out.append("Empezar los mensajes con minúscula")
        if stats["shorter"] >= half:
            out.append("Responder más corto de lo que propone la app")
        if stats["longer"] >= half:
            out.append("Responder más largo de lo que propone la app")
        if stats["fewer_emoji"] >= half:
            out.append("Usar menos emojis")
        if stats["more_emoji"] >= half:
            out.append("Usar más emojis")
    return out


def rule_swaps(rules: list[str]) -> list[tuple[str, str]]:
    """Las reglas confirmadas del tipo 'Escribir "x" en vez de "y"' se aplican solas al redactar."""
    out = []
    for r in rules:
        m = SWAP_RULE.match(r.strip())
        if m:
            out.append((m.group("old"), m.group("new")))
    return out


# --- tus palabras con cada persona --------------------------------------------------------
def contact_words(by_contact: dict[str, list[str]], k: int = 8) -> dict[str, dict]:
    """Palabras y emojis que usas con cada persona mucho más que con el resto."""
    # los textos largos suelen ser pegados o reenviados (código, artículos): no son tu forma de hablar
    by_contact = {c: [t for t in texts if len(t) <= 280 and "http" not in t] for c, texts in by_contact.items()}
    counts = {c: Counter(w for t in texts for w in _words(t) if len(w) > 1) for c, texts in by_contact.items()}
    emojis = {c: Counter(e for t in texts for e in style._EMOJI.findall(t)) for c, texts in by_contact.items()}
    total = Counter()
    for cnt in counts.values():
        total.update(cnt)
    n_all = sum(total.values()) or 1
    out = {}
    for c, cnt in counts.items():
        n_c = sum(cnt.values())
        n_rest = n_all - n_c
        if n_c < 50:
            continue
        scored = []
        for w, x in cnt.items():
            rest = total[w] - x
            if x < 3:
                continue
            # cuántas veces más frecuente con esta persona que con el resto (suavizado)
            ratio = ((x + 0.5) / n_c) / ((rest + 0.5) / max(n_rest, 1))
            if ratio >= 3:
                scored.append((ratio * math.log(x + 1), w))
        scored.sort(reverse=True)
        out[c] = {"words": [w for _, w in scored[:k]],
                  "emojis": [e for e, _ in emojis[c].most_common(5)]}
    return out
