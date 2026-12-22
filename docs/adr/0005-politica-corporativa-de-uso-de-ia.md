# 0005. Política corporativa de uso de IA: providers, credenciais e teto de gasto por aplicação

- Status: aceita (revisada em 2026-12-21: separada do mecanismo técnico, que foi para a ADR 0006)
- Data: 2026-12-20
- Nível: corporativa

## Contexto

Três meses depois de colocar IA no helpdesk "a conta chegou" (cenário). No diagnóstico da v1, um único pedido do relatório mensal que terminou em `504` para o usuário continuou consumindo o provider por mais ~5 minutos: US$ 0,85 de tokens, dos quais ~94% gastos depois que ninguém mais esperava a resposta. As chaves dos providers estavam na configuração da aplicação, sem limite de gasto ou de volume. A decisão aqui não é técnica: é o que a empresa aceita e quem responde por isso.

## Opções consideradas

1. Cada time contrata e usa providers com as próprias chaves (situação da v1).
2. Centralizar o acesso: aplicações nunca recebem credencial de provider; cada aplicação tem uma credencial própria, com teto de gasto e de volume definidos pelo dono do orçamento.
3. Proibir IA generativa em produção até haver contrato corporativo.

## Decisão

Opção 2, como política da empresa para qualquer sistema com IA:

- **Providers aceitos:** apenas OpenAI e Anthropic (os dois com contrato), sempre por trás do gateway corporativo (ADR 0001). Nenhum provider novo entra sem revisão desta ADR.
- **Credenciais:** chaves de provider ficam só no gateway. Toda aplicação recebe uma chave virtual própria, que identifica o sistema que consome.
- **Teto por aplicação:** toda chave virtual de aplicação tem orçamento e limite de requisições. Para o helpdesk: US$ 20 por ciclo de faturamento e 600 requisições por minuto. Estourar o teto recusa o pedido antes do provider; aumentar o teto é decisão do dono do orçamento, não do time.
- **Chaves de demonstração** com teto pequeno (US$ 0,001 e 1 req/min) existem para provar a política ao auditor.

## Consequências

- O gasto de IA tem dono e limite conhecidos; um defeito como o da v1 passa a ter custo máximo.
- Times dependem do gateway para qualquer chamada a modelo e de um pedido formal para subir teto.
- Os valores (US$ 20, 600 rpm) são da demonstração; em produção, saem do orçamento anual de cada área.
- O mecanismo que aplica a política (reserva, reconciliação, janela de RPM) e suas limitações estão na ADR 0006.

## Evidência

- `gateway/config.json`, bloco `keys`: `desk-local` com `budget` e `rpm`; `demo-budget` e `demo-rate`.
- `docker compose exec app env` não contém `FAKE_*`; a `app` recebe só `HELPDESK_KEY`.
- Roteiro de governança do README (`python3 tests/resilience.py --governance`).
