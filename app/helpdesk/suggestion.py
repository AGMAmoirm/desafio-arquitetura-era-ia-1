import json

from fastapi.responses import StreamingResponse

from .ports import Stream
from .schemas import TicketInput

CAPABILITY = "suggest"
MAX_TOKENS = 2000


def suggest(ticket: TicketInput, stream: Stream):
    async def events():
        try:
            async for chunk in stream(CAPABILITY, f"TASK: suggest\n{ticket.text}", MAX_TOKENS):
                yield "data: " + json.dumps({"chunk": chunk}, ensure_ascii=False) + "\n\n"
        except Exception:
            payload = {"ticket_id": ticket.ticket_id, "message": "A geração foi interrompida"}
            yield "event: error\ndata: " + json.dumps(payload, ensure_ascii=False) + "\n\n"
            return
        yield "event: end\ndata: " + json.dumps({"ticket_id":ticket.ticket_id}) + "\n\n"

    return StreamingResponse(events(), media_type="text/event-stream",
                             headers={"X-Accel-Buffering":"no","Cache-Control":"no-cache"})
