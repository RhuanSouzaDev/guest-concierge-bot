"""Horários de check-in/check-out, lembretes (4h e 1h antes) e encerramento automático."""

import logging
import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta, tzinfo
from zoneinfo import ZoneInfo

from app.core.exceptions import AIProviderError, WhatsAppError
from app.core.logging import mask_phone
from app.domain.models import Message, Stay, StayKind
from app.integrations.ai.base import AIProvider
from app.integrations.whatsapp.base import Messenger
from app.repositories.conversations import ConversationRepository
from app.repositories.stays import StayRepository
from app.services.notify import TEMPLATE_REMINDER, HostChannel, first_name
from app.services.prompt_builder import schedule_prompt

logger = logging.getLogger(__name__)

REMINDERS_BEFORE = (timedelta(hours=4), timedelta(hours=1))
LABELS: dict[StayKind, str] = {"checkin": "Check-in", "checkout": "Check-out"}
COMMANDS: dict[StayKind, str] = {"checkin": "#checkin", "checkout": "#checkout-horario"}
WEEKDAYS = ["segunda", "terça", "quarta", "quinta", "sexta", "sábado", "domingo"]
_SPEAKERS = {"guest": "Hóspede", "host": "Anfitriã", "bot": "Atendimento"}
# só chama a IA se a última mensagem parecer falar de data ou hora (economiza chamadas)
_TIME_HINT = re.compile(
    r"\d{1,2}\s*(h|:|hs|horas?)\b|\d{1,2}/\d{1,2}|amanh|hoje|depois de amanh|segunda|terça"
    r"|terca|quarta|quinta|sexta|s[áa]bado|domingo|check|cancel|chegada|sa[íi]da|chego|saio",
    re.IGNORECASE,
)
_LINE = re.compile(r"^(CHECKIN|CHECKOUT)\s+(CANCELADO|\d{4}-\d{2}-\d{2} \d{2}:\d{2})\s*$")


def parse_schedule(text: str, tz: tzinfo) -> list[tuple[StayKind, datetime | None]]:
    """Linhas da IA -> [(tipo, horário ou None se cancelado)]. Linhas fora do formato: ignoradas."""
    found: list[tuple[StayKind, datetime | None]] = []
    for line in text.strip().upper().splitlines():
        m = _LINE.match(line.strip())
        if not m:
            continue
        kind: StayKind = "checkin" if m[1] == "CHECKIN" else "checkout"
        when = None if m[2] == "CANCELADO" else datetime.fromisoformat(m[2]).replace(tzinfo=tz)
        found.append((kind, when))
    return found


def parse_when(date_text: str, time_text: str, now: datetime) -> datetime | None:
    """('10/12', '15h30', agora local) -> datetime no fuso de `now`. Ano omitido: o próximo 10/12."""
    d = re.fullmatch(r"(\d{1,2})/(\d{1,2})(?:/(\d{2,4}))?", date_text.strip())
    t = re.fullmatch(r"(\d{1,2})(?:[:h](\d{2})?)?h?", time_text.strip().lower())
    if not d or not t:
        return None
    year = int(d[3]) if d[3] else now.year
    year += 2000 if year < 100 else 0
    try:
        when = datetime(year, int(d[2]), int(d[1]), int(t[1]), int(t[2] or 0), tzinfo=now.tzinfo)
    except ValueError:
        return None
    if not d[3] and when < now - timedelta(days=1):
        when = when.replace(year=year + 1)
    return when


def fmt_when(when: datetime, tz: tzinfo) -> str:
    """'10/12 às 15h' ou '10/12 às 15h30', no fuso local."""
    local = when.astimezone(tz)
    hour = f"{local.hour}h" + (f"{local.minute:02d}" if local.minute else "")
    return f"{local:%d/%m} às {hour}"


def stamp(when: datetime | None) -> str:
    """Horário dentro do id de um botão: 202612101500 (UTC) ou 0 para cancelado."""
    return when.astimezone(ZoneInfo("UTC")).strftime("%Y%m%d%H%M") if when else "0"


def unstamp(value: str) -> datetime | None:
    if value == "0":
        return None
    return datetime.strptime(value, "%Y%m%d%H%M").replace(tzinfo=ZoneInfo("UTC"))


