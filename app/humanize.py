"""Que el borrador se escriba como tú lo escribes, no solo que diga lo que tú dirías.

Aprende de tus mensajes reales (sin API):
- Ritmo: cuántos mensajes seguidos mandas, cuánto tardas en responder según la hora.
- Forma: mayúscula inicial, punto final, signos de apertura.
- Tus variantes: "toy" por "estoy", "q" por "que", tildes que no pones, letras alargadas.
- Respuestas que no son texto: un "jajaja" suelto, un emoji o un sticker.
- Estilo según la hora y el día.
"""

from __future__ import annotations

import re
import statistics
from collections import Counter
from datetime import datetime

from . import style

STICKER = "[sticker]"

# forma estándar -> variantes que alguien puede usar en su lugar
VARIANTS: dict[str, tuple[str, ...]] = {
    "estoy": ("toy",),
    "está": ("ta", "tá"),
    "estás": ("tai", "estai", "tay"),
    "que": ("q", "k"),
    "porque": ("xq", "pq", "porq"),
    "por qué": ("xq", "pq", "porq"),
    "por favor": ("porfa", "pls", "plis"),
    "también": ("tb", "tmb", "tbn"),
    "nada": ("na",),
    "para": ("pa",),
    "weón": ("wn", "weon", "hueón", "huevón"),
    "huevada": ("weá", "wea", "hueá"),
    "después": ("dps", "desp"),
    "mañana": ("mñn", "mnn"),
    "bueno": ("bno", "wena", "weno"),
    "buena": ("wena", "weena"),
    "cualquier": ("cualquiera",),
    "mensaje": ("msj", "msje"),
    "gracias": ("grax", "gracia"),
    "nos vemos": ("nos vimo", "nv"),
    "quieres": ("querí", "queri"),
    "sabes": ("sabí", "sabi"),
    "tienes": ("tení", "teni"),
    "puedes": ("podí", "podi"),
    "vamos": ("vamo",),
    "ahora": ("ahorita", "aora"),
}

# palabras con tilde sin ambigüedad: sirve para medir si escribes las tildes
ACCENTED = {
    "también": "tambien", "después": "despues", "aquí": "aqui", "ahí": "ahi", "allá": "alla",
    "acá": "aca", "qué": "que", "cómo": "como", "dónde": "donde", "cuándo": "cuando",
    "sí": "si", "está": "esta", "estás": "estas", "más": "mas", "días": "dias", "algún": "algun",
    "jamás": "jamas", "papá": "papa", "mamá": "mama", "rápido": "rapido", "último": "ultimo",
}
# solo estas se pueden quitar sin cambiar el sentido para el lector
SAFE_TO_STRIP = {"también", "después", "aquí", "ahí", "allá", "acá", "algún", "jamás", "rápido", "último", "días", "estás"}

_WORD = re.compile(r"[a-záéíóúüñ]+", re.IGNORECASE)
_ELONG = re.compile(r"\b\w*([a-záéíóúñ])\1{2,}\w*\b", re.IGNORECASE)
_LAUGH_ONLY = re.compile(r"^\s*(?:(?:ja|je|ji|js)+j?|jsj\w*|xd+|lol)\s*[!.]*\s*$", re.IGNORECASE)
_SHORT_WORDS = {"ya", "ok", "oki", "okis", "dale", "sii", "si", "sí", "vale", "va", "ya po", "sipo", "obvio", "listo"}

BUCKETS = (("madrugada", 0, 6), ("mañana", 6, 12), ("tarde", 12, 19), ("noche", 19, 24))
MIN_BUCKET_REPLIES = 20


def bucket(hour: int) -> str:
    for name, start, end in BUCKETS:
        if start <= hour < end:
            return name
    return "noche"


def is_quick(text: str) -> bool:
    """Respuesta que no es una frase: sticker, solo emojis, una risa, un 'ya'."""
    t = text.strip()
    if not t:
        return False
    if t == STICKER:
        return True
    no_emoji = style._EMOJI.sub("", t).strip()
    if not no_emoji:
        return True
    if _LAUGH_ONLY.match(no_emoji):
        return True
    return no_emoji.lower().strip("!.") in _SHORT_WORDS


def _count_phrase(texts_l: list[str], phrase: str) -> int:
    pat = re.compile(r"(?<![\wáéíóúñ])" + re.escape(phrase) + r"(?![\wáéíóúñ])")
    return sum(len(pat.findall(t)) for t in texts_l)


