from app import examples, redlist, style

OWN = ["wena pedro", "sii vamos jaja 👍", "dale te transfiero en la tarde", "ya po nos vemos"]


def test_fingerprint_measures_traits():
    fp = style.fingerprint(OWN, [60, 240])
    assert fp["messages"] == 4
    assert fp["starts_uppercase"] == 0.0
    assert fp["ends_with_period"] == 0.0
    assert "👍" in fp["top_emojis"]
    assert fp["median_reply_minutes"] == 2.5
    assert "Largo típico" in style.describe(fp)


def test_distance_prefers_matching_style():
    fp = style.fingerprint(OWN)
    casual = "dale nos vemos"
    formal = "Estimado Pedro, le agradezco su mensaje. Quedo atento a su respuesta."
    assert style.distance(casual, fp) < style.distance(formal, fp)


def test_redlist_detects_topics():
    assert redlist.detect("me pasai la plata del asado") == ["dinero"]
    assert "salud" in redlist.detect("estoy con fiebre, voy al médico")
    assert "discusiones" in redlist.detect("estoy chato de que no me contestes, me fallaste")
    assert "personales" in redlist.detect("terminamos con mi polola")
    assert redlist.detect("dejame tranquila") == ["discusiones"]
    assert redlist.detect("déjame en paz, no quiero hablar") == ["discusiones"]
    assert redlist.detect("vamos a la pega mañana?") == []


def test_examples_ranks_similar_and_same_contact():
    pairs = [
        {"contact": "Ana", "incoming": "vamos al cine mañana?", "reply": "dale"},
        {"contact": "Pedro", "incoming": "qué hora es la reunión", "reply": "a las 10"},
        {"contact": "Pedro", "incoming": "vamos a la pega mañana?", "reply": "sii"},
    ]
    top = examples.most_similar("vamos mañana a la pega?", pairs, contact="Pedro", k=2)
    assert top[0]["reply"] == "sii"
