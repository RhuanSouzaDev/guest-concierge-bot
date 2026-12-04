# Modelos de mensagem (para aprovar na Meta)

Cadastre cada um no **WhatsApp Manager → Modelos de mensagem**, idioma **Português (BR)**.
O **nome** precisa ser exatamente o da tabela: é assim que o bot encontra o modelo
(`app/services/notify.py`). Os `{{1}}`, `{{2}}`... são preenchidos pelo bot.

| Nome | Categoria sugerida | Variáveis |
|---|---|---|
| `apresentacao` | Utilidade | {{1}} primeiro nome |
| `agradecimento` | Utilidade | {{1}} primeiro nome |
| `lembrete_checkin` | Utilidade | {{1}} nome, {{2}} data (10/12), {{3}} hora (15h) |
| `lembrete_checkout` | Utilidade | {{1}} nome, {{2}} data, {{3}} hora |
| `aviso_anfitria` | Utilidade | {{1}} texto do aviso |

A Meta pode reclassificar apresentação e agradecimento como **Marketing** (mais caro), porque não
tratam de uma transação. Se isso acontecer, aceite ou ajuste o texto para citar a reserva.

## Textos sugeridos

**apresentacao**
> Olá, {{1}}! 😊 Aqui é a equipe de atendimento da sua hospedagem. Muito obrigado por nos escolher!
> Estamos à disposição para ajudar no que precisar antes e durante a sua estadia. Qualquer dúvida, é
> só mandar uma mensagem por aqui.

**agradecimento**
> Olá, {{1}}! Muito obrigado por ter se hospedado com a gente. Foi um prazer receber você! Esperamos
> que tenha aproveitado a estadia e que volte sempre. 💛

**lembrete_checkin**
> Olá, {{1}}! Passando para lembrar que o seu check-in está combinado para {{2}}, às {{3}}. Qualquer
> imprevisto, é só avisar por aqui.

**lembrete_checkout**
> Olá, {{1}}! Lembrete: o seu check-out está combinado para {{2}}, às {{3}}. Qualquer dúvida, é só
> chamar por aqui.

**aviso_anfitria** (vai para o seu número pessoal quando a conversa com o bot está fechada há 24h)
> Aviso do atendimento: {{1}}

## Regras da Meta
- O texto não pode começar nem terminar com uma variável.
- Ao cadastrar, a Meta pede um exemplo para cada variável (ex.: "Maria", "10/12", "15h").
- Apresentação e agradecimento citam só o nome do hóspede, sem a casa (decisão de 04/12/2026).
- Os lembretes e o agradecimento saem sempre em português, mesmo para hóspede estrangeiro.
