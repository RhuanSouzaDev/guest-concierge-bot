"""Atendimento ao hóspede: quem é atendido, encaminhamento, pausa, mídia, eco e várias casas."""

from app.core.exceptions import AIProviderError
from app.domain.models import Message
from app.services.guest_support import ASK_ANYTHING, HANDOFF_FALLBACK, NO_MORE
from app.services.notify import TEMPLATE_HOST_ALERT
from tests.conftest import GUEST, HOST, NOW, guest_msg, incoming, tap


def test_responde_e_salva_historico(support, fake_ai, sent, repo, guest_stay):
    support.handle(guest_msg("Qual o Wi-Fi?"))

    assert sent == [(GUEST, fake_ai.reply)]
    system, history = fake_ai.calls[0]
    assert "Casa Teste" in system
    assert [m.role for m in repo.recent(GUEST, 10)] == ["guest", "bot"]
    assert history[-1].text == "Qual o Wi-Fi?"


def test_numero_sem_hospedagem_ativa_e_ignorado(support, fake_ai, messenger, repo):
    support.handle(guest_msg("Oi, quem é?"))
    assert fake_ai.calls == [] and messenger.sent == [] and messenger.options == []
    assert repo.recent(GUEST, 10) == []  # nem guarda a mensagem de desconhecidos


def test_hospedagem_encerrada_nao_e_atendida(support, fake_ai, stays, guest_stay):
    stays.close(guest_stay.id, NOW)
    support.handle(guest_msg("Oi"))
    assert fake_ai.calls == []


def test_encaminha_pausa_e_avisa_anfitria_por_modelo(support, fake_ai, messenger, repo, guest_stay):
    fake_ai.reply = "Já verifico para você. [ENCAMINHAR]"

    support.handle(guest_msg("O chuveiro quebrou"))

    assert (GUEST, "Já verifico para você.") in messenger.sent
    to, name, params = messenger.templates[0]  # anfitriã sem conversa aberta: só modelo
    assert (to, name) == (HOST, TEMPLATE_HOST_ALERT)
    assert "O chuveiro quebrou" in params[0] and "Maria (Casa Teste)" in params[0]
    assert repo.is_paused(GUEST)


def test_aviso_vai_como_texto_com_janela_aberta(support, fake_ai, messenger, repo, guest_stay):
    repo.save_if_new(Message(id="h1", phone=HOST, text="#hospedes", role="guest", created_at=NOW))
    fake_ai.reply = "[ENCAMINHAR]"

    support.handle(guest_msg("Quero desconto"))

    assert (GUEST, HANDOFF_FALLBACK) in messenger.sent
    assert any(p == HOST and "#retomar" in t for p, t in messenger.sent)
    assert messenger.templates == []


def test_ignora_mensagem_duplicada(support, fake_ai, sent, guest_stay):
    support.handle(guest_msg("Oi", msg_id="wamid.1"))
    support.handle(guest_msg("Oi", msg_id="wamid.1"))
    assert len(fake_ai.calls) == 1 and len(sent) == 1


def test_conversa_pausada_so_salva(support, fake_ai, sent, repo, guest_stay):
    repo.set_paused(GUEST, True)
    support.handle(guest_msg("Alô?"))
    assert fake_ai.calls == [] and sent == []
    assert repo.recent(GUEST, 10)[-1].text == "Alô?"


def test_falha_da_ia_encaminha(support, fake_ai, messenger, repo, guest_stay):
    def boom(system, messages):
        raise AIProviderError("timeout")

    fake_ai.generate_reply = boom
    support.handle(guest_msg("Oi"))

    assert (GUEST, HANDOFF_FALLBACK) in messenger.sent
    assert messenger.templates[0][0] == HOST
    assert repo.is_paused(GUEST)


def test_comando_vindo_de_hospede_e_ignorado(support, fake_ai, messenger, guest_stay):
    support.handle(guest_msg("#checkout 5511988887777"))
    assert fake_ai.calls == [] and messenger.sent == []


