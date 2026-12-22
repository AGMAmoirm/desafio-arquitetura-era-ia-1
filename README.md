# Helpdesk · IA em produção

## Visão geral

A borda encaminha tickets ao FastAPI. O único cliente do gateway fica em [gateway_client.py](app/helpdesk/gateway_client.py), importado apenas na composição em [main.py](app/helpdesk/main.py). Cada feature monta o próprio prompt e pede uma capacidade lógica (`classify`, `suggest`, `topics`, `extract`); o cliente envia `messages` em `POST /v1/chat/completions`, no formato OpenAI, com a chave virtual da aplicação. O [gateway local](gateway/proxy.py) escolhe o modelo físico pela [configuração](gateway/config.json), traduz para o formato nativo de cada provider e controla timeout, tentativas, fallback, orçamento e limite de requisições. Se o fornecedor principal cair, o outro recebe a chamada. Quando ambos os modelos principais falham, três fluxos aceitam uma versão reduzida e a extração recusa o risco de associar o pedido errado.

[Plano, piloto e revisão](docs/refactoring-plan.md) · [Medições](metrics/results/) · [Registro dos testes](docs/ensaios.md)

## Como rodar

Use Docker Compose com suporte a `--wait` e Python 3.12+ no host (`python3`; no Windows, `python`) para os scripts, que não têm dependências externas. Os comandos são Bash na raiz. Use dados fictícios. O ambiente usa apenas o simulador, sem chave paga. A primeira subida instala as dependências nas imagens.

```sh
cp .env.example .env
docker compose up -d --build --wait
curl -fsS http://localhost:8000/health
python3 tests/characterization/run.py
python3 tests/resilience.py
docker compose restart gateway
docker compose up -d --wait
python3 tests/resilience.py --governance
python3 tests/swap.py
```

Rode as provas sequencialmente, sem outras requisições. O simulador é compartilhado e o ensaio de resiliência altera falhas. O de troca não edita o `gateway/config.json` versionado: grava a variação em `gateway/config.local.json` (ignorado pelo Git, lido com precedência pelo gateway), reinicia só o gateway e apaga a cópia no fim, conferindo que o versionado não mudou. O teste de governança requer contadores zerados. Para encerrar use `docker compose down`.

Se as portas estiverem ocupadas, defina `EDGE_PORT`, `SIM_PORT` e `GW_PORT` tanto no Compose quanto no terminal dos testes. Os padrões são 8000, 8090 e 8700. O Docker escolhe a sub-rede. Se a máquina não tiver pools livres ou a faixa conflitar com uma VPN, use o override opcional: `HELPDESK_SUBNET=10.213.43.0/24 docker compose -f compose.yaml -f compose.subnet.yaml up -d --build --wait` (ou `COMPOSE_FILE` no `.env`, ver [compose.subnet.yaml](compose.subnet.yaml)). A API não exige login. O uso das chaves do simulador fica restrito ao gateway e ao serviço que verifica as chaves. O app recebe a chave virtual local. O setup é exclusivo para testes.

Para auditar cada marco, faça um checkout isolado com `git worktree add --detach ../helpdesk-v1 v1-coupled` ou `git worktree add --detach ../helpdesk-v2 v2-decoupled`. Execute em cada pasta a cópia do .env, a subida e o teste de caracterização acima, encerrando o compose de uma versão antes de iniciar a outra. As duas tags preservam o HTTP síncrono. Confira com `git diff v1-coupled v2-decoupled -- tests/characterization`.

## Diagnóstico da v1

Na tag `v1-coupled`, copie `.env.example` para `.env`, execute `docker compose up -d --build --wait` e rode `python3 tests/characterization/run.py`. Oito respostas completas são comparadas ao JSON observado, incluindo quatro erros 422. Para reproduzir as medições abaixo em Bash use as portas padrão. O ensaio local usou 8413 e 8913 para evitar conflito com outro projeto. Depois do 504 do relatório, repita `curl -s "$SIM/admin/calls?last=50"` a cada 15 s: as chamadas `topics` continuam chegando e concluindo, com tokens cobrados, até o último lote. No modo `timeout`, espere ~5 min e repita a consulta para ver a segunda tentativa do SDK.

