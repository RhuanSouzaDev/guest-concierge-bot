"""Monta os prompts: instruções de app/prompts/ + dados das casas + histórico recente."""

from dataclasses import replace
from pathlib import Path

from app.domain.models import House, Message

PROMPTS_DIR = Path(__file__).parents[1] / "prompts"


def _prompt(name: str) -> str:
    # lido a cada chamada: editar o prompt não exige reiniciar o app
    return (PROMPTS_DIR / name).read_text(encoding="utf-8").strip()


def build_system(house: House) -> str:
    return f"{_prompt('system.md')}\n\n# Informações da casa\n\n{house.content.strip()}"


def build_system_multi(houses: list[House]) -> str:
    """Hóspede com 2+ hospedagens ativas: a IA decide se a dúvida depende da casa."""
    blocks = "\n\n".join(f"## Hospedagem: {h.name}\n\n{h.content.strip()}" for h in houses)
    return (
        f"{_prompt('system.md')}\n\n{_prompt('multi_house.md')}\n\n"
        f"# Hospedagens ativas do hóspede\n\n{blocks}"
    )


def schedule_prompt() -> str:
    return _prompt("schedule.md")


def normalize_history(messages: list[Message], limit: int) -> list[Message]:
    """Corta nas últimas `limit`, junta mensagens seguidas do mesmo autor e começa no hóspede.

    O que a anfitriã escreveu pelo app conta como lado do atendimento ("bot").
    O Claude exige papéis alternados começando por "user"; o Gemini funciona melhor assim.
    """
    merged: list[Message] = []
    for msg in messages[-limit:]:
        if msg.role == "host":
            msg = replace(msg, role="bot")
        if merged and merged[-1].role == msg.role:
            merged[-1] = replace(merged[-1], text=f"{merged[-1].text}\n{msg.text}")
        else:
            merged.append(msg)
    while merged and merged[0].role != "guest":
        merged.pop(0)
    return merged
