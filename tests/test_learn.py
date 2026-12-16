from fastapi.testclient import TestClient

from app import learn
from app.config import Settings
from app.db import Store
from app.main import create_app

H = {"Authorization": "Bearer secreto"}

CHAT = ("[12/13/26, 9:00:00 PM] Flo: qué haces mañana?\n"
        "[12/13/26, 9:05:00 PM] Tú: <mensaje de voz omitido>\n"
        "[12/13/26, 9:06:00 PM] Flo: vamos al cine?\n"
        "[12/13/26, 9:07:00 PM] Tú: dale po\n")


def _client():
    store = Store(":memory:")
    s = Settings(app_token="secreto", owner_name="Jorge", db_path=":memory:", model="x", draft_mode="sin_api")
    return TestClient(create_app(s, store)), store


def test_mine_edits_finds_repeated_changes():
    edits = [{"proposed": "Estoy llegando.", "sent": "toy llegando"},
             {"proposed": "Estoy en la casa.", "sent": "toy en la casa"},
             {"proposed": "Ya voy.", "sent": "ya voy"}]
    rules = learn.mine_edits(edits)
    assert any(r.startswith('Escribir "toy" en vez de "estoy"') for r in rules)
    assert "No terminar los mensajes con punto" in rules
    assert "Empezar los mensajes con minúscula" in rules
    assert learn.rule_swaps(['Escribir "toy" en vez de "estoy" (lo cambiaste 2 veces)']) == [("estoy", "toy")]


def test_contact_words():
    by = {"Pechi": ["wn vamos al estadio wn"] * 20, "Flo": ["amor te amo amor"] * 20}
    cw = learn.contact_words(by)
    assert "wn" in cw["Pechi"]["words"] and "amor" in cw["Flo"]["words"]


def test_practice_flow_creates_examples():
    client, store = _client()
    r = client.post("/api/import", headers=H, files={"file": ("c.txt", CHAT.encode())}, data={"owner": "Tú"}).json()
    assert r["practice"] == 1
    p = client.get("/api/practice/next", headers=H).json()
    assert p["item"]["incoming"] == "qué haces mañana?" and p["counts"]["pending"] == 1
    client.post(f"/api/practice/{p['item']['id']}", headers=H, json={"answer": "nada amor y tu"})
    assert client.get("/api/practice/next", headers=H).json()["item"] is None
    assert any(x["reply"] == "nada amor y tu" and x["source"] == "practice" for x in store.pairs())
    # reimportar no duplica la práctica
    assert client.post("/api/import", headers=H, files={"file": ("c.txt", CHAT.encode())}, data={"owner": "Tú"}).json()["practice"] == 0


def test_training_labels_feed_detector():
    client, store = _client()
    client.post("/api/import", headers=H, files={"file": ("c.txt", CHAT.encode())}, data={"owner": "Tú"})
    t = client.get("/api/train/next", headers=H).json()
    assert t["text"]
    assert client.post("/api/train", headers=H, json={"text": "toy llegando wn", "is_me": True}).json()["labeled"] == 1
    assert {"text": "toy llegando wn", "is_me": 1} in store.labels()


def test_offline_rule_suggestions_and_swap_applied():
    client, store = _client()
    client.post("/api/import", headers=H, files={"file": ("c.txt", CHAT.encode())}, data={"owner": "Tú"})
    for _ in range(2):
        d = client.post("/api/draft", headers=H, json={"contact": "Flo", "message": "vamos al cine?"}).json()
        client.post(f"/api/drafts/{d['id']}/feedback", headers=H, json={"outcome": "edited", "final_text": "dale pos"})
    sug = client.post("/api/rules/suggest", headers=H).json()["suggestions"]
    assert any('"pos" en vez de "po"' in s for s in sug)
    client.post("/api/rules", headers=H, json={"text": sug[0]})
    d = client.post("/api/draft", headers=H, json={"contact": "Flo", "message": "vamos al cine?"}).json()
    assert d["reply"] == "dale pos"
