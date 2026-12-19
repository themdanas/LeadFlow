"""SQLite-only delivery simulator. No network, credentials or provider calls."""
import argparse
import json
import sqlite3
from datetime import UTC, datetime, timedelta
from pathlib import Path

from app.lifecycle import STATES, WAIT, draft
from app.storage import _transaction, initialize
from policy import Facts, decide

MAX_MESSAGES = 3
WINDOW = timedelta(hours=24)
RETRY_DELAYS = (timedelta(minutes=1), timedelta(minutes=2))
MODES = ("success", "transient", "persistent")


def _blocked(db: sqlite3.Connection, job: sqlite3.Row, now: datetime) -> str | None:
    lead = job["lead_id"]
    kind = job["kind"]
    if job["state"] != STATES[kind] or job["owner"] == "human":
        return "inactive_lead"
    if db.execute("""
        SELECT 1 FROM events WHERE lead_id = ? AND rowid > ?
    """, (lead, job["event_order"])).fetchone():
        return "superseded"
    if job["action"] != kind:
        return "mismatched_action"
    if kind == "follow_up" and (not job["due_at"] or job["due_at"] > now.isoformat()):
        return "not_due"
    try:
        facts = Facts(**json.loads(job["facts"]))
    except (TypeError, ValueError):
        return "invalid_facts"
    decision = decide(facts, timed_out=kind == "follow_up")
    if decision["suppress_outbound"] or decision["action"] != kind:
        return "policy"
    if not job["draft"] or job["draft"] != draft(kind, facts):
        return "unapproved_template"
    if not db.execute("SELECT 1 FROM identities WHERE lead_id = ?", (lead,)).fetchone():
        return "missing_contact"
    sent = db.execute("""
        SELECT count(*) FROM delivery_audit JOIN events USING (event_id)
        WHERE lead_id = ? AND outcome = 'sent' AND recorded_at > ?
    """, (lead, (now - WINDOW).isoformat())).fetchone()[0]
    if sent >= MAX_MESSAGES:
        return "message_cap"
    return None


def _attempt(db: sqlite3.Connection, job: sqlite3.Row, mode: str, now: datetime) -> str:
    event_id, kind = job["event_id"], job["kind"]
    timestamp = now.isoformat()
    reason = _blocked(db, job, now)
    attempt = job["attempts"] + 1
    retry_at = None
    if reason:
        attempt = 0  # No provider attempt for a safety block.
        outcome = "blocked"
    elif mode == "persistent" or (mode == "transient" and attempt == 1):
        reason = "simulated_provider_failure"
        if attempt <= len(RETRY_DELAYS):
            outcome = "retry"
            retry_at = (now + RETRY_DELAYS[attempt - 1]).isoformat()
        else:
            outcome = "failed"
            db.execute("""INSERT INTO error_queue (event_id, kind, attempts, reason, created_at)
                          VALUES (?, ?, ?, ?, ?)""", (event_id, kind, attempt, reason, timestamp))
    else:
        # The committed 'sent' receipt is the entire simulated side effect.
        outcome = "sent"
        if kind == "clarify":
            db.execute("UPDATE lifecycle_steps SET due_at = ? WHERE event_id = ?",
                       ((now + WAIT).isoformat(), event_id))
    db.execute("""
        INSERT INTO delivery_audit (event_id, kind, attempt, outcome, reason, recorded_at, retry_at)
        VALUES (?, ?, ?, ?, ?, ?, ?)
    """, (event_id, kind, attempt, outcome, reason, timestamp, retry_at))
    db.execute("UPDATE actions SET status = ? WHERE event_id = ? AND kind = ?",
               ("pending" if retry_at else outcome, event_id, kind))
    return outcome


def deliver(path: Path, *, mode: str = "success", now: datetime | None = None) -> dict[str, int]:
    """Run at most one due attempt per action, including across concurrent workers."""
    if mode not in MODES:
        raise ValueError("Unknown simulation mode")
    now = (now or datetime.now(UTC)).astimezone(UTC)
    initialize(path)
    totals = dict.fromkeys(("sent", "retry", "failed", "blocked"), 0)
    with _transaction(path) as db:
        db.row_factory = sqlite3.Row
        jobs = db.execute("""
            SELECT a.event_id, a.kind, e.rowid AS event_order, e.lead_id, l.status AS state,
                   l.owner, s.facts, s.draft, s.action, s.due_at, coalesce(d.attempt, 0) AS attempts
            FROM actions a JOIN events e USING (event_id) JOIN leads l ON l.id = e.lead_id
            LEFT JOIN lifecycle_steps s ON s.event_id = a.event_id AND s.lead_id = e.lead_id
            LEFT JOIN delivery_audit d ON d.id = (
                SELECT max(id) FROM delivery_audit WHERE event_id = a.event_id AND kind = a.kind
            )
            WHERE a.status = 'pending' AND a.kind IN ('clarify', 'book', 'follow_up')
              AND (d.id IS NULL OR (d.outcome = 'retry' AND d.retry_at <= ?))
            ORDER BY a.rowid
        """, (now.isoformat(),)).fetchall()
        for job in jobs:
            totals[_attempt(db, job, mode, now)] += 1
    return totals


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", type=Path, default=Path("leadflow.sqlite3"))
    parser.add_argument("--mode", choices=MODES, default="success")
    args = parser.parse_args()
    print(json.dumps(deliver(args.database, mode=args.mode)))


if __name__ == "__main__":
    main()
