# 0003. Decidir o modo de execução de cada feature (síncrono, streaming, assíncrono)

- Status: aceita
- Data: 2026-12-20
- Nível: solução

## Contexto

A borda (`edge/nginx.conf`) encerra com `504` a requisição que passa 30 s sem nenhum byte. Na v1 o relatório do mês morreu em `504` aos 30,027 s e a aplicação continuou chamando o modelo por mais ~5 minutos (diagnóstico no README); a sugestão só aparecia depois de ~16 s. Requisitos de experiência: F1 completa em até 3 s; F2 primeiro trecho em até 1,5 s; F3 aceita o mês em até 1 s e entrega o relatório dos 5.000 tickets depois; nada termina em `504`; síncronas respondem em até 15 s mesmo com o provider travado; tarefa assíncrona que não termina vira `failed` em até 60 s.

## Opções consideradas

Para cada feature: HTTP síncrono com timeout explícito, streaming SSE, ou Asynchronous Request-Reply (202 + status + 303).

## Decisão

### F1 · Classificação: síncrono
"Alguém está esperando agora?" Sim: o cliente espera a confirmação na abertura do ticket. "Cabe no orçamento de latência?" Sim: saída curta de valores fixos, 1,1 s medido. Categoria e prioridade só servem juntas, então não há o que consumir aos poucos. Timeout explícito: 2,3 s por tentativa no gateway e 13 s no cliente HTTP da aplicação.

### F2 · Sugestão: streaming SSE
"É consumível aos poucos?" Sim: o atendente começa a ler e editar assim que o texto aparece, e a saída é longa (~16 s para completar). `text/event-stream` com `data: {"chunk": ...}`, `event: end` no fim e `event: error` no próprio stream quando a geração cai depois do `200`. O gateway repassa SSE no formato OpenAI; a aplicação desliga buffer da borda com `X-Accel-Buffering: no`.

### F3 · Relatório de temas: assíncrono (Asynchronous Request-Reply)
"Cabe no orçamento de latência?" Não: 34 lotes de 150 tickets, ~10 s por lote; em série passaria de 5 minutos. "Alguém está esperando agora?" Não: painel interno no navegador, sem callback. `202` com `Location` e `Retry-After`; status `200` com `pending`/`running`/`failed` (com `reason`); `303` para o resultado em `done`. Até 12 lotes concorrentes; prazo global de 54 s por tarefa (`jobs.py`), abaixo dos 60 s exigidos. Estado em memória, processo único; o quinto relatório simultâneo recebe `429`.

### F4 · Extração: síncrono
"Alguém está esperando agora?" A automação de troca espera o objeto completo para agir; os dois campos são pequenos e só têm valor juntos. Síncrono com o mesmo timeout da F1, validando o formato do pedido antes de responder.

## Consequências

- O cliente da F2 interpreta eventos e precisa descartar a sugestão se receber `error`.
- O cliente da F3 consulta o `Location`; reiniciar a `app` perde tarefas e resultados (fora de escopo do enunciado). Réplicas exigiriam estado compartilhado.
- Nenhum serviço extra (fila, banco, worker) foi adicionado: a tarefa roda em `asyncio` no próprio processo da `app`.

## Evidência

`python3 tests/characterization/run.py` e `python3 tests/resilience.py` medem pela borda: F1 ~1,1 s; F2 primeiro trecho ~0,85 s e total ~16 s; F3 `202` em < 0,03 s e mês completo com `total_tickets` 5000 e 34 chamadas `topics` no `/admin/calls`; F3 com os dois providers em `error_500` chega a `failed` com motivo em ~0,5 s. Números em `docs/ensaios.md`.
