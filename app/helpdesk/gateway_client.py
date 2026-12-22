"""Único componente que fala com o AI Gateway, pela API compatível com OpenAI Chat Completions.

Recebe da feature a capacidade lógica e o prompt já montado e cuida só do transporte: formato
`messages`, chave virtual, timeout do cliente e tradução de falhas em erros da aplicação.
"""
import asyncio
import json

import httpx
from fastapi import HTTPException

from . import config

HEADERS = {"Authorization": "Bearer " + config.VIRTUAL_KEY}
PATH = "/v1/chat/completions"
client = httpx.Client(base_url=config.GATEWAY_URL, headers=HEADERS)
async_client = httpx.AsyncClient(base_url=config.GATEWAY_URL, headers=HEADERS)
slots = asyncio.Semaphore(12)


def body(capability: str, prompt: str, max_tokens: int, stream: bool = False) -> dict:
    return {"model": capability, "messages": [{"role": "user", "content": prompt}],
            "max_tokens": max_tokens, "stream": stream}


def complete(capability: str, prompt: str, max_tokens: int) -> str:
    try:
        response = client.post(PATH, json=body(capability, prompt, max_tokens), timeout=13)
        response.raise_for_status()
        return response.json()["choices"][0]["message"]["content"]
    except httpx.HTTPError as exc:
        raise HTTPException(503, "Capacidade de IA indisponível") from exc


async def batch(capability: str, prompt: str, max_tokens: int) -> str:
    async with slots:
        response = await async_client.post(PATH, json=body(capability, prompt, max_tokens), timeout=44)
        response.raise_for_status()
        return response.json()["choices"][0]["message"]["content"]


async def stream(capability: str, prompt: str, max_tokens: int):
    request = body(capability, prompt, max_tokens, stream=True)
    async with async_client.stream("POST", PATH, json=request, timeout=15) as res:
        res.raise_for_status()
        async for line in res.aiter_lines():
            if not line.startswith("data:"):
                continue
            raw = line[5:].strip()
            if raw == "[DONE]":
                return
            event = json.loads(raw)
            if "error" in event:
                raise RuntimeError("Fluxo interrompido")
            delta = event["choices"][0]["delta"].get("content")
            if delta:
                yield delta
    raise RuntimeError("Fluxo encerrado sem conclusão")
