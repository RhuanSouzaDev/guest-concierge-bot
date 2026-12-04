"""Retorna o AIProvider configurado em AI_PROVIDER (gemini | claude | fake)."""

from app.core.config import Settings
from app.core.exceptions import AIProviderError
from app.integrations.ai.base import AIProvider


def _require(value: str, name: str) -> None:
    if not value:
        raise AIProviderError(f"{name} não configurada no .env.")


def get_provider(settings: Settings) -> AIProvider:
    # SDKs importados só no ramo usado: falta de chave/pacote de um provedor não afeta o outro
    match settings.ai_provider:
        case "gemini":
            _require(settings.gemini_api_key, "GEMINI_API_KEY")
            from app.integrations.ai.providers.gemini import GeminiProvider

            return GeminiProvider(
                api_key=settings.gemini_api_key,
                model=settings.gemini_model,
                timeout_seconds=settings.ai_timeout_seconds,
                max_tokens=settings.ai_max_tokens,
            )
        case "claude":
            _require(settings.anthropic_api_key, "ANTHROPIC_API_KEY")
            from app.integrations.ai.providers.claude import ClaudeProvider

            return ClaudeProvider(
                api_key=settings.anthropic_api_key,
                model=settings.claude_model,
                timeout_seconds=settings.ai_timeout_seconds,
                max_tokens=settings.ai_max_tokens,
            )
        case "fake":
            from app.integrations.ai.providers.fake import FakeProvider

            return FakeProvider()
