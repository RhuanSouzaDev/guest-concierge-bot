"""Modelos aprovados pela Meta e avisos para a anfitriã.

Os nomes abaixo precisam ser iguais aos cadastrados no WhatsApp Manager (textos em
docs/templates.md). Mensagem iniciada pelo bot fora da janela de 24h só sai como modelo.
"""

import logging
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta

from app.core.exceptions import WhatsAppError
from app.integrations.whatsapp.base import Messenger, Option
from app.repositories.conversations import ConversationRepository

logger = logging.getLogger(__name__)

TEMPLATE_WELCOME = "apresentacao"  # {{1}} = nome
TEMPLATE_THANKS = "agradecimento"  # {{1}} = nome
TEMPLATE_REMINDER = {
    "checkin": "lembrete_checkin",
    "checkout": "lembrete_checkout",
}  # nome, data, hora
TEMPLATE_HOST_ALERT = "aviso_anfitria"  # {{1}} = texto do aviso

# margem de 10 min antes das 24h, para não mandar texto livre numa janela que fecha no caminho
WINDOW = timedelta(hours=23, minutes=50)
ALERT_MAX = 900  # o corpo do modelo tem limite de tamanho


def first_name(name: str) -> str:
    return name.split()[0] if name.split() else name


@dataclass
class HostChannel:
    """Avisos que o bot manda para a anfitriã sem ela ter pedido."""

    repo: ConversationRepository
    messenger: Messenger
    host_phone: str
    clock: Callable[[], datetime]

    def notify(self, text: str, buttons: list[Option] | None = None, hint: str = "") -> None:
        """Com a janela aberta manda texto/botões; fechada, o modelo de aviso + `hint`.

        `hint` diz o comando equivalente aos botões, já que o modelo não leva os botões.
        """
        if not self.host_phone:
            logger.warning("HOST_WHATSAPP vazio: aviso não enviado")
            return
        last = self.repo.last_received_at(self.host_phone)
        try:
            if last and self.clock() - last < WINDOW:
                if buttons:
                    self.messenger.send_buttons(self.host_phone, text, buttons)
                else:
                    self.messenger.send_text(self.host_phone, text)
            else:
                alert = f"{text} {hint}".strip()[:ALERT_MAX]
                self.messenger.send_template(self.host_phone, TEMPLATE_HOST_ALERT, [alert])
        except WhatsAppError:
            logger.exception("Falha ao avisar a anfitriã")
