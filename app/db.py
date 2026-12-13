"""Almacenamiento local en SQLite. Todo queda en tu máquina o servidor."""

from __future__ import annotations

import json
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone

SCHEMA = """
CREATE TABLE IF NOT EXISTS pairs (
    id INTEGER PRIMARY KEY,
    contact TEXT NOT NULL,
    incoming TEXT NOT NULL,
    reply TEXT NOT NULL,
    reply_parts INTEGER NOT NULL DEFAULT 1,
    delay_seconds REAL,
    ts TEXT,
    source TEXT NOT NULL DEFAULT 'import'  -- import | approved
);
CREATE TABLE IF NOT EXISTS own_messages (
    id INTEGER PRIMARY KEY,
    contact TEXT NOT NULL,
    text TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS rules (
    id INTEGER PRIMARY KEY,
    text TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS interview_answers (
    question_id TEXT PRIMARY KEY,
    answer TEXT,  -- NULL = saltada
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS profile (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS contact_info (
    contact TEXT PRIMARY KEY,      -- nombre tal como sale en WhatsApp
    real_name TEXT,
    nickname TEXT,                 -- cómo le dices tú
    relation TEXT,                 -- pareja, amigo, familia, trabajo, cliente...
    notes TEXT
);
CREATE TABLE IF NOT EXISTS audios (
    id INTEGER PRIMARY KEY,
    title TEXT NOT NULL,
    keywords TEXT NOT NULL DEFAULT '',
    contact TEXT,                  -- opcional: solo para este contacto
    filename TEXT NOT NULL,
    content_type TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS drafts (
    id INTEGER PRIMARY KEY,
    contact TEXT NOT NULL,
    incoming TEXT NOT NULL,
    result_json TEXT NOT NULL,
    final_text TEXT,
    outcome TEXT,  -- sent_as_is | edited | discarded
    created_at TEXT NOT NULL
);
"""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class Store:
    def __init__(self, path: str):
        self.path = path
        if path != ":memory:":
            os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        self._conn = sqlite3.connect(path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.executescript(SCHEMA)

    @contextmanager
    def tx(self):
        with self._conn:
            yield self._conn

    # --- importación -------------------------------------------------------
    def add_import(self, contact: str, pairs, own_texts: list[str]) -> int:
        with self.tx() as c:
            c.executemany(
                "INSERT INTO pairs(contact, incoming, reply, reply_parts, delay_seconds, ts) VALUES (?,?,?,?,?,?)",
                [(p.contact, p.incoming, p.reply, p.reply_parts, p.delay_seconds, p.ts.isoformat()) for p in pairs],
            )
            c.executemany(
                "INSERT INTO own_messages(contact, text) VALUES (?,?)", [(contact, t) for t in own_texts]
            )
        return len(pairs)

    def pairs(self, contact: str | None = None) -> list[dict]:
        q, args = "SELECT * FROM pairs", ()
        if contact:
            q, args = q + " WHERE lower(contact) = lower(?)", (contact,)
        return [dict(r) for r in self._conn.execute(q, args)]

    def own_texts(self, contact: str | None = None) -> list[str]:
        q, args = "SELECT text FROM own_messages", ()
        if contact:
            q, args = q + " WHERE lower(contact) = lower(?)", (contact,)
        return [r[0] for r in self._conn.execute(q, args)]

    def delays(self, contact: str | None = None) -> list[float]:
        return [p["delay_seconds"] for p in self.pairs(contact) if p["delay_seconds"] is not None]

    def contacts(self) -> list[dict]:
        rows = self._conn.execute(
            "SELECT p.contact, COUNT(*) AS n, i.real_name, i.nickname, i.relation, i.notes FROM pairs p "
            "LEFT JOIN contact_info i ON lower(i.contact) = lower(p.contact) GROUP BY p.contact ORDER BY n DESC"
        )
        return [dict(r) for r in rows]

    # --- datos de cada contacto -------------------------------------------
    def set_contact_info(self, contact: str, real_name: str | None, nickname: str | None,
                         relation: str | None, notes: str | None) -> None:
        with self.tx() as c:
            c.execute(
                "INSERT INTO contact_info(contact, real_name, nickname, relation, notes) VALUES (?,?,?,?,?) "
                "ON CONFLICT(contact) DO UPDATE SET real_name = excluded.real_name, nickname = excluded.nickname, "
                "relation = excluded.relation, notes = excluded.notes",
                (contact, real_name, nickname, relation, notes),
            )

    def contact_info(self, contact: str) -> dict | None:
        row = self._conn.execute(
            "SELECT * FROM contact_info WHERE lower(contact) = lower(?)", (contact,)
        ).fetchone()
        return dict(row) if row else None

    def resolve_contact(self, name: str) -> str:
        """Acepta el nombre de WhatsApp, el nombre real o el apodo, y devuelve el nombre de WhatsApp."""
        row = self._conn.execute(
            "SELECT contact FROM contact_info WHERE lower(contact) = lower(?) OR lower(real_name) = lower(?) "
            "OR lower(nickname) = lower(?)",
            (name, name, name),
        ).fetchone()
        return row[0] if row else name

    # --- audios predeterminados -------------------------------------------
    def add_audio(self, title: str, keywords: str, contact: str | None, filename: str, content_type: str) -> int:
        with self.tx() as c:
            return c.execute(
                "INSERT INTO audios(title, keywords, contact, filename, content_type, created_at) VALUES (?,?,?,?,?,?)",
                (title, keywords, contact, filename, content_type, _now()),
            ).lastrowid

    def audios(self, contact: str | None = None) -> list[dict]:
        rows = [dict(r) for r in self._conn.execute("SELECT * FROM audios ORDER BY id")]
        if contact is None:
            return rows
        return [a for a in rows if not a["contact"] or a["contact"].lower() == contact.lower()]

    def get_audio(self, audio_id: int) -> dict | None:
        row = self._conn.execute("SELECT * FROM audios WHERE id = ?", (audio_id,)).fetchone()
        return dict(row) if row else None

    def delete_audio(self, audio_id: int) -> dict | None:
        audio = self.get_audio(audio_id)
        if audio:
            with self.tx() as c:
                c.execute("DELETE FROM audios WHERE id = ?", (audio_id,))
        return audio

    # --- reglas de criterio -----------------------------------------------
    def add_rule(self, text: str) -> int:
        with self.tx() as c:
            return c.execute("INSERT INTO rules(text, created_at) VALUES (?,?)", (text, _now())).lastrowid

    def rules(self) -> list[dict]:
        return [dict(r) for r in self._conn.execute("SELECT * FROM rules ORDER BY id")]

    def delete_rule(self, rule_id: int) -> None:
        with self.tx() as c:
            c.execute("DELETE FROM rules WHERE id = ?", (rule_id,))

    # --- entrevista y perfil de criterio ----------------------------------
    def save_answer(self, question_id: str, answer: str | None) -> None:
        with self.tx() as c:
            c.execute(
                "INSERT INTO interview_answers(question_id, answer, updated_at) VALUES (?,?,?) "
                "ON CONFLICT(question_id) DO UPDATE SET answer = excluded.answer, updated_at = excluded.updated_at",
                (question_id, answer, _now()),
            )

    def answers(self) -> list[dict]:
        return [dict(r) for r in self._conn.execute("SELECT * FROM interview_answers")]

    def reset_interview(self) -> None:
        with self.tx() as c:
            c.execute("DELETE FROM interview_answers")

    def set_profile(self, key: str, value: str) -> None:
        with self.tx() as c:
            c.execute(
                "INSERT INTO profile(key, value, updated_at) VALUES (?,?,?) "
                "ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at",
                (key, value, _now()),
            )

    def get_profile(self, key: str) -> str | None:
        row = self._conn.execute("SELECT value FROM profile WHERE key = ?", (key,)).fetchone()
        return row[0] if row else None

    # --- borradores y correcciones -----------------------------------------
    def add_draft(self, contact: str, incoming: str, result: dict) -> int:
        with self.tx() as c:
            return c.execute(
                "INSERT INTO drafts(contact, incoming, result_json, created_at) VALUES (?,?,?,?)",
                (contact, incoming, json.dumps(result, ensure_ascii=False), _now()),
            ).lastrowid

    def get_draft(self, draft_id: int) -> dict | None:
        row = self._conn.execute("SELECT * FROM drafts WHERE id = ?", (draft_id,)).fetchone()
        if not row:
            return None
        d = dict(row)
        d["result"] = json.loads(d.pop("result_json"))
        return d

    def record_feedback(self, draft_id: int, final_text: str | None, outcome: str) -> None:
        draft = self.get_draft(draft_id)
        if not draft:
            raise KeyError(draft_id)
        with self.tx() as c:
            c.execute(
                "UPDATE drafts SET final_text = ?, outcome = ? WHERE id = ?", (final_text, outcome, draft_id)
            )
            if final_text and outcome in ("sent_as_is", "edited"):
                # Lo que tú enviaste es un ejemplo real nuevo: alimenta el banco y la huella.
                c.execute(
                    "INSERT INTO pairs(contact, incoming, reply, ts, source) VALUES (?,?,?,?, 'approved')",
                    (draft["contact"], draft["incoming"], final_text, _now()),
                )
                c.execute("INSERT INTO own_messages(contact, text) VALUES (?,?)", (draft["contact"], final_text))

    def stats(self) -> dict:
        rows = self._conn.execute(
            "SELECT contact, outcome, COUNT(*) AS n FROM drafts WHERE outcome IS NOT NULL GROUP BY contact, outcome"
        )
        out: dict[str, dict] = {}
        for r in rows:
            out.setdefault(r["contact"], {"sent_as_is": 0, "edited": 0, "discarded": 0})[r["outcome"]] = r["n"]
        for v in out.values():
            total = sum(v.values())
            v["approval_rate"] = round(v["sent_as_is"] / total, 3) if total else 0.0
        return out

    def recent_edits(self, limit: int = 30) -> list[dict]:
        rows = self._conn.execute(
            "SELECT contact, incoming, result_json, final_text FROM drafts WHERE outcome = 'edited' ORDER BY id DESC LIMIT ?",
            (limit,),
        )
        out = []
        for r in rows:
            res = json.loads(r["result_json"])
            out.append({"contact": r["contact"], "proposed": res.get("reply", ""), "sent": r["final_text"]})
        return out
