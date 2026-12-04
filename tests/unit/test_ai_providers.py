"""Testes da factory e da conversão de mensagens de cada provedor (sem rede, sem chave real)."""

import httpx2
import pytest
from google.genai import errors

from app.core.config import Settings
from app.core.exceptions import AIProviderError
from app.domain.models import Message
from app.integrations.ai.factory import get_provider
from app.integrations.ai.providers.claude import ClaudeProvider, to_claude_messages
from app.integrations.ai.providers.fake import FakeProvider
from app.integrations.ai.providers.gemini import GeminiProvider, to_gemini_contents

HISTORY = [
    Message(id="1", phone="1", text="Oi", role="guest"),
    Message(id="2", phone="1", text="Olá!", role="bot"),
]


def test_converte_para_claude():
    assert to_claude_messages(HISTORY) == [
        {"role": "user", "content": "Oi"},
        {"role": "assistant", "content": "Olá!"},
    ]


def test_converte_para_gemini():
    contents = to_gemini_contents(HISTORY)
    assert [(c.role, c.parts[0].text) for c in contents] == [("user", "Oi"), ("model", "Olá!")]


@pytest.mark.parametrize(
    ("provider", "cls", "key_field"),
    [("gemini", GeminiProvider, "gemini_api_key"), ("claude", ClaudeProvider, "anthropic_api_key")],
)
def test_factory_cria_provedor_com_chave(provider, cls, key_field):
    settings = Settings(_env_file=None, ai_provider=provider, **{key_field: "chave-teste"})
    assert isinstance(get_provider(settings), cls)


@pytest.mark.parametrize("provider", ["gemini", "claude"])
def test_factory_sem_chave_falha_com_mensagem_clara(provider, monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    with pytest.raises(AIProviderError, match="API_KEY não configurada"):
        get_provider(Settings(_env_file=None, ai_provider=provider))


def test_factory_fake():
    assert isinstance(get_provider(Settings(_env_file=None, ai_provider="fake")), FakeProvider)


@pytest.mark.parametrize(
    "error",
    [
        errors.ServerError(503, {"error": {"message": "sobrecarga"}}),
        httpx2.ReadTimeout("demorou"),
    ],
)
def test_gemini_tenta_3_vezes_antes_de_falhar(error, monkeypatch):
    monkeypatch.setattr("time.sleep", lambda _: None)
    provider = GeminiProvider("chave-teste", "modelo", timeout_seconds=1, max_tokens=10)
    calls = []

    def fail(*args, **kwargs):
        calls.append(1)
        raise error

    monkeypatch.setattr(provider._client._api_client, "_request_once", fail)

    with pytest.raises(AIProviderError):
        provider.generate_reply("sistema", HISTORY[:1])
    assert len(calls) == 3
