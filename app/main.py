"""Ponto de entrada: cria a aplicação FastAPI, monta os serviços e inicia os lembretes.

    uvicorn app.main:app

Rode com um único processo (sem --workers): os lembretes e o SQLite vivem nele.
"""

import logging
import threading
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api.routes import health, webhook
from app.core.config import get_settings
from app.core.logging import setup_logging
from app.db.connection import connect
from app.integrations.ai.factory import get_provider
from app.integrations.whatsapp.client import WhatsAppClient
from app.repositories.conversations import ConversationRepository
from app.repositories.stays import StayRepository
from app.services.guest_support import GuestSupport
from app.services.scheduling import Scheduling

logger = logging.getLogger(__name__)

TICK_SECONDS = 60


def _run_ticks(scheduling: Scheduling, stop: threading.Event) -> None:
    while not stop.wait(TICK_SECONDS):
        try:
            scheduling.tick()
        except Exception:
            logger.exception("Falha na rodada de lembretes")  # a próxima rodada tenta de novo


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    setup_logging(settings.log_level)
    db = connect(settings.database_path)
    support = GuestSupport(
        repo=ConversationRepository(db),
        stays=StayRepository(db),
        ai=get_provider(settings),
        messenger=WhatsAppClient(
            token=settings.whatsapp_token,
            phone_number_id=settings.whatsapp_phone_number_id,
            api_version=settings.whatsapp_api_version,
            timeout_seconds=settings.whatsapp_timeout_seconds,
            template_language=settings.template_language,
        ),
        settings=settings,
    )
    app.state.settings = settings
    app.state.support = support

    stop = threading.Event()
    ticker = threading.Thread(target=_run_ticks, args=(support.scheduling, stop), daemon=True)
    ticker.start()
    yield
    stop.set()
    ticker.join(timeout=5)
    db.conn.close()


app = FastAPI(title="guest-concierge-bot", lifespan=lifespan)
app.include_router(health.router)
app.include_router(webhook.router)
