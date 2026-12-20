# Helpdesk · IA em produção

## Visão geral

A borda encaminha tickets ao FastAPI. O único cliente do gateway fica em [gateway_client.py](app/helpdesk/gateway_client.py), importado apenas na composição em [main.py](app/helpdesk/main.py). A aplicação solicita uma capacidade e não conhece os provedores. O [gateway local](gateway/proxy.py) traduz as duas APIs e controla as tentativas. Se o fornecedor principal cair, o outro recebe a chamada. Quando ambos os modelos principais falham, três fluxos aceitam uma versão reduzida e a extração recusa o risco de associar o pedido errado.

[Plano, piloto e revisão](docs/refactoring-plan.md) · [Medições](metrics/results/) · [Registro dos testes](docs/ensaios.md)

## Como rodar

Use Docker Compose com suporte a `--wait` e Python 3.12 no host para scripts sem dependências externas. Os comandos são Bash na raiz. Use dados fictícios. O ambiente usa apenas o simulador, sem chave paga. A primeira subida instala as dependências nas imagens.

```sh
cp .env.example .env
docker compose up -d --build --wait
curl -fsS http://localhost:8000/health
python tests/characterization/run.py
python tests/resilience.py
docker compose restart gateway
docker compose up -d --wait
python tests/resilience.py --governance
python tests/swap.py
```

Rode as provas sequencialmente, sem outras requisições. O simulador é compartilhado, o ensaio de resiliência altera falhas e o de troca modifica temporariamente o arquivo de rotas, restaurado ao final. O teste de governança requer contadores zerados. Para encerrar use `docker compose down`.

Se as portas estiverem ocupadas, defina `EDGE_PORT`, `SIM_PORT` e `GW_PORT` tanto no Compose quanto no terminal dos testes. Os padrões são 8000, 8090 e 8700. Para outra rede interna use `HELPDESK_SUBNET`. A API não exige login. O uso das chaves do simulador fica restrito ao gateway e ao serviço que verifica as chaves. O app recebe a chave virtual local. O setup é exclusivo para testes.

Para auditar cada marco, faça um checkout isolado com `git worktree add --detach ../helpdesk-v1 v1-coupled` ou `git worktree add --detach ../helpdesk-v2 v2-decoupled`. Execute em cada pasta a cópia do .env, a subida e o teste de caracterização acima, encerrando o compose de uma versão antes de iniciar a outra. As duas tags preservam o HTTP síncrono. Confira com `git diff v1-coupled v2-decoupled -- tests/characterization`.

## Diagnóstico da v1

