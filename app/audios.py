"""Audios predeterminados: notas de voz que grabaste tú para responder ciertos mensajes.

No es clonación de voz: son tus propias grabaciones. La app sugiere cuál mandar
según las palabras clave y el título de cada audio, y tú lo envías.
"""

from __future__ import annotations

import os
import re
import uuid

from . import examples

MAX_AUDIO_BYTES = 10 * 1024 * 1024
ALLOWED = {
    "audio/webm": ".webm",
    "audio/ogg": ".ogg",
    "audio/mpeg": ".mp3",
    "audio/mp4": ".m4a",
    "audio/x-m4a": ".m4a",
    "audio/aac": ".aac",
    "audio/wav": ".wav",
    "audio/x-wav": ".wav",
    "audio/opus": ".opus",
}


def extension_for(content_type: str) -> str | None:
    base = (content_type or "").split(";")[0].strip().lower()
    return ALLOWED.get(base)


def new_filename(content_type: str) -> str:
    return uuid.uuid4().hex + (extension_for(content_type) or ".bin")


def audio_dir(db_path: str) -> str:
    base = os.path.dirname(db_path) if db_path != ":memory:" else "data"
    path = os.path.join(base or ".", "audios")
    os.makedirs(path, exist_ok=True)
    return path


def _keywords(text: str) -> list[str]:
    return [k.strip().lower() for k in re.split(r"[,\n;]", text or "") if k.strip()]


def best_match(incoming: str, audios: list[dict], min_score: float = 0.2) -> dict | None:
    """Elige el audio que mejor calza: una palabra clave presente gana; si no, parecido con título y claves."""
    text = incoming.lower()
    best, best_score = None, 0.0
    for a in audios:
        keys = _keywords(a.get("keywords", ""))
        hit = any(re.search(r"\b" + re.escape(k) + r"\b", text) for k in keys)
        score = 1.0 if hit else 0.0
        if not hit:
            ranked = examples.scored(incoming, [{"incoming": f"{a['title']} {a.get('keywords', '')}"}])
            score = ranked[0][0] if ranked else 0.0
        if score > best_score:
            best, best_score = a, score
    if best is None or best_score < min_score:
        return None
    return {**best, "match_score": round(best_score, 3)}
