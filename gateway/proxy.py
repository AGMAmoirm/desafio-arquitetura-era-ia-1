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
    payload = dict(model=model, messages=messages, max_tokens=2000, stream=stream)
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
    return config["routes"][request.task]


@app.post("/complete")
async def complete(request: Request, x_key: str = Header()):
    model = resolve(request, x_key)[0]
    path, headers, body = native(model, request)
    response = await client.post(path, headers=headers, json=body)
    response.raise_for_status()
    data = response.json()
    text = data["choices"][0]["message"]["content"] if "choices" in data else data["content"][0]["text"]
    return {"text": text}
