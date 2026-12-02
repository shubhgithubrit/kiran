import os

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from . import db, tools
from .hub import hub
from .live_session import CallSession
from .rag import ingest_policies

FRONTEND_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "frontend")


class NoCacheStaticFiles(StaticFiles):
    """Forces the browser to always revalidate static files instead of trusting
    its heuristic cache. This project's frontend is actively edited during
    development, and a silently stale cached .js/.css file is a recurring,
    hard-to-spot source of bugs (changes that work on disk but not in the
    browser until a manual hard refresh)."""

    def file_response(self, *args, **kwargs):
        response = super().file_response(*args, **kwargs)
        response.headers["Cache-Control"] = "no-cache"
        return response


app = FastAPI(title="Kiran Voice Agent")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.mount("/static", NoCacheStaticFiles(directory=os.path.join(FRONTEND_DIR, "static")), name="static")


@app.on_event("startup")
async def on_startup():
    db.init_db()
    ingest_policies()


@app.get("/")
async def borrower_page():
    return FileResponse(os.path.join(FRONTEND_DIR, "index.html"))


@app.get("/officer")
async def officer_page():
    return FileResponse(os.path.join(FRONTEND_DIR, "officer.html"))


@app.get("/api/loans/{loan_id}")
async def api_get_loan(loan_id: str):
    loan = await db.get_loan(loan_id)
    if not loan:
        return {"error": "loan_not_found"}
    return loan


@app.get("/api/loans/{loan_id}/transcript")
async def api_get_transcript(loan_id: str):
    return {"events": await db.get_transcript(loan_id)}


@app.post("/api/loans/{loan_id}/take_over")
async def api_take_over(loan_id: str):
    await db.set_loan_status(loan_id, "with_officer")
    await hub.broadcast(loan_id, {"type": "officer_took_over"})
    return {"status": "taken_over"}


@app.post("/api/loans/{loan_id}/approve_restructuring")
async def api_approve_restructuring(loan_id: str, requested_extension_days: int):
    plan = await tools.propose_payment_plan(loan_id, requested_extension_days)
    if "error" in plan:
        return plan
    await tools.update_ledger(loan_id, plan["proposed_due_date"])
    return {"status": "approved", "plan": plan}


@app.websocket("/ws/call/{loan_id}")
async def ws_call(websocket: WebSocket, loan_id: str):
    await websocket.accept()
    session = CallSession(loan_id, websocket)
    try:
        await session.run()
    except WebSocketDisconnect:
        pass
    except Exception as exc:
        print(f"[ws_call] loan={loan_id} unexpected error: {exc!r}")


@app.websocket("/ws/officer/{loan_id}")
async def ws_officer(websocket: WebSocket, loan_id: str):
    await websocket.accept()
    hub.register_officer(loan_id, websocket)
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        pass
    finally:
        hub.unregister_officer(loan_id, websocket)
