# Avaliação final do desafio 04.13

Em 20/12/2026, o Codex GPT-6 avaliou o commit `fb32e6685d2fa709f9d2eb5bb137e0e270b3c983` da `main` em clone local limpo. Os critérios técnicos verificados foram atendidos. A publicação do fork e das tags no GitHub ficou fora da verificação local.

## Execução independente da main

Segui a sequência de “Como rodar” do README com Python 3.13.12 no host e Python 3.12 nos serviços Python. Usei o projeto Compose `mba-04-13-aval`, rede `10.213.44.0/24` e portas 18413 para a borda, 18913 para o simulador e 18713 para o gateway. A cópia de `.env.example` e a subida com `docker compose up -d --build --wait` bastaram para obter HTTP 200 em `/health`.

A caracterização passou nos oito casos, com comparação de corpos e um erro 422 por feature. As suítes de resiliência, governança e troca de modelo passaram. Nenhum HTTP 504 apareceu nos registros da borda.

| Prova | Observação |
| --- | --- |
| F1 | Resposta completa em 1,106 s. Sob erro 500 e timeout no primário, duas chamadas a gpt-fake-large e sucesso em claude-fake-large em 1,304 s e 5,911 s, respectivamente. |
| F2 | Primeiro texto SSE em 0,860 s e término em 16,305 s. A interrupção no meio gerou evento error após 604 caracteres, sem repetição. |
| F3 | Agosto de 2026 aceito em 0,022 s com 202, Location e Retry-After. Após consultas de status, 303 e resultado 200 em 30,058 s, com 5.000 tickets e 34 lotes confirmados no simulador. |
| F3 com ambos os provedores em erro 500 | Estado failed com motivo em 0,532 s. |
| F4 | Sucesso em 1,086 s. O ensaio de troca forçada por mini confundiu a nota fiscal com o pedido e perdeu o produto, corroborando o ADR 04. |
| Ambos os large em erro 500 | F1, F2 e F3 usaram mini. F4 devolveu 503. |
| Governança | Orçamento recusado com 402 e contagem mantida em 1. Limite de requisições recusado com 429 e contagem mantida em 2. |
| Troca de modelo | F1 passou de gpt-fake-large para claude-fake-large após reiniciar só o gateway. O instante de início da app permaneceu igual. O teste restaurou a configuração. |

Em provas adicionais, F1 retornou 200 com o primário em `error_429` e `slow`, em 1,296 s e 5,893 s. Com os dois large indisponíveis, repeti F3 para o mês inteiro e obtive 5.000 tickets em 9,733 s, com 34 chamadas bem-sucedidas ao mini. Encerrei o Compose e confirmei a remoção dos quatro contêineres e da rede isolada.

## Histórico, arquitetura e documentação

- Comparei os marcos locais com a base `a1aedd7`. As pastas `provider-fake/`, `edge/` e `data/` foram preservadas. A aplicação em `v1-coupled` (`00cc82d`) é idêntica à base. A comparação de `tests/characterization/` com `v2-decoupled` (`924fa30`) ficou vazia. O responsável pela entrega informou oito casos aprovados por tag em execuções separadas em worktrees limpas. Nesta avaliação independente executei as suítes HTTP na main.
- Regenerei os três CSVs e gráficos pelo script da main, sem diferenças de conteúdo no Git. Na v1, quatro features importam llm, que importa config. Isso confirma Ca 4, Ce 1, I 0,20, A 0 e D 0,80. Na main, só config e schemas estão na zona de dor, conforme as exceções do ADR 06. O cliente do gateway tem Ca 1 e Ce 1.
- Na v2 e na main, apenas main.py importa gateway_client. A app não contém nomes físicos ou chaves do simulador. A definição do serviço app recebe apenas a chave virtual e monta os dados em leitura. Conferi também o ambiente do contêiner da main. As chaves físicas aparecem nos serviços gateway e provider-fake do Compose completo.
- O README cobre as dez seções exigidas. O plano registra piloto, medições, revisão justificada e handoff. Os seis ADRs cobrem os três níveis, incluindo execução e política de modelo fraco por feature. Os quatro serviços do Compose são os previstos no enunciado.

## Limites

Os tempos são amostras locais com o simulador. O diagnóstico histórico da v1 foi revisado no README e no código, sem repetir a medição do 504. O estado dos relatórios e os contadores de governança vivem em memória e se perdem ao reiniciar os respectivos serviços.
