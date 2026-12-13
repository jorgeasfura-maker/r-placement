import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.db import Store
from app.drafter import DraftOutput, SuggestedRules
from app.main import create_app
from conftest import ANDROID_CHAT

H = {"Authorization": "Bearer secreto"}


class FakeLLM:
    def __init__(self):
        self.last_system = self.last_user = None

    def draft(self, system, user):
        self.last_system, self.last_user = system, user
        if "plata" in user:
            return DraftOutput(category="normal", candidates=["ya", "lo veo", "ok"])
        return DraftOutput(
            category="normal",
            candidates=["Estimado Pedro, le confirmo mi asistencia.", "sii vamos", "dale vamos jaja"],
            doubts=None,
        )

    def suggest_rules(self, system, user):
        return SuggestedRules(rules=["Con Pedro no usa mayúscula inicial"])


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
    assert r.json() == {"contact": "Pedro", "pairs": 2, "own_messages": 3}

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
