"""Orquestra cada evento recebido do WhatsApp.

Síncrono de propósito: o FastAPI roda tarefas `def` do BackgroundTasks numa thread,
então sqlite3 e os SDKs de IA não bloqueiam o servidor.

Quem o bot atende:
- HOST_WHATSAPP -> comandos (host_commands.py);
- eco (anfitriã escreveu pelo app) -> histórico, pausa o contato e lê horários;
- número com hospedagem ativa -> atendimento;
- qualquer outro número -> silêncio.
"""

import logging
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from zoneinfo import ZoneInfo

from app.core.config import Settings
from app.core.exceptions import AIProviderError
from app.core.logging import mask_phone
from app.domain.models import Incoming, Message, Stay
from app.integrations.ai.base import AIProvider
from app.integrations.whatsapp.base import Messenger
from app.repositories.conversations import ConversationRepository
from app.repositories.stays import StayRepository
from app.services.handoff import CHOOSE_MARKER, host_notice, parse_reply
from app.services.host_commands import HostCommands
from app.services.knowledge import load_house
from app.services.notify import HostChannel, first_name
from app.services.prompt_builder import build_system, build_system_multi, normalize_history
from app.services.scheduling import Scheduling

logger = logging.getLogger(__name__)

HANDOFF_FALLBACK = "Só um minuto, vou verificar e já te retorno. 😊"
ASK_ANYTHING = "Pode perguntar! 😊"
NO_MORE = "Combinado! Se precisar de algo, é só chamar. 😊"


def _utcnow() -> datetime:
    return datetime.now(UTC)


