"""Modelos de dados puros do atendimento."""

from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Literal

Role = Literal["guest", "bot", "host"]  # host: anfitriã escrevendo pelo app (eco)
StayKind = Literal["checkin", "checkout"]

# text: texto | choice: toque em lista/botão | contact: cartão de contato
# media: áudio, foto, figurinha etc. | echo: anfitriã escreveu pelo app para o hóspede
IncomingKind = Literal["text", "choice", "contact", "media", "echo"]


@dataclass(frozen=True)
class Message:
    id: str  # id do WhatsApp (ou uuid para mensagens geradas aqui)
    phone: str  # telefone do hóspede, só dígitos com DDI: 5511999999999
    text: str
    role: Role
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))


@dataclass(frozen=True)
class Incoming:
    """Evento recebido do WhatsApp, já sem os detalhes do payload da Meta."""

    id: str
    phone: str  # quem enviou; no eco, o hóspede para quem a anfitriã escreveu
    kind: IncomingKind
    text: str = ""  # texto, título da opção tocada ou tipo da mídia
    choice_id: str = ""
    contacts: tuple[tuple[str, str], ...] = ()  # (telefone, nome) dos cartões de contato

    def as_message(self, role: Role = "guest") -> Message:
        return Message(id=self.id, phone=self.phone, text=self.text, role=role)


@dataclass(frozen=True)
class House:
    id: str
    content: str  # Markdown de data/houses/<id>.md

    @property
    def name(self) -> str:
        """Primeiro título do arquivo ("# Casa Ubatuba"); sem título, o id."""
        for line in self.content.splitlines():
            if line.startswith("# "):
                return line[2:].strip()
        return self.id


@dataclass(frozen=True)
class Stay:
    """Hospedagem: um hóspede numa casa. Encerrada fica só como histórico."""

    id: int
    phone: str
    guest_name: str
    house_id: str
    status: Literal["active", "closed"]
    created_at: datetime
    checkin_at: datetime | None = None
    checkout_at: datetime | None = None
