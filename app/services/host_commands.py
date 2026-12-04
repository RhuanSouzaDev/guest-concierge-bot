"""Comandos e menus da anfitriã. Só chega aqui o que veio de HOST_WHATSAPP.

Os ids das opções de lista/botão carregam os dados ("cad:<tel>:<casa>:<nome>",
"fim:<id>"...), então nenhum estado fica guardado entre a pergunta e o toque.
"""

import logging
import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime

from app.core.config import Settings
from app.core.exceptions import HouseNotFound, WhatsAppError
from app.domain.models import Incoming, Stay, StayKind
from app.integrations.whatsapp.base import Messenger, Option
from app.repositories.conversations import ConversationRepository
from app.repositories.stays import StayRepository
from app.services.handoff import parse_phone
from app.services.knowledge import list_houses, load_house
from app.services.notify import TEMPLATE_THANKS, TEMPLATE_WELCOME, first_name
from app.services.scheduling import (
    COMMANDS,
    LABELS,
    Scheduling,
    fmt_when,
    parse_when,
    stamp,
    unstamp,
)

logger = logging.getLogger(__name__)

MAX_OPTIONS = 10  # limite da lista do WhatsApp
HISTORY_PAGE = 20
NAME_MAX = 100  # o id da opção tem no máximo 200 caracteres

HELP = """📋 Comandos
#casas — lista as casas
#hospede <número> <nome> [nº da casa] — cadastra (ou encaminhe o contato)
#hospedes — hospedagens ativas
#historico [página | número] — todas as hospedagens
#checkin <número> <dd/mm> <hh:mm> — horário de entrada (ou "cancelar")
#checkout-horario <número> <dd/mm> <hh:mm> — horário de saída (ou "cancelar")
#checkout [número] — agradece e encerra a hospedagem
#retomar <número> — reativa o bot para o hóspede
#ajuda — esta lista"""

_REGISTER = re.compile(r"(?P<phone>[+\d][\d\s()+-]*?)\s+(?P<name>\D.*?)(?:\s+(?P<house>\d{1,2}))?")


