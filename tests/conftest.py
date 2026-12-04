"""Fixtures compartilhadas: settings de teste, banco SQLite em memória, FakeProvider."""

import uuid
from pathlib import Path

import pytest

from app.core.config import Settings
from app.db.connection import connect
from app.domain.models import Message
from app.integrations.ai.providers.fake import FakeProvider
from app.repositories.conversations import ConversationRepository
from app.services.guest_support import GuestSupport

HOST = "5511900000000"
GUEST = "5511988887777"


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    houses = tmp_path / "houses"
    houses.mkdir()
    (houses / "casa-teste.md").write_text("# Casa Teste\n## Wi-Fi\nRede: Teste\n", encoding="utf-8")
    return Settings(
        _env_file=None,
        ai_provider="fake",
        houses_dir=houses,
        default_house_id="casa-teste",
        host_whatsapp=HOST,
    )


@pytest.fixture
def repo() -> ConversationRepository:
    return ConversationRepository(connect(":memory:"))


@pytest.fixture
def fake_ai() -> FakeProvider:
    return FakeProvider()


@pytest.fixture
def sent() -> list[tuple[str, str]]:
    """Mensagens enviadas pelo bot: (telefone, texto)."""
    return []


@pytest.fixture
def support(repo, fake_ai, sent, settings) -> GuestSupport:
    return GuestSupport(
        repo=repo, ai=fake_ai, send=lambda p, t: sent.append((p, t)), settings=settings
    )


def guest_msg(text: str, phone: str = GUEST, msg_id: str | None = None) -> Message:
    return Message(id=msg_id or str(uuid.uuid4()), phone=phone, text=text, role="guest")