Na tag `v1-coupled`, copie `.env.example` para `.env`, execute `docker compose up -d --build --wait` e rode `python tests/characterization/run.py`. Oito respostas completas são comparadas ao JSON observado, incluindo quatro erros 422. Para reproduzir as medições abaixo em Bash use as portas padrão. O ensaio local usou 8413 e 8913 para evitar conflito com outro projeto.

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
docker compose exec -T app python -c "import os; os.environ['CLASSIFICATION_MODEL']='gpt-fake-mini'; from helpdesk import config; print(config.CLASSIFICATION_MODEL)"
```

| Dor | Observação pela borda e pelo simulador | Causa em app/helpdesk na v1 |
| --- | --- | --- |
| Mês sem resposta | HTTP 504 em 30,058 s. Uma chamada topics ainda estava aberta. | report.py, topics percorre lotes de 150 em série e main.py aguarda todos antes de devolver o primeiro byte. |
| Atendente sem retorno parcial | Sugestão HTTP 200 apenas depois de 15,970 s, uma geração suggest. | suggestion.py aguarda call_anthropic em llm.py, que pede a mensagem completa. |
| Dependência de um provedor | Classificação passou de 200 em 1,136 s para 500 em 1,246 s. Três registros classify com erro 500 no mesmo modelo. | classification.py usa call_openai sem rota alternativa. llm.py deixa retentativas a cargo do SDK. |
| Trocar modelo requer reconstrução | Mesmo com a variável alterada, o processo imprime gpt-fake-large, modelo das chamadas classify observadas. | config.py fixa CLASSIFICATION_MODEL e o Dockerfile copia o pacote para a imagem. A variável não é lida. |

A extração retornou 200 em 1,082 s. O relatório de um dia retornou 200 em 9,858 s. Os tempos representam uma execução local e variam com a máquina.

## Métrica

Com os dois worktrees criados, na raiz da main execute os três comandos.

```sh
python metrics/measure.py ../helpdesk-v1/app/helpdesk v1-coupled
python metrics/measure.py ../helpdesk-v2/app/helpdesk v2-decoupled
python metrics/measure.py app/helpdesk main
```

Cada ponto representa um ou mais módulos. O eixo horizontal mostra I, calculado como Ce dividido pela soma de Ca e Ce. O vertical mostra A, fração de classes abstratas. Denominador zero resulta em zero. D é o valor absoluto de A + I − 1 antes do arredondamento. A diagonal representa D zero.

| Marco | Interpretação |
| --- | --- |
| [v1](metrics/results/v1-coupled.svg) · [CSV](metrics/results/v1-coupled.csv) | llm recebe quatro dependências e importa um módulo. I 0,20 e D 0,80 tornam o cliente concreto difícil de substituir. |
| [v2](metrics/results/v2-decoupled.svg) · [CSV](metrics/results/v2-decoupled.csv) | ports concentra a abstração. gateway_client tem um consumidor, I 0,50 e D 0,50. |
| [main](metrics/results/main.svg) · [CSV](metrics/results/main.csv) | jobs coordena o relatório. report passa de I 0,80 para 0,67. O cliente continua fora da zona de dor. |

Somente config e schemas permanecem na zona de dor. As justificativas estão no [ADR 06](docs/adr/06.md).

![Main Sequence da aplicação final](metrics/results/main.svg)

## Tabela de capacidades

A ordem em [config.json](gateway/config.json) determina os destinos. Entre parênteses está o máximo de tentativas por destino e por chamada lógica. Na F3 o limite vale para cada lote. Cada repetição no mesmo destino espera 200 ms. Falhas definitivas e fluxos com texto já iniciado não são repetidos.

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

F1 e F4 têm 2,3 s por tentativa e espera de 13 s no cliente. F2 tem limite de inatividade de 2,3 s e prazo de 24 s por geração no gateway. F3 usa 13 s por tentativa, 44 s no cliente por lote e 54 s para o trabalho todo. A [decisão por feature](docs/adr/04.md) documenta o risco de usar mini.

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

Em `gateway/config.json`, troque de posição os dois primeiros elementos de `routes.classify`. Salve e execute `docker compose restart gateway`. Assim que a saúde do gateway voltar, repita o curl de F1 e confira `curl -s "$SIM/admin/calls?last=1"`. Deve aparecer claude-fake-large. Desfaça a inversão e reinicie apenas gateway. Compare `docker inspect -f '{{.State.StartedAt}}' "$(docker compose ps -q app)"` antes e depois. O script `python tests/swap.py` automatiza a prova e mede também o erro do mini na extração.

## Roteiro de governança

```sh
docker compose restart gateway
docker compose up -d --wait
python tests/resilience.py --governance
```

A primeira chamada de cada chave é aceita. A segunda com demo-budget excede a reserva de 1.000 microdólares e recebe 402. A segunda com demo-rate excede uma chamada em 60 segundos e recebe 429. O script compara os totais de /admin/calls antes e depois de cada negativa e zera o simulador no fim. A saída esperada é 1 → 1 e 2 → 2. As cotas são locais ao processo do gateway.

## Mapa de decisões

| ADR | Nível | Resumo |
| --- | --- | --- |
| [01](docs/adr/01.md) | solução | Gateway local |
| [02](docs/adr/02.md) | solução | Capacidades e modelos |
| [03](docs/adr/03.md) | solução | Modo de execução |
| [04](docs/adr/04.md) | solução | Retentativas e degradação |
| [05](docs/adr/05.md) | corporativa | Controle de consumo |
| [06](docs/adr/06.md) | software | Leitura da Main Sequence |

[Consultar o parecer independente e os limites do ensaio](docs/avaliacao-final.md).
