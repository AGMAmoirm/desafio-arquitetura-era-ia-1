"""AI Gateway do helpdesk.

Expõe um subconjunto da API OpenAI Chat Completions (`POST /v1/chat/completions`), em que `model`
é o nome de uma capacidade lógica. Para cada capacidade, `config.json` define a lista ordenada de
destinos físicos (primário, fallback técnico e, quando a feature aceita, modelo fraco). O gateway
traduz o pedido para o formato nativo de cada provider, aplica timeout, retry limitado com backoff
exponencial e jitter, fallback e governança por chave virtual. Não conhece tarefas nem prompts: a
mensagem montada pela aplicação é repassada como veio.
"""
import asyncio
import json
import logging
import os
import random
import time
import uuid
from pathlib import Path

import httpx
from fastapi import FastAPI, Header, Request
from fastapi.responses import JSONResponse, StreamingResponse

from governance import Refused, admit, remaining, reserve, settle

log = logging.getLogger("uvicorn.error")
SETTINGS = Path(os.getenv("GATEWAY_SETTINGS", "/settings"))


def load():
    """config.local.json (não versionado) tem precedência; serve para ensaios sem tocar no versionado."""
    override = SETTINGS / "config.local.json"
    source = override if override.exists() else SETTINGS / "config.json"
    return source.name, json.loads(source.read_text(encoding="utf-8"))


source, config = load()
retry = config["retry"]
# O teto de cada tentativa é o asyncio.timeout por capacidade (config.json); o do httpx só protege a conexão.
client = httpx.AsyncClient(base_url="http://provider-fake:8090", timeout=httpx.Timeout(60, connect=5))
app = FastAPI(title="Helpdesk AI Gateway")
log.info("configuração carregada de %s: %s", source, config["routes"])


class Retryable(Exception):
    """Falha transitória: vale repetir no mesmo destino."""


class NextTarget(Exception):
    """Falha que não melhora repetindo no mesmo destino (ex.: saída truncada): segue para o próximo."""


@app.exception_handler(Refused)
async def refused(_, error: Refused):
    return JSONResponse({"error": {"message": error.message, "type": "gateway_error", "code": error.code}},
                        status_code=error.status)


@app.get("/health")
def health():
    return {"status": "ok", "config": source}


def backoff(attempt):
    """Exponencial com jitter ("equal jitter"): metade fixa, metade aleatória, com teto."""
    ceiling = min(retry["backoff_max_s"], retry["backoff_base_s"] * 2 ** (attempt - 1))
    return ceiling / 2 + random.uniform(0, ceiling / 2)


def native(model, body, stream):
    """Converte o pedido OpenAI-like para o formato nativo do provider do destino."""
    messages = [m for m in body["messages"] if m["role"] != "system"]
    system = "\n".join(m["content"] for m in body["messages"] if m["role"] == "system")
    payload = dict(model=model, messages=messages, stream=stream,
                   max_tokens=body.get("max_tokens") or body.get("max_completion_tokens") or config["default_max_tokens"])
    if model.startswith("gpt-"):
        if system:
            payload["messages"] = [{"role": "system", "content": system}] + messages
        if stream:
            payload["stream_options"] = {"include_usage": True}
        headers = {"Authorization": "Bearer " + os.environ["FAKE_OPENAI_KEY"]}
        return "/openai/v1/chat/completions", headers, payload
    if system:
        payload["system"] = system
    headers = {"x-api-key": os.environ["FAKE_ANTHROPIC_KEY"], "anthropic-version": "2023-06-01"}
    return "/anthropic/v1/messages", headers, payload


def resolve(body, authorization):
    key = (authorization or "").removeprefix("Bearer ").strip()
    if key not in config["keys"]:
        raise Refused(401, "invalid_api_key", "Chave inválida")
    if body.get("model") not in config["routes"]:
        raise Refused(404, "model_not_found", "Capacidade desconhecida")
    if not body.get("messages"):
        raise Refused(400, "invalid_request", "messages é obrigatório")
    policy = config["keys"][key]
    admit(key, policy)
    return key, policy


def check(response):
    if response.status_code in (408, 429) or response.status_code >= 500:
        raise Retryable
    if response.is_error:
        raise Refused(502, "upstream_rejected", "Pedido rejeitado pelo destino")


def plan(capability):
    """Sequência de tentativas: (destino, número da tentativa nesse destino)."""
    for model in config["routes"][capability]:
        attempts = retry["weak_attempts"] if model.endswith("mini") else retry["attempts"]
        for attempt in range(1, attempts + 1):
            yield model, attempt


def completion(capability, text, usage):
    return {"id": "chatcmpl-" + uuid.uuid4().hex, "object": "chat.completion", "created": int(time.time()),
            "model": capability,
            "choices": [{"index": 0, "message": {"role": "assistant", "content": text}, "finish_reason": "stop"}],
            "usage": {"prompt_tokens": usage[0], "completion_tokens": usage[1], "total_tokens": sum(usage)}}


def chunk(capability, delta=None, finish=None):
    data = {"object": "chat.completion.chunk", "model": capability,
            "choices": [{"index": 0, "delta": {"content": delta} if delta else {}, "finish_reason": finish}]}
    return "data: " + json.dumps(data, ensure_ascii=False) + "\n\n"


