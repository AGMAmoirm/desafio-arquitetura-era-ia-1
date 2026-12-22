# Ensaios pela borda (20 e 21/12/2026)

Ambiente local do Docker Desktop. Portas do Helpdesk 8413, 8913 e 8713. Os comandos de reprodução estão no README. Latências em segundos.

## Aplicação original

```text
/tickets/classification 422 0.006
/tickets/classification 200 1.136
/tickets/reply-suggestion 422 0.027
/tickets/reply-suggestion 200 15.97
/reports/topics 422 0.004
/reports/topics 200 9.858
/tickets/extraction 422 0.023
/tickets/extraction 200 1.082
/tickets/classification 500 1.246
/reports/topics 504 30.058
[('topics', None, 'claude-fake-large'), ('classify', 500, 'gpt-fake-large'), ('classify', 500, 'gpt-fake-large'), ('classify', 500, 'gpt-fake-large'), ('extract', 200, 'gpt-fake-large'), ('topics', 200, 'claude-fake-large'), ('topics', 200, 'claude-fake-large'), ('topics', 200, 'claude-fake-large'), ('suggest', 200, 'claude-fake-large'), ('topics', 200, 'claude-fake-large'), ('classify', 200, 'gpt-fake-large')]
```

## Piloto

```text
F1-invalid 422 OK
F1 200 OK
F2-invalid 422 OK
F2 200 OK
F3-invalid 422 OK
F3 200 OK
F4-invalid 422 OK
F4 200 OK
```

## Versão desacoplada

```text
F1-invalid 422 OK
F1 200 OK
F2-invalid 422 OK
F2 200 OK
F3-invalid 422 OK
F3 200 OK
F4-invalid 422 OK
F4 200 OK
```

## Versão final (gateway com API própria `/complete`, 20/12/2026; histórico)

Execução anterior à revisão de 21/12, mantida como registro. A execução vigente está em "Versão final revisada".



```text
F1-invalid 422 OK
F1 1.093
F1 200 OK
F2-invalid 422 OK
F2 end primeiro=0.8700993000529706 total=16.334s caracteres=2424
F2 200 OK
F3-invalid 422 OK
F3 202 em 0.004s
F3 303 → 200 137 10.207
F3 200 OK
F4-invalid 422 OK
F4 1.112
F4 200 OK
demo-budget 402 {'detail': 'budget'} 1 1
demo-rate 429 {'detail': 'rate_limit'} 2 2
F3 202 em 0.027s
F3 303 → 200 5000 30.069
34 lotes / 5000 tickets
F1 error_500 ['gpt-fake-large', 'gpt-fake-large', 'claude-fake-large'] 1.293
F1 timeout ['gpt-fake-large', 'gpt-fake-large', 'claude-fake-large'] 5.903
F2 error primeiro=0.8337804999900982 total=4.684s caracteres=604
F2 end primeiro=0.7647253000177443 total=2.732s caracteres=1066
F3 202 em 0.028s
F3 303 → 200 137 3.62
Sem large: F1/F2/F3 mini, F4 503
F3 202 em 0.003s
F3 falha visível {'state': 'failed', 'reason': 'Falha no processamento dos lotes de temas'} 0.508
```

## Troca e contraexemplo

O ensaio `python3 tests/swap.py` registrou os modelos gpt-fake-large, gpt-fake-large, claude-fake-large e gpt-fake-mini, nessa ordem. O instante de início do app foi 2026-12-20T15:05:08.609678535Z antes e depois da troca. A primeira classificação e a segunda retornaram delivery e high. Na extração o resultado mudou de #481516 e smartwatch para #123456 e null. A configuração original foi restaurada.

## Repetição independente dos ambientes

O implementador repetiu a caracterização em duas worktrees limpas, com nomes Compose e portas separados. Tanto a tag v1-coupled quanto a v2-decoupled passaram nos oito casos. A árvore Git de tests/characterization nas duas versões é `7ac704e021d8de17e344997030c102b7791e8dd5`.

Com os dois provedores em error_500, F2 entregou HTTP 200 com evento error e F4 respondeu 503.

## Diagnóstico complementar da v1 (21/12/2026)

