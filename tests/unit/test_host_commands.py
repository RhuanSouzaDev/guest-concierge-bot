"""Comandos e menus da anfitriã."""

from datetime import timedelta

from app.services.notify import TEMPLATE_THANKS, TEMPLATE_WELCOME
from tests.conftest import GUEST, HOST, NOW, host_msg, tap


def _last_text(messenger) -> str:
    return next(t for p, t in reversed(messenger.sent) if p == HOST)


def test_cadastra_com_numero_da_casa(support, stays, messenger):
    support.handle(host_msg("#hospede +55 11 98888-7777 Maria Silva 1"))

    [stay] = stays.active(GUEST)
    assert (stay.guest_name, stay.house_id) == ("Maria Silva", "casa-teste")
    _, body, buttons = messenger.options[-1]
    assert "Maria Silva cadastrada em Casa Teste" in body
    assert buttons[0] == (f"apr:{stay.id}", "Enviar")


def test_numero_sem_ddi_assume_brasil(support, stays):
    support.handle(host_msg("#hospede 11988887777 Maria 2"))
    assert stays.active(GUEST)[0].house_id == "chale-serra"


def test_cadastro_sem_casa_mostra_lista_e_toque_cadastra(support, stays, messenger):
    support.handle(host_msg("#hospede 5511988887777 Maria Silva"))

    _, body, options = messenger.options[-1]
    assert "Para qual casa é Maria Silva" in body
    assert [t for _, t in options] == ["Casa Teste", "Chalé Serra"]

    support.handle(tap(options[1][0]))
    assert stays.active(GUEST)[0].house_id == "chale-serra"


def test_contato_encaminhado_pede_a_casa(support, stays, messenger):
    support.handle(host_msg(kind="contact", contacts=((GUEST, "Maria Silva"),)))

    _, body, options = messenger.options[-1]
    assert f"+{GUEST}" in body and options[0][0] == f"cad:{GUEST}:casa-teste:Maria Silva"


def test_nao_duplica_mesma_casa_mas_aceita_outra(support, stays, messenger):
    support.handle(host_msg("#hospede 5511988887777 Maria 1"))
    support.handle(host_msg("#hospede 5511988887777 Maria 1"))
    assert "já tem hospedagem ativa" in _last_text(messenger)

    support.handle(host_msg("#hospede 5511988887777 Maria 2"))
    assert len(stays.active(GUEST)) == 2
    assert "Agora são 2 hospedagens ativas" in messenger.options[-1][1]


def test_apresentacao_cita_so_o_primeiro_nome(support, messenger, guest_stay):
    support.handle(tap(f"apr:{guest_stay.id}"))
    assert messenger.templates == [(GUEST, TEMPLATE_WELCOME, ["Maria"])]


def test_hospedes_mostra_ativas_e_pausa(support, repo, stays, messenger, guest_stay):
    stays.set_time(guest_stay.id, "checkin", NOW + timedelta(days=6))  # 10/12 12h em Brasília
    repo.set_paused(GUEST, True)

    support.handle(host_msg("#hospedes"))

    text = _last_text(messenger)
    assert "Maria Silva — +5511988887777 — Casa Teste" in text
    assert "Check-in 10/12 às 12h · Check-out a combinar" in text
    assert "bot pausado (#retomar 5511988887777)" in text


def test_historico_mostra_ativas_e_encerradas(support, stays, messenger):
    old = stays.create("5521977776666", "João", "chale-serra", NOW - timedelta(days=30))
    stays.close(old.id, NOW)
    stays.create(GUEST, "Maria Silva", "casa-teste", NOW)

    support.handle(host_msg("#historico"))

    lines = _last_text(messenger).splitlines()
    assert lines[1].startswith("1. ✅ Maria Silva — Casa Teste")
    assert lines[2].startswith("2. ⬜ João — Chalé Serra")


def test_historico_por_numero(support, stays, messenger):
    stays.create("5521977776666", "João", "chale-serra", NOW)
    stays.create(GUEST, "Maria Silva", "casa-teste", NOW)

    support.handle(host_msg("#historico 11 98888-7777"))

    text = _last_text(messenger)
    assert "Maria" in text and "João" not in text


def test_checkout_com_uma_hospedagem_agradece_e_encerra(support, stays, messenger, guest_stay):
    support.handle(host_msg("#checkout 5511988887777"))

    assert stays.active(GUEST) == []
    assert messenger.templates == [(GUEST, TEMPLATE_THANKS, ["Maria"])]
    assert "agradecimento enviado" in _last_text(messenger)


def test_checkout_com_varias_hospedagens_pergunta_qual(support, stays, messenger, guest_stay):
    other = stays.create(GUEST, "Maria Silva", "chale-serra", NOW)

    support.handle(host_msg("#checkout 5511988887777"))

    _, _, options = messenger.options[-1]
    assert options == [(f"fim:{guest_stay.id}", "Casa Teste"), (f"fim:{other.id}", "Chalé Serra")]
    assert messenger.templates == []

    support.handle(tap(f"fim:{other.id}"))
    assert [s.house_id for s in stays.active(GUEST)] == ["casa-teste"]


def test_checkout_sem_numero_lista_todas(support, stays, messenger, guest_stay):
    stays.create("5521977776666", "João", "chale-serra", NOW)
    support.handle(host_msg("#checkout"))
    assert len(messenger.options[-1][2]) == 2


def test_checkin_por_comando_agenda_lembretes(support, stays, messenger, guest_stay):
    support.handle(host_msg("#checkin 5511988887777 10/12 15h"))

    stay = stays.get(guest_stay.id)
    assert stay.checkin_at == NOW.replace(day=10, hour=18)  # 15h Brasília = 18h UTC
    assert "Check-in de Maria (Casa Teste): 10/12 às 15h" in _last_text(messenger)
    assert len(stays.due_reminders(NOW + timedelta(days=7))) == 2


def test_checkin_cancelar(support, stays, guest_stay):
    support.handle(host_msg("#checkin 5511988887777 10/12 15:00"))
    support.handle(host_msg("#checkin 5511988887777 cancelar"))
    assert stays.get(guest_stay.id).checkin_at is None
    assert stays.due_reminders(NOW + timedelta(days=7)) == []


def test_retomar(support, repo, messenger):
    repo.set_paused(GUEST, True)
    support.handle(host_msg("#retomar +55 11 98888-7777"))
    assert not repo.is_paused(GUEST)
    assert _last_text(messenger) == f"Bot reativado para +{GUEST}."


def test_comando_desconhecido(support, messenger, fake_ai):
    support.handle(host_msg("oi bot"))
    assert "#ajuda" in _last_text(messenger)
    assert fake_ai.calls == []
