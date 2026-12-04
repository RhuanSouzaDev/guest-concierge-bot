# Design — Chatbot de atendimento para locação por diária

## Intenção
Bot de WhatsApp que responde dúvidas de hóspedes (check-in, check-out, regras,
Wi-Fi, como chegar, limpeza) usando IA, e encaminha para a anfitriã quando não
souber ou quando o assunto for delicado (reclamação, dinheiro, emergência).

## Objetivos
- Responder com base apenas nas informações cadastradas de cada casa.
- Trocar o provedor de IA (Gemini nos testes → Claude em produção) mudando só a configuração.
- Encaminhar para a anfitriã e pausar o bot naquela conversa.

## Fora do escopo (por enquanto)
- Integração com o chat do Airbnb.
- Painel web, banco de dados de reservas, pagamentos.
- Enviar senhas (porta, Wi-Fi) ou dados de acesso: só a anfitriã informa, e elas não são cadastradas nas casas.

## Anti-objetivos
- Bot que inventa informação (preço, disponibilidade, regras) que não está cadastrada.
- Bot que responde sobre qualquer assunto (proibido pela Meta e inútil aqui).

## Abordagem escolhida
App Python único (FastAPI) + WhatsApp Cloud API oficial + informações das casas
em Markdown + histórico em SQLite.
Descartadas: plataforma com painel e RAG (trabalho demais para poucas casas) e
WhatsApp Web não oficial (risco de banimento do número).

## Camadas
| Pasta | Responsabilidade | Pode depender de |
|---|---|---|
| `app/api` | Rotas HTTP (webhook, health). Sem regra de negócio | services, core |
| `app/core` | Configuração, logs, segurança, exceções | nada do projeto |
| `app/domain` | Modelos de dados puros (mensagem, conversa, casa) | nada do projeto |
| `app/services` | Regras de negócio e orquestração do atendimento | domain, repositories, interfaces de integrations |
| `app/integrations` | Conversa com serviços externos (IA, WhatsApp) | domain, core |
| `app/repositories` | Leitura e escrita do histórico | db, domain |
| `app/db` | Conexão e esquema SQLite | core |

Regra principal: `services` só conhece a interface `AIProvider` (`integrations/ai/base.py`).
Qual provedor usar é decidido em `integrations/ai/factory.py` a partir do `.env`.

## Fluxo de uma mensagem
1. Meta chama `POST /webhook` → `api/routes/webhook.py` valida a assinatura (`core/security.py`).
2. Payload vira `domain.Message` (`integrations/whatsapp/schemas.py`).
3. `services/guest_support.py`: carrega histórico, verifica se a conversa está pausada,
   monta o prompt (`services/prompt_builder.py` + `services/knowledge.py`), chama a IA.
4. Se a IA pedir encaminhamento → `services/handoff.py` avisa a anfitriã e pausa a conversa.
5. Resposta enviada por `integrations/whatsapp/client.py` e salva no histórico.

## Decisões minhas (podem ser revistas)
- SQLite via `sqlite3` da biblioteca padrão, sem ORM. Trocar por SQLAlchemy se o banco crescer.
- Webhook responde 200 rápido e processa em `BackgroundTasks` do FastAPI (a Meta reenvia se demorar).
- Deduplicação pelo ID da mensagem do WhatsApp (a Meta pode entregar a mesma mensagem duas vezes).
- Provedor `fake` para testes, sem chamar API nenhuma.
- Fluxo síncrono: o `BackgroundTasks` roda funções `def` numa thread, então `sqlite3` e os SDKs
  não bloqueiam o servidor. Deduplicação atômica com `INSERT OR IGNORE` no `whatsapp_id`.
- Marcador de encaminhamento: a IA escreve `[ENCAMINHAR]`; `services/handoff.py` remove e decide.
  Se a IA falhar (timeout, erro), o bot também encaminha.
- Histórico: últimas `HISTORY_LIMIT` (10) mensagens, juntando seguidas do mesmo autor.
- A casa vem da hospedagem ativa do hóspede. `DEFAULT_HOUSE_ID` só é usado no `chat_terminal`.
- A anfitriã reativa o bot enviando `#retomar <número>` do `HOST_WHATSAPP` para o número do bot.
- `guest_support` recebe a função `send(phone, text)`: terminal, testes e WhatsApp usam o mesmo fluxo.
- O bot fala como atendente da equipe: em vez de dizer que não sabe, diz que vai verificar. Não se
  apresenta como robô, mas não nega se perguntarem a sério.

