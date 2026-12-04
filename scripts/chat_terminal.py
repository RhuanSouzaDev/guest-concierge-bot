"""Conversa com o bot pelo terminal, sem WhatsApp. Usa o fluxo real de atendimento.

    python scripts/chat_terminal.py [telefone_do_hospede]

O hóspede de teste já começa cadastrado na casa DEFAULT_HOUSE_ID.
- linha comum: mensagem do hóspede
- "/anfitria <texto>": mensagem da anfitriã (ex.: /anfitria #hospedes); precisa de HOST_WHATSAPP
- "/eco <texto>": anfitriã escrevendo pelo app na conversa do hóspede
- "/opcao <id>": toque numa opção de lista/botão (o id aparece entre colchetes)
Aceita entrada por pipe: cada linha é uma mensagem.
"""

import sys
import uuid
from datetime import UTC, datetime

from app.core.config import get_settings
from app.core.logging import setup_logging
from app.db.connection import connect
from app.domain.models import Incoming
from app.integrations.ai.factory import get_provider
from app.integrations.whatsapp.base import Option
from app.repositories.conversations import ConversationRepository
from app.repositories.stays import StayRepository
from app.services.guest_support import GuestSupport


class ConsoleMessenger:
    """Imprime o que seria enviado pelo WhatsApp."""

    def __init__(self, host_phone: str) -> None:
        self.host_phone = host_phone
        self.last_to = ""  # para quem foi a última lista/botão (quem vai tocar na opção)

    def _who(self, to: str) -> str:
        return "para anfitriã" if self.host_phone and to == self.host_phone else "bot"

    def send_text(self, to: str, text: str) -> None:
        print(f"[{self._who(to)}] {text}\n", flush=True)

    def _options(self, to: str, body: str, options: list[Option]) -> None:
        self.last_to = to
        lines = "\n".join(f"   [{oid}] {title}" for oid, title in options)
        print(f"[{self._who(to)}] {body}\n{lines}\n   (responda com /opcao <id>)\n", flush=True)

    def send_list(self, to: str, body: str, button: str, options: list[Option]) -> None:
        self._options(to, body, options)

    def send_buttons(self, to: str, body: str, buttons: list[Option]) -> None:
        self._options(to, body, buttons)

    def send_template(self, to: str, name: str, params: list[str]) -> None:
        print(f"[{self._who(to)}] (modelo '{name}': {', '.join(params)})\n", flush=True)


def main() -> None:
    # acentos e emojis em pipe no Windows (o padrão cp1252 quebra)
    sys.stdin.reconfigure(encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8")
    settings = get_settings()
    setup_logging(settings.log_level)
    guest = sys.argv[1] if len(sys.argv) > 1 else "5500000000000"
    host = settings.host_whatsapp
    db = connect(":memory:")
    stays = StayRepository(db)
    stays.create(guest, "Hóspede Teste", settings.default_house_id, datetime.now(UTC))
    messenger = ConsoleMessenger(host)
    support = GuestSupport(
        repo=ConversationRepository(db),
        stays=stays,
        ai=get_provider(settings),
        messenger=messenger,
        settings=settings,
    )
    print(f"Provedor: {settings.ai_provider} | Casa: {settings.default_house_id} | Ctrl+C sai\n")

    while True:
        try:
            line = input("> ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if not line:
            continue
        msg_id = str(uuid.uuid4())
        command, _, rest = line.partition(" ")
        if command in ("/anfitria", "/eco") and not host:
            print("Defina HOST_WHATSAPP no .env para simular a anfitriã.\n")
            continue
        if command == "/anfitria":
            incoming = Incoming(msg_id, host, "text", text=rest)
        elif command == "/eco":
            incoming = Incoming(msg_id, guest, "echo", text=rest)
        elif command == "/opcao":
            who = messenger.last_to or guest
            incoming = Incoming(msg_id, who, "choice", text=rest, choice_id=rest)
        else:
            incoming = Incoming(msg_id, guest, "text", text=line)
        support.handle(incoming)


if __name__ == "__main__":
    main()