def headers_for(key, policy):
    left = remaining(key, policy)
    return {} if left is None else {"x-budget-remaining-usd": f"{left / 1e6:.6f}"}


@app.post("/v1/chat/completions")
async def chat(request: Request, authorization: str | None = Header(None)):
    body = await request.json()
    key, policy = resolve(body, authorization)
    capability = body["model"]
    if body.get("stream"):
        # A primeira reserva acontece antes dos headers: estouro de orçamento ainda vira HTTP 402.
        first = next(plan(capability))[0]
        reserved = reserve(key, policy, native(first, body, True)[2])
        return StreamingResponse(pieces(capability, body, key, policy, reserved),
                                 media_type="text/event-stream", headers={"Cache-Control": "no-cache"})
    timeout = config["timeouts_s"][capability]
    truncated = set()
    for model, attempt in plan(capability):
        if model in truncated:
            continue
        if attempt > 1:
            await asyncio.sleep(backoff(attempt - 1))
        path, headers, payload = native(model, body, False)
        reserved = reserve(key, policy, payload)
        usage = None
        try:
            async with asyncio.timeout(timeout):
                response = await client.post(path, headers=headers, json=payload)
            if response.is_error:
                settle(key, reserved, model, (0, 0))  # o provider recusou sem gerar: devolve a reserva
                reserved = 0
            check(response)
            data = response.json()
            if "choices" in data:
                usage = data["usage"]["prompt_tokens"], data["usage"]["completion_tokens"]
                if data["choices"][0]["finish_reason"] != "stop":
                    raise NextTarget
                text = data["choices"][0]["message"]["content"]
            else:
                usage = data["usage"]["input_tokens"], data["usage"]["output_tokens"]
                if data["stop_reason"] != "end_turn":
                    raise NextTarget
                text = data["content"][0]["text"]
            settle(key, reserved, model, usage)
            log.info("%s -> %s tentativa %d: ok", capability, model, attempt)
            return JSONResponse(completion(capability, text, usage), headers=headers_for(key, policy))
        except NextTarget:
            settle(key, reserved, model, usage)
            log.info("%s -> %s: saída truncada, segue para o próximo destino", capability, model)
            truncated.add(model)
        except (Retryable, httpx.TransportError, TimeoutError) as error:
            settle(key, reserved, model, usage)
            log.info("%s -> %s tentativa %d: %s", capability, model, attempt, type(error).__name__)
    raise Refused(503, "targets_exhausted", "Destinos esgotados")


def stream_usage(event, usage):
    if "choices" in event and event.get("usage"):  # chunk final do formato OpenAI com include_usage
        usage[0], usage[1] = event["usage"]["prompt_tokens"], event["usage"]["completion_tokens"]
    if event.get("type") == "message_start":
        usage[0] = event["message"]["usage"]["input_tokens"]
    if event.get("type") == "message_delta":
        usage[1] = event["usage"]["output_tokens"]


async def pieces(capability, body, key, policy, reserved):
    started = False
    idle = config["timeouts_s"][capability]
    for n, (model, attempt) in enumerate(plan(capability)):
        if attempt > 1:
            await asyncio.sleep(backoff(attempt - 1))
        path, headers, payload = native(model, body, True)
        if n:
            try:
                reserved = reserve(key, policy, payload)
            except Refused as error:
                yield "data: " + json.dumps({"error": {"message": error.message, "code": error.code}}) + "\n\n"
                return
        usage, finished = [0, None], False
        try:
            async with asyncio.timeout(config["stream_total_s"]):
                async with client.stream("POST", path, headers=headers, json=payload, timeout=idle) as response:
                    if response.is_error:
                        usage = [0, 0]  # recusado sem gerar: a reserva é devolvida no settle
                    check(response)
                    async for line in response.aiter_lines():
                        if not line.startswith("data:"):
                            continue
                        raw = line[5:].strip()
                        if raw == "[DONE]":
                            finished = True
                            break
                        event = json.loads(raw)
                        if "error" in event:
                            raise Retryable
                        stream_usage(event, usage)
                        if event.get("type") == "message_stop":
                            finished = True
                            break
                        if event.get("choices"):
                            delta = event["choices"][0]["delta"].get("content")
                        else:
                            delta = (event.get("delta") or {}).get("text")
                        if delta:
                            started = True
                            yield chunk(capability, delta)
            if not finished:
                raise Retryable
            settle(key, reserved, model, tuple(usage) if usage[1] is not None else None)
            log.info("%s -> %s tentativa %d: stream ok", capability, model, attempt)
            yield chunk(capability, finish="stop")
            yield "data: [DONE]\n\n"
            return
        except Refused as error:
            settle(key, reserved, model, tuple(usage) if usage[1] is not None else None)
            yield "data: " + json.dumps({"error": {"message": error.message, "code": error.code}}) + "\n\n"
            return
        except (Retryable, httpx.TransportError, TimeoutError, ValueError) as error:
            settle(key, reserved, model, tuple(usage) if usage[1] is not None else None)
            log.info("%s -> %s tentativa %d: %s", capability, model, attempt, type(error).__name__)
            if started:
                break  # texto já entregue ao cliente: não recomeça em outro destino
    yield "data: " + json.dumps({"error": {"message": "A geração foi interrompida", "code": "stream_interrupted"}}) + "\n\n"