## Fase 2 — Hospedagens e anfitriã (decidido em 04/12/2026)

### Números
- **Número do atendimento:** um só, com **coexistência** da Meta. A anfitriã usa o app WhatsApp
  Business nesse número e o bot usa a Cloud API. O que ela digita no app chega ao bot pelo webhook
  `smb_message_echoes` (precisa assinar esse campo além de `messages`).
- **Número pessoal da anfitriã (`HOST_WHATSAPP`):** usado só para enviar comandos ao bot e receber
  avisos. Ela não consegue mandar comando para o próprio número do atendimento.

### Quem o bot atende
- Comandos (`#...`) só valem se vierem de `HOST_WHATSAPP`. De qualquer outro número: ignorados em
  silêncio (sem resposta e sem chamar a IA).
- O webhook valida a assinatura `X-Hub-Signature-256` com `WHATSAPP_APP_SECRET`. Sem isso, alguém
  poderia forjar uma mensagem "da anfitriã" chamando o webhook direto.
- O bot só responde a números com **hospedagem ativa**. Desconhecidos, grupos e números com hospedagem
  encerrada não recebem nada: a anfitriã responde pelo app. A coexistência não sincroniza grupos.
- Mensagem da anfitriã digitada no app (eco) numa conversa: entra no histórico e serve para detectar
  horários. Nunca é tratada como comando.
- Quando a anfitriã escreve pelo app numa conversa, o bot **pausa só aquele contato** (como no
  encaminhamento). Os outros seguem normais. Ela reativa com `#retomar <número>`.

### Hospedagens
Tabela `hospedagens`: telefone, nome, casa, check-in, check-out, situação (`ativa` | `encerrada`).
- Cadastro: encaminhar o **cartão de contato** ao bot (ele responde com a lista de casas) ou
  `#hospede <número> <nome> <nº da casa>`. `#casas` lista as casas numeradas.
- Hóspede que volta: o check-out encerra a hospedagem (fica só como histórico). Um novo cadastro cria
  outra hospedagem ativa; a casa da conversa vem sempre da hospedagem ativa.
- Mesmo telefone e mesma casa já ativos: o bot avisa e não duplica.
- Mais de uma hospedagem ativa ao mesmo tempo é permitido (ver abaixo).

### Hóspede com 2+ hospedagens ativas
1. Ele manda uma mensagem. A IA recebe as casas ativas: cumprimento ou assunto geral é respondido
   direto; dúvida que depende da casa vem com o marcador `[ESCOLHER_CASA]`.
2. O bot envia a lista: "Sobre qual hospedagem é a sua dúvida?".
3. Ao escolher, o bot responde a pergunta que ele já tinha mandado.
4. Depois de responder: "Mais alguma dúvida sobre a <casa>?" com os botões [Sim] [Não].
   Sim → a próxima pergunta vai para a mesma casa. Não, ou nova pergunta digitada sem tocar no botão →
   a próxima dúvida mostra a lista de novo.
- Com 1 hospedagem ativa nada disso aparece.
- Estado na tabela `conversations`: etapa do menu e casa escolhida. A pergunta pendente não precisa
  ser guardada: ela já está no histórico e a IA a vê junto com a casa escolhida.
- Com 2+ hospedagens ativas a IA não lê horários da conversa; a anfitriã usa `#checkin`.

### Horários de check-in e check-out
- A IA olha mensagens do hóspede e da anfitriã (ecos) que contenham data ou hora (filtro simples antes,
  para não gastar chamada). Se achar horário combinado ou cancelado, pede confirmação à anfitriã:
  "Check-in da Maria (Casa X) em 10/12 às 15h. [Confirmar] [Corrigir]".
- Ou direto: `#checkin <número> <dd/mm> <hh:mm>` e `#checkout-horario <número> <dd/mm> <hh:mm>`.
- Lembretes 4h e 1h antes de cada horário confirmado, salvos na tabela `lembretes` e enviados por uma
  tarefa que roda a cada minuto. Horário mudou ou foi cancelado: os lembretes pendentes são apagados.
  Lembrete cujo horário já passou não é enviado.

### Check-out e agradecimento
- `#checkout <número>`: com 1 hospedagem ativa, envia o agradecimento e encerra. Com 2+, a anfitriã
  recebe a lista para escolher qual encerrar. `#checkout` sem número lista todas as ativas.

