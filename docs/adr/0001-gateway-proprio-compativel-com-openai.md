# 0001. Usar um gateway próprio, com API compatível com OpenAI, entre a aplicação e os providers

- Status: aceita (revisada em 2026-12-21: a API passou de `/complete` proprietário para `/v1/chat/completions`)
- Data: 2026-12-20
- Nível: solução

## Contexto

Na v1, cada feature conhecia um SDK, uma chave e um nome de modelo físico (diagnóstico no README). O enunciado exige um AI Gateway self-hosted como serviço `gateway` no compose, que entregue: capacidades lógicas, chaves dos providers só nele, troca de modelo por config + restart só do gateway, uma chave com orçamento e outra com limite de requisições (recusa antes do provider), timeout, retry limitado com backoff, fallback técnico entre providers e fallback com modelo fraco decidido por feature. Todo efeito precisa ser demonstrável pelo `/admin/calls` do simulador e o ambiente sobe com `docker compose up -d --build --wait`, sem passo manual. O enunciado sugere o LiteLLM Proxy e avisa que gateways com chave virtual costumam precisar de banco e de chaves criadas sem passo manual, e que o gateway pode calcular custo zero para os modelos simulados.

Fatos que pesaram:

- O app só precisa de quatro capacidades, um único cliente e uma API (Chat Completions). Os dois formatos nativos (Chat Completions e Messages) são os únicos destinos.
- O simulador conta tokens como `ceil(caracteres/4)` e publica preços por modelo; o orçamento precisa usar esses preços para estourar de fato.
- A política de fallback é diferente por feature (F4 recusa o `mini`), o que exige listas de destinos por capacidade, não um fallback global.

## Opções consideradas

| Critério | 1. LiteLLM Proxy (imagem `ghcr.io/berriai/litellm`) | 2. Portkey Gateway OSS / Kong AI Gateway | 3. Gateway próprio em FastAPI (~250 linhas) |
| --- | --- | --- | --- |
| Capacidades lógicas e fallback por capacidade | Sim (`model_list` + `router_settings.fallbacks`) | Sim (configs/plugins de roteamento) | Sim (`routes` em `config.json`) |
| Chave virtual com orçamento e com RPM | Sim, mas exige Postgres e criação das chaves pela API admin (passo extra automatizado por um job de bootstrap) | Portkey OSS: orçamento/chaves virtuais são do produto pago; Kong: plugins `ai-rate-limiting-advanced` são Enterprise | Sim, em memória (`governance.py`) |
| Custo dos modelos simulados | Precisa declarar `input_cost_per_token`/`output_cost_per_token` por modelo, senão custo zero | Precisa de tabela de preço própria | Tabela do README do provider em `governance.py` |
| Serviços extras no compose | `gateway` + `postgres` (+ job de criação de chaves), cada um com ADR | `gateway` (+ Redis/Postgres no Kong) | só `gateway` |
| Superfície a manter | Configuração; código de terceiros | Configuração; código de terceiros | Código próprio: tradução dos dois formatos, parser de SSE, retry, orçamento |
| Maturidade/recursos fora do escopo (logs de custo, UI, cache, mais providers) | Alta | Média/alta | Nenhum além do necessário |
| Risco de surpresa no ensaio (retries internos que se multiplicam, buffer de stream, custo zero) | Médio: precisa desligar `num_retries` do SDK interno e conferir `/admin/calls` | Médio | Baixo: cada tentativa é explícita e logada |

## Decisão

Opção 3: um gateway próprio, mínimo, que expõe **um subconjunto da API OpenAI Chat Completions** (`POST /v1/chat/completions`, `model` = capacidade lógica, `Authorization: Bearer <chave virtual>`, `stream: true` em SSE com `data: [DONE]`, erros no formato `{"error": {...}}`). O gateway não conhece tarefas nem prompts: repassa as `messages` que a aplicação montou, traduz para o formato nativo de cada provider e aplica a política descrita nas ADRs 0002, 0004 e 0006.

Por quê, em uma frase por critério: entrega todos os efeitos exigidos sem nenhum serviço além do próprio `gateway` (sem banco, sem job de bootstrap), sem passo manual na subida, com custo calculado pelos preços do simulador e com cada tentativa visível no log e no `/admin/calls`. A compatibilidade com OpenAI foi escolhida para que a aplicação **não dependa do gateway escolhido**: o adaptador `app/helpdesk/gateway_client.py` fala o mesmo protocolo que o LiteLLM e outros gateways expõem.

## Consequências

- Melhor: um serviço só; subida sem passo manual; governança com preço real; contrato da aplicação padrão de mercado.
- Pior (limitações concretas, medidas no código):
  - Orçamento e janelas de RPM vivem **em memória** no processo do gateway: reiniciar o gateway (inclusive na troca de modelo) zera saldos. Não há persistência, rotação nem criação de chaves por API; as chaves estão em `gateway/config.json`.
  - Processo único: não escala horizontalmente sem estado compartilhado (Redis/Postgres), que é exatamente o que o LiteLLM traz pronto.
  - Só o subconjunto usado da API OpenAI é suportado (sem `tools`, `n>1`, `response_format`, imagens).
  - A equipe passa a manter a tradução dos dois formatos e o parser de SSE; uma mudança de formato num provider real exige alteração de código no gateway.
  - Não há trilha de custo por chamada além dos logs.
- Custo operacional: uma imagem Python a manter (dependências fixadas em `gateway/Dockerfile`), sem banco.
- Gatilho para migrar ao LiteLLM: precisar de mais de uma réplica do gateway, de chaves criadas/rotacionadas por API, de saldo que sobreviva a reinícios ou de providers além dos dois simulados.
- Como migrar: (1) escrever o `model_list` com os quatro nomes lógicos e as listas de destino de `config.json` em `router_settings.fallbacks`, com `input_cost_per_token`/`output_cost_per_token` do README do provider; (2) subir `postgres` e um job que cria `desk-local`, `demo-budget` (max_budget) e `demo-rate` (rpm_limit) pela API admin; (3) trocar `GATEWAY_URL` em `app/helpdesk/config.py`. O adaptador da aplicação não muda, porque já fala `/v1/chat/completions` com Bearer. A suíte `tests/` vale como critério de aceite da migração.

## Evidência

- `gateway/proxy.py` (`native`, `chat`, `pieces`) e `gateway/config.json`.
- `grep -rE "gpt-fake|claude-fake|FAKE_" app/` não retorna nada; `docker compose config` mostra as chaves `FAKE_*` só nos serviços `provider-fake` e `gateway`.
- `python3 tests/characterization/run.py`, `python3 tests/resilience.py` e `python3 tests/swap.py` passam contra este gateway (registro em `docs/ensaios.md`).
