"""Lee chats exportados de WhatsApp (.txt) y arma pares mensaje recibido -> tu respuesta.

Formatos soportados (los dos que produce WhatsApp al "Exportar chat sin archivos"):
  Android: 13/12/26, 10:15 - Nombre: texto
  iPhone:  [13/12/26, 10:15:30] Nombre: texto
También acepta "p. m."/"a. m." y años de 4 dígitos.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime

_ANDROID = re.compile(
    r"^(?P<date>\d{1,2}/\d{1,2}/\d{2,4}),? (?P<time>\d{1,2}:\d{2}(?::\d{2})?)\s?(?P<ampm>[ap]\.?\s?m\.?)?\s[-–]\s(?P<rest>.*)$",
    re.IGNORECASE,
)
_IOS = re.compile(
    r"^‎?\[(?P<date>\d{1,2}/\d{1,2}/\d{2,4}),? (?P<time>\d{1,2}:\d{2}(?::\d{2})?)\s?(?P<ampm>[ap]\.?\s?m\.?)?\]\s(?P<rest>.*)$",
    re.IGNORECASE,
)

# Líneas del sistema o de medios que no son texto escrito por una persona.
_SKIP = (
    "<multimedia omitido>",
    "<media omitted>",
    "imagen omitida",
    "audio omitido",
    "video omitido",
    "sticker omitido",
    "los mensajes y las llamadas están cifrados",
    "messages and calls are end-to-end encrypted",
    "se eliminó este mensaje",
    "eliminaste este mensaje",
    "this message was deleted",
    "<se editó este mensaje.>",
    "esperando el mensaje",  # mensajes que WhatsApp no pudo descifrar al exportar
    "waiting for this message",
    "omitido",
    "omitted",
    "[reenviado]",  # reenviados: no los escribiste tú
    "[forwarded]",
)
_STICKER = ("sticker omitido", "sticker omitted")
STICKER = "[sticker]"
_AUDIO = ("mensaje de voz omitido", "audio omitido", "audio omitted", "voice message omitted")
AUDIO = "[audio]"  # nota de voz: no se puede leer, pero dice que ahí respondiste
_ONLY_TAG = re.compile(r"^<[^>]*>$")  # "<Mensaje de album>", "<adjunto: ...>"

# Cómo aparece tu nombre cuando exportas desde tu propio teléfono.
OWNER_ALIASES = ("tú", "tu", "yo", "you")


@dataclass
class Message:
    sender: str
    text: str
    ts: datetime


@dataclass
class Turn:
    """Mensajes consecutivos de la misma persona."""

    sender: str
    messages: list[Message] = field(default_factory=list)

    @property
    def text(self) -> str:
        return "\n".join(m.text for m in self.messages)

    @property
    def start(self) -> datetime:
        return self.messages[0].ts

    @property
    def end(self) -> datetime:
        return self.messages[-1].ts


@dataclass
class Pair:
    contact: str
    incoming: str
    reply: str
    reply_parts: int
    delay_seconds: float
    ts: datetime


def _day_first(dates: list[str]) -> bool:
    """WhatsApp usa día/mes o mes/día según el idioma del teléfono. Se deduce de las fechas."""
    for date in dates:
        a, b = (int(x) for x in date.split("/")[:2])
        if a > 12:
            return True
        if b > 12:
            return False
    return True


def _parse_ts(date: str, time: str, ampm: str | None, day_first: bool = True) -> datetime:
    d, m, y = date.split("/")
    if not day_first:
        d, m = m, d
    y = int(y)
    if y < 100:
        y += 2000
    parts = [int(p) for p in time.split(":")]
    hour, minute = parts[0], parts[1]
    second = parts[2] if len(parts) > 2 else 0
    if ampm:
        pm = ampm.lower().startswith("p")
        if pm and hour < 12:
            hour += 12
        if not pm and hour == 12:
            hour = 0
    return datetime(y, int(m), int(d), hour, minute, second)


def parse_messages(raw: str) -> list[Message]:
    lines = [l.replace("\u202f", " ").replace("\u200e", "").rstrip() for l in raw.splitlines()]
    matches = [_ANDROID.match(l) or _IOS.match(l) for l in lines]
    day_first = _day_first([m.group("date") for m in matches if m])
    messages: list[Message] = []
    for line, match in zip(lines, matches):
        if match:
            rest = match.group("rest")
            if ": " not in rest:
                continue  # aviso del sistema (alguien se unió, cambió el número, etc.)
            sender, text = rest.split(": ", 1)
            ts = _parse_ts(match.group("date"), match.group("time"), match.group("ampm"), day_first)
            messages.append(Message(sender.strip(), text.strip(), ts))
        elif messages and line:
            messages[-1].text += "\n" + line  # continuación de un mensaje con varias líneas
    out = []
    for m in messages:
        low = m.text.lower()
        if any(s in low for s in _AUDIO):
            m.text = AUDIO
            out.append(m)
        elif any(s in low for s in _STICKER):
            m.text = STICKER  # un sticker también es una forma de responder
            out.append(m)
        elif m.text and not _ONLY_TAG.match(m.text) and not any(s in low for s in _SKIP):
            out.append(m)
    return out


def split_thread(text: str, owner: str) -> tuple[str, list[str]]:
    """Si pegaste o compartiste varios mensajes del chat, separa el último que te escribieron
    (el que hay que responder) del contexto anterior. Si es un solo mensaje, no hay contexto."""
    msgs = parse_messages(text)
    if len(msgs) < 2:
        return text.strip(), []
    owners = {owner.strip().lower(), *OWNER_ALIASES}
    turns = group_turns(msgs)
    last = max((i for i, t in enumerate(turns) if t.sender.lower() not in owners), default=None)
    if last is None:
        return text.strip(), []
    context = [
        f"{'Tú' if t.sender.lower() in owners else t.sender}: {m.text}"
        for t in turns[:last] for m in t.messages
    ]
    return turns[last].text, context[-12:]


def detect_owner(raw: str) -> str | None:
    """Si exportaste desde tu teléfono, tus mensajes salen como "Tú"."""
    for name in senders(raw):
        if name.lower() in OWNER_ALIASES:
            return name
    return None


def group_turns(messages: list[Message]) -> list[Turn]:
    turns: list[Turn] = []
    for msg in messages:
        if turns and turns[-1].sender == msg.sender:
            turns[-1].messages.append(msg)
        else:
            turns.append(Turn(msg.sender, [msg]))
    return turns


def build_pairs(raw: str, owner: str, max_gap_hours: float = 24.0) -> tuple[list[Pair], list[str]]:
    """Devuelve los pares de aprendizaje y todos tus mensajes (para la huella de estilo).

    Un par es un turno de otra persona seguido de tu turno, si respondiste dentro de max_gap_hours.
    """
    pairs, own_texts, _ = analyze(raw, owner, max_gap_hours)
    return pairs, own_texts


def _text(msgs: list[Message]) -> str:
    return "\n".join(m.text for m in msgs if m.text != AUDIO)


def analyze(raw: str, owner: str, max_gap_hours: float = 24.0) -> tuple[list[Pair], list[str], list[dict]]:
    """Pares de aprendizaje, tus mensajes escritos, y mensajes que contestaste solo con audio.

    Los que contestaste con audio sirven para practicar: la app te los muestra para que escribas
    cómo responderías, y así aprende de casos reales que de otro modo se pierden.
    """
    owner_l = owner.strip().lower()
    turns = group_turns(parse_messages(raw))
    own_texts = [m.text for t in turns if t.sender.lower() == owner_l for m in t.messages if m.text != AUDIO]
    pairs: list[Pair] = []
    practice: list[dict] = []
    for prev, cur in zip(turns, turns[1:]):
        if cur.sender.lower() != owner_l or prev.sender.lower() == owner_l:
            continue
        delay = (cur.start - prev.end).total_seconds()
        if delay < 0 or delay > max_gap_hours * 3600:
            continue
        incoming, reply = _text(prev.messages), _text(cur.messages)
        if not incoming.strip():
            continue
        if not reply.strip():
            practice.append({"contact": prev.sender, "incoming": incoming, "ts": cur.start.isoformat()})
            continue
        pairs.append(
            Pair(
                contact=prev.sender,
                incoming=incoming,
                reply=reply,
                reply_parts=sum(1 for m in cur.messages if m.text != AUDIO),
                delay_seconds=delay,
                ts=cur.start,
            )
        )
    return pairs, own_texts, practice


def senders(raw: str) -> list[str]:
    seen: dict[str, int] = {}
    for m in parse_messages(raw):
        seen[m.sender] = seen.get(m.sender, 0) + 1
    return sorted(seen, key=seen.get, reverse=True)
