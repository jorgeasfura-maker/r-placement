"""API y app web de R-PLACEMENT (v1: WhatsApp por compartir y copiar)."""

from __future__ import annotations

import hmac
from pathlib import Path
from typing import Literal

from fastapi import BackgroundTasks, Depends, Request, FastAPI, File, Form, Header, HTTPException, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import audios, humanize, interview, learn, style, whatsapp_import
from .config import Settings, get_settings
from .db import Store
from .drafter import ClaudeLLM, Drafter, NoCredentials

STATIC = Path(__file__).parent / "static"
MAX_UPLOAD_BYTES = 20 * 1024 * 1024


class DraftIn(BaseModel):
    contact: str = Field(min_length=1, max_length=200)
    message: str = Field(min_length=1, max_length=8000)
    context: list[str] | None = Field(default=None, max_length=30)  # mensajes anteriores del hilo
    hour: int | None = Field(default=None, ge=0, le=23)  # hora local del teléfono
    weekday: int | None = Field(default=None, ge=0, le=6)  # 0 = lunes


class CheckIn(BaseModel):
    text: str = Field(min_length=1, max_length=4000)


class ShadowIn(BaseModel):
    contact: str | None = Field(default=None, max_length=200)
    n: int = Field(default=10, ge=1, le=50)


class PracticeIn(BaseModel):
    answer: str | None = Field(default=None, max_length=4000)  # vacío = saltar


class LabelIn(BaseModel):
    text: str = Field(min_length=1, max_length=1000)
    is_me: bool


class GuessIn(BaseModel):
    choice: int = Field(ge=0, le=1)

class FeedbackIn(BaseModel):
    outcome: Literal["sent_as_is", "edited", "discarded"]
    final_text: str | None = Field(default=None, max_length=8000)

class AnswerIn(BaseModel):
    question_id: str = Field(min_length=1, max_length=10)
    answer: str | None = Field(default=None, max_length=4000)  # vacío o null = saltar


class ProfileIn(BaseModel):
    text: str = Field(min_length=10, max_length=6000)


class ContactInfoIn(BaseModel):
    real_name: str | None = Field(default=None, max_length=200)
    nickname: str | None = Field(default=None, max_length=100)
    relation: str | None = Field(default=None, max_length=100)
    notes: str | None = Field(default=None, max_length=1000)


class RuleIn(BaseModel):
    text: str = Field(min_length=3, max_length=500)


