"""Lista roja: temas que el agente nunca responde por su cuenta.

Decidido por jorge: dinero, salud, discusiones y temas personales.
Esta revisión por palabras clave es la primera barrera, rápida y sin costo.
Claude hace una segunda revisión al clasificar cada mensaje.
"""

from __future__ import annotations

import re

RED_TOPICS: dict[str, list[str]] = {
    "dinero": [
        r"plata", r"luca", r"lucas", r"dinero", r"pago", r"pagar", r"pagu[eé]", r"transfer\w*",
        r"pr[eé]stam\w*", r"prest[aá]\w*", r"deuda", r"debo", r"me debes", r"cuenta rut", r"banco",
        r"tarjeta", r"cobr\w*", r"factura", r"sueldo", r"precio", r"cu[aá]nto (?:cuesta|sale|vale)",
        r"\$\s?\d", r"\d+\s?(?:clp|usd|pesos|d[oó]lares)",
    ],
    "salud": [
        r"m[eé]dico", r"doctor\w*", r"hospital", r"cl[ií]nica", r"enferm\w*", r"remedio\w*",
        r"medicamento\w*", r"s[ií]ntoma\w*", r"diagn[oó]stico", r"ex[aá]men(?:es)?", r"urgencia",
        r"licencia m[eé]dica", r"dolor", r"fiebre", r"covid", r"embaraz\w*", r"psic[oó]log\w*",
        r"terapia", r"depresi[oó]n", r"ansiedad",
    ],
    "discusiones": [
        r"enoj\w*", r"molest\w*", r"pelea\w*", r"pele\w*", r"discut\w*", r"discusi[oó]n",
        r"no me (?:hables|escribas)", r"estoy (?:harto|harta|chato|chata)", r"me fallaste",
        r"decepcion\w*", r"reclam\w*", r"por qu[eé] no me (?:contestaste|respondiste)",
        r"d[eé]ja?me tranquil[oa]", r"d[eé]jame en paz", r"no quiero hablar", r"no me hables",
        r"ya no (?:te|me) importa", r"siempre (?:haces|es) lo mismo", r"me tienes (?:chato|chata|harto|harta)",
        r"est[aá]s (?:enojad[oa]|picad[oa])", r"qu[eé] te pasa", r"necesito espacio",
    ],
    "personales": [
        r"te (?:quiero|amo|extra[nñ]o)", r"pareja", r"polol\w*", r"novi[oa]", r"separ\w*",
        r"divorci\w*", r"terminamos", r"secreto", r"conf[ií]o en ti", r"necesito hablar(?:te)?",
        r"falleci\w*", r"funeral", r"muri[oó]", r"p[eé]same",
    ],
}

_COMPILED = {
    topic: re.compile(r"\b(?:" + "|".join(patterns) + r")", re.IGNORECASE)
    for topic, patterns in RED_TOPICS.items()
}


def detect(text: str) -> list[str]:
    """Devuelve los temas de la lista roja que aparecen en el texto."""
    return [topic for topic, rx in _COMPILED.items() if rx.search(text)]
