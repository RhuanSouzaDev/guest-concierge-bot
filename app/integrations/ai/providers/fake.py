"""FakeProvider: resposta fixa, sem rede. Usado nos testes automatizados."""

from app.domain.models import Message


class FakeProvider:
    def __init__(self, reply: str = "Olá! Como posso ajudar na sua estadia?") -> None:
        self.reply = reply
        self.calls: list[tuple[str, list[Message]]] = []

    def generate_reply(self, system: str, messages: list[Message]) -> str:
        self.calls.append((system, messages))
        return self.reply
