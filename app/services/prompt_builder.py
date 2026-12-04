"""Monta o prompt: instruções de app/prompts/system.md + dados da casa + histórico recente."""

from dataclasses import replace
from pathlib import Path

from app.domain.models import House, Message

SYSTEM_PROMPT_PATH = Path(__file__).parents[1] / "prompts" / "system.md"


def build_system(house: House) -> str:
    # lido a cada chamada: editar o prompt não exige reiniciar o app
    instructions = SYSTEM_PROMPT_PATH.read_text(encoding="utf-8").strip()
    return f"{instructions}\n\n# Informações da casa\n\n{house.content.strip()}"


def normalize_history(messages: list[Message], limit: int) -> list[Message]:
    """Corta nas últimas `limit`, junta mensagens seguidas do mesmo autor e começa no hóspede.

    O Claude exige papéis alternados começando por "user"; o Gemini funciona melhor assim.
    """
    merged: list[Message] = []
    for msg in messages[-limit:]:
        if merged and merged[-1].role == msg.role:
            merged[-1] = replace(merged[-1], text=f"{merged[-1].text}\n{msg.text}")
        else:
            merged.append(msg)
    while merged and merged[0].role != "guest":
        merged.pop(0)
    return merged
