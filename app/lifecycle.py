"""Route qualified messages and trusted local events. No delivery or calendar calls."""
import argparse
import json
import sqlite3
from dataclasses import asdict
from datetime import UTC, datetime, timedelta
from pathlib import Path

from app.storage import _transaction, cancel_outreach, initialize
from policy import Facts, decide

WAIT = timedelta(hours=24)
STATES = {
    "clarify": "awaiting_reply", "book": "booking", "follow_up": "follow_up",
    "park": "parked", "review": "handover", "suppress": "opted_out",
}


def route(state: str, recommendation: str, trigger: str) -> tuple[str, str]:
    """Safety overrides commercial routing. Only trusted confirmation closes a booking."""
    if state not in {"new", "booked", *STATES.values()}:
        raise ValueError("Unknown lead state")
    if trigger not in {"booked", "handover", "message", "timeout"}:
        raise ValueError("Unknown lifecycle event")
    if trigger == "timeout" and state != "awaiting_reply":
        raise ValueError("No clarification is pending")
    if trigger == "booked":
        if state not in {"booking", "follow_up"} or recommendation in {"suppress", "review"}:
            raise ValueError("Booking requires an active invitation or follow-up")
        return "booked", "confirmed"
    if state == "handover":
        return state, "hold"
    if trigger == "handover" or recommendation == "review":
        return "handover", "review"
    if state == "opted_out" or recommendation == "suppress":
        return "opted_out", "suppress"
    if state == "booked":
        return state, "hold"
    return STATES[recommendation], recommendation


def draft(action: str, facts: Facts) -> str | None:
    if action == "clarify":
        questions = []
        if not facts.need:
            questions.append("What business problem would you like to solve?")
        if not facts.fit:
            questions.append("Which service are you interested in?")
        return " ".join(questions)
    if action == "book":
        return "Would you prefer Google Meet or Microsoft Teams? What time and time zone work for you?"
    if action == "follow_up":
        if facts.urgent:
            return "Given your timeline, would you like to discuss the next steps this week?"
        if facts.budget:
            return "Thanks for sharing your budget. Would you like to discuss project scope?"
        return "Following up on your project enquiry. What timeline would work for you?"
    return None


def _apply(db: sqlite3.Connection, lead_id: int, event_id: str, trigger: str,
           now: datetime, incoming: Facts | None = None) -> None:
    state = db.execute("SELECT status FROM leads WHERE id = ?", (lead_id,)).fetchone()[0]
    previous = db.execute("""
        SELECT facts FROM lifecycle_steps WHERE lead_id = ? ORDER BY rowid DESC LIMIT 1
    """, (lead_id,)).fetchone()
    facts = Facts(**json.loads(previous[0])) if previous else Facts()
    if incoming is not None:
        # Keep positive evidence during an active conversation. A parked enquiry starts fresh.
        if state == "parked":
            facts = incoming
        else:
            facts = Facts(**{k: v or getattr(incoming, k) for k, v in asdict(facts).items()})
    # End clarification after one round, even if the reply is incomplete.
    decision = decide(facts, timed_out=state == "awaiting_reply")
    target, action = route(state, decision["action"], trigger)
    due = (now + WAIT).isoformat() if action == "follow_up" else None
    timestamp = now.isoformat()
    cancel_outreach(db, lead_id, timestamp)
    if trigger != "message":
        db.execute("INSERT INTO events (event_id, lead_id, source, payload, received_at) VALUES (?, ?, ?, ?, ?)",
                   (event_id, lead_id, "lifecycle", json.dumps({"trigger": trigger}), timestamp))
    db.execute("""
        INSERT INTO lifecycle_steps (event_id, lead_id, facts, classification, points, action, draft, due_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
    """, (event_id, lead_id, json.dumps(asdict(facts)), decision["tier"], decision["points"],
          action, draft(action, facts), due))
    if action in {"suppress", "review", "hold", "park"}:
        db.execute("""INSERT INTO delivery_audit
                      (event_id, kind, attempt, outcome, reason, recorded_at)
                      VALUES (?, ?, 0, 'blocked', ?, ?)""", (event_id, action, target, timestamp))
    if state != target:
        db.execute("""INSERT INTO transitions (event_id, from_status, to_status, changed_at)
                      VALUES (?, ?, ?, ?)""", (event_id, state, target, timestamp))
    db.execute("""UPDATE leads SET status = ?, updated_at = ?,
                  owner = CASE WHEN ? = 'handover' THEN 'human' ELSE owner END WHERE id = ?""",
               (target, timestamp, target, lead_id))
    if action in {"clarify", "follow_up", "book", "review"}:
        status = "scheduled" if action == "follow_up" else "pending"
        db.execute("INSERT INTO actions (event_id, kind, status) VALUES (?, ?, ?)",
                   (event_id, action, status))


