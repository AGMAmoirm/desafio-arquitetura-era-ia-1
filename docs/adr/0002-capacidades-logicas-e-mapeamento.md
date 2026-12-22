# 0002. Expor capacidades lógicas e mapear modelos físicos só no gateway

- Status: aceita (revisada em 2026-12-21: o prompt `TASK:` passou para a aplicação)
- Data: 2026-12-20
- Nível: solução

## Contexto

Na v1, trocar o modelo de uma feature exigia editar `config.py` e reconstruir a imagem (dor 4 do diagnóstico, reproduzida com `docker compose restart app` sem efeito e `docker compose up -d --build app` com efeito). Os dois `large` dão a mesma saída para a mesma entrada; os `mini` não (ADR 0004). A suíte de caracterização fixa a saída do `large`.

Na primeira versão do gateway, a aplicação enviava `{task, content}` para `/complete` e o gateway montava a linha `TASK:`: conhecimento do domínio (o protocolo de tarefas do modelo) dentro da infraestrutura e uma API proprietária.

## Opções consideradas

1. Um nome lógico único para tudo: esconde que cada feature tem política de fallback diferente.
2. Expor à aplicação nomes de provider/modelo: mantém o acoplamento que a refatoração removeu.
3. Uma capacidade por feature (`classify`, `suggest`, `topics`, `extract`), com a lista ordenada de destinos no gateway; o prompt é responsabilidade da feature.

## Decisão

Opção 3. Cada feature declara `CAPABILITY`, `MAX_TOKENS` e monta o próprio prompt (`TASK: classify\n<texto>` em `classification.py`, idem nas outras). O adaptador `gateway_client.py` só embrulha o prompt em `messages` no formato OpenAI e envia `model=<capacidade>`. Em `gateway/config.json`, `routes.<capacidade>` é a lista ordenada de destinos: primário, fallback técnico (o `large` do outro provider) e, quando a feature aceita, o `mini`. O primário de cada capacidade continua o mesmo da v1 (`gpt-fake-large` para classify/extract, `claude-fake-large` para suggest/topics), para que a caracterização passe sem mudança. O arquivo é lido na inicialização do gateway.

## Consequências

- Trocar o modelo físico é editar `gateway/config.json` e `docker compose restart gateway`; a `app` não é reconstruída nem reiniciada.
- Um destino só é equivalente se aceitar o mesmo prompt dentro da janela de contexto (8.000 tokens nos quatro modelos); o lote de 150 tickets da F3 cabe com folga (~6.100 tokens de entrada medidos no `/admin/calls`).
- Como o prompt saiu do gateway, ele pode ser substituído por outro gateway OpenAI-compatível sem mexer nas features (ADR 0001).
- Se o gateway for reiniciado com um `config.local.json` presente (usado só pelo ensaio `tests/swap.py`), ele tem precedência; `GET /health` do gateway informa qual arquivo foi carregado.

## Evidência

- `grep -rE "gpt-fake|claude-fake" app/` vazio.
- `python3 tests/swap.py`: inverte o primário de `classify` e o `/admin/calls` passa de `gpt-fake-large` para `claude-fake-large` com o `StartedAt` do container `app` inalterado (registro em `docs/ensaios.md`).
