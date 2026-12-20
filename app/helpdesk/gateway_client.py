import asyncio
import json
import httpx
from fastapi import HTTPException

from . import config

client = httpx.Client(base_url=config.GATEWAY_URL, headers={"X-Key": config.VIRTUAL_KEY})


def complete(task: str, content: str) -> str:
    try:
        response = client.post("/complete", json=dict(task=task, content=content),
                               timeout=13)
        response.raise_for_status()
        return response.json()["text"]
    except httpx.HTTPError as exc:
        raise HTTPException(503, "Capacidade de IA indisponível") from exc

async_client = httpx.AsyncClient(base_url=config.GATEWAY_URL, headers={"X-Key": config.VIRTUAL_KEY})
slots = asyncio.Semaphore(12)


async def batch(content: str) -> str:
    async with slots:
        response = await async_client.post("/complete", json=dict(task="topics", content=content), timeout=44)
        response.raise_for_status()
        return response.json()["text"]


async def stream(text: str):
    async with async_client.stream("POST", "/stream", json=dict(task="suggest", content=text), timeout=15) as res:
        res.raise_for_status()
        async for line in res.aiter_lines():
            event = json.loads(line)
            if "error" in event:
                raise RuntimeError("Fluxo interrompido")
            yield event["chunk"]
