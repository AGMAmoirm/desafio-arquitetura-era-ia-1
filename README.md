# Helpdesk · caracterização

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

## Marco v2
Use `cp .env.example .env`, `docker compose up -d --build --wait`, `python tests/characterization/run.py` e `python metrics/measure.py app/helpdesk v2-decoupled`. O cliente em app/helpdesk/gateway_client.py envia somente capacidades ao gateway com chave virtual.
