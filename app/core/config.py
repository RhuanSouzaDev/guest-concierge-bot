"""Configurações lidas do .env."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_ignore_empty=True, extra="ignore")

    # IA
    ai_provider: Literal["gemini", "claude", "fake"] = "fake"
    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.5-flash-lite"
    anthropic_api_key: str = ""
    claude_model: str = "claude-haiku-5-5"
    ai_timeout_seconds: float = 30
    ai_max_tokens: int = 1024
    history_limit: int = 10

    # WhatsApp Cloud API
    whatsapp_token: str = ""
    whatsapp_phone_number_id: str = ""
    whatsapp_verify_token: str = ""
    whatsapp_app_secret: str = ""
    whatsapp_api_version: str = "v26.0"
    whatsapp_timeout_seconds: float = 10
    template_language: str = "pt_BR"

    # Negócio
    host_whatsapp: str = ""
    timezone: str = "America/Sao_Paulo"
    auto_close_days: int = 2  # encerra sozinha N dias depois do check-out, sem agradecimento
    default_house_id: str = "example-house"  # só o chat_terminal usa (hóspede de teste)

    # App
    database_path: Path = Path("data/chatbot.db")
    houses_dir: Path = Path("data/houses")
    log_level: str = "INFO"


@lru_cache
def get_settings() -> Settings:
    return Settings()
