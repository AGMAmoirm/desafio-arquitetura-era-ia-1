import json
import re

from fastapi import HTTPException

from .ports import Completion
from .schemas import OrderData, TicketInput

ORDER_FORMAT = re.compile(r"^#\d{6}$")
CAPABILITY = "extract"
MAX_TOKENS = 2000


def extract(ticket: TicketInput, complete: Completion) -> OrderData:
    text = complete(CAPABILITY, f"TASK: extract\n{ticket.text}", MAX_TOKENS)
    try:
        data = json.loads(text)
    except ValueError:
        raise HTTPException(status_code=502, detail="Resposta da extração fora do formato JSON")
    if not isinstance(data, dict):
        raise HTTPException(status_code=502, detail="Resposta da extração fora do formato JSON")
    order_number = data.get("order_number")
    if order_number is not None and not (isinstance(order_number, str) and ORDER_FORMAT.match(order_number)):
        raise HTTPException(status_code=502, detail="Número de pedido em formato inválido")
    return OrderData(ticket_id=ticket.ticket_id, order_number=order_number, product=data.get("product"))
