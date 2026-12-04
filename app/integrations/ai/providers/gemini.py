"""GeminiProvider: implementa AIProvider com o SDK google-genai. Usado nos testes."""

import httpx
import httpx2
from google import genai
from google.genai import errors, types

from app.core.exceptions import AIProviderError
from app.domain.models import Message

_ROLES = {"guest": "user", "bot": "model"}
# 1 chamada + 2 novas tentativas em 408, 429, 5xx (ex.: 503 de sobrecarga), timeout e conexão
_RETRY = types.HttpRetryOptions(attempts=3, initial_delay=1, max_delay=8)


def to_gemini_contents(messages: list[Message]) -> list[types.Content]:
    return [types.Content(role=_ROLES[m.role], parts=[types.Part(text=m.text)]) for m in messages]


class GeminiProvider:
    def __init__(self, api_key: str, model: str, timeout_seconds: float, max_tokens: int) -> None:
        self._client = genai.Client(
            api_key=api_key,
            http_options=types.HttpOptions(
                timeout=int(timeout_seconds * 1000),  # em ms, por tentativa
                retry_options=_RETRY,
            ),
        )
        self._model = model
        self._max_tokens = max_tokens

    def generate_reply(self, system: str, messages: list[Message]) -> str:
        try:
            response = self._client.models.generate_content(
                model=self._model,
                contents=to_gemini_contents(messages),
                config=types.GenerateContentConfig(
                    system_instruction=system,
                    max_output_tokens=self._max_tokens,
                ),
            )
        except errors.APIError as e:
            raise AIProviderError(f"Gemini falhou ({e.code}): {e.message}") from e
        except (httpx.HTTPError, httpx2.HTTPError) as e:  # timeout e rede não viram APIError
            raise AIProviderError(f"Gemini inacessível: {e!r}") from e

        text = (response.text or "").strip()
        if not text:
            raise AIProviderError("Gemini retornou resposta vazia (bloqueio ou limite de tokens).")
        return text
