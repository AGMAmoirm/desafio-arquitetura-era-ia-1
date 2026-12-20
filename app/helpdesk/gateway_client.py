import httpx
from fastapi import HTTPException

from . import config

client = httpx.Client(base_url=config.GATEWAY_URL, headers={"X-Key": config.VIRTUAL_KEY})


def complete(task: str, content: str) -> str:
    try:
        response = client.post("/complete", json=dict(task=task, content=content),
                               timeout=24 if task == "suggest" else 13)
        response.raise_for_status()
        return response.json()["text"]
    except httpx.HTTPError as exc:
        raise HTTPException(503, "Capacidade de IA indisponível") from exc
