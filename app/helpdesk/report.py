import json
import asyncio
from fastapi import HTTPException

from . import config, tickets
from .ports import Batch
from .schemas import PeriodInput, Topic, TopicsReport

CAPABILITY = "topics"
MAX_TOKENS = 2000


def validate(period: PeriodInput):
    if period.start > period.end:
        raise HTTPException(status_code=422, detail="A data inicial é posterior à data final")


async def topics(period: PeriodInput, complete: Batch) -> TopicsReport:
    selected = await asyncio.to_thread(tickets.in_period, period.start, period.end)

    # A lista de tarefas preserva a ordem de entrada para manter os exemplos determinísticos.
    calls = []
    totals: dict[str, dict] = {}
    for first in range(0, len(selected), config.TICKETS_PER_CALL):
        batch = selected[first:first + config.TICKETS_PER_CALL]
        content = "\n".join(f"[{t['id']}] {t['text']}" for t in batch)
        calls.append(complete(CAPABILITY, f"TASK: topics\n{content}", MAX_TOKENS))
    async with asyncio.TaskGroup() as group:
        batches = [group.create_task(c) for c in calls]
    for task in batches:
        answer = json.loads(task.result())
        for item in answer["topics"]:
            current = totals.setdefault(item["topic"], {"count": 0, "examples": []})
            current["count"] += item["count"]
            current["examples"] = (current["examples"] + item["examples"])[:3]

    items = [Topic(topic=name, **data) for name, data in totals.items()]
    items.sort(key=lambda t: (-t.count, t.topic))
    return TopicsReport(start=period.start, end=period.end, total_tickets=len(selected), topics=items)
