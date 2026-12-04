"""Testes do atendimento: responde, encaminha, ignora duplicada, respeita conversa pausada."""

from app.core.exceptions import AIProviderError
from app.services.guest_support import HANDOFF_FALLBACK
from tests.conftest import GUEST, HOST, guest_msg


def test_responde_e_salva_historico(support, fake_ai, sent, repo):
    support.handle(guest_msg("Qual o Wi-Fi?"))

    assert sent == [(GUEST, fake_ai.reply)]
    system, history = fake_ai.calls[0]
    assert "Casa Teste" in system
    assert [m.role for m in repo.recent(GUEST, 10)] == ["guest", "bot"]
    assert history[-1].text == "Qual o Wi-Fi?"


def test_encaminha_pausa_e_avisa_anfitria(support, fake_ai, sent, repo):
    fake_ai.reply = "A anfitriã já te responde. [ENCAMINHAR]"

    support.handle(guest_msg("O chuveiro quebrou"))

    assert (GUEST, "A anfitriã já te responde.") in sent
    host_notice = next(t for p, t in sent if p == HOST)
    assert "O chuveiro quebrou" in host_notice and f"#retomar {GUEST}" in host_notice
    assert repo.is_paused(GUEST)


def test_encaminha_com_texto_padrao_quando_so_marcador(support, fake_ai, sent):
    fake_ai.reply = "[ENCAMINHAR]"
    support.handle(guest_msg("Quero desconto"))
    assert (GUEST, HANDOFF_FALLBACK) in sent


def test_ignora_mensagem_duplicada(support, fake_ai, sent):
    support.handle(guest_msg("Oi", msg_id="wamid.1"))
    support.handle(guest_msg("Oi", msg_id="wamid.1"))
    assert len(fake_ai.calls) == 1 and len(sent) == 1


def test_conversa_pausada_so_salva(support, fake_ai, sent, repo):
    repo.set_paused(GUEST, True, "casa-teste")
    support.handle(guest_msg("Alô?"))
    assert fake_ai.calls == [] and sent == []
    assert repo.recent(GUEST, 10)[-1].text == "Alô?"


def test_anfitria_retoma_conversa(support, fake_ai, sent, repo):
    repo.set_paused(GUEST, True, "casa-teste")

    support.handle(guest_msg("#retomar +55 11 98888-7777", phone=HOST))

    assert not repo.is_paused(GUEST)
    assert sent == [(HOST, f"Bot reativado para +{GUEST}.")]
    assert fake_ai.calls == []


def test_anfitria_comando_invalido(support, sent):
    support.handle(guest_msg("oi bot", phone=HOST))
    assert "Comando não reconhecido" in sent[0][1]


def test_falha_da_ia_encaminha(support, fake_ai, sent, repo):
    def boom(system, messages):
        raise AIProviderError("timeout")

    fake_ai.generate_reply = boom
    support.handle(guest_msg("Oi"))

    assert (GUEST, HANDOFF_FALLBACK) in sent
    assert any(p == HOST for p, _ in sent)
    assert repo.is_paused(GUEST)