def test_audio_encaminha_para_anfitria(support, fake_ai, messenger, repo, guest_stay):
    support.handle(incoming("um áudio", kind="media"))

    assert fake_ai.calls == []
    assert (GUEST, HANDOFF_FALLBACK) in messenger.sent
    assert "[enviou um áudio]" in messenger.templates[0][2][0]
    assert repo.is_paused(GUEST)


def test_eco_da_anfitria_pausa_so_esse_contato(support, fake_ai, repo, stays, guest_stay):
    outro = "5521977776666"
    stays.create(outro, "João", "casa-teste", NOW)

    support.handle(incoming("Oi Maria, já te respondo", kind="echo"))

    assert repo.is_paused(GUEST) and not repo.is_paused(outro)
    assert repo.recent(GUEST, 1)[0].role == "host"
    support.handle(guest_msg("Tudo bem!", phone=outro))
    assert len(fake_ai.calls) == 1  # o outro hóspede segue com o bot


def test_eco_para_numero_desconhecido_e_ignorado(support, repo):
    support.handle(incoming("Oi", kind="echo"))
    assert repo.recent(GUEST, 10) == [] and not repo.is_paused(GUEST)


# ---------- hóspede com duas hospedagens ativas ----------


def _two_stays(stays):
    a = stays.create(GUEST, "Maria Silva", "casa-teste", NOW)
    b = stays.create(GUEST, "Maria Silva", "chale-serra", NOW)
    return a, b


def test_varias_casas_pergunta_qual_e_responde_a_duvida(support, fake_ai, messenger, repo, stays):
    a, b = _two_stays(stays)
    fake_ai.reply = "[ESCOLHER_CASA]"

    support.handle(guest_msg("Qual a rede do Wi-Fi?"))

    to, body, options = messenger.options[-1]
    assert to == GUEST and "qual hospedagem" in body
    assert options == [(f"casa:{a.id}", "Casa Teste"), (f"casa:{b.id}", "Chalé Serra")]
    assert messenger.sent == []

    fake_ai.reply = "A rede é Lareira."
    support.handle(tap(f"casa:{b.id}", phone=GUEST))

    system, history = fake_ai.calls[-1]
    assert "Chalé Serra" in system and "Casa Teste" not in system
    assert "Qual a rede do Wi-Fi?" in history[-1].text  # responde a pergunta já enviada
    assert (GUEST, "A rede é Lareira.") in messenger.sent
    _, body, buttons = messenger.options[-1]
    assert "Chalé Serra" in body and [t for _, t in buttons] == ["Sim", "Não"]
    assert repo.get_menu(GUEST) == ("more", b.id)


def test_varias_casas_sim_mantem_a_casa_escolhida(support, fake_ai, messenger, repo, stays):
    _, b = _two_stays(stays)
    repo.set_menu(GUEST, "more", b.id)

    support.handle(tap(f"mais:sim:{b.id}", phone=GUEST))
    assert messenger.sent[-1] == (GUEST, ASK_ANYTHING)

    support.handle(guest_msg("Tem lenha?"))
    system, _ = fake_ai.calls[-1]
    assert "Chalé Serra" in system and "Casa Teste" not in system  # sem mostrar a lista de novo
    assert "Chalé Serra" in messenger.options[-1][1]


def test_varias_casas_nao_encerra_o_menu(support, messenger, repo, stays):
    _, b = _two_stays(stays)
    repo.set_menu(GUEST, "more", b.id)

    support.handle(tap("mais:nao", phone=GUEST))

    assert messenger.sent[-1] == (GUEST, NO_MORE)
    assert repo.get_menu(GUEST) == (None, None)


def test_varias_casas_cumprimento_responde_direto(support, fake_ai, messenger, stays):
    _two_stays(stays)
    fake_ai.reply = "Oi, Maria! Como posso ajudar?"

    support.handle(guest_msg("Oi!"))

    assert messenger.sent == [(GUEST, "Oi, Maria! Como posso ajudar?")]
    assert messenger.options == []


def test_hospede_nao_escolhe_casa_de_outra_pessoa(support, fake_ai, messenger, stays, guest_stay):
    other = stays.create("5521977776666", "João", "chale-serra", NOW)
    support.handle(tap(f"casa:{other.id}", phone=GUEST))
    assert fake_ai.calls == [] and messenger.sent == []
