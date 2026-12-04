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
O hóspede de teste (5500000000000) já começa cadastrado na casa `DEFAULT_HOUSE_ID`.
- Cada linha é uma mensagem do hóspede.
- `/anfitria <texto>` envia como a anfitriã, ex.: `/anfitria #ajuda` (precisa de `HOST_WHATSAPP` no `.env`).
- `/eco <texto>` simula a anfitriã escrevendo pelo app na conversa do hóspede (pausa o bot).
- `/opcao <id>` toca numa opção de lista/botão; o id aparece entre colchetes.
- Também aceita pipe: `"Qual o Wi-Fi?" | python scripts/chat_terminal.py`.

## Rodar o servidor
```powershell
uvicorn app.main:app --port 8000
```
Um processo só (sem `--workers`): os lembretes rodam dentro dele. O webhook fica em `/webhook`.

## Comandos da anfitriã (do número `HOST_WHATSAPP`)
`#ajuda`, `#casas`, `#hospede`, `#hospedes`, `#historico`, `#checkin`, `#checkout-horario`,
`#checkout`, `#retomar`. Encaminhar um contato para o bot também cadastra o hóspede.

Os modelos de mensagem que precisam de aprovação da Meta estão em [docs/templates.md](docs/templates.md).

## Trocar o provedor de IA
Mude `AI_PROVIDER` no `.env` para `gemini`, `claude` ou `fake`, e preencha a chave correspondente.