def create_app(settings: Settings | None = None, store: Store | None = None, llm=None) -> FastAPI:
    settings = settings or get_settings()
    if not settings.app_token and not settings.local_only:
        raise RuntimeError("Define APP_TOKEN antes de iniciar la app.")
    store = store or Store(settings.db_path)
    if settings.local_only:
        llm = None  # modo local: nunca se llama a la API de Claude
    elif llm is None and settings.draft_mode != "sin_api":
        llm = ClaudeLLM(settings.model)
    drafter_ = Drafter(store, llm, settings.owner_name or "el usuario")
    if settings.local_only:
        drafter_.offline_reason = "local"

    app = FastAPI(title="R-PLACEMENT", version="0.1.0")

    def auth(request: Request, authorization: str = Header(default="")) -> None:
        # Modo local: quien entra desde este mismo computador no necesita clave.
        if settings.local_only and request.client and request.client.host in ("127.0.0.1", "::1"):
            return
        token = authorization.removeprefix("Bearer ").strip()
        if not settings.app_token or not hmac.compare_digest(token.encode(), settings.app_token.encode()):
            raise HTTPException(401, "Token inválido")

    @app.get("/api/health")
    def health():
        return {"ok": True, "local_only": settings.local_only, "api": drafter_.llm is not None}

    @app.post("/api/import", dependencies=[Depends(auth)])
    async def import_chat(
        background: BackgroundTasks,
        file: UploadFile = File(...),
        owner: str = Form(default=""),
        contact: str = Form(default=""),
    ):
        raw_bytes = await file.read(MAX_UPLOAD_BYTES + 1)
        if len(raw_bytes) > MAX_UPLOAD_BYTES:
            raise HTTPException(413, "Archivo demasiado grande")
        raw = raw_bytes.decode("utf-8", errors="replace")
        people = whatsapp_import.senders(raw)
        owner = owner or whatsapp_import.detect_owner(raw) or settings.owner_name
        if owner and owner.lower() not in (p.lower() for p in people):
            owner = whatsapp_import.detect_owner(raw) or owner
        if not owner or owner.lower() not in (p.lower() for p in people):
            raise HTTPException(400, {"error": "No encontré tu nombre en el chat", "senders": people})
        pairs, own, practice = whatsapp_import.analyze(raw, owner)
        others = [p for p in people if p.lower() != owner.lower()]
        contact_name = contact or (others[0] if len(others) == 1 else "grupo")
        n = store.add_import(contact_name, pairs, own)
        n_practice = store.add_practice(practice)
        if n:
            # Modo sombra: el agente responde mensajes recientes de este chat sin ver tu respuesta,
            # y se compara contigo. Corre después de contestar, para no hacerte esperar.
            background.add_task(_safe_shadow, contact_name)
        return {"contact": contact_name, "pairs": n, "own_messages": len(own), "practice": n_practice}

    def _safe_shadow(contact: str) -> None:
        try:
            drafter_.shadow(contact, n=10)
        except Exception:  # noqa: BLE001 - el modo sombra nunca debe romper una importación
            pass

    @app.get("/api/profile", dependencies=[Depends(auth)])
    def profile(contact: str | None = None):
        fp = style.fingerprint(store.own_texts(contact), store.delays(contact))
        rhythm = drafter_.rhythm(contact)
        return {"fingerprint": fp, "description": style.describe(fp), "contacts": store.contacts(),
                "rhythm": rhythm, "rhythm_description": humanize.describe(rhythm)}

    @app.get("/api/detector", dependencies=[Depends(auth)])
    def detector_info():
        det = drafter_.detector(evaluate=True)
        return {"ready": det.ready, "accuracy": det.accuracy,
                "own_messages": det.docs[True], "other_messages": det.docs[False]}

    @app.post("/api/detector/check", dependencies=[Depends(auth)])
    def detector_check(body: CheckIn):
        det = drafter_.detector()
        if not det.ready:
            raise HTTPException(409, "Importa al menos un chat para entrenar el detector")
        return {"score": det.score(body.text)}

    @app.get("/api/shadow", dependencies=[Depends(auth)])
    def shadow_get():
        return drafter_.shadow_summary()

    @app.post("/api/shadow", dependencies=[Depends(auth)])
    def shadow_run(body: ShadowIn):
        contact = store.resolve_contact(body.contact) if body.contact else None
        return drafter_.shadow(contact, n=body.n)

    @app.get("/api/blind/round", dependencies=[Depends(auth)])
    def blind_round():
        r = drafter_.blind_round()
        if r is None:
            raise HTTPException(409, "Aún no hay borradores del agente hechos con Claude para comparar")
        return r

    @app.post("/api/blind/{round_id}/guess", dependencies=[Depends(auth)])
    def blind_guess(round_id: int, body: GuessIn):
        r = store.answer_blind_round(round_id, body.choice)
        if r is None:
            raise HTTPException(404, "No existe esa ronda")
        return {"correct": r["guess"] == r["real_index"], "real_index": r["real_index"]}

    @app.get("/api/blind/stats", dependencies=[Depends(auth)])
    def blind_stats():
        return {"weeks": store.blind_stats(), "available": len(store.blind_candidates())}

    @app.post("/api/draft", dependencies=[Depends(auth)])
    def draft(body: DraftIn):
        try:
            context = [c.strip() for c in (body.context or []) if c.strip()]
            return drafter_.draft(body.contact.strip(), body.message.strip(), context or None,
                                  body.hour, body.weekday)
        except RuntimeError as e:
            raise HTTPException(422, str(e)) from e

    @app.post("/api/drafts/{draft_id}/feedback", dependencies=[Depends(auth)])
    def feedback(draft_id: int, body: FeedbackIn):
        if body.outcome != "discarded" and not body.final_text:
            raise HTTPException(400, "Falta el texto que enviaste")
        try:
            store.record_feedback(draft_id, body.final_text, body.outcome)
        except KeyError:
            raise HTTPException(404, "Borrador no encontrado")
        return {"ok": True}

    @app.get("/api/contacts", dependencies=[Depends(auth)])
    def list_contacts():
        return store.contacts()

    @app.put("/api/contacts/{contact}", dependencies=[Depends(auth)])
    def put_contact(contact: str, body: ContactInfoIn):
        clean = lambda v: (v or "").strip() or None
        store.set_contact_info(contact, clean(body.real_name), clean(body.nickname), clean(body.relation), clean(body.notes))
        return store.contact_info(contact)

    # --- Audios predeterminados --------------------------------------------
    audio_path = audios.audio_dir(settings.db_path)

    @app.get("/api/audios", dependencies=[Depends(auth)])
    def list_audios():
        return store.audios()

    @app.post("/api/audios", dependencies=[Depends(auth)])
    async def upload_audio(
        file: UploadFile = File(...),
        title: str = Form(...),
        keywords: str = Form(default=""),
        contact: str = Form(default=""),
    ):
        if not audios.extension_for(file.content_type or ""):
            raise HTTPException(415, "Formato de audio no soportado")
        data = await file.read(audios.MAX_AUDIO_BYTES + 1)
        if len(data) > audios.MAX_AUDIO_BYTES:
            raise HTTPException(413, "El audio pesa más de 10 MB")
        if not data:
            raise HTTPException(400, "El audio está vacío")
        title = title.strip()[:120]
        if not title:
            raise HTTPException(400, "Ponle un título al audio")
        name = audios.new_filename(file.content_type)
        with open(f"{audio_path}/{name}", "wb") as fh:
            fh.write(data)
        content_type = (file.content_type or "").split(";")[0].strip().lower()
        audio_id = store.add_audio(title, keywords.strip()[:500], contact.strip() or None, name, content_type)
        return store.get_audio(audio_id)

    @app.get("/api/audios/{audio_id}/file", dependencies=[Depends(auth)])
    def audio_file(audio_id: int):
        audio = store.get_audio(audio_id)
        if not audio:
            raise HTTPException(404, "Audio no encontrado")
        return FileResponse(f"{audio_path}/{audio['filename']}", media_type=audio["content_type"])

    @app.delete("/api/audios/{audio_id}", dependencies=[Depends(auth)])
    def delete_audio(audio_id: int):
        audio = store.delete_audio(audio_id)
        if audio:
            try:
                Path(audio_path, audio["filename"]).unlink()
            except FileNotFoundError:
                pass
        return {"ok": True}

    @app.get("/api/stats", dependencies=[Depends(auth)])
    def stats():
        return store.stats()

    @app.get("/api/rules", dependencies=[Depends(auth)])
    def list_rules():
        return store.rules()

    @app.post("/api/rules", dependencies=[Depends(auth)])
    def add_rule(body: RuleIn):
        return {"id": store.add_rule(body.text.strip())}

    @app.delete("/api/rules/{rule_id}", dependencies=[Depends(auth)])
    def delete_rule(rule_id: int):
        store.delete_rule(rule_id)
        return {"ok": True}

    @app.post("/api/rules/suggest", dependencies=[Depends(auth)])
    def suggest_rules():
        try:
            return {"suggestions": drafter_.suggest_rules()}
        except NoCredentials as e:
            raise HTTPException(422, f"Esto necesita la API de Claude. {e}") from e

    # --- Entrenar: práctica y "¿lo dirías tú?" -------------------------------
    @app.get("/api/practice/next", dependencies=[Depends(auth)])
    def practice_next():
        return {"item": store.next_practice(), "counts": store.practice_counts()}

    @app.post("/api/practice/{practice_id}", dependencies=[Depends(auth)])
    def practice_answer(practice_id: int, body: PracticeIn):
        answer = (body.answer or "").strip() or None
        if not store.answer_practice(practice_id, answer):
            raise HTTPException(404, "No existe ese mensaje")
        return {"ok": True}

    @app.get("/api/train/next", dependencies=[Depends(auth)])
    def train_next():
        det = drafter_.detector()
        labeled = {l["text"] for l in store.labels()}
        text = learn.training_item(det, store.own_texts(), store.incoming_texts(), labeled)
        return {"text": text, "labeled": len(labeled)}

    @app.post("/api/train", dependencies=[Depends(auth)])
    def train_label(body: LabelIn):
        store.add_label(body.text.strip(), body.is_me)
        return {"ok": True, "labeled": len(store.labels())}

    @app.get("/api/contact-words", dependencies=[Depends(auth)])
    def contact_words():
        return drafter_.contact_words()

    # --- Entrevista de criterio -------------------------------------------
    def _progress() -> dict:
        answers = store.answers()
        answered = sum(1 for a in answers if a["answer"])
        return {"answered": answered, "skipped": len(answers) - answered, "total": len(interview.QUESTIONS)}

    @app.get("/api/interview/next", dependencies=[Depends(auth)])
    def interview_next():
        done = {a["question_id"] for a in store.answers()}
        q = interview.next_question(done)
        return {"question": interview.as_dict(q) if q else None, "progress": _progress()}

    @app.get("/api/interview/answers", dependencies=[Depends(auth)])
    def interview_answers():
        by_id = {a["question_id"]: a["answer"] for a in store.answers()}
        return [
            {**interview.as_dict(q), "answer": by_id.get(q.id)} for q in interview.QUESTIONS if q.id in by_id
        ]

    @app.post("/api/interview/answer", dependencies=[Depends(auth)])
    def interview_answer(body: AnswerIn):
        if body.question_id not in interview.BY_ID:
            raise HTTPException(404, "Pregunta no encontrada")
        answer = (body.answer or "").strip() or None
        store.save_answer(body.question_id, answer)
        return {"ok": True, "progress": _progress()}

    @app.post("/api/interview/reset", dependencies=[Depends(auth)])
    def interview_reset():
        store.reset_interview()
        return {"ok": True}

    @app.post("/api/interview/synthesize", dependencies=[Depends(auth)])
    def interview_synthesize():
        try:
            return drafter_.synthesize_interview()
        except NoCredentials as e:
            raise HTTPException(422, f"Esto necesita la API de Claude. {e} Tus respuestas quedan guardadas.") from e
        except RuntimeError as e:
            raise HTTPException(422, str(e)) from e

    @app.get("/api/criterio", dependencies=[Depends(auth)])
    def get_criterio():
        return {"text": store.get_profile("criterio")}

    @app.put("/api/criterio", dependencies=[Depends(auth)])
    def put_criterio(body: ProfileIn):
        store.set_profile("criterio", body.text.strip())
        return {"ok": True}

    # App web: la ruta /share recibe lo que compartes desde WhatsApp (Web Share Target).
    @app.get("/share")
    def share():
        return FileResponse(STATIC / "index.html")

    app.mount("/", StaticFiles(directory=STATIC, html=True), name="static")
    return app
