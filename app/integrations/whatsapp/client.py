"""Cliente da WhatsApp Cloud API (POST /{phone_number_id}/messages) via httpx."""

import logging

import httpx

from app.core.exceptions import WhatsAppError
from app.integrations.whatsapp.base import Option

logger = logging.getLogger(__name__)

# limites da Meta para mensagens interativas
MAX_LIST_OPTIONS = 10
LIST_TITLE_MAX = 24
BUTTON_TITLE_MAX = 20


def _cut(text: str, size: int) -> str:
    return text if len(text) <= size else text[: size - 1] + "…"


def _flat(text: str) -> str:
    """Parâmetros de modelo não aceitam quebra de linha, tab nem 4+ espaços seguidos."""
    return " ".join(text.split())


class WhatsAppClient:
    def __init__(
        self,
        token: str,
        phone_number_id: str,
        api_version: str,
        timeout_seconds: float,
        template_language: str,
    ) -> None:
        if not token or not phone_number_id:
            raise WhatsAppError("WHATSAPP_TOKEN e WHATSAPP_PHONE_NUMBER_ID são obrigatórios.")
        self._language = template_language
        self._http = httpx.Client(
            base_url=f"https://graph.facebook.com/{api_version}/{phone_number_id}",
            headers={"Authorization": f"Bearer {token}"},
            timeout=timeout_seconds,
        )

    def _post(self, to: str, payload: dict) -> None:
        body = {"messaging_product": "whatsapp", "to": to, **payload}
        try:
            response = self._http.post("/messages", json=body)
        except httpx.HTTPError as e:
            raise WhatsAppError(f"WhatsApp inacessível: {e!r}") from e
        if response.is_error:
            # o corpo traz o código da Meta (ex.: 131047 = fora da janela de 24h)
            raise WhatsAppError(f"WhatsApp recusou ({response.status_code}): {response.text}")

    def send_text(self, to: str, text: str) -> None:
        self._post(to, {"type": "text", "text": {"body": text}})

    def send_list(self, to: str, body: str, button: str, options: list[Option]) -> None:
        if not 1 <= len(options) <= MAX_LIST_OPTIONS:
            raise WhatsAppError(f"Lista precisa de 1 a {MAX_LIST_OPTIONS} opções.")
        rows = [{"id": oid, "title": _cut(title, LIST_TITLE_MAX)} for oid, title in options]
        self._post(
            to,
            {
                "type": "interactive",
                "interactive": {
                    "type": "list",
                    "body": {"text": body},
                    "action": {
                        "button": _cut(button, BUTTON_TITLE_MAX),
                        "sections": [{"rows": rows}],
                    },
                },
            },
        )

    def send_buttons(self, to: str, body: str, buttons: list[Option]) -> None:
        self._post(
            to,
            {
                "type": "interactive",
                "interactive": {
                    "type": "button",
                    "body": {"text": body},
                    "action": {
                        "buttons": [
                            {
                                "type": "reply",
                                "reply": {"id": bid, "title": _cut(t, BUTTON_TITLE_MAX)},
                            }
                            for bid, t in buttons
                        ]
                    },
                },
            },
        )

    def send_template(self, to: str, name: str, params: list[str]) -> None:
        template: dict = {"name": name, "language": {"code": self._language}}
        if params:
            template["components"] = [
                {"type": "body", "parameters": [{"type": "text", "text": _flat(p)} for p in params]}
            ]
        self._post(to, {"type": "template", "template": template})
