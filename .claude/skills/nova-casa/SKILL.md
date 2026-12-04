---
name: nova-casa
description: Cadastra uma nova casa para o bot em data/houses/<id>.md a partir do modelo e confere se nenhuma seção ficou vazia.
disable-model-invocation: true
argument-hint: <id-da-casa> [informações da casa coladas]
---

Cadastre a casa `$ARGUMENTS` para o bot de atendimento.

1. O id é a primeira palavra dos argumentos: minúsculas, sem acento, palavras separadas por hífen (ex.: `casa-da-praia`). Se o arquivo `data/houses/<id>.md` já existir, pare e pergunte se deve sobrescrever.
2. Use `data/houses/example-house.md` como modelo: mesmos títulos `##`, na mesma ordem.
3. Preencha com as informações que o usuário passou. **Nunca invente** horário, endereço, regra ou senha: o bot responde só com o que está aqui.
4. Não coloque nenhuma senha (nem a do Wi-Fi), código de fechadura ou dado de acesso: qualquer pessoa pode escrever para o bot, e só a anfitriã informa isso.
5. Ao terminar, liste as seções que ficaram vazias ou incompletas e pergunte ao usuário o que falta.
6. Lembre que o bot usa a casa definida em `DEFAULT_HOUSE_ID` no `.env`.
