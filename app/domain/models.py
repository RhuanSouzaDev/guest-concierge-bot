"""Modelos de dados puros do atendimento."""

from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Literal

Role = Literal["guest", "bot"]


@dataclass(frozen=True)
class Message:
    id: str  # id do WhatsApp (ou uuid para mensagens geradas aqui)
    phone: str  # telefone do hóspede, só dígitos com DDI: 5511999999999
    text: str
    role: Role
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))


@dataclass(frozen=True)
class House:
    id: str
    content: str  # Markdown de data/houses/<id>.md
