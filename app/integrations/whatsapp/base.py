"""Interface de envio. É a única coisa que services/ conhece sobre o WhatsApp.

O cliente real (client.py), o terminal e os testes implementam a mesma interface.
Todos os métodos levantam WhatsAppError em falha.
"""

from typing import Protocol

Option = tuple[str, str]  # (id devolvido quando tocam, título exibido)


class Messenger(Protocol):
    def send_text(self, to: str, text: str) -> None: ...

    def send_list(self, to: str, body: str, button: str, options: list[Option]) -> None:
        """Lista com até 10 opções. Títulos acima de 24 caracteres são cortados."""
        ...

    def send_buttons(self, to: str, body: str, buttons: list[Option]) -> None:
        """Até 3 botões. Títulos acima de 20 caracteres são cortados."""
        ...

    def send_template(self, to: str, name: str, params: list[str]) -> None:
        """Modelo aprovado pela Meta; `params` preenche {{1}}, {{2}}... do corpo."""
        ...
