from fastapi.responses import StreamingResponse
from governance import admit, reserve
import asyncio
import json
import os
from pathlib import Path

import httpx
from fastapi import FastAPI, Header, HTTPException
from pydantic import BaseModel

app = FastAPI()
config = json.loads(Path("/settings/config.json").read_text())
client = httpx.AsyncClient(base_url="http://provider-fake:8090", timeout=22)


class Request(BaseModel):
    task: str
    content: str


@app.get("/health")
def health():
    return {"status": "ok"}


def native(model, request, stream=False):
    messages = [{"role": "user", "content": f"TASK: {request.task}\n{request.content}"}]
    payload = dict(model=model, messages=messages, max_tokens=64 if request.task == "classify" else 2000, stream=stream)
    if model.startswith("gpt-"):
        headers = {"Authorization": "Bearer " + os.environ["FAKE_OPENAI_KEY"]}
        return "/openai/v1/chat/completions", headers, payload
    headers = {"x-api-key": os.environ["FAKE_ANTHROPIC_KEY"], "anthropic-version": "2023-06-01"}
    return "/anthropic/v1/messages", headers, payload


def resolve(request, key):
    if key not in config["keys"]:
        raise HTTPException(401, "Chave inválida")
    if request.task not in config["routes"]:
        raise HTTPException(400, "Capacidade desconhecida")
    admit(key,config["keys"][key])


def check(response):
    if response.status_code in (408,429) or response.status_code >= 500:
        raise Retryable
    if response.is_error:
        raise HTTPException(502, "Pedido rejeitado pelo destino")


class Retryable(Exception):
    pass


async def attempts(request, key):
    policy = config["keys"][key]
    for model in config["routes"][request.task]:
        for attempt in range(1 if model.endswith("mini") else 2):
            if attempt:
                await asyncio.sleep(0.2)
            path, headers, payload = native(model, request, request.task=="suggest")
            if not (request.task=="suggest" and model==config["routes"]["suggest"][0] and attempt==0):
                reserve(key, policy, payload)
            yield path, headers, payload


@app.post("/complete")
async def complete(request: Request, x_key: str = Header()):
    resolve(request,x_key)
    if request.task == "suggest":
        raise HTTPException(400, "Use /stream")
    timeout = 13 if request.task == "topics" else 2.3
    async for path, headers, body in attempts(request,x_key):
        try:
            async with asyncio.timeout(timeout):
                response = await client.post(path, headers=headers, json=body)
                check(response)
                data = response.json()
                if "choices" in data:
                    choice = data["choices"][0]
                    if choice["finish_reason"] != "stop":
                        raise Retryable
                    text = choice["message"]["content"]
                else:
                    if data["stop_reason"] != "end_turn":
                        raise Retryable
                    text = data["content"][0]["text"]
                return {"text": text}
        except (Retryable, httpx.TransportError, TimeoutError):
            continue
    raise HTTPException(503, "Destinos esgotados")


async def pieces(request, key):
    started = False
    async for path, headers, body in attempts(request,key):
        try:
            async with asyncio.timeout(24):
                async with client.stream("POST",path,headers=headers,json=body,timeout=2.3) as response:
                    check(response)
                    async for line in response.aiter_lines():
                        if not line.startswith("data:"):
                            continue
                        raw = line[5:].strip()
                        if raw == "[DONE]":
                            return
                        event = json.loads(raw)
                        if "error" in event:
                            raise Retryable
                        if event.get("type") == "message_stop":
                            return
                        if "choices" in event:
                            delta = event["choices"][0]["delta"].get("content")
                        else:
                            delta = event.get("delta",{}).get("text")
                        if delta:
                            started = True
                            yield json.dumps({"chunk":delta}) + "\n"
                    raise Retryable
        except (Retryable, httpx.TransportError, TimeoutError, ValueError):
            if started:
                break
    yield '{"error":true}\n'


@app.post("/stream")
async def stream(request: Request, x_key: str = Header()):
    resolve(request,x_key)
    if request.task != "suggest":
        raise HTTPException(400, "Use /complete")
    if "budget" in config["keys"][x_key]:
        # A reserva do primeiro destino precisa ocorrer antes dos headers.
        model = config["routes"][request.task][0]
        reserve(x_key, config["keys"][x_key], native(model,request,True)[2])
    return StreamingResponse(pieces(request,x_key), media_type="application/x-ndjson")
