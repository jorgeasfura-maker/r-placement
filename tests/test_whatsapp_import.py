from datetime import datetime

from app import whatsapp_import as wa
from conftest import ANDROID_CHAT, IOS_CHAT


def test_parses_android_and_skips_system_and_media():
    msgs = wa.parse_messages(ANDROID_CHAT)
    assert [m.sender for m in msgs] == ["Pedro", "Pedro", "Jorge", "Jorge", "Pedro", "Jorge"]
    assert msgs[-1].text == "dale te transfiero en la tarde\nsegunda línea"


def test_parses_ios_with_pm():
    msgs = wa.parse_messages(IOS_CHAT)
    assert msgs[0].ts == datetime(2026, 12, 13, 21, 15, 2)
    assert msgs[1].sender == "Jorge"


def test_builds_pairs_grouping_consecutive_messages():
    pairs, own = wa.build_pairs(ANDROID_CHAT, "jorge")
    assert len(pairs) == 2
    first = pairs[0]
    assert first.contact == "Pedro"
    assert first.incoming == "hola jorge\nvamos a la pega mañana?"
    assert first.reply == "wena pedro\nsii vamos jaja 👍"
    assert first.reply_parts == 2
    assert first.delay_seconds == 240
    assert len(own) == 3


def test_ignores_replies_after_long_gap():
    chat = "01/12/26, 10:00 - Ana: hola\n05/12/26, 10:00 - Jorge: perdón recién veo\n"
    pairs, _ = wa.build_pairs(chat, "Jorge", max_gap_hours=24)
    assert pairs == []


def test_senders_sorted_by_volume():
    assert wa.senders(ANDROID_CHAT) == ["Pedro", "Jorge"]


US_CHAT = """Los mensajes y las llamadas están cifrados de extremo a extremo.
[7/14/26, 6:59:53 PM] - [Llamada]
[10/27/26, 11:51:57 AM] Tú: Esperando el mensaje.… Esto puede demorar un poco.
[10/27/26, 12:06:43 PM] Flo: <mensaje de voz omitido>
[10/27/26, 12:07:00 PM] Flo: <Mensaje de album>
[10/27/26, 12:07:10 PM] Flo: llegaste bien?
[10/27/26, 12:09:10 PM] Tú: [Reenviado] mira esto
[10/27/26, 12:10:10 PM] Tú: sii amor recién
"""


def test_month_first_dates_owner_alias_and_noise():
    msgs = wa.parse_messages(US_CHAT)
    assert [m.text for m in msgs] == ["[audio]", "llegaste bien?", "sii amor recién"]
    assert msgs[1].ts == datetime(2026, 10, 27, 12, 7, 10)
    assert wa.detect_owner(US_CHAT) == "Tú"
    pairs, own = wa.build_pairs(US_CHAT, "Tú")
    assert pairs[0].reply == "sii amor recién" and pairs[0].delay_seconds == 180


def test_audio_answers_become_practice():
    raw = ("[12/13/26, 9:00:00 PM] Flo: <mensaje de voz omitido>\n"
           "[12/13/26, 9:00:10 PM] Flo: qué haces mañana?\n"
           "[12/13/26, 9:05:00 PM] Tú: <mensaje de voz omitido>\n"
           "[12/13/26, 9:06:00 PM] Flo: ya amor\n"
           "[12/13/26, 9:07:00 PM] Tú: te amo\n")
    pairs, own, practice = wa.analyze(raw, "Tú")
    assert practice == [{"contact": "Flo", "incoming": "qué haces mañana?", "ts": "2026-12-13T21:05:00"}]
    assert [(p.incoming, p.reply) for p in pairs] == [("ya amor", "te amo")]
    assert own == ["te amo"]