def learn_quirks(texts: list[str]) -> dict:
    """Mide qué variantes usas en vez de la forma estándar, y con qué frecuencia."""
    texts = [t for t in texts if t.strip() and t.strip() != STICKER]
    low = [t.lower() for t in texts]
    swaps = []
    for std, variants in VARIANTS.items():
        n_std = _count_phrase(low, std)
        counts = {v: _count_phrase(low, v) for v in variants}
        best, n_var = max(counts.items(), key=lambda kv: kv[1])
        total = n_std + sum(counts.values())
        if total >= 5 and n_var >= 3:
            swaps.append({"standard": std, "variant": best, "rate": round(sum(counts.values()) / total, 2), "seen": total})
    swaps.sort(key=lambda s: -s["seen"])

    with_accent = sum(_count_phrase(low, w) for w in ACCENTED)
    without = sum(_count_phrase(low, w) for w in ACCENTED.values() if w not in ("que", "como", "donde", "cuando", "si", "esta", "mas", "papa", "mama"))
    accent_words = sum(_count_phrase(low, w) for w in SAFE_TO_STRIP)
    plain_words = sum(_count_phrase(low, ACCENTED[w]) for w in SAFE_TO_STRIP)
    accent_drop = round(plain_words / (accent_words + plain_words), 2) if accent_words + plain_words >= 5 else 0.0

    elong = Counter(m.group(0).lower() for t in texts for m in _ELONG.finditer(t) if not _LAUGH_ONLY.match(m.group(0)))
    return {
        "swaps": swaps[:15],
        "accent_drop_rate": accent_drop,
        "accent_samples": with_accent + without,
        "elongations": [w for w, c in elong.most_common(10) if c >= 2],
    }


def learn(pairs: list[dict], own_texts: list[str]) -> dict:
    """Perfil de ritmo y forma a partir de tus pares y tus mensajes."""
    texts = [t for t in own_texts if t.strip() and t.strip() != STICKER]
    replies = [p["reply"] for p in pairs]
    parts = [p.get("reply_parts") or 1 for p in pairs if p.get("reply_parts")]
    quick = [r for r in replies if is_quick(r)]
    fp = style.fingerprint(texts)
    by_bucket: dict[str, list[float]] = {}
    for p in pairs:
        if p.get("delay_seconds") is None or not p.get("ts"):
            continue
        try:
            h = datetime.fromisoformat(p["ts"]).hour
        except ValueError:
            continue
        by_bucket.setdefault(bucket(h), []).append(p["delay_seconds"])
    return {
        "messages": len(texts),
        "median_parts": statistics.median(parts) if parts else 1,
        "multi_part_rate": round(sum(1 for x in parts if x > 1) / len(parts), 2) if parts else 0.0,
        "starts_uppercase": fp.get("starts_uppercase", 1.0),
        "ends_with_period": fp.get("ends_with_period", 0.0),
        "uses_opening_question_mark": fp.get("uses_opening_question_mark", 1.0),
        "uses_opening_exclamation": fp.get("uses_opening_exclamation", 1.0),
        "quick_rate": round(len(quick) / len(replies), 2) if replies else 0.0,
        "sticker_rate": round(sum(1 for r in replies if r.strip() == STICKER) / len(replies), 3) if replies else 0.0,
        "delay_minutes_by_time": {
            b: round(statistics.median(v) / 60, 1) for b, v in by_bucket.items() if len(v) >= 5
        },
        "quirks": learn_quirks(texts),
    }


def _replace_word(text: str, std: str, variant: str) -> str:
    pat = re.compile(r"(?<![\wáéíóúñ])" + re.escape(std) + r"(?![\wáéíóúñ])", re.IGNORECASE)

    def sub(m: re.Match) -> str:
        return variant.capitalize() if m.group(0)[:1].isupper() else variant

    return pat.sub(sub, text)


def apply(text: str, prof: dict) -> str:
    """Aplica tu forma de escribir a un borrador: tus variantes, tus tildes, tu puntuación."""
    if not text.strip() or not prof.get("messages"):
        return text
    out = text
    q = prof.get("quirks", {})
    for s in q.get("swaps", []):
        if s["rate"] >= 0.6:
            out = _replace_word(out, s["standard"], s["variant"])
    if q.get("accent_drop_rate", 0) >= 0.6:
        for w in SAFE_TO_STRIP:
            out = _replace_word(out, w, ACCENTED[w])
    lines = []
    for line in out.split("\n"):
        line = line.rstrip()
        if prof.get("uses_opening_question_mark", 1) < 0.2:
            line = line.replace("¿", "")
        if prof.get("uses_opening_exclamation", 1) < 0.2:
            line = line.replace("¡", "")
        if prof.get("ends_with_period", 1) < 0.2 and line.endswith(".") and not line.endswith(".."):
            line = line[:-1]
        if prof.get("starts_uppercase", 1) < 0.4:
            # sin mayúscula al empezar, tampoco después de un punto (salvo siglas)
            line = re.sub(r"(^|[.!?]\s+)([A-ZÁÉÍÓÚÑ])(?![A-ZÁÉÍÓÚÑ])",
                          lambda m: m.group(1) + m.group(2).lower(), line)
        elif prof.get("starts_uppercase", 0) > 0.7 and line[:1].islower():
            line = line[:1].upper() + line[1:]
        lines.append(line.strip())
    return "\n".join(l for l in lines if l)


