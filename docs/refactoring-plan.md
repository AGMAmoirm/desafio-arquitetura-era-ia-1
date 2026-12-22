# Plano de refatoração incremental

## Ponto de partida
A v1 tem quatro consumidores de llm e D=0,80. A classificação tem Ca=1, Ce=3, I=0,75 e D=0,25. A regra é retirar o conhecimento de fornecedores das quatro features e de config, mantendo os validadores e algoritmos locais. O piloto é só a classificação. Inverter a dependência por um Protocol em ports, passar a chamada no ponto de composição e inicialmente tentar reduzir D também na feature. Comparar a métrica e executar os oito casos antes de escalar.

## Critério de aceite
Nenhum componente volátil com A e I abaixo de 0,50 e D de pelo menos 0,50. Apenas main conhece o adaptador concreto. Nenhuma mudança de corpo ou status entre as duas tags. Calcular com o mesmo analisador em cada etapa. Na fase seguinte, manter a extração e a classificação síncronas, avaliar fluxo incremental na sugestão e separar o ciclo do relatório da requisição HTTP.

## Piloto e revisão
O Codex recebeu o contrato HTTP, as respostas capturadas, a régua de módulos e a proibição de editar simulador, dados e borda. No piloto recebeu a tarefa de trocar somente o acesso de classification por uma função injetada em main. O módulo passou de Ce 3 para 2 e de I 0,75 para 0,67. O [CSV do piloto](../metrics/results/pilot.csv) mostra D subindo de 0,25 para 0,33 apesar de remover uma dependência. Os oito testes passaram. llm continuou com Ca 4 porque main tomou o lugar de classification.

Revisão da estratégia — abandonei a meta de diminuir D em toda feature. Ela incentivaria acrescentar imports desnecessários. O critério passa a ser manter features fora da zona de dor, eliminar importações do adaptador por features e conferir o Ca do adaptador após migrar todas em conjunto. Aceitei o piloto pela conservação do contrato e por ports ter A=1 e D=0.

## Escala
O segundo pedido ao agente foi reutilizar Completion em extraction, suggestion e report, mover a seleção de modelo para o serviço gateway e substituir llm pelo adaptador gateway_client. A composição carrega a implementação concreta uma vez. As features mantêm a validação e a combinação dos lotes. A aprovação exige diferença vazia em tests/characterization entre as tags, os oito casos verdes e nova medição antes de mudar os fluxos.

## Aceite da v2
O novo adaptador gateway_client tem Ca 1, Ce 1, A 0, I 0,50 e D 0,50. As quatro features importam o contrato, com Ca 4 e A 1 em ports. Os oito testes passaram contra o gateway com a suíte inalterada. A comparação de árvores em Git permite auditar o marco.

## Revisão pós-entrega (2026-12-21): prompt na aplicação e API OpenAI-like

O que mudou e por quê: na v2 o gateway recebia `{task, content}` em `/complete` e montava a linha `TASK:`. Isso deixava conhecimento do domínio (o protocolo de tarefas do modelo) na infraestrutura e prendia a aplicação a uma API proprietária do nosso gateway. Na `main`, cada feature declara a capacidade, o `max_tokens` e monta o próprio prompt; `gateway_client` só envia `messages` em `POST /v1/chat/completions` com `Authorization: Bearer` (ADR 0001 e 0002).

Critério de aceite usado, o mesmo do plano: (1) suíte de caracterização da `main` passando sem alteração de `tests/characterization/`; (2) `tests/resilience.py`, governança e `tests/swap.py` passando contra a stack reconstruída; (3) métrica refeita com `python3 metrics/measure.py app/helpdesk main`. A mudança não acrescentou nem removeu imports internos, então `metrics/results/main.csv` e `main.svg` foram regenerados e ficaram idênticos aos versionados: nenhuma feature passou a depender do adaptador, e `gateway_client` continua com Ca 1, Ce 1, I 0,50, D 0,50.