def process_ready(path: Path, *, now: datetime | None = None) -> int:
    """Process qualified turns in intake order, then advance due timers."""
    now = (now or datetime.now(UTC)).astimezone(UTC)
    initialize(path)
    with _transaction(path) as db:
        blocked = set()
        count = 0
        rows = db.execute("""
            SELECT e.lead_id, e.event_id, q.facts FROM events e
            LEFT JOIN qualifications q USING (event_id)
            LEFT JOIN lifecycle_steps s USING (event_id)
            WHERE e.source != 'lifecycle' AND s.event_id IS NULL ORDER BY e.rowid
        """).fetchall()
        for lead_id, event_id, raw in rows:
            if raw is None:
                blocked.add(lead_id)
                cancel_outreach(db, lead_id, now.isoformat())
            if lead_id in blocked:
                continue
            _apply(db, lead_id, event_id, "message", now, Facts(**json.loads(raw)))
            count += 1

        timers = db.execute("""
            SELECT s.lead_id, s.event_id, s.action FROM lifecycle_steps s
            JOIN actions a ON a.event_id = s.event_id AND a.kind = s.action
            WHERE s.due_at <= ? AND (s.action = 'follow_up' OR a.status = 'sent') AND s.rowid IN
                (SELECT max(rowid) FROM lifecycle_steps GROUP BY lead_id)
        """, (now.isoformat(),)).fetchall()
        for lead_id, event_id, action in timers:
            if lead_id in blocked:
                continue
            if action == "clarify":
                _apply(db, lead_id, f"timeout:{event_id}", "timeout", now)
                count += 1
            elif action == "follow_up":
                count += db.execute("""UPDATE actions SET status = 'pending'
                    WHERE event_id = ? AND kind = 'follow_up' AND status = 'scheduled'""",
                                    (event_id,)).rowcount
        return count


def confirm(path: Path, lead_id: int, trigger: str, *, now: datetime | None = None) -> bool:
    """Trusted synthetic booking confirmation or operator handover."""
    if trigger not in {"booked", "handover"}:
        raise ValueError("Unknown lifecycle event")
    with _transaction(path) as db:
        row = db.execute("SELECT status FROM leads WHERE id = ?", (lead_id,)).fetchone()
        if not row:
            raise ValueError("Unknown lead")
        if row[0] == trigger:
            return False
        if trigger == "booked" and db.execute("""
            SELECT 1 FROM events e LEFT JOIN lifecycle_steps s USING (event_id)
            WHERE e.lead_id = ? AND s.event_id IS NULL
        """, (lead_id,)).fetchone():
            raise ValueError("Process outstanding replies before confirming")
        _apply(db, lead_id, f"{trigger}:{lead_id}", trigger, (now or datetime.now(UTC)).astimezone(UTC))
        return True


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", type=Path, default=Path("leadflow.sqlite3"))
    controls = parser.add_mutually_exclusive_group()
    controls.add_argument("--booked", type=int)
    controls.add_argument("--handover", type=int)
    args = parser.parse_args()
    initialize(args.database)
    try:
        if args.booked is not None:
            print(confirm(args.database, args.booked, "booked"))
        elif args.handover is not None:
            print(confirm(args.database, args.handover, "handover"))
        else:
            print(f"Processed {process_ready(args.database)} lifecycle events")
    except ValueError as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
