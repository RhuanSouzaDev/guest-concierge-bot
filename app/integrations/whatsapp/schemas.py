"""Converte o payload do webhook da Meta em eventos `Incoming`.

Lê com .get() em vez de validar o formato inteiro: a Meta acrescenta campos com frequência
e um campo novo não pode derrubar o atendimento. Ignora status de entrega, leitura etc.
"""

import logging

from app.domain.models import Incoming

logger = logging.getLogger(__name__)

_MEDIA_NAMES = {
    "audio": "um áudio",
    "voice": "um áudio",
    "image": "uma foto",
    "video": "um vídeo",
    "sticker": "uma figurinha",
    "document": "um documento",
    "location": "uma localização",
}


def _digits(value: object) -> str:
    return "".join(c for c in str(value or "") if c.isdigit())


def _contacts(msg: dict) -> tuple[tuple[str, str], ...]:
    found = []
    for card in msg.get("contacts", []):
        name = (card.get("name") or {}).get("formatted_name", "").strip()
        for phone in card.get("phones", []):
            number = _digits(phone.get("wa_id") or phone.get("phone"))
            if number:
                found.append((number, name))
                break  # um número por cartão
    return tuple(found)


def _parse_message(msg: dict) -> Incoming | None:
    phone = _digits(msg.get("from"))
    if not phone:
        return None  # usuário com nome de usuário, sem telefone: o bot não reconhece
    if msg.get("group_id"):
        return None  # mensagem de grupo: nunca respondida
    msg_id, kind = msg.get("id", ""), msg.get("type")
    if kind == "text":
        return Incoming(msg_id, phone, "text", text=msg.get("text", {}).get("body", ""))
    if kind == "interactive":
        interactive = msg.get("interactive", {})
        reply = interactive.get("list_reply") or interactive.get("button_reply") or {}
        return Incoming(
            msg_id, phone, "choice", text=reply.get("title", ""), choice_id=reply.get("id", "")
        )
    if kind == "button":  # toque em botão de modelo
        button = msg.get("button", {})
        return Incoming(
            msg_id,
            phone,
            "choice",
            text=button.get("text", ""),
            choice_id=button.get("payload", ""),
        )
    if kind == "contacts":
        return Incoming(msg_id, phone, "contact", contacts=_contacts(msg))
    if kind in ("reaction", "system", "unsupported", "ephemeral"):
        return None
    return Incoming(msg_id, phone, "media", text=_MEDIA_NAMES.get(kind, f"uma mensagem ({kind})"))


def _parse_echo(echo: dict) -> Incoming | None:
    """Anfitriã escreveu pelo app WhatsApp Business (coexistência). `to` é o hóspede."""
    phone = _digits(echo.get("to"))
    if not phone or echo.get("group_id"):
        return None
    text = echo.get("text", {}).get("body", "") if echo.get("type") == "text" else ""
    return Incoming(echo.get("id", ""), phone, "echo", text=text)


def parse_webhook(payload: dict) -> list[Incoming]:
    events: list[Incoming] = []
    for entry in payload.get("entry", []):
        for change in entry.get("changes", []):
            value = change.get("value", {})
            parsed = [_parse_message(m) for m in value.get("messages", [])]
            parsed += [_parse_echo(e) for e in value.get("message_echoes", [])]
            events += [e for e in parsed if e is not None and e.id]
    return events
