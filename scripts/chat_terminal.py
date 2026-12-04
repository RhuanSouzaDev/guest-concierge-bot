"""Conversa com o bot pelo terminal, sem WhatsApp. Usa o fluxo real de atendimento.

    python scripts/chat_terminal.py [telefone_do_hospede]

Linhas começando com "/anfitria " são enviadas como a anfitriã (ex.: /anfitria #retomar 5500000000000).
Aceita entrada por pipe: cada linha é uma mensagem do hóspede.
"""

import sys
import uuid

from app.core.config import get_settings
from app.core.logging import setup_logging
from app.db.connection import connect
from app.domain.models import Message
from app.integrations.ai.factory import get_provider
from app.repositories.conversations import ConversationRepository
from app.services.guest_support import GuestSupport

HOST_PREFIX = "/anfitria "


def main() -> None:
    settings = get_settings()
    setup_logging(settings.log_level)
    guest_phone = sys.argv[1] if len(sys.argv) > 1 else "5500000000000"
    host_phone = settings.host_whatsapp

    def send(phone: str, text: str) -> None:
        who = "para anfitriã" if host_phone and phone == host_phone else "bot"
        print(f"[{who}] {text}\n", flush=True)

    support = GuestSupport(
        repo=ConversationRepository(connect(":memory:")),
        ai=get_provider(settings),
        send=send,
        settings=settings,
    )
    print(f"Provedor: {settings.ai_provider} | Casa: {settings.default_house_id} | Ctrl+C sai\n")

    while True:
        try:
            text = input("hóspede> ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if not text:
            continue
        phone = guest_phone
        if text.startswith(HOST_PREFIX):
            if not host_phone:
                print("Defina HOST_WHATSAPP no .env para simular a anfitriã.\n")
                continue
            phone, text = host_phone, text.removeprefix(HOST_PREFIX)
        support.handle(Message(id=str(uuid.uuid4()), phone=phone, text=text, role="guest"))


if __name__ == "__main__":
    main()
