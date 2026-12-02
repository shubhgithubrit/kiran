# Kiran — Customer & Frontline Voice Agent (prototype)

Real-time Hindi/Hinglish voice-to-voice collections agent for NBFC/microfinance lenders, built on the
Gemini Live API. Matches the "Build with Google Gemini" submission deck in this folder.

## Layout

```
backend/
  main.py               FastAPI app: REST endpoints + 2 websocket routes
  live_session.py        Bridges one borrower call to one Gemini Live session, handles tool calls
  gemini_tools_schema.py Function declarations + system instruction for Kiran
  tools.py                Implementations of the 6 agent tools + search_policy (RAG)
  rag.py                  ChromaDB ingestion/retrieval over backend/policies/*.txt
  db.py                   SQLite ledger, call transcript log, tickets
  policies/               Sample lender policy docs (penalty, restructuring, FAQs)
frontend/
  index.html / app.js     Borrower in-call screen (mic capture, playback, captions, latency)
  officer.html / officer.js  Collections officer escalation console
  static/styles.css
```

## Setup

```bash
python -m venv .venv
.venv\Scripts\activate         # Windows
pip install -r requirements.txt
copy .env.example .env         # then paste your Gemini API key into GOOGLE_API_KEY
```

Get a key from Google AI Studio. The Live API model name changes between SDK/API versions — if
`GEMINI_LIVE_MODEL` in `.env` 404s, check the available Live models for your key and update it.

`chromadb` is pinned to `>=1.0.0` because older 0.x releases pull in a `tokenizers` version whose
Rust extension doesn't yet build on very new Python releases (this was hit on Python 3.14). The
`PersistentClient`/`get_or_create_collection`/`add`/`query` calls `rag.py` uses are stable across
both the 0.x and 1.x lines, so this only affects which exact version installs cleanly.

## Run

```bash
uvicorn backend.main:app --reload --port 8000
```

- Borrower screen: http://localhost:8000/
- Officer console: http://localhost:8000/officer?loan_id=LN-48213

Open both in separate tabs. Click the phone button on the borrower screen to start a call; speak
Hindi/Hinglish. Tool calls and transcript stream live to the officer console as the call happens.

## Demo script (maps to the hackathon checklist on slide 11)

1. Kiran greets and verifies identity (name + DOB) for loan LN-48213.
2. Ask "Mera kitna bakaya hai?" — triggers `get_loan_status`.
3. Ask "Agar main 10 din late pay karu to penalty kitni hogi?" — triggers `search_policy`,
   answered from `policies/penalty_rules.txt` (grounding requirement).
4. Interrupt Kiran mid-sentence to correct the amount — demonstrates barge-in.
5. Ask for a 5-day extension — triggers `propose_payment_plan` → `update_ledger` →
   `generate_payment_link` (real backend action requirement).
6. Mention job loss / ask for a longer extension — triggers `create_ticket` →
   `escalate_to_human`; officer console flips to "ESCALATED — NEEDS HUMAN" with full
   transcript + ledger snapshot (human oversight requirement).
7. Point at the on-screen response-latency readout during steps 2–5 (visible latency requirement).

## Known gaps / what to build next

- **Gemini Live SDK surface**: `live_session.py` is written against `google-genai==1.40.0`,
  and every field/method it uses (`LiveConnectConfig`, `send_realtime_input`,
  `send_tool_response`, `server_content.input_transcription`/`output_transcription`,
  `model_turn.parts[].inline_data`) was checked against that installed version. If you
  upgrade the SDK later and something throws `AttributeError`, diff
  `google.genai.types.LiveServerMessage` for your installed version against this module.
- **Sentiment**: the officer console currently uses a client-side keyword heuristic
  (`DISTRESS_WORDS` in `officer.js`) to color the sentiment meter, not a model-driven signal.
  A real version would have Kiran call a `report_sentiment` tool (or run a lightweight
  classifier over the transcript) each turn.
- **Audio capture**: `app.js` uses `ScriptProcessorNode` (deprecated but simplest to get
  running) for mic downsampling. An `AudioWorkletNode` would be the production-quality swap.
  **This must run from `localhost` or HTTPS** — `getUserMedia` is blocked on plain HTTP over a
  network IP.
- **Mocked integrations**: ledger, payment link, and ticketing are all local SQLite/UUID stubs
  per the deck's "Integrations (mocked for prototype)" note — swap in real Loan Management
  System / Payment Gateway / CRM APIs for production.
- **Analytics dashboard (bonus)**: not yet built — `call_events` and `tickets` tables already
  capture what a Chart.js resolution-rate/promise-to-pay dashboard would need.
- **Auth/compliance**: no consent capture, encryption-at-rest, or DPDP/RBI handling is
  implemented yet; the deck calls these out as spanning all layers.
