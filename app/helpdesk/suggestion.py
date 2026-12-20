from .ports import Completion
from .schemas import ReplySuggestion, TicketInput


def suggest(ticket: TicketInput, complete: Completion) -> ReplySuggestion:
    text = complete("suggest", ticket.text)
    return ReplySuggestion(ticket_id=ticket.ticket_id, suggestion=text)
