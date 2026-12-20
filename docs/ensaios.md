# Ensaios pela borda em 20/12/2026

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

## Versão final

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

O ensaio python tests/swap.py registrou os modelos gpt-fake-large, gpt-fake-large, claude-fake-large e gpt-fake-mini, nessa ordem. O instante de início do app foi 2026-12-20T15:05:08.609678535Z antes e depois da troca. A primeira classificação e a segunda retornaram delivery e high. Na extração o resultado mudou de #481516 e smartwatch para #123456 e null. A configuração original foi restaurada.

## Repetição independente dos ambientes

O implementador repetiu a caracterização em duas worktrees limpas, com nomes Compose e portas separados. Tanto a tag v1-coupled quanto a v2-decoupled passaram nos oito casos. A árvore Git de tests/characterization nas duas versões é `7ac704e021d8de17e344997030c102b7791e8dd5`.

Com os dois provedores em error_500, F2 entregou HTTP 200 com evento error e F4 respondeu 503. Após restaurar o simulador, executei o mesmo ticket de classificação pela documentação interativa no Edge e recebi HTTP 200.

![Swagger UI com a classificação delivery e prioridade high](classificacao.png)
