import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.db import Store
from app.drafter import CriterioProfile, DraftOutput, SuggestedRules
from app.main import create_app
from conftest import ANDROID_CHAT

H = {"Authorization": "Bearer secreto"}


class FakeLLM:
    def __init__(self):
        self.last_system = self.last_user = None

    def draft(self, system, user):
        self.last_system, self.last_user = system, user
        self.users = getattr(self, "users", []) + [user]
        if "plata" in user:
            return DraftOutput(category="normal", candidates=["ya", "lo veo", "ok"])
        return DraftOutput(
            category="normal",
            candidates=["Estimado Pedro, le confirmo mi asistencia.", "sii vamos", "dale vamos jaja"],
            doubts=None,
        )

    def suggest_rules(self, system, user):
        return SuggestedRules(rules=["Con Pedro no usa mayúscula inicial"])

    def synthesize(self, system, user):
        self.last_synth = user
        return CriterioProfile(summary="Priorizas a tu familia.", rules=["No respondes trabajo el domingo"])


@pytest.fixture
def setup():
    llm = FakeLLM()
    store = Store(":memory:")
    app = create_app(Settings(app_token="secreto", owner_name="Jorge", db_path=":memory:", model="x"), store, llm)
    return TestClient(app), llm, store


def test_requires_token(setup):
    client, _, _ = setup
    assert client.post("/api/draft", json={"contact": "a", "message": "b"}).status_code == 401
    assert client.get("/api/health").status_code == 200


def test_import_draft_and_feedback_flow(setup):
    client, llm, store = setup
    r = client.post("/api/import", headers=H, files={"file": ("chat.txt", ANDROID_CHAT.encode())}, data={"owner": "Jorge"})
    assert r.status_code == 200, r.text
    assert r.json() == {"contact": "Pedro", "pairs": 2, "own_messages": 3, "practice": 0}

    r = client.post("/api/draft", headers=H, json={"contact": "Pedro", "message": "vamos a la pega mañana?"})
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["reply"] != "Estimado Pedro, le confirmo mi asistencia."  # el juez descarta la versión formal
    assert d["category"] == "normal"
    # el mensaje recibido va delimitado como dato y con ejemplos reales
    assert "<mensaje_recibido>" in llm.last_user and "<respuesta_real>" in llm.last_user

    r = client.post(f"/api/drafts/{d['id']}/feedback", headers=H, json={"outcome": "edited", "final_text": "sii po vamos"})
    assert r.status_code == 200
    assert any(p["reply"] == "sii po vamos" and p["source"] == "approved" for p in store.pairs())
    assert client.get("/api/stats", headers=H).json()["Pedro"]["edited"] == 1


def test_redlist_overrides_model_category(setup):
    client, _, _ = setup
    d = client.post("/api/draft", headers=H, json={"contact": "Pedro", "message": "me pasai la plata?"}).json()
    assert d["category"] == "lista_roja"
    assert d["red_topics"] == ["dinero"]
    assert d["warning"]


def test_import_rejects_unknown_owner(setup):
    client, _, _ = setup
    r = client.post("/api/import", headers=H, files={"file": ("c.txt", ANDROID_CHAT.encode())}, data={"owner": "Luis"})
    assert r.status_code == 400


def test_rules_and_suggestions(setup):
    client, _, _ = setup
    rid = client.post("/api/rules", headers=H, json={"text": "No acepto reuniones antes de las 9"}).json()["id"]
    assert client.get("/api/rules", headers=H).json()[0]["id"] == rid
    assert client.post("/api/rules/suggest", headers=H).json() == {"suggestions": []}  # sin correcciones aún
    client.delete(f"/api/rules/{rid}", headers=H)
    assert client.get("/api/rules", headers=H).json() == []


def test_share_target_serves_app(setup):
    client, _, _ = setup
    r = client.get("/share?text=hola")
    assert r.status_code == 200 and "R-PLACEMENT" in r.text


def test_interview_flow_feeds_drafts(setup):
    client, llm, _ = setup
    first = client.get("/api/interview/next", headers=H).json()
    assert first["question"]["id"] == "v01" and first["progress"]["total"] >= 40

    client.post("/api/interview/answer", headers=H, json={"question_id": "v01", "answer": "tranquilo, leal, tallero"})
    client.post("/api/interview/answer", headers=H, json={"question_id": "v02", "answer": None})  # saltada
    nxt = client.get("/api/interview/next", headers=H).json()
    assert nxt["question"]["id"] == "v03"
    assert nxt["progress"]["answered"] == 1 and nxt["progress"]["skipped"] == 1

    r = client.post("/api/interview/answer", headers=H, json={"question_id": "s01", "answer": "uh no puedo, tengo otro plan po"})
    assert r.status_code == 200
    assert client.post("/api/interview/answer", headers=H, json={"question_id": "zz", "answer": "x"}).status_code == 404

    proposal = client.post("/api/interview/synthesize", headers=H).json()
    assert proposal["rules"] == ["No respondes trabajo el domingo"]
    assert "tranquilo, leal, tallero" in llm.last_synth

    client.put("/api/criterio", headers=H, json={"text": "Priorizas a tu familia y no trabajas el domingo."})
    client.post("/api/draft", headers=H, json={"contact": "Pedro", "message": "vamos a un asado el sábado?"})
    assert "no trabajas el domingo" in llm.last_system  # el perfil confirmado se usa al redactar
    assert "tengo otro plan po" in llm.last_user  # la situación respondida sirve de ejemplo

    client.post("/api/interview/reset", headers=H)
    assert client.get("/api/interview/next", headers=H).json()["progress"]["answered"] == 0


