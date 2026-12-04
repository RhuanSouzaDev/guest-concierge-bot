"""ClaudeProvider: implementa AIProvider com o SDK anthropic. Usado em produção."""

import anthropic

from app.core.exceptions import AIProviderError
from app.domain.models import Message

_ROLES = {"guest": "user", "bot": "assistant"}


def to_claude_messages(messages: list[Message]) -> list[dict[str, str]]:
    return [{"role": _ROLES[m.role], "content": m.text} for m in messages]


class ClaudeProvider:
    def __init__(self, api_key: str, model: str, timeout_seconds: float, max_tokens: int) -> None:
        self._client = anthropic.Anthropic(api_key=api_key, timeout=timeout_seconds, max_retries=2)
        self._model = model
        self._max_tokens = max_tokens

    def generate_reply(self, system: str, messages: list[Message]) -> str:
        try:
            response = self._client.messages.create(
                model=self._model,
                max_tokens=self._max_tokens,
                system=system,
                messages=to_claude_messages(messages),
            )
        except anthropic.APIError as e:  # inclui timeout e erro de conexão
            raise AIProviderError(f"Claude falhou: {e}") from e

        text = "".join(b.text for b in response.content if b.type == "text").strip()
        if not text:
            raise AIProviderError(
                f"Claude retornou resposta vazia (stop_reason={response.stop_reason})."
            )
        return text