Stack da tag `v1-coupled` extraída com `git archive v1-coupled` para uma pasta temporária e subida como projeto Compose separado (`mba-04-13-v1diag`, borda 18413, simulador 18913), sem tocar na stack da `main`. Removida ao final.

Padrões dos SDKs, lidos no container da v1 (`docker compose exec -T app python -c ...`):

```text
openai 3.19.0 DEFAULT_TIMEOUT= Timeout(connect=5.0, read=600, write=600, pool=600) DEFAULT_MAX_RETRIES= 2
anthropic 1.8.0 DEFAULT_TIMEOUT= Timeout(connect=5.0, read=600, write=600, pool=600) DEFAULT_MAX_RETRIES= 2
openai_client.timeout= Timeout(connect=5.0, read=600, write=600, pool=600) max_retries= 2
anthropic_client.timeout= Timeout(connect=5.0, read=600, write=600, pool=600) max_retries= 2
```

Relatório do mês e tokens depois do `504` (pedido pela borda; `/admin/calls` amostrado a cada 15 s; custo pelos preços do `claude-fake-large`):

```text
inicio 2026-12-21T20:16:18
borda HTTP 504 em 30.027s
no_504 t=30s chamadas_topics=3 concluidas=2 abertas=1 tokens_in=13348 tokens_out=722 custo_usd=0.0509
apos_504 t=60s chamadas_topics=7 concluidas=6 abertas=1 tokens_in=39856 tokens_out=2138 custo_usd=0.1516
apos_504 t=120s chamadas_topics=13 concluidas=12 abertas=1 tokens_in=79939 tokens_out=4291 custo_usd=0.3042
apos_504 t=180s chamadas_topics=19 concluidas=18 abertas=1 tokens_in=119860 tokens_out=6452 custo_usd=0.4564
apos_504 t=240s chamadas_topics=25 concluidas=24 abertas=1 tokens_in=159855 tokens_out=8609 custo_usd=0.6087
apos_504 t=300s chamadas_topics=31 concluidas=30 abertas=1 tokens_in=199963 tokens_out=10765 custo_usd=0.7614
apos_504 t=345s chamadas_topics=34 concluidas=34 abertas=0 tokens_in=222114 tokens_out=12162 custo_usd=0.8488
fim 2026-12-21T20:22:03
```

(Linhas intermediárias de 15 em 15 s omitidas; seguem a mesma progressão de um lote a cada ~10 s.)

Troca de modelo sem e com rebuild (classificação do TK-00042; última linha de `/admin/calls` em cada passo):

```text
== base
{"ticket_id":"TK-00042","category":"delivery","priority":"high"} HTTP 200 total=1.329518s
   openai gpt-fake-large classify 200 1077
== dor4: config.py -> gpt-fake-mini + docker compose restart app
CLASSIFICATION_MODEL = "gpt-fake-mini"
{"ticket_id":"TK-00042","category":"delivery","priority":"high"} HTTP 200 total=1.128216s
   openai gpt-fake-large classify 200 1076
== dor4: docker compose up -d --build app
{"ticket_id":"TK-00042","category":"delivery","priority":"high"} HTTP 200 total=0.491164s
   openai gpt-fake-mini classify 200 374
```

A alteração de `config.py` foi feita só na cópia temporária e desfeita antes de remover a stack.

Provider travado (`openai` em `timeout`) na classificação:

```text
HTTP 504 total=30.039411s   (borda)
   openai gpt-fake-large classify 504 None          (aberta 5 s depois do 504 da borda)
2026-12-21T20:29:44 (~5 min depois):
   2026-12-21T23:29:05.863+00:00 openai gpt-fake-large classify 504 None
   2026-12-21T23:24:05.429+00:00 openai gpt-fake-large classify 504 300002
```

O SDK esperou os 300 s do simulador, recebeu `504` e abriu a segunda tentativa (de até três), com a requisição do cliente já encerrada pela borda.

## Versão final revisada (21/12/2026)

Gateway com API `POST /v1/chat/completions`, prompt montado na aplicação, backoff exponencial com jitter, orçamento reconciliado com `usage`, cota na chave da aplicação. Stack reconstruída com `docker compose up -d --build --wait`. Saídas integrais.