```sh
EDGE=http://localhost:8000
SIM=http://localhost:8090
T='{"ticket_id":"TK-00042","text":"Meu pedido #481516 não chegou e já passou do prazo, urgente"}'
M='{"start":"2026-08-01","end":"2026-08-31"}'
post() { curl -sS -H 'Content-Type: application/json' -d "$2" -w '\nHTTP %{http_code} primeiro=%{time_starttransfer} total=%{time_total}\n' "$1"; }
post "$EDGE/reports/topics" "$M"
post "$EDGE/tickets/reply-suggestion" "$T"
post "$SIM/admin/failures" '{"provider":"openai","mode":"error_500"}'
post "$EDGE/tickets/classification" "$T"
curl -s "$SIM/admin/calls?last=15"
post "$SIM/admin/reset" '{}'
post "$SIM/admin/failures" '{"provider":"openai","mode":"timeout"}'
post "$EDGE/tickets/classification" "$T"
curl -s "$SIM/admin/calls?last=3"
post "$SIM/admin/reset" '{}'
docker compose exec -T app python -c "import openai, anthropic; print(openai.DEFAULT_TIMEOUT, openai.DEFAULT_MAX_RETRIES, anthropic.DEFAULT_TIMEOUT, anthropic.DEFAULT_MAX_RETRIES)"
python3 -c "import pathlib,re; p=pathlib.Path('app/helpdesk/config.py'); p.write_text(re.sub(r'^CLASSIFICATION_MODEL = .*', 'CLASSIFICATION_MODEL = \"gpt-fake-mini\"', p.read_text(), flags=re.M))"
docker compose restart app && docker compose up -d --wait && post "$EDGE/tickets/classification" "$T" && curl -s "$SIM/admin/calls?last=1"
docker compose up -d --build --wait app && post "$EDGE/tickets/classification" "$T" && curl -s "$SIM/admin/calls?last=1"
git checkout -- app/helpdesk/config.py && docker compose up -d --build --wait app
```

| Dor | Observação pela borda e pelo simulador | Causa em app/helpdesk na v1 |
| --- | --- | --- |
| Mês sem resposta, e pago depois do 504 | HTTP 504 em 30,03 s. Depois do 504 a app continuou: o `/admin/calls` foi de 2 para 34 chamadas `topics` concluídas em ~345 s, 222.114 tokens de entrada e 12.162 de saída, US$ 0,85 pelos preços do `claude-fake-large`, ~94% gastos depois que a borda desistiu. | `report.py`: `topics` percorre os lotes de 150 em série; `main.py` só responde quando todos terminam; nada cancela o trabalho quando o cliente cai. |
| Atendente sem retorno parcial | Sugestão HTTP 200 só depois de 15,97 s, com tempo até o primeiro byte igual ao total; uma geração `suggest` não streaming. | `suggestion.py` aguarda `call_anthropic` em `llm.py`, que pede a mensagem completa (`messages.create` sem `stream`). |
| Um provider fora para parte do helpdesk | OpenAI em `error_500`: classificação passou de 200 (1,14 s) para 500 (1,25 s), com três registros `classify` 500 no mesmo modelo (1 + 2 retries do SDK). OpenAI em `timeout`: borda 504 aos 30,04 s, chamada ainda aberta no simulador e, 300 s depois, o SDK abriu a segunda tentativa. Padrões lidos nos SDKs da v1: `openai` 3.19.0 e `anthropic` 1.8.0 com `max_retries=2` e timeout de leitura de 600 s, 20× os 30 s da borda. | `classification.py`/`extraction.py` só chamam `call_openai`, sem destino alternativo; `llm.py` cria os clientes sem `timeout` nem `max_retries`, valendo os padrões dos SDKs. |
| Trocar modelo exige rebuild | `CLASSIFICATION_MODEL = "gpt-fake-mini"` em `config.py` + `docker compose restart app`: a chamada seguinte ainda foi para `gpt-fake-large`. Só depois de `docker compose up -d --build app` o `/admin/calls` mostrou `gpt-fake-mini`. | `config.py` fixa os nomes dos modelos físicos no código e o `Dockerfile` copia o pacote para a imagem. |

A extração retornou 200 em 1,082 s. O relatório de um dia retornou 200 em 9,858 s. Os tempos representam uma execução local e variam com a máquina. As saídas completas (inclusive a coleta de 21/12 com a tag `v1-coupled` num projeto Compose separado) estão em [docs/ensaios.md](docs/ensaios.md).

## Métrica

Com os dois worktrees criados, na raiz da main execute os três comandos.

```sh
python3 metrics/measure.py ../helpdesk-v1/app/helpdesk v1-coupled
python3 metrics/measure.py ../helpdesk-v2/app/helpdesk v2-decoupled
python3 metrics/measure.py app/helpdesk main
```

Cada ponto representa um ou mais módulos. O eixo horizontal mostra I, calculado como Ce dividido pela soma de Ca e Ce. O vertical mostra A, fração de classes abstratas. Denominador zero resulta em zero. D é o valor absoluto de A + I − 1 antes do arredondamento. A diagonal representa D zero.