@dataclass
class HostCommands:
    repo: ConversationRepository
    stays: StayRepository
    messenger: Messenger
    scheduling: Scheduling
    settings: Settings
    clock: Callable[[], datetime]

    @property
    def _host(self) -> str:
        return self.settings.host_whatsapp

    def _say(self, text: str) -> None:
        self.messenger.send_text(self._host, text)

    def _house_name(self, house_id: str) -> str:
        try:
            return load_house(self.settings.houses_dir, house_id).name
        except HouseNotFound:
            return house_id

    def _label(self, stay: Stay) -> str:
        return f"{stay.guest_name} — {self._house_name(stay.house_id)}"

    # ---------- entrada ----------

    def handle(self, inc: Incoming) -> None:
        try:
            if inc.kind == "contact":
                self._contacts(inc.contacts)
            elif inc.kind == "choice":
                self._choice(inc.choice_id)
            elif inc.kind == "text" and inc.text.strip().startswith("#"):
                self._command(inc.text.strip())
            else:
                self._say("Não entendi. Envie #ajuda para ver os comandos.")
        except WhatsAppError:
            logger.exception("Falha ao responder a anfitriã")

    def _command(self, text: str) -> None:
        command, _, arg = text.partition(" ")
        arg = arg.strip()
        match command.lower():
            case "#ajuda":
                self._say(HELP)
            case "#casas":
                self._list_houses()
            case "#hospede":
                self._register_command(arg)
            case "#hospedes":
                self._active()
            case "#historico" | "#histórico":
                self._history(arg)
            case "#checkin":
                self._time_command("checkin", arg)
            case "#checkout-horario" | "#checkout-horário":
                self._time_command("checkout", arg)
            case "#checkout":
                self._checkout_command(arg)
            case "#retomar":
                self._resume(arg)
            case _:
                self._say("Comando não reconhecido. Envie #ajuda para ver a lista.")

    def _choice(self, choice_id: str) -> None:
        kind, _, rest = choice_id.partition(":")
        if kind == "cad":
            phone, house_id, name = (rest.split(":", 2) + ["", ""])[:3]
            self._register(phone, name, house_id)
        elif kind == "nada":
            self._say("Combinado! 👍")
        elif (stay := self._stay_from(rest)) is None:
            self._say("Essa hospedagem não está mais ativa.")
        elif kind == "apr":
            self._welcome(stay)
        elif kind == "fim":
            self._checkout(stay)
        elif kind == "hor":
            _, time_kind, value = rest.split(":", 2)
            self._confirm_time(stay, time_kind, unstamp(value))  # type: ignore[arg-type]
        elif kind == "corrigir":
            time_kind: StayKind = rest.split(":")[1]  # type: ignore[assignment]
            self._say(f"Envie o horário certo: {COMMANDS[time_kind]} {stay.phone} <dd/mm> <hh:mm>")

    def _stay_from(self, rest: str) -> Stay | None:
        head = rest.split(":")[0]
        stay = self.stays.get(int(head)) if head.isdigit() else None
        return stay if stay and stay.status == "active" else None

    # ---------- casas e cadastro ----------

    def _list_houses(self) -> None:
        houses = list_houses(self.settings.houses_dir)
        if not houses:
            self._say("Nenhuma casa cadastrada em data/houses/.")
            return
        lines = [f"{i}. {h.name}" for i, h in enumerate(houses, 1)]
        self._say("🏠 Casas\n" + "\n".join(lines))

    def _contacts(self, contacts: tuple[tuple[str, str], ...]) -> None:
        if not contacts:
            self._say("Não encontrei um número de WhatsApp nesse contato.")
        for phone, name in contacts:
            self._ask_house(phone, name or "Hóspede")

    def _register_command(self, arg: str) -> None:
        m = _REGISTER.fullmatch(arg)
        phone = parse_phone(m["phone"]) if m else None
        if not m or not phone:
            self._say(
                "Use: #hospede <número> <nome> [nº da casa]\nEx.: #hospede 11999998888 Maria 1"
            )
            return
        name = m["name"].strip()
        if m["house"] is None:
            self._ask_house(phone, name)
            return
        houses = list_houses(self.settings.houses_dir)
        index = int(m["house"])
        if not 1 <= index <= len(houses):
            self._say(f"Casa {index} não existe. Envie #casas para ver os números.")
            return
        self._register(phone, name, houses[index - 1].id)

    def _ask_house(self, phone: str, name: str) -> None:
        houses = list_houses(self.settings.houses_dir)
        if not houses:
            self._say("Nenhuma casa cadastrada em data/houses/.")
            return
        if len(houses) > MAX_OPTIONS:
            self._say(f"Envie #hospede {phone} {name} <nº da casa>. Veja os números com #casas.")
            return
        name = name[:NAME_MAX].replace(":", " ")
        options: list[Option] = [(f"cad:{phone}:{h.id}:{name}", h.name) for h in houses]
        self.messenger.send_list(
            self._host, f"Para qual casa é {name} (+{phone})?", "Ver casas", options
        )

    def _register(self, phone: str, name: str, house_id: str) -> None:
        try:
            house = load_house(self.settings.houses_dir, house_id)
        except HouseNotFound:
            self._say("Essa casa não existe mais. Envie #casas.")
            return
        active = self.stays.active(phone)
        if any(s.house_id == house_id for s in active):
            self._say(f"{name} já tem hospedagem ativa em {house.name}.")
            return
        stay = self.stays.create(phone, name, house_id, self.clock())
        self.repo.set_paused(phone, False)
        self.repo.set_menu(phone, None)
        extra = (
            f"\nAgora são {len(active) + 1} hospedagens ativas para esse número." if active else ""
        )
        self.messenger.send_buttons(
            self._host,
            f"✅ {name} cadastrada em {house.name}.{extra}\nEnvio a mensagem de apresentação?",
            [(f"apr:{stay.id}", "Enviar"), ("nada", "Agora não")],
        )

    def _welcome(self, stay: Stay) -> None:
        try:
            self.messenger.send_template(
                stay.phone, TEMPLATE_WELCOME, [first_name(stay.guest_name)]
            )
        except WhatsAppError:
            logger.exception("Apresentação não enviada (hospedagem %s)", stay.id)
            self._say(
                f"Não consegui enviar a apresentação para {stay.guest_name}. Tente mais tarde."
            )
            return
        self._say(f"Apresentação enviada para {stay.guest_name}. 👋")

    # ---------- listagens ----------

    def _active(self) -> None:
        stays = self.stays.active()
        if not stays:
            self._say("Nenhuma hospedagem ativa.")
            return
        paused = self.repo.paused_phones()
        tz = self.scheduling.tz
        lines = []
        for i, s in enumerate(stays, 1):
            checkin = fmt_when(s.checkin_at, tz) if s.checkin_at else "a combinar"
            checkout = fmt_when(s.checkout_at, tz) if s.checkout_at else "a combinar"
            line = f"{i}. {s.guest_name} — +{s.phone} — {self._house_name(s.house_id)}"
            line += f"\n   Check-in {checkin} · Check-out {checkout}"
            if s.phone in paused:
                line += f" · ⏸️ bot pausado (#retomar {s.phone})"
            lines.append(line)
        self._say("🏡 Hospedagens ativas\n" + "\n".join(lines))

    def _history(self, arg: str) -> None:
        phone = parse_phone(arg) if len(arg) > 3 else None
        page = int(arg) if arg.isdigit() and not phone else 1
        stays = self.stays.history(phone, HISTORY_PAGE, (page - 1) * HISTORY_PAGE)
        if not stays:
            self._say("Nada encontrado no histórico.")
            return
        tz = self.scheduling.tz
        lines = []
        for i, s in enumerate(stays, (page - 1) * HISTORY_PAGE + 1):
            icon = "✅" if s.status == "active" else "⬜"
            start = s.checkin_at or s.created_at
            period = f"{start.astimezone(tz):%d/%m/%Y}"
            if s.checkout_at:
                period += f" a {s.checkout_at.astimezone(tz):%d/%m/%Y}"
            lines.append(f"{i}. {icon} {self._label(s)} — {period}")
        more = f"\nMais: #historico {page + 1}" if len(stays) == HISTORY_PAGE and not phone else ""
        self._say("📚 Histórico\n" + "\n".join(lines) + more)

    # ---------- horários ----------

    def _pick(self, phone_text: str, prefix: str, body: str, none_text: str) -> Stay | None:
        """Hospedagem ativa do número: devolve se for só uma; com várias, manda a lista."""
        phone = parse_phone(phone_text)
        stays = self.stays.active(phone) if phone else []
        if not stays:
            self._say(none_text if phone else "Número inválido.")
            return None
        if len(stays) == 1:
            return stays[0]
        options = [(f"{prefix.format(id=s.id)}", self._house_name(s.house_id)) for s in stays]
        self.messenger.send_list(self._host, body, "Ver hospedagens", options[:MAX_OPTIONS])
        return None

    def _time_command(self, kind: StayKind, arg: str) -> None:
        parts = arg.split()
        usage = f"Use: {COMMANDS[kind]} <número> <dd/mm> <hh:mm>  (ou: <número> cancelar)"
        if not parts:
            self._say(usage)
            return
        if parts[-1].lower() == "cancelar":
            phone_text, when = " ".join(parts[:-1]), None
        elif len(parts) >= 3:
            now = self.clock().astimezone(self.scheduling.tz)
            phone_text, when = " ".join(parts[:-2]), parse_when(parts[-2], parts[-1], now)
            if when is None:
                self._say(f"Data ou hora inválida. {usage}")
                return
        else:
            self._say(usage)
            return
        stay = self._pick(
            phone_text,
            f"hor:{{id}}:{kind}:{stamp(when)}",
            f"Qual hospedagem? ({LABELS[kind]})",
            "Não há hospedagem ativa para esse número.",
        )
        if stay:
            self._confirm_time(stay, kind, when)

    def _confirm_time(self, stay: Stay, kind: StayKind, when: datetime | None) -> None:
        self.scheduling.set_time(stay, kind, when)
        who = self.scheduling.describe(stay, self._house_name(stay.house_id))
        if when is None:
            self._say(f"{LABELS[kind]} de {who} cancelado. Lembretes removidos.")
        else:
            self._say(
                f"{LABELS[kind]} de {who}: {fmt_when(when, self.scheduling.tz)}. "
                "Lembretes agendados para 4h e 1h antes. ✅"
            )

    # ---------- check-out e retomar ----------

    def _checkout_command(self, arg: str) -> None:
        if not arg:
            stays = self.stays.active()
            if not stays:
                self._say("Nenhuma hospedagem ativa.")
            elif len(stays) > MAX_OPTIONS:
                self._say("São muitas hospedagens. Envie #checkout <número>.")
            else:
                options = [(f"fim:{s.id}", self._label(s)) for s in stays]
                self.messenger.send_list(self._host, "Qual check-out?", "Ver hospedagens", options)
            return
        stay = self._pick(
            arg,
            "fim:{id}",
            "Qual hospedagem encerrar?",
            "Não há hospedagem ativa para esse número.",
        )
        if stay:
            self._checkout(stay)

    def _checkout(self, stay: Stay) -> None:
        self.stays.close(stay.id, self.clock())
        self.repo.set_menu(stay.phone, None)
        label = self._label(stay)
        try:
            self.messenger.send_template(stay.phone, TEMPLATE_THANKS, [first_name(stay.guest_name)])
        except WhatsAppError:
            logger.exception("Agradecimento não enviado (hospedagem %s)", stay.id)
            self._say(f"Check-out de {label} feito, mas o agradecimento não foi enviado.")
            return
        self._say(f"Check-out de {label} feito e agradecimento enviado. 💛")

    def _resume(self, arg: str) -> None:
        phone = parse_phone(arg)
        if not phone:
            self._say("Use: #retomar <número>")
            return
        self.repo.set_paused(phone, False)
        self._say(f"Bot reativado para +{phone}.")
