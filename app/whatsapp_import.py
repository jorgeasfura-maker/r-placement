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
)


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


def _parse_ts(date: str, time: str, ampm: str | None) -> datetime:
    d, m, y = date.split("/")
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
    messages: list[Message] = []
    for line in raw.splitlines():
        line = line.replace(" ", " ").replace("‎", "").rstrip()
        match = _ANDROID.match(line) or _IOS.match(line)
        if match:
            rest = match.group("rest")
            if ": " not in rest:
                continue  # aviso del sistema (alguien se unió, cambió el número, etc.)
            sender, text = rest.split(": ", 1)
            ts = _parse_ts(match.group("date"), match.group("time"), match.group("ampm"))
            messages.append(Message(sender.strip(), text.strip(), ts))
        elif messages and line:
            messages[-1].text += "\n" + line  # continuación de un mensaje con varias líneas
    return [m for m in messages if m.text and not any(s in m.text.lower() for s in _SKIP)]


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
    owner_l = owner.strip().lower()
    turns = group_turns(parse_messages(raw))
    own_texts = [m.text for t in turns if t.sender.lower() == owner_l for m in t.messages]
    pairs: list[Pair] = []
    for prev, cur in zip(turns, turns[1:]):
        if cur.sender.lower() != owner_l or prev.sender.lower() == owner_l:
            continue
        delay = (cur.start - prev.end).total_seconds()
        if delay < 0 or delay > max_gap_hours * 3600:
            continue
        pairs.append(
            Pair(
                contact=prev.sender,
                incoming=prev.text,
                reply=cur.text,
                reply_parts=len(cur.messages),
                delay_seconds=delay,
                ts=cur.start,
            )
        )
    return pairs, own_texts


def senders(raw: str) -> list[str]:
    seen: dict[str, int] = {}
    for m in parse_messages(raw):
        seen[m.sender] = seen.get(m.sender, 0) + 1
    return sorted(seen, key=seen.get, reverse=True)
