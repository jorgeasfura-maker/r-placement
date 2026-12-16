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
CREATE TABLE IF NOT EXISTS shadow_runs (
    id INTEGER PRIMARY KEY,
    contact TEXT NOT NULL,
    incoming TEXT NOT NULL,
    real_reply TEXT NOT NULL,
    agent_reply TEXT NOT NULL,
    mode TEXT NOT NULL,            -- claude | sin_api
    similarity REAL,               -- parecido de palabras entre lo del agente y lo tuyo (0 a 1)
    agent_score REAL,              -- cuánto suena a ti lo del agente, según el detector
    real_score REAL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS blind_rounds (
    id INTEGER PRIMARY KEY,
    contact TEXT NOT NULL,
    incoming TEXT NOT NULL,
    options_json TEXT NOT NULL,
    real_index INTEGER NOT NULL,
    guess INTEGER,
    created_at TEXT NOT NULL,
    answered_at TEXT
);
CREATE TABLE IF NOT EXISTS practice (
    id INTEGER PRIMARY KEY,
    contact TEXT NOT NULL,
    incoming TEXT NOT NULL,
    ts TEXT NOT NULL,
    answer TEXT,                   -- lo que escribiste al practicar
    skipped INTEGER NOT NULL DEFAULT 0,
    answered_at TEXT,
    UNIQUE (contact, ts, incoming)
);
CREATE TABLE IF NOT EXISTS labels (
    id INTEGER PRIMARY KEY,
    text TEXT NOT NULL UNIQUE,
    is_me INTEGER NOT NULL,        -- 1 = "lo diría yo", 0 = "no lo diría"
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
        """Guarda un chat exportado. Si ya habías importado este chat, lo actualiza sin duplicar."""
        with self.tx() as c:
            seen = {
                (r[0], r[1], r[2]) for r in c.execute(
                    "SELECT contact, ts, reply FROM pairs WHERE source = 'import'")
            }
            new = [p for p in pairs if (p.contact, p.ts.isoformat(), p.reply) not in seen]
            c.executemany(
                "INSERT INTO pairs(contact, incoming, reply, reply_parts, delay_seconds, ts) VALUES (?,?,?,?,?,?)",
                [(p.contact, p.incoming, p.reply, p.reply_parts, p.delay_seconds, p.ts.isoformat()) for p in new],
            )
            # tus mensajes de este chat se reemplazan por los del archivo nuevo, más tus aprobados
            approved = [r[0] for r in c.execute(
                "SELECT reply FROM pairs WHERE source = 'approved' AND lower(contact) = lower(?)", (contact,))]
            c.execute("DELETE FROM own_messages WHERE lower(contact) = lower(?)", (contact,))
            c.executemany(
                "INSERT INTO own_messages(contact, text) VALUES (?,?)",
                [(contact, t) for t in list(own_texts) + approved],
            )
        return len(new)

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

    # --- práctica: mensajes que contestaste con audio --------------------------------
    def add_practice(self, items: list[dict]) -> int:
        with self.tx() as c:
            before = c.total_changes
            c.executemany(
                "INSERT OR IGNORE INTO practice(contact, incoming, ts) VALUES (?,?,?)",
                [(i["contact"], i["incoming"], i["ts"]) for i in items],
            )
            return c.total_changes - before

    def next_practice(self) -> dict | None:
        row = self._conn.execute(
            "SELECT * FROM practice WHERE answer IS NULL AND skipped = 0 ORDER BY ts DESC LIMIT 1"
        ).fetchone()
        return dict(row) if row else None

    def practice_counts(self) -> dict:
        r = self._conn.execute(
            "SELECT COUNT(*), SUM(answer IS NOT NULL), SUM(skipped) FROM practice").fetchone()
        total, done, skipped = r[0] or 0, r[1] or 0, r[2] or 0
        return {"total": total, "answered": done, "skipped": skipped, "pending": total - done - skipped}

    def answer_practice(self, practice_id: int, answer: str | None) -> bool:
        row = self._conn.execute("SELECT * FROM practice WHERE id = ?", (practice_id,)).fetchone()
        if not row:
            return False
        with self.tx() as c:
            if not answer:
                c.execute("UPDATE practice SET skipped = 1, answered_at = ? WHERE id = ?", (_now(), practice_id))
                return True
            c.execute("UPDATE practice SET answer = ?, answered_at = ? WHERE id = ?", (answer, _now(), practice_id))
            # tu respuesta escrita se vuelve un ejemplo real más
            c.execute(
                "INSERT INTO pairs(contact, incoming, reply, ts, source) VALUES (?,?,?,?, 'practice')",
                (row["contact"], row["incoming"], answer, row["ts"]),
            )
            c.execute("INSERT INTO own_messages(contact, text) VALUES (?,?)", (row["contact"], answer))
        return True

    # --- entrenamiento: "¿lo dirías tú?" ------------------------------------------------
    def add_label(self, text: str, is_me: bool) -> None:
        with self.tx() as c:
            c.execute(
                "INSERT INTO labels(text, is_me, created_at) VALUES (?,?,?) "
                "ON CONFLICT(text) DO UPDATE SET is_me = excluded.is_me",
                (text, int(is_me), _now()),
            )

    def labels(self) -> list[dict]:
        return [dict(r) for r in self._conn.execute("SELECT text, is_me FROM labels")]

    # --- detector, modo sombra y prueba a ciegas --------------------------------
    def incoming_texts(self) -> list[str]:
        """Lo que te escriben otras personas, mensaje por mensaje."""
        out = []
        for (t,) in self._conn.execute("SELECT incoming FROM pairs WHERE source = 'import'"):
            out.extend(x for x in t.split("\n") if x.strip())
        return out

    def rejected_proposals(self) -> list[str]:
        """Borradores del agente (no tus respuestas antiguas) que corregiste o descartaste."""
        out = []
        for r in self._conn.execute(
            "SELECT result_json FROM drafts WHERE outcome IN ('edited', 'discarded')"
        ):
            res = json.loads(r[0])
            if res.get("mode") == "claude" and res.get("reply"):
                out.append(res["reply"])
        out += [r[0] for r in self._conn.execute("SELECT agent_reply FROM shadow_runs WHERE mode = 'claude'")]
        return out

    def data_version(self) -> tuple:
        q = "SELECT (SELECT COUNT(*) FROM own_messages), (SELECT COUNT(*) FROM pairs), " \
            "(SELECT COUNT(*) FROM drafts WHERE outcome IS NOT NULL), (SELECT COUNT(*) FROM shadow_runs), " \
            "(SELECT COUNT(*) FROM labels)"
        return tuple(self._conn.execute(q).fetchone())

    def add_shadow(self, rows: list[dict]) -> None:
        with self.tx() as c:
            c.executemany(
                "INSERT INTO shadow_runs(contact, incoming, real_reply, agent_reply, mode, similarity, "
                "agent_score, real_score, created_at) VALUES (?,?,?,?,?,?,?,?,?)",
                [(r["contact"], r["incoming"], r["real_reply"], r["agent_reply"], r["mode"], r["similarity"],
                  r["agent_score"], r["real_score"], _now()) for r in rows],
            )

    def shadow_runs(self, limit: int = 200) -> list[dict]:
        return [dict(r) for r in self._conn.execute(
            "SELECT * FROM shadow_runs ORDER BY id DESC LIMIT ?", (limit,))]

    def blind_candidates(self) -> list[dict]:
        """Pares (mensaje, tu respuesta real, respuesta del agente) para la prueba a ciegas.

        Solo cuentan respuestas que redactó el agente con Claude: en modo sin API el agente
        reutiliza respuestas tuyas, y adivinar entre dos textos tuyos no mide nada.
        """
        out = [
            {"contact": r["contact"], "incoming": r["incoming"], "real": r["real_reply"], "agent": r["agent_reply"]}
            for r in self._conn.execute("SELECT * FROM shadow_runs WHERE mode = 'claude'")
        ]
        for r in self._conn.execute("SELECT * FROM drafts WHERE outcome = 'edited' AND final_text IS NOT NULL"):
            res = json.loads(r["result_json"])
            if res.get("mode") == "claude" and res.get("reply") and res["reply"].strip() != r["final_text"].strip():
                out.append({"contact": r["contact"], "incoming": r["incoming"], "real": r["final_text"],
                            "agent": res["reply"]})
        return out

    def add_blind_round(self, contact: str, incoming: str, options: list[str], real_index: int) -> int:
        with self.tx() as c:
            return c.execute(
                "INSERT INTO blind_rounds(contact, incoming, options_json, real_index, created_at) VALUES (?,?,?,?,?)",
                (contact, incoming, json.dumps(options, ensure_ascii=False), real_index, _now()),
            ).lastrowid

    def answer_blind_round(self, round_id: int, guess: int) -> dict | None:
        row = self._conn.execute("SELECT * FROM blind_rounds WHERE id = ?", (round_id,)).fetchone()
        if not row:
            return None
        if row["guess"] is None:
            with self.tx() as c:
                c.execute("UPDATE blind_rounds SET guess = ?, answered_at = ? WHERE id = ?", (guess, _now(), round_id))
            row = self._conn.execute("SELECT * FROM blind_rounds WHERE id = ?", (round_id,)).fetchone()
        d = dict(row)
        d["options"] = json.loads(d.pop("options_json"))
        return d

    def blind_stats(self) -> list[dict]:
        rows = self._conn.execute(
            "SELECT substr(answered_at, 1, 10) AS day, guess = real_index AS ok FROM blind_rounds "
            "WHERE guess IS NOT NULL"
        )
        weeks: dict[str, list[int]] = {}
        for r in rows:
            y, w, _ = datetime.fromisoformat(r["day"]).isocalendar()
            weeks.setdefault(f"{y}-S{w:02d}", []).append(r["ok"])
        return [{"week": k, "rounds": len(v), "accuracy": round(sum(v) / len(v), 3)} for k, v in sorted(weeks.items())]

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
