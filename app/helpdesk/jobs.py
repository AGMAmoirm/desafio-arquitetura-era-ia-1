"""Registro local limitado ao processo único da demonstração."""
import asyncio
import uuid
from dataclasses import dataclass

from fastapi import HTTPException
from fastapi.responses import JSONResponse, RedirectResponse

from . import report
from .ports import Batch
from .schemas import PeriodInput, TopicsReport


@dataclass
class Job:
    created: float
    state: str = "pending"
    value: TopicsReport | None = None
    reason: str = ""


records: dict[str, Job] = {}
active = set()


async def execute(job, period, batch):
    job.state = "running"
    try:
        async with asyncio.timeout_at(job.created + 54):
            job.value = await report.topics(period, batch)
        job.state = "done"
    except TimeoutError:
        job.state, job.reason = "failed", "Prazo de processamento esgotado"
    except Exception:
        job.state, job.reason = "failed", "Falha no processamento dos lotes de temas"


def submit(period: PeriodInput, batch: Batch):
    now = asyncio.get_running_loop().time()
    for key in list(records):
        if now - records[key].created > 3600:
            del records[key]
    if len(active) >= 4:
        raise HTTPException(429, "Limite de relatórios em processamento")
    key = uuid.uuid4().hex
    records[key] = Job(now)
    task = asyncio.create_task(execute(records[key], period, batch))
    active.add(task)
    task.add_done_callback(active.discard)
    return JSONResponse({"state":"pending"},status_code=202,
                        headers={"Location":f"/reports/topics/status/{key}","Retry-After":"2"})


def lookup(key):
    if key not in records:
        raise HTTPException(404,"Relatório desconhecido")
    return records[key]


def status(key):
    job = lookup(key)
    if job.state == "done":
        return RedirectResponse(f"/reports/topics/{key}",status_code=303)
    if job.state == "failed":
        return {"state":"failed","reason":job.reason}
    return {"state":job.state}


def result(key):
    job = lookup(key)
    if job.state != "done":
        raise HTTPException(409,"Resultado indisponível")
    return job.value
