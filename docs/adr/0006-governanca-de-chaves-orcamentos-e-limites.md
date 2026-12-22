# 0006. Aplicar orçamento e limite de requisições no gateway, com reserva antes e reconciliação depois

- Status: aceita (revisada em 2026-12-21: reconciliação com `usage` e cota na chave da aplicação)
- Data: 2026-12-20
- Nível: solução

## Contexto

A ADR 0005 exige teto de gasto e de volume por chave, com recusa antes do provider. O enunciado avisa que o gateway pode não conhecer os preços dos modelos simulados (custo zero, orçamento que nunca estoura). Na primeira versão, o gateway só reservava o teto de cada tentativa e nunca devolvia a diferença para o uso real: o saldo media o pior caso, não o gasto, e a chave da aplicação não tinha cota.

## Opções consideradas

1. Contar só depois da resposta: sob concorrência, vários pedidos passam antes de o gasto ser registrado e o teto é ultrapassado.
2. Reservar o teto antes e nunca reconciliar: nunca ultrapassa, mas recusa pedidos que caberiam.
3. Reservar o teto antes de cada tentativa e reconciliar com o `usage` devolvido pelo provider.

## Decisão

Opção 3, em `gateway/governance.py`:

- **Preço:** tabela do README do provider (US$ por milhão de tokens = microdólares por token). Orçamento em microdólares em `config.json`.
- **Reserva:** antes de cada tentativa, `ceil(caracteres/4)` da entrada (mesma regra do provider) × preço de entrada + `max_tokens` × preço de saída. Se não couber no saldo, `402 budget_exceeded` e a chamada não sai.
- **Reconciliação:** com sucesso, troca a reserva pelo custo real do `usage` (`prompt/completion_tokens` ou `input/output_tokens`; no stream, o chunk final com `include_usage` ou os eventos `message_start`/`message_delta`). Se o provider respondeu erro sem gerar, a reserva volta inteira. Se a tentativa terminou sem `usage` conhecido (timeout, conexão caída, erro no meio do stream), a reserva fica debitada: o custo real é desconhecido e o lado conservador é não devolver.
- **Limite de requisições:** janela móvel de 60 s por chave, contando pedidos ao gateway (não tentativas). Acima do limite, `429 rate_limit_exceeded` antes de qualquer chamada.
- **Transparência:** respostas de chaves com orçamento trazem `x-budget-remaining-usd`.
- No streaming, a reserva da primeira tentativa acontece antes dos headers, para que o estouro ainda vire `402`; as seguintes, se recusadas, viram evento `error` no stream.

## Consequências

- O saldo reflete o gasto real, e a recusa continua acontecendo antes do provider. Com `demo-budget` (1.000 µUS$) e o prompt do roteiro, três chamadas são aceitas (custo real ~143 µUS$ cada, teto reservado ~660 µUS$) e a quarta é recusada; sem reconciliação, a segunda já seria recusada.
- Saldos e janelas vivem em memória no processo do gateway: reiniciar o gateway zera tudo (limitação da ADR 0001). O "ciclo de faturamento" da ADR 0005 é, na demonstração, o tempo de vida do processo.
- A reserva retida em falhas sem `usage` faz o saldo ser conservador sob falhas.

## Evidência

`docker compose restart gateway && python3 tests/resilience.py --governance`: imprime o saldo após cada chamada aceita, o `402` e o `429`, e a contagem do `/admin/calls` igual antes e depois de cada recusa (registro em `docs/ensaios.md`).
