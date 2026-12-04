"""Testes da montagem do prompt e do histórico."""

from app.domain.models import House, Message
from app.services.prompt_builder import build_system, normalize_history


def _msg(role: str, text: str) -> Message:
    return Message(id=text, phone="1", text=text, role=role)


def test_build_system_inclui_instrucoes_e_casa():
    system = build_system(House(id="x", content="# Casa X\nWi-Fi: abc"))
    assert "[ENCAMINHAR]" in system and "Wi-Fi: abc" in system


def test_normalize_junta_seguidas_e_comeca_no_hospede():
    history = [
        _msg("bot", "b0"),
        _msg("guest", "g1"),
        _msg("guest", "g2"),
        _msg("bot", "b1"),
        _msg("guest", "g3"),
    ]

    result = normalize_history(history, limit=10)

    assert [(m.role, m.text) for m in result] == [
        ("guest", "g1\ng2"),
        ("bot", "b1"),
        ("guest", "g3"),
    ]


def test_normalize_respeita_limite():
    history = [_msg("guest", "g1"), _msg("bot", "b1"), _msg("guest", "g2")]
    assert [m.text for m in normalize_history(history, limit=1)] == ["g2"]
