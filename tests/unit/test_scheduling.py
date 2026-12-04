"""Horários: leitura de datas, detecção pela IA, lembretes e encerramento automático."""

from datetime import timedelta
from zoneinfo import ZoneInfo

import pytest

from app.domain.models import Message
from app.services.notify import TEMPLATE_REMINDER
from app.services.scheduling import parse_schedule, parse_when
from tests.conftest import GUEST, HOST, NOW, guest_msg, tap

SP = ZoneInfo("America/Sao_Paulo")
LOCAL_NOW = NOW.astimezone(SP)  # 04/12/2026 12h


@pytest.mark.parametrize(
    ("date", "time", "expected"),
    [
        ("10/12", "15h", (2026, 12, 10, 15, 0)),
        ("10/12", "15h30", (2026, 12, 10, 15, 30)),
        ("10/12", "15:30", (2026, 12, 10, 15, 30)),
        ("5/1", "11", (2027, 1, 5, 11, 0)),  # janeiro já passou: próximo ano
        ("10/12/27", "9h", (2027, 12, 10, 9, 0)),
    ],
)
def test_parse_when(date, time, expected):
    when = parse_when(date, time, LOCAL_NOW)
    assert (when.year, when.month, when.day, when.hour, when.minute) == expected


@pytest.mark.parametrize(("date", "time"), [("32/12", "15h"), ("10/12", "25h"), ("amanhã", "10h")])
def test_parse_when_invalido(date, time):
    assert parse_when(date, time, LOCAL_NOW) is None


def test_parse_schedule():
    found = parse_schedule("CHECKIN 2026-12-10 15:00\nCheckout cancelado\nlixo", SP)
    assert found[0] == ("checkin", LOCAL_NOW.replace(day=10, hour=15))
    assert found[1] == ("checkout", None)
    assert parse_schedule("NADA", SP) == []


def test_lembretes_4h_e_1h_antes_enviados_uma_vez(support, stays, messenger, clock, guest_stay):
    checkin = NOW + timedelta(hours=10)
    support.scheduling.set_time(guest_stay, "checkin", checkin)

    clock.now = checkin - timedelta(hours=4)
    support.scheduling.tick()
    support.scheduling.tick()
    assert messenger.templates == [(GUEST, TEMPLATE_REMINDER["checkin"], ["Maria", "04/12", "22h"])]

    clock.now = checkin - timedelta(hours=1)
    support.scheduling.tick()
    assert len(messenger.templates) == 2


def test_lembrete_que_ja_passou_nao_e_agendado(support, stays, guest_stay):
    support.scheduling.set_time(guest_stay, "checkout", NOW + timedelta(hours=2))
    assert len(stays.due_reminders(NOW + timedelta(days=1))) == 1  # só o de 1h antes


def test_novo_horario_substitui_lembretes(support, stays, guest_stay):
    support.scheduling.set_time(guest_stay, "checkin", NOW + timedelta(hours=10))
    support.scheduling.set_time(guest_stay, "checkin", NOW + timedelta(hours=20))
    assert len(stays.due_reminders(NOW + timedelta(days=2))) == 2


def test_encerra_sozinha_2_dias_depois_do_checkout(support, stays, messenger, clock, guest_stay):
    stays.set_time(guest_stay.id, "checkout", NOW)

    clock.now = NOW + timedelta(days=1)
    support.scheduling.tick()
    assert stays.active(GUEST)

    clock.now = NOW + timedelta(days=2, minutes=1)
    support.scheduling.tick()
    assert stays.active(GUEST) == []
    assert messenger.templates == []  # sem agradecimento


def test_ia_detecta_horario_e_pede_confirmacao(
    support, fake_ai, repo, messenger, stays, guest_stay
):
    repo.save_if_new(Message(id="h", phone=HOST, text="#hospedes", role="guest", created_at=NOW))
    replies = iter(["Combinado, te espero às 15h!", "CHECKIN 2026-12-10 15:00"])
    fake_ai.generate_reply = lambda system, messages: next(replies)

    support.handle(guest_msg("Posso chegar dia 10 às 15h?"))

    to, body, buttons = messenger.options[-1]
    assert to == HOST and "Check-in de Maria (Casa Teste): 10/12 às 15h" in body
    assert stays.get(guest_stay.id).checkin_at is None  # só grava depois de confirmar

    support.handle(tap(buttons[0][0]))
    assert stays.get(guest_stay.id).checkin_at == LOCAL_NOW.replace(day=10, hour=15)


def test_ia_nao_e_chamada_sem_sinal_de_horario(support, fake_ai, guest_stay):
    support.handle(guest_msg("Tem toalha?"))
    assert len(fake_ai.calls) == 1  # só a resposta, sem leitura de horários