| Marco | Interpretação |
| --- | --- |
| [v1](metrics/results/v1-coupled.svg) · [CSV](metrics/results/v1-coupled.csv) | llm recebe quatro dependências e importa um módulo. I 0,20 e D 0,80 tornam o cliente concreto difícil de substituir. |
| [v2](metrics/results/v2-decoupled.svg) · [CSV](metrics/results/v2-decoupled.csv) | ports concentra a abstração. gateway_client tem um consumidor, I 0,50 e D 0,50. |
| [main](metrics/results/main.svg) · [CSV](metrics/results/main.csv) | jobs coordena o relatório. report passa de I 0,80 para 0,67. O cliente continua fora da zona de dor. |

Somente config e schemas permanecem na zona de dor. As justificativas estão na [ADR 0007](docs/adr/0007-leitura-da-main-sequence.md). A revisão de 21/12 (prompt nas features e API OpenAI-like no adaptador) não alterou imports; a `main` foi medida de novo e o CSV e o gráfico saíram idênticos.

![Main Sequence da aplicação final](metrics/results/main.svg)

## Tabela de capacidades

A ordem em [config.json](gateway/config.json) determina os destinos. Entre parênteses está o máximo de tentativas por destino e por chamada lógica (`retry` no mesmo arquivo); no total, 5 tentativas por chamada (4 na F4). Na F3 o limite vale para cada lote. Cada repetição no mesmo destino espera um backoff exponencial com jitter (entre 100 e 200 ms com 2 tentativas; teto de 1 s). Trocar de destino não espera. Falhas definitivas, saída truncada e fluxos com texto já iniciado não são repetidos. A aplicação não repete e não usa SDK, então as tentativas não se multiplicam.

| Capacidade | Feature | Primário | Alternativa técnica | Redução |
| --- | --- | --- | --- | --- |
| classify | F1 classificação | gpt-fake-large (2) | claude-fake-large (2) | gpt-fake-mini (1) |
| suggest | F2 sugestão | claude-fake-large (2) | gpt-fake-large (2) | claude-fake-mini (1) |
| topics | F3 relatório | claude-fake-large (2) | gpt-fake-large (2) | claude-fake-mini (1) |
| extract | F4 extração | gpt-fake-large (2) | claude-fake-large (2) | Recusada (0) |

## Tabela de fallback

| Feature | Dois large indisponíveis | Todos indisponíveis |
| --- | --- | --- |
| F1 | 200 com categoria e prioridade do mini | 503 |
| F2 | 200, texto do mini em SSE e end | 200 com evento error |
| F3 | 202, consulta e 303 para resultado 200 gerado com mini | 202, depois estado failed com motivo em 200 |
| F4 | 503, capacidade indisponível | 503 |

F1 e F4 têm 2,3 s por tentativa e espera de 13 s no cliente. F2 tem limite de inatividade de 2,3 s e prazo de 24 s por geração no gateway. F3 usa 13 s por tentativa, 44 s no cliente por lote e 54 s para o trabalho todo. A [ADR 0004](docs/adr/0004-retry-fallback-tecnico-e-modelo-fraco.md) traz a conta dessas margens, a evidência do mini em 50 tickets (`python3 tests/mini_vs_large.py`) e a limitação medida: com o primário da F3 travado (`timeout`, não `error_500`), o mês não cabe nos 54 s e a tarefa termina `failed` com motivo em ~54 s.

## Fluxos

Defina as variáveis uma vez no mesmo terminal. F1 e F4 devolvem JSON. F2 começa a entregar texto antes de concluir. Leia cada campo chunk até end ou descarte o texto se houver error. A sugestão não é enviada ao consumidor pelo serviço.

```sh
EDGE=http://localhost:8000
SIM=http://localhost:8090
T='{"ticket_id":"TK-00042","text":"Meu pedido #481516 não chegou e já passou do prazo, urgente"}'
M='{"start":"2026-08-01","end":"2026-08-31"}'
curl -sS "$EDGE/tickets/classification" -H 'Content-Type: application/json' -d "$T"
curl -N "$EDGE/tickets/reply-suggestion" -H 'Content-Type: application/json' -d "$T"
curl -sS "$EDGE/tickets/extraction" -H 'Content-Type: application/json' -d "$T"
```

F3 devolve 202 com Location e Retry-After. O exemplo respeita o intervalo de dois segundos. Enquanto recebe 200, verifique state. Em failed consulte reason e encerre a consulta. Ao receber 303, siga o novo Location para obter o resumo.

```sh
headers=$(mktemp)
curl -sS -D "$headers" "$EDGE/reports/topics" -H 'Content-Type: application/json' -d "$M"
status=$(awk 'tolower($1)=="location:" {print $2}' "$headers" | tr -d '\r')
while true; do
  sleep 2
  code=$(curl -sS -D "$headers" -o "$headers.body" -w '%{http_code}' "$EDGE$status")
  if [ "$code" = 303 ]; then
    result=$(awk 'tolower($1)=="location:" {print $2}' "$headers" | tr -d '\r')
    curl -sS "$EDGE$result"
    break
  fi
  cat "$headers.body"
  if [ "$code" != 200 ] || grep -q failed "$headers.body"; then break; fi
done
curl -sS "$SIM/admin/calls?last=40"
```

