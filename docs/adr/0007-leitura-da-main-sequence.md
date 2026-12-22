# 0007. Ler a Main Sequence com exceções declaradas para componentes estáveis por natureza

- Status: aceita
- Data: 2026-12-20
- Nível: software

## Contexto

Na v1, `llm` era concreto e volátil e era importado pelas quatro features (Ca 4, Ce 1, I 0,20, A 0, D 0,80): zona de dor. A distância D sozinha não distingue um contrato estável de uma implementação que muda com frequência.

## Opções consideradas

1. Criar abstrações para todos os módulos até zerar D.
2. Acrescentar imports para mover componentes no gráfico.
3. Medir com a régua fixa do enunciado e declarar, com justificativa, os poucos componentes concretos e estáveis por natureza.

## Decisão

Opção 3. O script `metrics/measure.py` usa o AST dos módulos de `app/helpdesk/` (exceto `__init__.py`), conta imports internos distintos (relativos e absolutos), e considera abstratas as classes que herdam de `typing.Protocol` ou `abc.ABC`. Zona de dor: A < 0,5, I < 0,5 e D ≥ 0,5. Exceções declaradas na `main`:

- `schemas`: tipos de valor do contrato HTTP (pydantic). Mudam só quando o contrato público muda, o que já é uma decisão deliberada.
- `config`: URL do gateway, nome da variável da chave virtual, caminho dos dados e tamanho do lote. Não conhece modelos físicos nem providers.

O componente que chama o gateway (`gateway_client`, I 0,50, A 0, D 0,50) e as features (I ≥ 0,67) não são exceção e estão fora da zona de dor.

## Consequências

- Mudar `schemas` ainda exige rever os consumidores; reavaliar a exceção de `config` se ele ganhar regra de negócio.
- A revisão de 2026-12-21 (prompt montado nas features, API OpenAI-like no adaptador) não mudou nenhum import; a medição da `main` foi refeita e ficou idêntica.
- O script não mede chamadas dinâmicas nem dependências externas.

## Evidência

`python3 metrics/measure.py app/helpdesk main` gera `metrics/results/main.csv` e `main.svg`; rodar o mesmo script sobre um checkout da `v1-coupled` reproduz `metrics/results/v1-coupled.csv`.