_SENT_END = re.compile(r"(?<=[.!?])\s+(?=\S)")


def split_parts(text: str, prof: dict) -> list[str]:
    """Parte la respuesta en mensajes seguidos, como tú los mandas."""
    text = text.strip()
    if not text:
        return []
    chunks = [c.strip() for c in text.split("\n") if c.strip()]
    if len(chunks) == 1 and prof.get("multi_part_rate", 0) >= 0.4:
        chunks = [c.strip() for c in _SENT_END.split(text) if c.strip()]
    if prof.get("multi_part_rate", 0) < 0.25:
        return [" ".join(chunks)] if len(chunks) > 1 and len(" ".join(chunks)) < 80 else chunks
    limit = max(2, int(round(prof.get("median_parts", 2))) + 1)
    while len(chunks) > limit:
        # junta los dos trozos más cortos que estén seguidos
        i = min(range(len(chunks) - 1), key=lambda k: len(chunks[k]) + len(chunks[k + 1]))
        chunks[i:i + 2] = [chunks[i] + " " + chunks[i + 1]]
    return chunks


def send_hint(prof: dict, hour: int | None) -> str | None:
    if hour is None:
        return None
    b = bucket(hour)
    minutes = prof.get("delay_minutes_by_time", {}).get(b)
    if minutes is None:
        return None
    if minutes < 1:
        when = "casi al tiro (menos de un minuto)"
    elif minutes < 60:
        when = f"unos {round(minutes)} minutos después"
    else:
        when = f"como {round(minutes / 60, 1)} horas después"
    return f"En la {b} sueles responder {when}. Mandarlo mucho más rápido o lento se nota."


def quick_suggestion(similar: list[dict], prof: dict) -> str | None:
    """Si a mensajes parecidos sueles contestar con un jaja, un emoji o un sticker, sugiérelo."""
    top = similar[:8]
    if len(top) < 3 or prof.get("quick_rate", 0) < 0.05:
        return None
    quick = [p["reply"].strip() for p in top if is_quick(p["reply"])]
    if len(quick) / len(top) < 0.4:
        return None
    return Counter(quick).most_common(1)[0][0]


def time_style(pairs: list[dict], hour: int | None, weekday: int | None) -> tuple[dict | None, str]:
    """Huella de tus respuestas a esta hora (y si es fin de semana), si hay suficientes."""
    if hour is None:
        return None, ""
    b = bucket(hour)
    weekend = weekday is not None and weekday >= 5
    picked_hour, picked_both = [], []
    for p in pairs:
        if not p.get("ts") or is_quick(p["reply"]):
            continue
        try:
            ts = datetime.fromisoformat(p["ts"])
        except ValueError:
            continue
        if bucket(ts.hour) != b:
            continue
        picked_hour.append(p["reply"])
        if weekday is not None and (ts.weekday() >= 5) == weekend:
            picked_both.append(p["reply"])
    if len(picked_both) >= MIN_BUCKET_REPLIES:
        label = f"la {b} de {'fin de semana' if weekend else 'semana'}"
        return style.fingerprint(picked_both), label
    if len(picked_hour) >= MIN_BUCKET_REPLIES:
        return style.fingerprint(picked_hour), f"la {b}"
    return None, ""


def describe(prof: dict) -> str:
    """Resumen legible para el modelo y para la pantalla Mi estilo."""
    if not prof.get("messages"):
        return ""
    lines = [
        f"- Manda la respuesta en {prof['median_parts']} mensaje(s) seguidos en la mediana; "
        f"en {int(prof['multi_part_rate'] * 100)}% de las veces usa más de uno.",
        f"- Responde solo con una risa, un emoji, un 'ya' o un sticker en {int(prof['quick_rate'] * 100)}% de las respuestas.",
    ]
    q = prof.get("quirks", {})
    if q.get("swaps"):
        lines.append("- Escribe así: " + ", ".join(
            f"\"{s['variant']}\" en vez de \"{s['standard']}\" ({int(s['rate'] * 100)}%)" for s in q["swaps"][:10]
        ) + ".")
    if q.get("accent_drop_rate", 0) >= 0.3:
        lines.append(f"- Omite tildes en {int(q['accent_drop_rate'] * 100)}% de las palabras que las llevan.")
    if q.get("elongations"):
        lines.append(f"- Alarga letras: {', '.join(q['elongations'][:6])}.")
    return "\n".join(lines)