### Comandos da anfitriã
`#casas`, `#hospede`, `#hospedes`, `#historico`, `#checkin`, `#checkout-horario`, `#checkout`,
`#retomar <número>`, `#ajuda`.

- `#hospedes`: hospedagens **ativas**, ordenadas pelo check-in mais próximo. Cada linha traz nome,
  número, casa, check-in e check-out (ou "a combinar") e se o bot está **pausado** naquele contato.
  ```
  1. Maria Silva — +55 11 99999-9999 — Casa Ubatuba
     Check-in 10/12 15h · Check-out 14/12 11h · ⏸️ bot pausado (#retomar 5511999999999)
  ```
- `#historico`: **todas** as hospedagens, ativas e encerradas, da mais recente para a mais antiga
  (pela data de check-in; sem data, pela data do cadastro). Cada linha traz ✅ ativa ou ⬜ encerrada.
  Mostra 20 por vez: `#historico 2` traz a página seguinte. `#historico <número>` mostra só as
  hospedagens daquele hóspede.

### Regras da Meta que afetam o desenho (conferidas em 04/12/2026)
- Mensagem iniciada pelo bot fora da janela de 24h exige **modelo aprovado**: apresentação, lembretes,
  agradecimento e aviso à anfitriã serão modelos de categoria "utilidade".
- Desde 01/10/2026, segundo avisos de parceiros da Meta, mensagens de utilidade dentro da janela também
  passaram a ser cobradas. Conferir a tabela de preços antes de subir.
- Lista interativa: no máximo 10 opções no total. Botões de resposta: no máximo 3.
- Coexistência: o cadastro é feito pelo Embedded Signup de um parceiro da Meta (Solution Partner ou
  Tech Provider); o app precisa ser aberto pelo menos a cada ~13 dias. A disponibilidade no Brasil não
  foi confirmada.
- Nomes de usuário (BSUID): quem adotar nome de usuário pode chegar sem telefone no webhook. Nesse caso
  o bot não reconhece a pessoa e fica em silêncio (a anfitriã atende). Guardar o `user_id` junto.

## Deploy e finalização (decidido, a fazer depois da Fase 2)
- Hospedagem **com disco persistente**; o `chatbot.db` fica nele (`DATABASE_PATH`). Hospedagem a escolher.
- **Backup diário no Cloudflare R2**, em bucket privado: script gera a cópia com `VACUUM INTO`, envia,
  e mantém os últimos 30 dias. Credenciais só no `.env`.
- Testar a restauração antes de publicar. Guardar o `.env` num gerenciador de senhas.

### Outras decisões (04/12/2026)
- **Áudio, foto, figurinha, vídeo, documento, contato do hóspede:** o bot responde "Só um minuto, vou
  verificar..." e pausa o contato, avisando a anfitriã (a IA só lê texto).
- **Check-out esquecido:** a hospedagem encerra sozinha 2 dias depois da data de check-out
  (`AUTO_CLOSE_DAYS`), sem agradecimento. Sem data de check-out ela não encerra sozinha.
- **Idioma:** o bot responde no idioma do hóspede. Modelos (lembretes etc.) saem em português.
- **Apresentação e agradecimento:** modelos cordiais que citam só o nome do hóspede. Textos em
  `docs/templates.md`.
- **Lembretes:** 4h e 1h antes do check-in e do check-out, no fuso `TIMEZONE` (Brasília).
- **Comandos:** só `HOST_WHATSAPP`.
- **Lembrete que falhou** não é reenviado (evita lembrete atrasado); fica no log.

### Como funciona por dentro
- `services/guest_support.py` decide quem é atendido; `services/host_commands.py` trata comandos e
  menus da anfitriã; `services/scheduling.py` cuida de horários, lembretes e encerramento.
- Os ids das opções de lista/botão carregam os dados (`cad:<tel>:<casa>:<nome>`, `fim:<id>`,
  `hor:<id>:<tipo>:<horário>`), então nada fica guardado entre a pergunta e o toque.
- Os lembretes rodam numa thread do próprio app, a cada minuto. Rodar com **um processo só**.
- Aviso à anfitriã: texto/botões se ela falou com o bot nas últimas ~24h; senão, o modelo
  `aviso_anfitria` com o comando equivalente escrito no texto.

## Pendente
- Aprovar os modelos de `docs/templates.md` na Meta.
- Testar com o número de teste gratuito da Cloud API (sem coexistência) e depois com a coexistência.
- Escolher o parceiro da Meta para a coexistência e confirmar que ela funciona no Brasil.