def test_contact_nickname_resolves_and_reaches_prompt(setup):
    client, llm, _ = setup
    client.post("/api/import", headers=H, files={"file": ("chat.txt", ANDROID_CHAT.encode())}, data={"owner": "Jorge"})
    r = client.put("/api/contacts/Pedro", headers=H,
                   json={"real_name": "José Pedro", "nickname": "Pechi", "relation": "amigo"})
    assert r.json()["nickname"] == "Pechi"
    assert client.get("/api/contacts", headers=H).json()[0]["nickname"] == "Pechi"
    d = client.post("/api/draft", headers=H, json={"contact": "pechi", "message": "vamos a la pega?"}).json()
    assert d["contact"] == "Pedro"  # el apodo se resuelve al contacto de WhatsApp
    assert 'le dice "Pechi"' in llm.last_system and "José Pedro" in llm.last_system


class NoCredsLLM(FakeLLM):
    def draft(self, system, user):
        from app.drafter import NoCredentials
        raise NoCredentials("No hay credencial de Claude configurada.")

    synthesize = draft


def test_offline_mode_returns_your_real_replies():
    store = Store(":memory:")
    app = create_app(Settings(app_token="secreto", owner_name="Jorge", db_path=":memory:", model="x"), store, NoCredsLLM())
    client = TestClient(app)
    client.post("/api/import", headers=H, files={"file": ("chat.txt", ANDROID_CHAT.encode())}, data={"owner": "Jorge"})
    d = client.post("/api/draft", headers=H, json={"contact": "Pedro", "message": "vamos mañana a la pega?"}).json()
    assert d["mode"] == "sin_api"
    assert d["reply"] == "wena pedro\nsii vamos jaja 👍"
    assert d["matches"][0]["original"].startswith("hola jorge")
    assert "Modo sin API" in d["notice"]
    client.post("/api/interview/answer", headers=H, json={"question_id": "v01", "answer": "tranquilo"})
    r = client.post("/api/interview/synthesize", headers=H)
    assert r.status_code == 422 and "API" in r.json()["detail"]


def test_sin_api_setting_skips_claude():
    store = Store(":memory:")
    app = create_app(Settings(app_token="secreto", owner_name="Jorge", db_path=":memory:", model="x", draft_mode="sin_api"), store)
    client = TestClient(app)
    d = client.post("/api/draft", headers=H, json={"contact": "Ana", "message": "hola"}).json()
    assert d["mode"] == "sin_api" and d["reply"] == ""


def test_audios_upload_suggest_and_delete(tmp_path):
    db = str(tmp_path / "rp.db")
    store = Store(db)
    client = TestClient(create_app(Settings(app_token="secreto", owner_name="Jorge", db_path=db, model="x", draft_mode="sin_api"), store))
    r = client.post("/api/audios", headers=H, files={"file": ("a.webm", b"OggS-fake-audio", "audio/webm")},
                    data={"title": "Estoy manejando", "keywords": "dónde estás, llegaste"})
    assert r.status_code == 200, r.text
    audio = r.json()
    assert client.get(f"/api/audios/{audio['id']}/file", headers=H).content == b"OggS-fake-audio"
    assert client.post("/api/audios", headers=H, files={"file": ("x.exe", b"MZ", "application/octet-stream")},
                       data={"title": "x"}).status_code == 415

    d = client.post("/api/draft", headers=H, json={"contact": "Flo", "message": "amor dónde estás?"}).json()
    assert d["suggested_audio"]["title"] == "Estoy manejando"
    d = client.post("/api/draft", headers=H, json={"contact": "Flo", "message": "me pasai plata? dónde estás"}).json()
    assert d["suggested_audio"] is None  # lista roja: nunca sugiere audio
    d = client.post("/api/draft", headers=H, json={"contact": "Flo", "message": "qué vamos a comer"}).json()
    assert d["suggested_audio"] is None

    client.delete(f"/api/audios/{audio['id']}", headers=H)
    assert client.get("/api/audios", headers=H).json() == []
    assert list((tmp_path / "audios").iterdir()) == []


