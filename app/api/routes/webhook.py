"""Webhook do WhatsApp.

GET  /webhook  -> verificação da Meta (hub.mode, hub.verify_token, hub.challenge).
POST /webhook  -> valida assinatura, converte o payload e agenda o atendimento em background.
Responde 200 rápido: a Meta reenvia a mensagem se a resposta demorar.
"""

import json
import logging
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Request
from fastapi.responses import PlainTextResponse

from app.api.deps import get_app_settings, get_support
from app.core.config import Settings
from app.core.security import is_valid_signature
from app.integrations.whatsapp.schemas import parse_webhook
from app.services.guest_support import GuestSupport

logger = logging.getLogger(__name__)
router = APIRouter()


@router.get("/webhook", response_class=PlainTextResponse)
def verify(
    settings: Annotated[Settings, Depends(get_app_settings)],
    mode: Annotated[str, Query(alias="hub.mode")] = "",
    token: Annotated[str, Query(alias="hub.verify_token")] = "",
    challenge: Annotated[str, Query(alias="hub.challenge")] = "",
) -> str:
    expected = settings.whatsapp_verify_token
    if mode == "subscribe" and expected and token == expected:
        return challenge
    raise HTTPException(status_code=403)


@router.post("/webhook")
async def receive(
    request: Request,
    background: BackgroundTasks,
    settings: Annotated[Settings, Depends(get_app_settings)],
    support: Annotated[GuestSupport, Depends(get_support)],
) -> dict[str, bool]:
    body = await request.body()  # bytes crus: a assinatura é calculada sobre eles
    signature = request.headers.get("x-hub-signature-256")
    if not is_valid_signature(body, signature, settings.whatsapp_app_secret):
        logger.warning("Webhook com assinatura inválida recusado")
        raise HTTPException(status_code=401)
    try:
        payload = json.loads(body)
    except ValueError:
        logger.warning("Webhook assinado mas ilegível; ignorado")
        return {"ok": True}  # 200: um payload ruim não deve ser reenviado pela Meta
    for incoming in parse_webhook(payload):
        background.add_task(support.handle, incoming)
    return {"ok": True}
