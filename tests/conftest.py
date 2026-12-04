"""Fixtures compartilhadas: settings de teste, banco em memória, FakeProvider e FakeMessenger."""

import uuid
from datetime import UTC, datetime
from pathlib import Path

import pytest

from app.core.config import Settings
from app.db.connection import connect
from app.domain.models import Incoming
from app.integrations.ai.providers.fake import FakeProvider
from app.integrations.whatsapp.base import Option
from app.repositories.conversations import ConversationRepository
from app.repositories.stays import StayRepository
from app.services.guest_support import GuestSupport

HOST = "5511900000000"
GUEST = "5511988887777"
NOW = datetime(2026, 12, 4, 15, 0, tzinfo=UTC)  # 12h em Brasília


class FakeMessenger:
    """Guarda tudo o que seria enviado. `sent` = textos (telefone, texto), como antes."""

    def __init__(self) -> None:
        self.sent: list[tuple[str, str]] = []
        self.options: list[tuple[str, str, list[Option]]] = []  # (telefone, corpo, opções)
        self.templates: list[tuple[str, str, list[str]]] = []  # (telefone, nome, parâmetros)

    def send_text(self, to: str, text: str) -> None:
        self.sent.append((to, text))

    def send_list(self, to: str, body: str, button: str, options: list[Option]) -> None:
        self.options.append((to, body, options))

    def send_buttons(self, to: str, body: str, buttons: list[Option]) -> None:
        self.options.append((to, body, buttons))

    def send_template(self, to: str, name: str, params: list[str]) -> None:
        self.templates.append((to, name, params))


class Clock:
    def __init__(self) -> None:
        self.now = NOW

    def __call__(self) -> datetime:
        return self.now


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    houses = tmp_path / "houses"
    houses.mkdir()
    (houses / "casa-teste.md").write_text("# Casa Teste\n## Wi-Fi\nRede: Teste\n", encoding="utf-8")
    (houses / "chale-serra.md").write_text("# Chalé Serra\nLareira.\n", encoding="utf-8")
    return Settings(_env_file=None, ai_provider="fake", houses_dir=houses, host_whatsapp=HOST)


@pytest.fixture
def db():
    return connect(":memory:")


@pytest.fixture
def repo(db) -> ConversationRepository:
    return ConversationRepository(db)


@pytest.fixture
def stays(db) -> StayRepository:
    return StayRepository(db)


@pytest.fixture
def fake_ai() -> FakeProvider:
    return FakeProvider()


@pytest.fixture
def messenger() -> FakeMessenger:
    return FakeMessenger()


@pytest.fixture
def sent(messenger) -> list[tuple[str, str]]:
    return messenger.sent


@pytest.fixture
def clock() -> Clock:
    return Clock()


@pytest.fixture
def support(repo, stays, fake_ai, messenger, settings, clock) -> GuestSupport:
    return GuestSupport(repo, stays, fake_ai, messenger, settings, clock)


@pytest.fixture
def guest_stay(stays):
    """Hóspede padrão com uma hospedagem ativa na Casa Teste."""
    return stays.create(GUEST, "Maria Silva", "casa-teste", NOW)


def incoming(text: str = "", phone: str = GUEST, kind: str = "text", **kw) -> Incoming:
    return Incoming(
        id=kw.pop("msg_id", None) or str(uuid.uuid4()), phone=phone, kind=kind, text=text, **kw
    )


def guest_msg(text: str, phone: str = GUEST, msg_id: str | None = None) -> Incoming:
    return incoming(text, phone, msg_id=msg_id)


def host_msg(text: str = "", kind: str = "text", **kw) -> Incoming:
    return incoming(text, HOST, kind, **kw)


def tap(choice_id: str, phone: str = HOST) -> Incoming:
    return incoming(choice_id, phone, "choice", choice_id=choice_id)
