"""Orquestra o atendimento de uma mensagem recebida.

Síncrono de propósito: o FastAPI roda tarefas `def` do BackgroundTasks numa thread,
então sqlite3 e os SDKs de IA não bloqueiam o servidor.
"""

import logging
import uuid
from collections.abc import Callable
from dataclasses import dataclass

from app.core.config import Settings
from app.core.exceptions import AIProviderError
from app.core.logging import mask_phone
from app.domain.models import Message
from app.integrations.ai.base import AIProvider
from app.repositories.conversations import ConversationRepository
from app.services.handoff import RESUME_COMMAND, host_notice, parse_reply, parse_resume_command
from app.services.knowledge import load_house
from app.services.prompt_builder import build_system, normalize_history

logger = logging.getLogger(__name__)

Sender = Callable[[str, str], None]  # send(phone, text); no WhatsApp, levanta WhatsAppError

HANDOFF_FALLBACK = "Só um minuto, vou verificar e já te retorno. 😊"


@dataclass
class GuestSupport:
    repo: ConversationRepository
    ai: AIProvider
    send: Sender
    settings: Settings

    def handle(self, msg: Message) -> None:
        if self.settings.host_whatsapp and msg.phone == self.settings.host_whatsapp:
            self._handle_host(msg)
            return
        if not self.repo.save_if_new(msg):
            logger.info("Mensagem duplicada ignorada: %s", msg.id)
            return
        if self.repo.is_paused(msg.phone):
            logger.info("Conversa pausada, aguardando anfitriã: %s", mask_phone(msg.phone))
            return

        house = load_house(self.settings.houses_dir, self.settings.default_house_id)
        limit = self.settings.history_limit
        history = normalize_history(self.repo.recent(msg.phone, limit), limit)
        try:
            text, handoff = parse_reply(self.ai.generate_reply(build_system(house), history))
        except AIProviderError:
            logger.exception("IA falhou; encaminhando %s para a anfitriã", mask_phone(msg.phone))
            text, handoff = "", True

        if handoff:
            self._handoff(msg)
            text = text or HANDOFF_FALLBACK
        self._reply(msg.phone, text)

    def _handoff(self, msg: Message) -> None:
        self.repo.set_paused(msg.phone, True, self.settings.default_house_id)
        if not self.settings.host_whatsapp:
            logger.warning(
                "HOST_WHATSAPP vazio: encaminhamento de %s sem aviso", mask_phone(msg.phone)
            )
            return
        self.send(self.settings.host_whatsapp, host_notice(msg.phone, msg.text))

    def _reply(self, phone: str, text: str) -> None:
        self.send(phone, text)
        self.repo.save_if_new(Message(id=f"bot-{uuid.uuid4()}", phone=phone, text=text, role="bot"))

    def _handle_host(self, msg: Message) -> None:
        guest_phone = parse_resume_command(msg.text)
        if guest_phone is None:
            reply = f"Comando não reconhecido. Para reativar o bot: {RESUME_COMMAND} <número>"
        else:
            self.repo.set_paused(guest_phone, False, self.settings.default_house_id)
            logger.info("Bot reativado para %s", mask_phone(guest_phone))
            reply = f"Bot reativado para +{guest_phone}."
        self.send(msg.phone, reply)
