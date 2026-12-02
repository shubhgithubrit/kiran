import asyncio
import datetime
import sqlite3

from . import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS loans (
    loan_id TEXT PRIMARY KEY,
    borrower_name TEXT,
    phone TEXT,
    dob TEXT,
    outstanding REAL,
    due_date TEXT,
    days_overdue INTEGER,
    last_paid TEXT,
    status TEXT
);

CREATE TABLE IF NOT EXISTS call_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    loan_id TEXT,
    ts TEXT,
    speaker TEXT,
    text TEXT
);

CREATE TABLE IF NOT EXISTS tickets (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    loan_id TEXT,
    reason TEXT,
    details TEXT,
    status TEXT,
    created_at TEXT
);
"""

SEED_LOANS = [
    ("LN-48213", "Shubham", "+919800011122", "2001-08-14", 2500.0, "2026-11-14", 12, "2026-10-02", "overdue"),
]


def _connect():
    conn = sqlite3.connect(config.DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def _init_db_sync():
    conn = _connect()
    conn.executescript(SCHEMA)
    count = conn.execute("SELECT COUNT(*) FROM loans").fetchone()[0]
    if count == 0:
        conn.executemany(
            "INSERT INTO loans (loan_id, borrower_name, phone, dob, outstanding, due_date, "
            "days_overdue, last_paid, status) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            SEED_LOANS,
        )
    conn.commit()
    conn.close()


def init_db():
    _init_db_sync()


def _get_loan_sync(loan_id):
    conn = _connect()
    row = conn.execute("SELECT * FROM loans WHERE loan_id = ?", (loan_id,)).fetchone()
    conn.close()
    return dict(row) if row else None


async def get_loan(loan_id: str):
    return await asyncio.to_thread(_get_loan_sync, loan_id)


def _update_due_date_sync(loan_id, new_due_date):
    conn = _connect()
    conn.execute("UPDATE loans SET due_date = ?, status = 'promise_to_pay' WHERE loan_id = ?", (new_due_date, loan_id))
    conn.commit()
    conn.close()


async def update_due_date(loan_id: str, new_due_date: str):
    await asyncio.to_thread(_update_due_date_sync, loan_id, new_due_date)


def _set_loan_status_sync(loan_id, status):
    conn = _connect()
    conn.execute("UPDATE loans SET status = ? WHERE loan_id = ?", (status, loan_id))
    conn.commit()
    conn.close()


async def set_loan_status(loan_id: str, status: str):
    await asyncio.to_thread(_set_loan_status_sync, loan_id, status)


def _create_ticket_sync(loan_id, reason, details):
    conn = _connect()
    cur = conn.execute(
        "INSERT INTO tickets (loan_id, reason, details, status, created_at) VALUES (?, ?, ?, 'open', ?)",
        (loan_id, reason, details, datetime.datetime.utcnow().isoformat()),
    )
    conn.commit()
    ticket_id = cur.lastrowid
    conn.close()
    return ticket_id


async def create_ticket(loan_id: str, reason: str, details: str):
    return await asyncio.to_thread(_create_ticket_sync, loan_id, reason, details)


def _log_event_sync(loan_id, speaker, text):
    conn = _connect()
    conn.execute(
        "INSERT INTO call_events (loan_id, ts, speaker, text) VALUES (?, ?, ?, ?)",
        (loan_id, datetime.datetime.utcnow().isoformat(), speaker, text),
    )
    conn.commit()
    conn.close()


async def log_event(loan_id: str, speaker: str, text: str):
    await asyncio.to_thread(_log_event_sync, loan_id, speaker, text)


def _get_transcript_sync(loan_id):
    conn = _connect()
    rows = conn.execute(
        "SELECT ts, speaker, text FROM call_events WHERE loan_id = ? ORDER BY id ASC", (loan_id,)
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


async def get_transcript(loan_id: str):
    return await asyncio.to_thread(_get_transcript_sync, loan_id)