@dataclass
class GuestSupport:
    repo: ConversationRepository
    stays: StayRepository
    ai: AIProvider
    messenger: Messenger
    settings: Settings
    clock: Callable[[], datetime] = _utcnow
    host: HostChannel = field(init=False)
    scheduling: Scheduling = field(init=False)
    commands: HostCommands = field(init=False)

    def __post_init__(self) -> None:
        self.host = HostChannel(self.repo, self.messenger, self.settings.host_whatsapp, self.clock)
        self.scheduling = Scheduling(
            stays=self.stays,
            repo=self.repo,
            ai=self.ai,
            messenger=self.messenger,
            host=self.host,
            tz=ZoneInfo(self.settings.timezone),
            clock=self.clock,
            auto_close_days=self.settings.auto_close_days,
        )
        self.commands = HostCommands(
            self.repo, self.stays, self.messenger, self.scheduling, self.settings, self.clock
        )

    def _save(self, inc: Incoming, role: str = "guest", text: str | None = None) -> bool:
        msg = Message(
            id=inc.id,
            phone=inc.phone,
            text=inc.text if text is None else text,
            role=role,  # type: ignore[arg-type]
            created_at=self.clock(),
        )
        return self.repo.save_if_new(msg)

    # ---------- entrada ----------

    def handle(self, inc: Incoming) -> None:
        if inc.kind == "echo":
            self._handle_echo(inc)
            return
        if self.settings.host_whatsapp and inc.phone == self.settings.host_whatsapp:
            if self._save(inc):
                self.commands.handle(inc)
            return

        stays = self.stays.active(inc.phone)
        if not stays:
            logger.info("Número sem hospedagem ativa ignorado: %s", mask_phone(inc.phone))
            return
        stored = f"[enviou {inc.text}]" if inc.kind == "media" else None
        if inc.kind == "contact":
            stored = "[enviou um contato]"
        if not self._save(inc, text=stored):
            logger.info("Mensagem duplicada ignorada: %s", inc.id)
            return
        if inc.kind == "text" and inc.text.lstrip().startswith("#"):
            logger.info("Comando de quem não é a anfitriã ignorado: %s", mask_phone(inc.phone))
            return
        if self.repo.is_paused(inc.phone):
            logger.info("Conversa pausada, aguardando anfitriã: %s", mask_phone(inc.phone))
            return

        if inc.kind in ("media", "contact"):
            # a IA só lê texto: áudio, foto etc. vão para a anfitriã
            self._handoff(inc.phone, stored or "", self._who(stays))
            self._reply(inc.phone, HANDOFF_FALLBACK)
        elif inc.kind == "choice":
            self._handle_choice(inc, stays)
        else:
            self._handle_text(inc, stays)

    def _handle_echo(self, inc: Incoming) -> None:
        stays = self.stays.active(inc.phone)
        if not stays or not self._save(inc, role="host"):
            return
        self.repo.set_paused(inc.phone, True)
        logger.info("Anfitriã respondeu pelo app; bot pausado para %s", mask_phone(inc.phone))
        if inc.text and len(stays) == 1:
            self._detect(stays[0])

    # ---------- hóspede ----------

    def _handle_text(self, inc: Incoming, stays: list[Stay]) -> None:
        if len(stays) == 1:
            self._answer(inc.phone, stays[0], ask_more=False)
            self._detect(stays[0])
            return
        menu, selected_id = self.repo.get_menu(inc.phone)
        selected = next((s for s in stays if s.id == selected_id), None)
        if menu == "selected" and selected:
            self._answer(inc.phone, selected, ask_more=True)
            return
        # shortcut: com 2+ hospedagens a IA não lê horários; a anfitriã usa #checkin

        houses = {s.id: load_house(self.settings.houses_dir, s.house_id) for s in stays}
        raw = self._generate(build_system_multi(list(houses.values())), inc.phone)
        if raw is not None and CHOOSE_MARKER in raw:
            self.repo.set_menu(inc.phone, "choose")
            self.messenger.send_list(
                inc.phone,
                "Sobre qual hospedagem é a sua dúvida?",
                "Ver hospedagens",
                [(f"casa:{s.id}", houses[s.id].name) for s in stays],
            )
            return
        self.repo.set_menu(inc.phone, None)
        self._deliver(inc.phone, raw, self._who(stays))

    def _handle_choice(self, inc: Incoming, stays: list[Stay]) -> None:
        kind, _, rest = inc.choice_id.partition(":")
        by_id = {str(s.id): s for s in stays}
        if kind == "casa" and rest in by_id:
            self._answer(inc.phone, by_id[rest], ask_more=True)
        elif kind == "mais" and rest.startswith("sim:") and rest[4:] in by_id:
            self.repo.set_menu(inc.phone, "selected", by_id[rest[4:]].id)
            self._reply(inc.phone, ASK_ANYTHING)
        elif kind == "mais":
            self.repo.set_menu(inc.phone, None)
            self._reply(inc.phone, NO_MORE)
        else:
            logger.info("Opção desconhecida de %s: %s", mask_phone(inc.phone), inc.choice_id)

    def _answer(self, phone: str, stay: Stay, ask_more: bool) -> None:
        """Responde com a casa dessa hospedagem; com 2+ hospedagens, pergunta se há mais dúvidas."""
        house = load_house(self.settings.houses_dir, stay.house_id)
        raw = self._generate(build_system(house), phone)
        handed_off = self._deliver(phone, raw, self._who([stay]))
        if ask_more and not handed_off:
            self.messenger.send_buttons(
                phone,
                f"Mais alguma dúvida sobre {house.name}?",
                [(f"mais:sim:{stay.id}", "Sim"), ("mais:nao", "Não")],
            )
            self.repo.set_menu(phone, "more", stay.id)
        elif ask_more:
            self.repo.set_menu(phone, None)

    def _generate(self, system: str, phone: str) -> str | None:
        """Resposta crua da IA; None se ela falhou (o chamador encaminha)."""
        limit = self.settings.history_limit
        history = normalize_history(self.repo.recent(phone, limit), limit)
        try:
            return self.ai.generate_reply(system, history)
        except AIProviderError:
            logger.exception("IA falhou; encaminhando %s para a anfitriã", mask_phone(phone))
            return None

    def _deliver(self, phone: str, raw: str | None, who: str) -> bool:
        """Envia a resposta; se a IA pediu (ou falhou), encaminha. Devolve se encaminhou."""
        text, handoff = parse_reply(raw) if raw is not None else ("", True)
        if handoff:
            last = self.repo.recent(phone, 1)
            self._handoff(phone, last[-1].text if last else "", who)
            text = text or HANDOFF_FALLBACK
        self._reply(phone, text)
        return handoff

    def _detect(self, stay: Stay) -> None:
        house_name = load_house(self.settings.houses_dir, stay.house_id).name
        self.scheduling.detect(stay, house_name)

    # ---------- envio ----------

    def _who(self, stays: list[Stay]) -> str:
        houses = ", ".join(load_house(self.settings.houses_dir, s.house_id).name for s in stays)
        return f"{first_name(stays[0].guest_name)} ({houses})"

    def _handoff(self, phone: str, guest_text: str, who: str) -> None:
        self.repo.set_paused(phone, True)
        self.host.notify(host_notice(phone, guest_text, who))

    def _reply(self, phone: str, text: str) -> None:
        self.messenger.send_text(phone, text)
        self.repo.save_if_new(
            Message(
                id=f"bot-{uuid.uuid4()}",
                phone=phone,
                text=text,
                role="bot",
                created_at=self.clock(),
            )
        )
