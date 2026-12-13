"""Huella de estilo medible (estilometría) y distancia entre un borrador y tu estilo."""

from __future__ import annotations

import re
import statistics
from collections import Counter

_EMOJI = re.compile(
    "[\U0001F300-\U0001FAFF\U00002600-\U000027BF\U0001F000-\U0001F2FF\U0001F900-\U0001F9FF]"
)
_WORD = re.compile(r"[a-záéíóúüñ]+", re.IGNORECASE)
_LAUGH = re.compile(r"\b(?:(?:ja){2,}j?|(?:je){2,}|(?:js){2,}|jsj\w*|xd+|lol)\b", re.IGNORECASE)
_USTED = re.compile(r"\b(usted|ustedes|le agradezco|su(?:s)? (?:mensaje|correo))\b", re.IGNORECASE)
_TU = re.compile(r"\b(tú|tu|te|contigo|tienes|puedes|quieres|estás|cachai|po)\b", re.IGNORECASE)

# Palabras muy comunes que no dicen nada del estilo personal.
_STOP = set(
    """a al algo como con de del el en es esta este eso esto ha hay la las le lo los me mi mas más
    muy no o para pero por que qué se si sí sin su sus te tu tú un una uno y ya yo""".split()
)


def _ratio(n: int, d: int) -> float:
    return round(n / d, 3) if d else 0.0


def fingerprint(texts: list[str], delays: list[float] | None = None) -> dict:
    """Calcula rasgos medibles a partir de tus mensajes."""
    texts = [t for t in texts if t.strip() and t.strip() != "[sticker]"]
    n = len(texts)
    if n == 0:
        return {"messages": 0}
    words_per = [len(_WORD.findall(t)) for t in texts]
    all_words = [w.lower() for t in texts for w in _WORD.findall(t)]
    vocab = Counter(w for w in all_words if w not in _STOP and len(w) > 2)
    emojis = Counter(e for t in texts for e in _EMOJI.findall(t))
    laughs = Counter(m.group(0).lower() for t in texts for m in _LAUGH.finditer(t))
    questions = [t for t in texts if "?" in t]
    exclaims = [t for t in texts if "!" in t]
    first_lines = [t.strip().split("\n")[0] for t in texts]
    openers = Counter(" ".join(_WORD.findall(f.lower())[:2]) for f in first_lines if _WORD.findall(f))
    fp = {
        "messages": n,
        "avg_words": round(statistics.mean(words_per), 1),
        "median_words": statistics.median(words_per),
        "starts_uppercase": _ratio(sum(1 for t in texts if t.strip()[:1].isupper()), n),
        "ends_with_period": _ratio(sum(1 for t in texts if t.rstrip().endswith(".")), n),
        "uses_opening_question_mark": _ratio(sum(1 for t in questions if "¿" in t), len(questions)),
        "uses_opening_exclamation": _ratio(sum(1 for t in exclaims if "¡" in t), len(exclaims)),
        "accent_rate": _ratio(sum(1 for w in all_words if re.search("[áéíóú]", w)), len(all_words)),
        "emoji_per_message": round(sum(emojis.values()) / n, 2),
        "top_emojis": [e for e, _ in emojis.most_common(8)],
        "laugh_styles": [l for l, _ in laughs.most_common(3)],
        "top_words": [w for w, _ in vocab.most_common(25)],
        "common_openers": [o for o, c in openers.most_common(6) if c > 1],
        "usted_rate": _ratio(sum(1 for t in texts if _USTED.search(t)), n),
        "tu_rate": _ratio(sum(1 for t in texts if _TU.search(t)), n),
    }
    if delays:
        fp["median_reply_minutes"] = round(statistics.median(delays) / 60, 1)
    return fp


def describe(fp: dict) -> str:
    """Convierte la huella en instrucciones legibles para el modelo."""
    if not fp.get("messages"):
        return "Aún no hay mensajes suficientes para medir el estilo."
    lines = [
        f"- Largo típico: {fp['median_words']} palabras (promedio {fp['avg_words']}).",
        f"- Empieza con mayúscula en {int(fp['starts_uppercase'] * 100)}% de los mensajes.",
        f"- Termina con punto en {int(fp['ends_with_period'] * 100)}% de los mensajes.",
        f"- Usa '¿' al preguntar en {int(fp['uses_opening_question_mark'] * 100)}% de las preguntas.",
        f"- Usa '¡' al exclamar en {int(fp['uses_opening_exclamation'] * 100)}% de las exclamaciones.",
        f"- Emojis por mensaje: {fp['emoji_per_message']}. Favoritos: {' '.join(fp['top_emojis']) or 'ninguno'}.",
        f"- Risa: {', '.join(fp['laugh_styles']) or 'casi no escribe risas'}.",
        f"- Trato: usted en {int(fp['usted_rate'] * 100)}% de mensajes, tú en {int(fp['tu_rate'] * 100)}%.",
        f"- Palabras propias frecuentes: {', '.join(fp['top_words'][:15])}.",
    ]
    if fp.get("common_openers"):
        lines.append(f"- Aperturas habituales: {', '.join(fp['common_openers'])}.")
    if "median_reply_minutes" in fp:
        lines.append(f"- Tarda en responder unos {fp['median_reply_minutes']} minutos (mediana).")
    return "\n".join(lines)


def distance(text: str, fp: dict) -> float:
    """Qué tan lejos está un borrador de tu huella: 0 es idéntico, más alto es peor.

    Es el "juez" simple de la v1: compara largo, puntuación, mayúsculas y emojis.
    """
    if not fp.get("messages"):
        return 0.0
    single = fingerprint([text])
    score = 0.0
    target_words = max(fp["median_words"], 1)
    score += min(abs(single["median_words"] - target_words) / target_words, 2.0)
    for key in ("starts_uppercase", "ends_with_period"):
        score += abs(single[key] - fp[key])
    score += min(abs(single["emoji_per_message"] - fp["emoji_per_message"]), 2.0) / 2
    if "?" in text:
        score += abs(single["uses_opening_question_mark"] - fp["uses_opening_question_mark"])
    if fp["usted_rate"] < 0.1 and single["usted_rate"] > 0:
        score += 1.0  # nunca tratas de usted a esta persona
    return round(score, 3)
