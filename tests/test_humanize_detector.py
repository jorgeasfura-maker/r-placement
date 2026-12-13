import random

from app import detector, humanize, whatsapp_import as wa


def _mine():
    rng = random.Random(0)
    base = ["toy llegando wn", "q onda wn", "sii vamos", "jajajaj", "ya po", "toy en la casa",
            "xq no vienes", "dale wn nos vemos", "q lata wn", "tambien voy", "despues te digo",
            "weeena", "toy cansado", "q hora es", "aqui toy"]
    return [rng.choice(base) + rng.choice(["", " jaja", " 😂", ""]) for _ in range(200)]


def _others():
    rng = random.Random(1)
    base = ["Hola, ¿cómo estás?", "Estoy en reunión, te llamo después.", "¿Qué hora es la junta?",
            "Perfecto, nos vemos mañana.", "Gracias por avisar.", "¿Vienes a la comida del domingo?",
            "Te mando el documento en un rato.", "Ok, quedo atento."]
    return [rng.choice(base) for _ in range(200)]


def test_learn_quirks_finds_variants_and_accent_drop():
    q = humanize.learn_quirks(_mine())
    swaps = {s["standard"]: s["variant"] for s in q["swaps"]}
    assert swaps.get("estoy") == "toy"
    assert swaps.get("que") == "q"
    assert q["accent_drop_rate"] >= 0.6
    assert "weeena" in q["elongations"]


def test_apply_and_split():
    pairs = [{"reply": "a\nb", "reply_parts": 2, "delay_seconds": 30, "ts": "2026-12-01T21:10:00"} for _ in range(10)]
    prof = humanize.learn(pairs, _mine())
    out = humanize.apply("Estoy llegando. ¿Qué dices? También voy.", prof)
    assert out.startswith("toy llegando")
    assert "¿" not in out and not out.endswith(".")
    assert "tambien" in out
    parts = humanize.split_parts("toy llegando. tambien voy", prof)
    assert len(parts) == 2
    assert "noche" in humanize.send_hint(prof, 22)


def test_quick_suggestion():
    prof = {"quick_rate": 0.3}
    similar = [{"reply": "jajajaj"}, {"reply": "jajajaj"}, {"reply": "[sticker]"}, {"reply": "ya voy"}]
    assert humanize.quick_suggestion(similar, prof) == "jajajaj"
    assert humanize.quick_suggestion([{"reply": "ya voy a ir"}] * 5, prof) is None


def test_detector_separates_you_from_others():
    det = detector.train(_mine(), _others())
    assert det.ready and det.accuracy >= 0.9
    assert det.score("toy llegando wn") > 0.5
    assert det.score("Perfecto, quedo atento a su respuesta.") < 0.5


def test_split_thread_and_stickers():
    raw = ("[12/1/26, 9:00:00 PM] Flo: hola amor\n"
           "[12/1/26, 9:01:00 PM] Tú: holi\n"
           "[12/1/26, 9:02:00 PM] Flo: vamos al cine?\n"
           "[12/1/26, 9:02:30 PM] Flo: o te da lata\n"
           "[12/1/26, 9:03:00 PM] Tú: ‎sticker omitido\n")
    incoming, ctx = wa.split_thread(raw, "Jorge")
    assert incoming == "vamos al cine?\no te da lata"
    assert ctx == ["Flo: hola amor", "Tú: holi"]
    pairs, own = wa.build_pairs(raw, "Tú")
    assert pairs[-1].reply == "[sticker]"
    assert wa.split_thread("solo un mensaje", "Jorge") == ("solo un mensaje", [])
