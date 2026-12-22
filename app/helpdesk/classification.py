import json
from fastapi import HTTPException

from .ports import Completion
from .schemas import Classification, TicketInput

CATEGORIES = {"delivery", "payment", "exchange_return", "product_defect", "other"}
PRIORITIES = {"low", "medium", "high"}
CAPABILITY = "classify"
MAX_TOKENS = 64


def classify(ticket: TicketInput, complete: Completion) -> Classification:
    text = complete(CAPABILITY, f"TASK: classify\n{ticket.text}", MAX_TOKENS)
    try:
        data = json.loads(text)
    except ValueError:
        raise HTTPException(status_code=502, detail="Resposta da classificação fora do formato JSON")
    if not isinstance(data, dict) or data.get("category") not in CATEGORIES or data.get("priority") not in PRIORITIES:
        raise HTTPException(status_code=502, detail="Classificação fora dos valores permitidos")
    return Classification(ticket_id=ticket.ticket_id, **data)
