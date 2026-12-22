# 0004. Retry com backoff, fallback técnico entre providers e fallback com modelo fraco por feature

- Status: aceita (revisada em 2026-12-21: backoff exponencial com jitter, evidência do `mini` em amostra de 50 tickets, conta da margem da F3)
- Data: 2026-12-20
- Nível: solução

## Contexto

Na v1, com a OpenAI em `error_500` a classificação respondeu `500` e o `/admin/calls` mostrou três chamadas ao mesmo modelo: os SDKs `openai` 3.19.0 e `anthropic` 1.8.0 usados pela v1 têm, por padrão, `max_retries=2` e timeout de leitura de 600 s (lidos dos próprios SDKs no container da v1, ver README). Com a OpenAI em `timeout`, a borda devolveu `504` aos 30 s, a chamada continuou aberta e o SDK fez uma segunda tentativa 300 s depois. Retries em mais de uma camada se multiplicam. Os `large` são equivalentes entre si; os `mini` são mais rápidos, mais baratos e piores em pelo menos uma tarefa.

## Opções consideradas

1. Sem retry, só fallback: perde falhas transitórias de um único pedido.
2. Retry em várias camadas (SDK + gateway + app): multiplica tentativas e custo.
3. Retry só no gateway, limitado e com backoff, seguido de fallback para o `large` do outro provider e, por feature, para um `mini`.

E para o `mini`: aceitar em todas as features, em nenhuma, ou decidir por feature com evidência.

## Decisão

Opção 3, toda a resiliência no gateway; a aplicação não repete chamadas e não usa SDK.

- **Falhas que disparam retry:** erro de transporte, timeout da tentativa, `408`, `429` e `5xx`. Erros `4xx` definitivos não são repetidos. Saída truncada (`finish_reason`/`stop_reason` de corte) pula para o próximo destino sem repetir, porque a saída é determinística.
- **Máximo de tentativas por destino** (`gateway/config.json`, `retry`): `large` primário 2, `large` do outro provider 2, `mini` 1. Total máximo por chamada lógica: 5 (4 na F4, que não tem `mini`). Na F3 o limite vale por lote.
- **Backoff:** exponencial com jitter ("equal jitter"): antes da tentativa *n*+1 no mesmo destino espera `c/2 + U(0, c/2)`, com `c = min(1,0 s; 0,2 s × 2^(n-1))`. Com 2 tentativas por destino, a espera fica entre 100 e 200 ms; aumentar `attempts` alonga a espera (0,2 → 0,4 → 0,8 → 1,0 s de teto) sem mudar código. A troca de destino não espera: o outro provider não compartilha a falha.
- **Timeouts por tentativa** (`timeouts_s`): F1/F4 2,3 s (≈ 1,1 s medidos de resposta completa, ~2× de folga); F2 2,3 s de inatividade entre trechos e 24 s por geração; F3 13 s (lote de 150 tickets leva ~9,8 s medidos).
- **Streaming:** depois que o primeiro trecho chegou ao cliente, não há nova tentativa: o gateway emite `error` e a aplicação o converte no evento `error` do contrato.

### Conta das margens

- F1/F4 com o primário travado: 2 × 2,3 s + ≤ 0,2 s + ~1,1 s no fallback ≈ 5,9 s (medido: 5,83 s) < 15 s exigidos e < 13 s do cliente. Pior caso sem nenhum destino: 2,3 × 4 (+ 2,3 do `mini` na F1) + backoffs ≈ 11,9 s < 13 s do cliente → `503` explícito.
- F3, por lote: pior caso 5 × 13 s + backoffs ≈ 65 s, que excede tanto o timeout do cliente por lote (44 s) quanto o prazo global da tarefa (54 s). Quem limita é o prazo global: a tarefa vira `failed` em ≤ 54 s, dentro dos 60 s exigidos, e nunca fica presa em `running`. Medido com `claude-fake-large` em `timeout`: o mês inteiro chega a `failed` ("Prazo de processamento esgotado") em 54,2 s, com 48 tentativas `504` no primário e 12 lotes concluídos no `gpt-fake-large`. Ou seja, com o primário **travado** (não caído) o relatório do mês não se completa: cada lote gasta 2 × 13 s antes do fallback e 34 lotes em ondas de 12 não cabem em 54 s. Com o primário em `error_500` (falha imediata) o mês se completa pelo fallback. Mitigação possível, não adotada: não repetir o mesmo destino após timeout e aumentar a concorrência; fica registrada como limitação conhecida.

### F1 · Classificação: aceitar `mini`
Amostra dos 50 primeiros tickets de `data/tickets.jsonl` (`python3 tests/mini_vs_large.py`): `gpt-fake-mini` deu categoria e prioridade idênticas ao `large` em 50/50. A classificação ajuda a triagem e é revisável pelo atendente; responder com o `mini` é melhor que parar a abertura do ticket.

### F2 · Sugestão: aceitar `mini`
Em 10 tickets, o texto do `claude-fake-mini` nunca foi idêntico ao do `large` e teve 44% do tamanho. É um rascunho que o atendente lê e edita; um texto mais curto é melhor que nenhum. Se a geração cair depois de começar, o cliente recebe `error` e descarta o parcial.

### F3 · Relatório de temas: aceitar `mini`
Em 7 lotes diários (2026-08-01 a 2026-08-07), o relatório do `claude-fake-mini` foi idêntico ao do `large` em 7/7. Relatório interno, agregado e não automatizado. Se todos os destinos falharem, a tarefa vai a `failed` com motivo; nunca se publica relatório parcial.

### F4 · Extração: recusar `mini`
Nos mesmos 50 tickets, o `gpt-fake-mini` acertou o número do pedido em 45/50 e o produto em 43/50 (resposta idêntica em 39/50); em 5 tickets devolveu um número de pedido **diferente** do que o `large` extraiu (o `large` citou pedido em 28). Exemplo reproduzido em `tests/swap.py`: "Nota fiscal 123456, pedido #481516, produto smartwatch" → `large` `#481516`/`smartwatch`, `mini` `#123456`/`null`. A F4 alimenta automação de troca sem revisão humana: um pedido errado gera troca errada (frete, estoque, cliente). Falhar explicitamente (`503`) é melhor que responder errado.

## Consequências

- Custo máximo por chamada lógica cresce com falhas consecutivas (até 5 tentativas), mas cada tentativa reserva orçamento antes de sair (ADR 0006).
- A qualidade do `mini` foi medida só no simulador; com modelos reais a amostra precisa ser refeita.
- Circuit breaker está fora do escopo: com um provider fora, cada pedido ainda paga as 2 tentativas no primário antes do fallback.

## Evidência

- `python3 tests/resilience.py`: com `error_500` e com `timeout` no primário da F1, `/admin/calls` mostra `gpt-fake-large`, `gpt-fake-large`, `claude-fake-large`; com os dois `large` em `error_500`, F1/F2/F3 respondem pelo `mini` e F4 devolve `503`.
- `python3 tests/mini_vs_large.py`: números da amostra acima.
- Registro das execuções em `docs/ensaios.md`.
