"""Entrevista guiada: el agente aprende tu criterio (etapa 3 del método).

Tres bloques:
  1. Preguntas abiertas sobre tu forma de ser, prioridades y límites.
  2. Situaciones concretas: ¿qué responderías tú? Tu respuesta se guarda tal cual,
     sirve de ejemplo al redactar y después como prueba de criterio.
  3. Tu voz por persona: cómo cambias al escribirle a cada tipo de contacto.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Question:
    id: str
    block: str  # valores | situacion | voz
    text: str
    hint: str = ""


QUESTIONS: list[Question] = [
    # --- 1. Valores, prioridades y límites ---------------------------------
    Question("v01", "valores", "¿Cómo te describirían tus amigos cercanos en tres palabras? ¿Y alguien del trabajo?"),
    Question("v02", "valores", "¿Qué es lo que más te importa hoy en tu vida, en orden de prioridad?",
             "Por ejemplo: familia, trabajo, salud, un proyecto, amigos."),
    Question("v03", "valores", "¿Qué cosas nunca dirías ni prometerías por mensaje?"),
    Question("v04", "valores", "¿Cómo dices que no? ¿Directo, con una excusa, proponiendo otra cosa, o lo dejas pasar?"),
    Question("v05", "valores", "¿Qué te molesta que te escriban o cómo te molesta que te respondan?"),
    Question("v06", "valores", "¿Eres de responder al tiro o te tomas tu tiempo? ¿Hay horas o días en que no respondes?"),
    Question("v07", "valores", "¿A quién le respondes siempre primero, aunque estés ocupado?"),
    Question("v08", "valores", "¿Qué haces cuando no sabes la respuesta a algo que te preguntan?"),
    Question("v09", "valores", "¿Cómo manejas el humor por escrito? ¿Ironía, tallas, nada?"),
    Question("v10", "valores", "¿Qué valores no negocias? Por ejemplo, puntualidad, honestidad, lealtad."),
    Question("v11", "valores", "¿Hay algo en lo que eres muy flexible y algo en lo que eres muy estricto?"),
    Question("v12", "valores", "Si el agente tiene que elegir entre ser amable y ser breve, ¿qué prefieres?"),

    # --- 2. Situaciones concretas -----------------------------------------
    Question("s01", "situacion", "Un amigo te escribe: \"¿vamos a un asado el sábado?\" y ya tienes otro plan. ¿Qué le respondes?",
             "Escríbelo tal cual lo mandarías."),
    Question("s02", "situacion", "Alguien que no conoces te escribe ofreciéndote un servicio. ¿Qué respondes, si respondes?"),
    Question("s03", "situacion", "Tu jefe o un cliente te escribe un domingo a las 22:00 pidiendo algo para el lunes temprano. ¿Qué respondes?"),
    Question("s04", "situacion", "Un cliente te pide un descuento. ¿Qué le respondes?"),
    Question("s05", "situacion", "Te invitan a una reunión a una hora que no te acomoda. ¿Qué respondes?"),
    Question("s06", "situacion", "Un grupo familiar comparte una cadena o noticia dudosa. ¿Respondes algo?"),
    Question("s07", "situacion", "Un amigo te cuenta que consiguió trabajo nuevo. ¿Qué le escribes?"),
    Question("s08", "situacion", "Alguien te pregunta \"¿estai ocupado?\" sin decir para qué. ¿Qué respondes?"),
    Question("s09", "situacion", "Te recuerdan algo que olvidaste hacer. ¿Cómo te disculpas, si te disculpas?"),
    Question("s10", "situacion", "Un conocido te pide el contacto de otra persona. ¿Qué haces?"),
    Question("s11", "situacion", "Te preguntan tu opinión sobre política o un tema polémico. ¿Qué respondes?"),
    Question("s12", "situacion", "Un proveedor se atrasa con algo que te prometió. ¿Qué le escribes?"),
    Question("s13", "situacion", "Alguien te manda un audio largo y estás en una reunión. ¿Qué respondes?"),
    Question("s14", "situacion", "Te saludan por tu cumpleaños. ¿Cómo agradeces?"),
    Question("s15", "situacion", "Un amigo te pide un favor que te quita una tarde completa. ¿Qué respondes?"),
    Question("s16", "situacion", "Te escriben \"¿te puedo llamar?\". ¿Qué respondes si puedes y qué si no puedes?"),
    Question("s17", "situacion", "Alguien te felicita por un logro tuyo. ¿Qué contestas?"),
    Question("s18", "situacion", "Te piden confirmar asistencia a un evento al que aún no sabes si irás. ¿Qué respondes?"),
    Question("s19", "situacion", "Un compañero de trabajo te pide ayuda con algo que no es tu responsabilidad. ¿Qué respondes?"),
    Question("s20", "situacion", "Te llega un mensaje que no entiendes bien. ¿Qué respondes?"),
    Question("s21", "situacion", "Alguien insiste por tercera vez con algo que ya contestaste. ¿Qué escribes?"),
    Question("s22", "situacion", "Un cliente nuevo te pregunta si tienes disponibilidad esta semana. ¿Qué respondes?"),
    Question("s23", "situacion", "Te mandan una foto o meme sin texto. ¿Respondes algo? ¿Qué?"),
    Question("s24", "situacion", "Te escribe alguien con quien no hablas hace años. ¿Qué respondes?"),
    Question("s25", "situacion", "Te piden tu opinión sobre algo que hizo otra persona y no te gustó. ¿Qué respondes?"),
    Question("s26", "situacion", "Te dicen \"avísame cuando llegues\". ¿Qué escribes al llegar?"),
    Question("s27", "situacion", "Te invitan a un plan que te encanta pero estás cansado. ¿Qué respondes?"),
    Question("s28", "situacion", "Te piden algo urgente que sí puedes hacer. ¿Qué respondes?"),
    Question("s29", "situacion", "Alguien te agradece un favor. ¿Qué contestas?"),
    Question("s30", "situacion", "Un mensaje de un número desconocido dice \"hola, ¿quién eres?\". ¿Qué respondes?"),

    # --- 3. Tu voz con cada tipo de persona ---------------------------------
    Question("t01", "voz", "¿Cómo le escribes a tu familia? Pega o escribe un mensaje típico tuyo."),
    Question("t02", "voz", "¿Cómo le escribes a tus amigos más cercanos? Un mensaje típico."),
    Question("t03", "voz", "¿Cómo le escribes a un cliente o a alguien del trabajo? Un mensaje típico."),
    Question("t04", "voz", "¿Cómo le escribes a alguien que no conoces? Un mensaje típico."),
    Question("t05", "voz", "¿Qué palabras o chilenismos usas mucho? ¿Y cuáles no usarías nunca?",
             "Por ejemplo: po, cachai, wena, al tiro, filo, bacán."),
    Question("t06", "voz", "¿Cómo saludas y cómo te despides según con quién hablas?"),
]

BY_ID = {q.id: q for q in QUESTIONS}

BLOCK_NAMES = {
    "valores": "Tu forma de ser y tus límites",
    "situacion": "¿Qué responderías tú?",
    "voz": "Tu voz con cada persona",
}


def as_dict(q: Question) -> dict:
    return {"id": q.id, "block": q.block, "block_name": BLOCK_NAMES[q.block], "text": q.text, "hint": q.hint}


def next_question(answered_or_skipped: set[str]) -> Question | None:
    for q in QUESTIONS:
        if q.id not in answered_or_skipped:
            return q
    return None


def transcript(answers: list[dict]) -> str:
    """Respuestas en orden, listas para que Claude las sintetice."""
    out = []
    for a in answers:
        q = BY_ID.get(a["question_id"])
        if q and a.get("answer"):
            out.append(f"<respuesta bloque=\"{q.block}\">\n<pregunta>{q.text}</pregunta>\n<dijo>{a['answer']}</dijo>\n</respuesta>")
    return "\n".join(out)


def situation_examples(answers: list[dict]) -> list[dict]:
    """Las situaciones respondidas funcionan como pares mensaje -> respuesta de ejemplo."""
    out = []
    for a in answers:
        q = BY_ID.get(a["question_id"])
        if q and q.block == "situacion" and a.get("answer"):
            out.append({"contact": "entrevista", "incoming": q.text, "reply": a["answer"]})
    return out
