import asyncio
import datetime
import uuid

from . import config, db
from .hub import hub
from .rag import search_policy as rag_search


async def get_loan_status(loan_id: str):
    loan = await db.get_loan(loan_id)
    if not loan:
        return {"error": "loan_not_found"}
    return loan


async def propose_payment_plan(loan_id: str, requested_extension_days: int):
    loan = await db.get_loan(loan_id)
    if not loan:
        return {"error": "loan_not_found"}
    requested = int(requested_extension_days)
    within_policy = requested <= config.MAX_EXTENSION_DAYS
    approved_days = min(requested, config.MAX_EXTENSION_DAYS)
    due = datetime.date.fromisoformat(loan["due_date"])
    proposed_date = due + datetime.timedelta(days=approved_days)
    return {
        "within_policy": within_policy,
        "requested_extension_days": requested,
        "approved_extension_days": approved_days,
        "proposed_due_date": proposed_date.isoformat(),
    }


async def update_ledger(loan_id: str, new_due_date: str):
    await db.update_due_date(loan_id, new_due_date)
    await hub.broadcast(loan_id, {"type": "ledger_updated", "new_due_date": new_due_date})
    return {"status": "updated", "loan_id": loan_id, "new_due_date": new_due_date}


async def generate_payment_link(loan_id: str, amount: float):
    link = f"https://pay.kiran-demo.local/{loan_id}/{uuid.uuid4().hex[:8]}"
    await hub.broadcast(loan_id, {"type": "payment_link_sent", "amount": amount, "link": link})
    return {"status": "sent", "link": link, "amount": amount}


async def create_ticket(loan_id: str, reason: str, details: str = ""):
    ticket_id = await db.create_ticket(loan_id, reason, details)
    await hub.broadcast(loan_id, {"type": "ticket_created", "ticket_id": ticket_id, "reason": reason})
    return {"status": "created", "ticket_id": ticket_id}


async def escalate_to_human(loan_id: str, reason: str):
    await db.set_loan_status(loan_id, "escalated")
    await hub.broadcast(loan_id, {"type": "escalated", "reason": reason})
    return {"status": "escalated", "reason": reason}


async def search_policy(loan_id: str, query: str):
    return {"results": await asyncio.to_thread(rag_search, query)}


async def end_call(loan_id: str, reason: str = ""):
    return {"status": "ending", "reason": reason}


async def log_transcript(loan_id: str, speaker: str, text: str):
    await db.log_event(loan_id, speaker, text)
    await hub.broadcast(loan_id, {"type": "transcript", "speaker": speaker, "text": text})


FUNCTION_IMPL = {
    "get_loan_status": get_loan_status,
    "propose_payment_plan": propose_payment_plan,
    "update_ledger": update_ledger,
    "generate_payment_link": generate_payment_link,
    "create_ticket": create_ticket,
    "escalate_to_human": escalate_to_human,
    "search_policy": search_policy,
    "end_call": end_call,
}