As tarefas vivem em memória, em processo único. Reiniciar app perde consultas pendentes e resultados. Os IDs são aleatórios. Não há autenticação de usuário. O endpoint de status pode retornar 404 quando o identificador não existe.

## Troca de modelo

Em `gateway/config.json`, troque de posição os dois primeiros elementos de `routes.classify`. Salve e execute `docker compose restart gateway`. Assim que a saúde do gateway voltar, repita o curl de F1 e confira `curl -s "$SIM/admin/calls?last=1"`. Deve aparecer claude-fake-large. Desfaça a inversão e reinicie apenas gateway. Compare `docker inspect -f '{{.State.StartedAt}}' "$(docker compose ps -q app)"` antes e depois. O script `python3 tests/swap.py` automatiza a prova sem editar o arquivo versionado (usa `gateway/config.local.json`, apagado no fim; `curl -s localhost:$GW_PORT/health` mostra qual arquivo o gateway carregou) e mede também o erro do mini na extração.

## Roteiro de governança

```sh
docker compose restart gateway
docker compose up -d --wait
python3 tests/resilience.py --governance
```

O script chama o gateway como a aplicação chama (`POST /v1/chat/completions`, `Authorization: Bearer <chave>`). Com `demo-budget` (orçamento de 1.000 microdólares), cada chamada reserva o teto (~660 µUS$) antes de sair e, na resposta, a reserva é trocada pelo custo real do `usage` (~143 µUS$); o saldo aparece no header `x-budget-remaining-usd`. Três chamadas são aceitas e a quarta recebe `402 budget_exceeded`. Com `demo-rate` (1 requisição por minuto), a segunda recebe `429 rate_limit_exceeded`. Para cada recusa o script compara o total de `/admin/calls` antes e depois (saída esperada: `3 -> 3` e `4 -> 4`) e zera o simulador no fim. Equivalente manual:

```sh
GW=http://localhost:8700
B='{"model":"classify","max_tokens":64,"messages":[{"role":"user","content":"TASK: classify\nMeu pedido não chegou"}]}'
for i in 1 2 3 4; do curl -s -D - -o /dev/null "$GW/v1/chat/completions" -H 'Authorization: Bearer demo-budget' -H 'Content-Type: application/json' -d "$B" | grep -iE '^HTTP|x-budget'; done
for i in 1 2; do curl -s -w ' HTTP %{http_code}\n' "$GW/v1/chat/completions" -H 'Authorization: Bearer demo-rate' -H 'Content-Type: application/json' -d "$B"; done
curl -s "$SIM/admin/calls?last=10"
```

A chave da aplicação, `desk-local`, também tem cota (US$ 20 e 600 req/min), conforme a política da [ADR 0005](docs/adr/0005-politica-corporativa-de-uso-de-ia.md). Saldos e janelas são locais ao processo do gateway e zeram quando ele reinicia ([ADR 0006](docs/adr/0006-governanca-de-chaves-orcamentos-e-limites.md)).

## Mapa de decisões

| ADR | Nível | Resumo |
| --- | --- | --- |
| [0001](docs/adr/0001-gateway-proprio-compativel-com-openai.md) | solução | Gateway próprio com API compatível com OpenAI; comparação com LiteLLM, Portkey e Kong, limitações e caminho de migração |
| [0002](docs/adr/0002-capacidades-logicas-e-mapeamento.md) | solução | Capacidades lógicas por feature; modelos físicos só em `gateway/config.json`; prompt montado na aplicação |
| [0003](docs/adr/0003-modo-de-execucao-por-feature.md) | solução | F1 e F4 síncronas, F2 em SSE, F3 assíncrona com 202/303 |
| [0004](docs/adr/0004-retry-fallback-tecnico-e-modelo-fraco.md) | solução | Retry com backoff exponencial e jitter, fallback técnico, mini aceito em F1/F2/F3 e recusado na F4 |
| [0005](docs/adr/0005-politica-corporativa-de-uso-de-ia.md) | corporativa | Providers aceitos, credenciais só no gateway e teto de gasto e de volume por aplicação |
| [0006](docs/adr/0006-governanca-de-chaves-orcamentos-e-limites.md) | solução | Orçamento com reserva antes e reconciliação pelo `usage`; limite por janela de 60 s |
| [0007](docs/adr/0007-leitura-da-main-sequence.md) | software | Leitura da Main Sequence e exceções `config` e `schemas` |
