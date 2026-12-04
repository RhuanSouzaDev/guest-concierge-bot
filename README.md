# guest-concierge-bot

Bot de WhatsApp com IA para atendimento de hóspedes em locação por diária.

Veja o desenho do projeto em [docs/design.md](docs/design.md).

## Como rodar (Windows / PowerShell)
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
copy .env.example .env               # preencha as chaves
python scripts/chat_terminal.py      # testar a IA sem WhatsApp
pytest
```
No Linux/macOS, ative com `source .venv/bin/activate`.

## Testar no terminal
- Cada linha é uma mensagem do hóspede.
- `/anfitria #retomar 5500000000000` simula a anfitriã reativando o bot (precisa de `HOST_WHATSAPP` no `.env`).
- Também aceita pipe: `"Qual o Wi-Fi?" | python scripts/chat_terminal.py`.

## Trocar o provedor de IA
Mude `AI_PROVIDER` no `.env` para `gemini`, `claude` ou `fake`, e preencha a chave correspondente.