def test_reimport_does_not_duplicate(setup):
    client, _, store = setup
    for _ in range(2):
        client.post("/api/import", headers=H, files={"file": ("chat.txt", ANDROID_CHAT.encode())}, data={"owner": "Jorge"})
    assert len([p for p in store.pairs() if p["source"] == "import"]) == 2
    assert len(store.own_texts("Pedro")) == 3


def test_import_runs_shadow_and_feeds_blind_test(setup):
    client, llm, store = setup
    client.post("/api/import", headers=H, files={"file": ("chat.txt", ANDROID_CHAT.encode())}, data={"owner": "Jorge"})
    s = client.get("/api/shadow", headers=H).json()
    assert s["by_mode"]["claude"]["runs"] == 2
    # el agente no ve tu respuesta real al mensaje que está respondiendo
    plata = [u for u in llm.users if "<mensaje_recibido>\ny me pasai la plata" in u]
    assert plata and "dale te transfiero" not in plata[0]
    r = client.get("/api/blind/round", headers=H)
    assert r.status_code == 200, r.text
    rd = r.json()
    assert len(rd["options"]) == 2 and rd["options"][0] != rd["options"][1]
    g = client.post(f"/api/blind/{rd['id']}/guess", headers=H, json={"choice": 0}).json()
    assert g["correct"] == (g["real_index"] == 0)
    assert client.get("/api/blind/stats", headers=H).json()["weeks"][0]["rounds"] == 1


def test_blind_test_needs_claude_drafts():
    store = Store(":memory:")
    client = TestClient(create_app(Settings(app_token="secreto", owner_name="Jorge", db_path=":memory:", model="x", draft_mode="sin_api"), store))
    client.post("/api/import", headers=H, files={"file": ("chat.txt", ANDROID_CHAT.encode())}, data={"owner": "Jorge"})
    assert client.get("/api/shadow", headers=H).json()["by_mode"]["sin_api"]["runs"] == 1  # la respuesta sobre plata no se reutiliza
    assert client.get("/api/blind/round", headers=H).status_code == 409


def test_draft_uses_thread_context_and_rhythm(setup):
    client, llm, _ = setup
    client.post("/api/import", headers=H, files={"file": ("chat.txt", ANDROID_CHAT.encode())}, data={"owner": "Jorge"})
    thread = ("[13/12/26, 9:00:00 p. m.] Pedro: oye el sábado hay asado\n"
              "[13/12/26, 9:01:00 p. m.] Jorge: buena\n"
              "[13/12/26, 9:02:00 p. m.] Pedro: vamos a la pega mañana?\n")
    d = client.post("/api/draft", headers=H, json={"contact": "Pedro", "message": thread, "hour": 21, "weekday": 5}).json()
    assert d["context_used"] == 2
    assert "<contexto>" in llm.last_user and "sábado hay asado" in llm.last_user
    assert "<mensaje_recibido>\nvamos a la pega mañana?" in llm.last_user
    assert d["parts"] and "quick_reply" in d and "send_hint" in d
    d2 = client.post("/api/draft", headers=H, json={"contact": "Pedro", "message": "y?", "context": ["Pedro: vamos al cine"]}).json()
    assert d2["context_used"] == 1


def test_detector_endpoints(setup):
    client, _, _ = setup
    assert client.post("/api/detector/check", headers=H, json={"text": "hola"}).status_code == 409
    info = client.get("/api/detector", headers=H).json()
    assert info["ready"] is False
    p = client.get("/api/profile", headers=H).json()
    assert "rhythm" in p


def test_offline_never_reuses_red_list_replies():
    store = Store(":memory:")
    client = TestClient(create_app(Settings(app_token="secreto", owner_name="Jorge", db_path=":memory:", model="x", draft_mode="sin_api"), store))
    client.post("/api/import", headers=H, files={"file": ("chat.txt", ANDROID_CHAT.encode())}, data={"owner": "Jorge"})
    d = client.post("/api/draft", headers=H, json={"contact": "Pedro", "message": "me pasai lo del asado"}).json()
    texts = [d["reply"]] + [a["text"] for a in d["alternatives"]]
    assert not any("transfiero" in t for t in texts)


def test_local_only_needs_no_key_and_no_api():
    store = Store(":memory:")
    app = create_app(Settings(app_token="", owner_name="Jorge", db_path=":memory:", model="x", local_only=True), store, FakeLLM())
    client = TestClient(app, client=("127.0.0.1", 50000))
    h = client.get("/api/health").json()
    assert h["local_only"] is True and h["api"] is False
    client.post("/api/import", files={"file": ("chat.txt", ANDROID_CHAT.encode())}, data={"owner": "Jorge"})
    d = client.post("/api/draft", json={"contact": "Pedro", "message": "vamos a la pega mañana?"}).json()
    assert d["mode"] == "sin_api" and "API" not in d["notice"]
    # desde otro equipo de la red sí pide clave
    other = TestClient(app, client=("192.168.1.20", 50000))
    assert other.post("/api/draft", json={"contact": "Pedro", "message": "hola"}).status_code == 401
