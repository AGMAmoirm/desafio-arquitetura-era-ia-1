from .gateway_client import complete, stream, batch
from fastapi import FastAPI

from . import classification, extraction, report, suggestion, jobs
from .schemas import (Classification, OrderData, PeriodInput, TicketInput,
                      TopicsReport)

app = FastAPI(title="Helpdesk")


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/tickets/classification")
def classify_ticket(ticket: TicketInput) -> Classification:
    return classification.classify(ticket, complete)


@app.post("/tickets/reply-suggestion")
async def suggest_reply(ticket: TicketInput):
    return suggestion.suggest(ticket, stream)


@app.post("/tickets/extraction")
def extract_order_data(ticket: TicketInput) -> OrderData:
    return extraction.extract(ticket, complete)


@app.post("/reports/topics")
async def topics_report(period: PeriodInput):
    report.validate(period)
    return jobs.submit(period, batch)


@app.get("/reports/topics/status/{job_id}")
async def status(job_id: str):
    return jobs.status(job_id)


@app.get("/reports/topics/{job_id}")
async def result(job_id: str) -> TopicsReport:
    return jobs.result(job_id)