`python3 tests/characterization/run.py`

```text
F1-invalid 422 OK
F1 1.1
F1 200 OK
F2-invalid 422 OK
F2 end primeiro=0.9151393999345601 total=16.497s caracteres=2424
F2 200 OK
F3-invalid 422 OK
F3 202 em 0.030s
F3 303 → 200 137 10.435
F3 200 OK
F4-invalid 422 OK
F4 1.095
F4 200 OK
```

`python3 tests/resilience.py`

```text
F3 202 em 0.006s
F3 303 → 200 5000 30.079
34 lotes / 5000 tickets
F1 error_500 ['gpt-fake-large', 'gpt-fake-large', 'claude-fake-large'] 1.196
F1 timeout ['gpt-fake-large', 'gpt-fake-large', 'claude-fake-large'] 5.88
F2 error primeiro=0.847460399963893 total=4.749s caracteres=604
F2 end primeiro=0.762142000021413 total=2.953s caracteres=1066
F3 202 em 0.009s
F3 303 → 200 137 3.586
Sem large: F1/F2/F3 mini, F4 503
F3 202 em 0.007s
F3 falha visível {'state': 'failed', 'reason': 'Falha no processamento dos lotes de temas'} 0.519
```

`docker compose restart gateway` e `python3 tests/resilience.py --governance`

```text
demo-budget 200 saldo US$ 0.000857 chamadas 0 -> 1
demo-budget 200 saldo US$ 0.000715 chamadas 1 -> 2
demo-budget 200 saldo US$ 0.000572 chamadas 2 -> 3
demo-budget 402 {'error': {'message': 'Orçamento da chave esgotado', 'type': 'gateway_error', 'code': 'budget_exceeded'}} chamadas 3 -> 3 aceitas antes da recusa: 3
demo-rate 429 {'error': {'message': 'Limite de requisições da chave excedido', 'type': 'gateway_error', 'code': 'rate_limit_exceeded'}} chamadas 4 -> 4
```

`python3 tests/swap.py` (linhas do Compose omitidas)

```text
Original [200, {'ticket_id': 'TK-00042', 'category': 'delivery', 'priority': 'high'}] [200, {'ticket_id': 'TK-00042', 'order_number': '#481516', 'product': 'smartwatch'}]
['gpt-fake-large', 'gpt-fake-large']
Troca [200, {'ticket_id': 'TK-00042', 'category': 'delivery', 'priority': 'high'}]
Extração com mini [200, {'ticket_id': 'TK-00042', 'order_number': '#123456', 'product': None}]
['gpt-fake-large', 'gpt-fake-large', 'claude-fake-large', 'gpt-fake-mini']
App sem reinício 2026-12-21T23:19:32.452268507Z
gateway/config.json versionado intacto; config.local.json removido
```

F3 com o primário `claude-fake-large` em `timeout` (mês inteiro; contagem de `/admin/calls` por modelo e status):

```text
F3 202 em 0.006s
F3 falha visível {'state': 'failed', 'reason': 'Prazo de processamento esgotado'} 54.245
Counter({('claude-fake-large', 504): 48, ('gpt-fake-large', 200): 12})
```

Leitura na ADR 0004 (conta das margens): com o primário travado, o mês não cabe nos 54 s e falha de forma visível antes dos 60 s.

`python3 tests/mini_vs_large.py` (direto no simulador)

```text
classify (50 tickets, gpt-fake-large x gpt-fake-mini): categoria igual 50/50, prioridade igual 50/50, resposta idêntica 50/50
extract (50 tickets, gpt-fake-large x gpt-fake-mini): pedido igual 45/50, produto igual 43/50, resposta idêntica 39/50; mini devolveu número de pedido diferente do large em 5 (large citou pedido em 28)
suggest (10 tickets, claude-fake-large x claude-fake-mini): idênticas 0/10, tamanho do texto do mini = 44% do large
topics (7 lotes diários 2026-08-01..2026-08-07, claude-fake-large x claude-fake-mini): relatório idêntico 7/7
```