@dataclass
class Scheduling:
    stays: StayRepository
    repo: ConversationRepository
    ai: AIProvider
    messenger: Messenger
    host: HostChannel
    tz: tzinfo
    clock: Callable[[], datetime]
    auto_close_days: int

    def describe(self, stay: Stay, house_name: str) -> str:
        return f"{first_name(stay.guest_name)} ({house_name})"

    def set_time(self, stay: Stay, kind: StayKind, when: datetime | None) -> None:
        """Grava o horário e refaz os lembretes. None = cancelado (apaga os pendentes)."""
        self.stays.set_time(stay.id, kind, when)
        now = self.clock()
        send_at = [when - b for b in REMINDERS_BEFORE if when and when - b > now]
        self.stays.replace_reminders(stay.id, kind, send_at)

    def detect(self, stay: Stay, house_name: str) -> None:
        """Pede à IA os horários combinados na conversa e, se mudaram, pede confirmação à anfitriã."""
        recent = self.repo.recent(stay.phone, 8)
        if not recent or not _TIME_HINT.search(recent[-1].text):
            return
        now = self.clock().astimezone(self.tz)
        current = {k: getattr(stay, f"{k}_at") for k in LABELS}
        known = ", ".join(
            f"{LABELS[k]}: {fmt_when(v, self.tz) if v else 'não combinado'}"
            for k, v in current.items()
        )
        system = (
            f"{schedule_prompt()}\n\nHoje é {WEEKDAYS[now.weekday()]}, {now:%Y-%m-%d %H:%M}."
            f"\nJá registrado: {known}."
        )
        transcript = "\n".join(f"{_SPEAKERS[m.role]}: {m.text}" for m in recent)
        try:
            answer = self.ai.generate_reply(
                system, [Message(id="horarios", phone=stay.phone, text=transcript, role="guest")]
            )
        except AIProviderError:
            logger.exception("IA falhou ao ler horários de %s", mask_phone(stay.phone))
            return
        for kind, when in parse_schedule(answer, self.tz):
            if when != current[kind]:
                self._ask_host(stay, house_name, kind, when)

    def _ask_host(self, stay: Stay, house_name: str, kind: StayKind, when: datetime | None) -> None:
        who = self.describe(stay, house_name)
        if when:
            text = f"🕒 {LABELS[kind]} de {who}: {fmt_when(when, self.tz)}. Confirma?"
            local = when.astimezone(self.tz)
            hint = f"Para confirmar, envie: {COMMANDS[kind]} {stay.phone} {local:%d/%m %H:%M}"
        else:
            text = f"🕒 {LABELS[kind]} de {who} foi cancelado. Confirma?"
            hint = f"Para confirmar, envie: {COMMANDS[kind]} {stay.phone} cancelar"
        self.host.notify(
            text,
            buttons=[
                (f"hor:{stay.id}:{kind}:{stamp(when)}", "Confirmar"),
                (f"corrigir:{stay.id}:{kind}", "Corrigir"),
            ],
            hint=hint,
        )

    def tick(self) -> None:
        """Roda a cada minuto: envia lembretes vencidos e encerra hospedagens esquecidas."""
        now = self.clock()
        for reminder_id, kind, stay in self.stays.due_reminders(now):
            when = stay.checkin_at if kind == "checkin" else stay.checkout_at
            # shortcut: falha de envio não é repetida (evita lembrete atrasado); só fica no log
            self.stays.mark_reminder_sent(reminder_id, now)
            if when is None:
                continue
            local = when.astimezone(self.tz)
            hour = f"{local.hour}h" + (f"{local.minute:02d}" if local.minute else "")
            try:
                self.messenger.send_template(
                    stay.phone,
                    TEMPLATE_REMINDER[kind],
                    [first_name(stay.guest_name), f"{local:%d/%m}", hour],
                )
            except WhatsAppError:
                logger.exception("Lembrete não enviado para %s", mask_phone(stay.phone))
        for stay in self.stays.checkout_before(now - timedelta(days=self.auto_close_days)):
            self.stays.close(stay.id, now)
            logger.info("Hospedagem %s encerrada automaticamente", stay.id)
