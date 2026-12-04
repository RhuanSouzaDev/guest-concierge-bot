"""Interface que todo provedor de IA implementa. É a única coisa que services/ conhece sobre IA."""

from typing import Protocol

from app.domain.models import Message


class AIProvider(Protocol):
    def generate_reply(self, system: str, messages: list[Message]) -> str:
        """Gera a resposta do bot. `messages` alterna guest/bot e começa e termina em guest.

        Levanta AIProviderError em qualquer falha.
        """
        ...
