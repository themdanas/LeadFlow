"""Transactional intake for the synthetic webhook demo."""
import sqlite3
from hashlib import sha256
from collections.abc import Iterator
from contextlib import closing, contextmanager
from datetime import UTC, datetime
from pathlib import Path

from pydantic import ValidationError

from app.schemas import LeadInput


class IntakeConflict(Exception):
    """The event or its identities disagree with existing records."""


def record_intake_failure(path: Path, event_id: str) -> None:
    """A failed transaction has no event row. Keep a separate reconciliation key."""
    sidecar = path.with_name(path.name + ".failures")
    with closing(sqlite3.connect(sidecar)) as db, db:
        db.execute("""CREATE TABLE IF NOT EXISTS failed_intake (
                      event_key TEXT PRIMARY KEY, attempts INTEGER, last_failed_at TEXT)""")
        db.execute("""INSERT INTO failed_intake VALUES (?, 2, ?)
                      ON CONFLICT(event_key) DO UPDATE SET attempts = attempts + 2,
                      last_failed_at = excluded.last_failed_at""",
                   (sha256(event_id.encode()).hexdigest(), datetime.now(UTC).isoformat()))


def initialize(path: Path) -> None:
    with closing(sqlite3.connect(path)) as db:
        db.executescript("""
            CREATE TABLE IF NOT EXISTS leads (
                id INTEGER PRIMARY KEY,
                status TEXT NOT NULL,
                owner TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS identities (
                kind TEXT NOT NULL,
                value TEXT NOT NULL,
                lead_id INTEGER NOT NULL REFERENCES leads(id),
                PRIMARY KEY (kind, value)
            );
            CREATE TABLE IF NOT EXISTS events (
                event_id TEXT PRIMARY KEY NOT NULL,
                lead_id INTEGER NOT NULL REFERENCES leads(id),
                source TEXT NOT NULL,
                payload TEXT NOT NULL,
                received_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS transitions (
                id INTEGER PRIMARY KEY,
                event_id TEXT NOT NULL REFERENCES events(event_id),
                from_status TEXT,
                to_status TEXT NOT NULL,
                changed_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS actions (
                event_id TEXT NOT NULL REFERENCES events(event_id),
                kind TEXT NOT NULL,
                status TEXT NOT NULL,
                PRIMARY KEY (event_id, kind)
            );
            CREATE TABLE IF NOT EXISTS qualifications (
                event_id TEXT PRIMARY KEY NOT NULL REFERENCES events(event_id),
                extraction TEXT,
                facts TEXT NOT NULL,
                classification TEXT NOT NULL,
                points INTEGER NOT NULL,
                signals TEXT NOT NULL,
                confidence REAL NOT NULL,
                reasoning TEXT NOT NULL,
                recommended_action TEXT NOT NULL,
                suppress_outbound INTEGER NOT NULL,
                prompt_version TEXT NOT NULL,
                model_version TEXT NOT NULL,
                attempts INTEGER NOT NULL,
                error TEXT,
                created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS lifecycle_steps (
                event_id TEXT PRIMARY KEY NOT NULL REFERENCES events(event_id),
                lead_id INTEGER NOT NULL REFERENCES leads(id),
                facts TEXT NOT NULL,
                classification TEXT NOT NULL,
                points INTEGER NOT NULL,
                action TEXT NOT NULL,
                draft TEXT,
                due_at TEXT
            );
            CREATE TABLE IF NOT EXISTS delivery_audit (
                id INTEGER PRIMARY KEY,
                event_id TEXT NOT NULL REFERENCES events(event_id),
                kind TEXT NOT NULL,
                attempt INTEGER NOT NULL,
                outcome TEXT NOT NULL,
                reason TEXT,
                recorded_at TEXT NOT NULL,
                retry_at TEXT,
                UNIQUE (event_id, kind, attempt)
            );
            CREATE TABLE IF NOT EXISTS error_queue (
                event_id TEXT NOT NULL,
                kind TEXT NOT NULL,
                attempts INTEGER NOT NULL,
                reason TEXT NOT NULL,
                created_at TEXT NOT NULL,
                PRIMARY KEY (event_id, kind),
                FOREIGN KEY (event_id, kind) REFERENCES actions(event_id, kind)
            );
            CREATE VIEW IF NOT EXISTS masked_delivery_audit AS
                SELECT a.id, s.lead_id, e.source, '[redacted]' AS masked_input,
                       s.facts AS extracted_flags, s.classification, s.points,
                       q.model_version, q.prompt_version, a.kind, a.attempt,
                       a.outcome, a.reason, a.recorded_at, a.retry_at
                FROM delivery_audit a JOIN lifecycle_steps s USING (event_id)
                JOIN events e USING (event_id)
                LEFT JOIN qualifications q ON q.event_id = CASE
                    WHEN e.source = 'lifecycle' AND e.event_id LIKE 'timeout:%'
                    THEN substr(e.event_id, 9) ELSE e.event_id END;
        """)


@contextmanager
def _transaction(path: Path) -> Iterator[sqlite3.Connection]:
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("PRAGMA foreign_keys = ON")
        # Reserve the writer before checking for a replay or matching identities.
        db.execute("BEGIN IMMEDIATE")
        yield db


def _identities(event: LeadInput) -> list[tuple[str, str]]:
    keys = []
    if event.instagram_sender_id:
        keys.append(("instagram", event.instagram_sender_id))
    if event.email:
        keys.append(("email", event.email.casefold()))
    if event.phone:
        keys.append(("phone", event.phone))
    return keys


def _match(db: sqlite3.Connection, keys: list[tuple[str, str]]) -> int | None:
    matches = set()
    for key in keys:
        row = db.execute(
            "SELECT lead_id FROM identities WHERE kind = ? AND value = ?", key
        ).fetchone()
        if row:
            matches.add(row[0])
    if len(matches) > 1:
        raise IntakeConflict("Identities belong to different leads")
    return next(iter(matches), None)


def _attach(db: sqlite3.Connection, lead_id: int, keys: list[tuple[str, str]]) -> None:
    db.executemany(
        """INSERT INTO identities (kind, value, lead_id) VALUES (?, ?, ?)
           ON CONFLICT (kind, value) DO NOTHING""",
        [(kind, value, lead_id) for kind, value in keys],
    )


def link_verified_email(path: Path, *, sender_id: str, email: str) -> None:
    """Internal only. A trusted caller must verify ownership before linking."""
    keys = [("instagram", sender_id.strip()), ("email", email.strip().casefold())]
    if not all(value for _, value in keys):
        raise ValueError("Both identities are required")
    with _transaction(path) as db:
        lead_id = _match(db, keys)
        if lead_id is None:
            raise ValueError("At least one identity must already exist")
        _attach(db, lead_id, keys)


def cancel_outreach(db: sqlite3.Connection, lead_id: int, timestamp: str) -> None:
    cancelled = db.execute("""
        UPDATE actions SET status = 'cancelled'
        WHERE kind IN ('clarify', 'book', 'follow_up') AND status IN ('pending', 'scheduled')
        AND event_id IN (SELECT event_id FROM events WHERE lead_id = ?)
        RETURNING event_id, kind
    """, (lead_id,)).fetchall()
    db.executemany("""
        INSERT INTO delivery_audit (event_id, kind, attempt, outcome, reason, recorded_at)
        VALUES (?, ?, 0, 'blocked', 'superseded', ?)
    """, [(event_id, kind, timestamp) for event_id, kind in cancelled])


def ingest(path: Path, event: LeadInput) -> int:
    """Return the lead ID only after all intake writes commit together."""
    with _transaction(path) as db:
        previous = db.execute(
            "SELECT lead_id, payload FROM events WHERE event_id = ?", (event.event_id,)
        ).fetchone()
        if previous:
            try:
                stored = LeadInput.model_validate_json(previous[1])
            except ValidationError as exc:
                raise IntakeConflict("Stored event requires review before replay") from exc
            if stored != event:
                raise IntakeConflict("Event ID reused with a different payload")
            return previous[0]

        now = datetime.now(UTC).isoformat()
        keys = _identities(event)
        lead_id = _match(db, keys)
        is_new = lead_id is None
        if lead_id is None:
            lead_id = db.execute(
                """INSERT INTO leads (status, created_at, updated_at)
                   VALUES ('new', ?, ?) RETURNING id""", (now, now)
            ).fetchone()[0]
        else:
            # Website-only leads can add contacts. Once linked to Instagram,
            # a public form must not extend that association to new identities.
            if event.source == "website" and len(keys) > 1:
                existing = set(db.execute(
                    "SELECT kind, value FROM identities WHERE lead_id = ?", (lead_id,)
                ))
                if any(kind == "instagram" for kind, _ in existing) and not existing.issuperset(keys):
                    raise IntakeConflict("New contacts require verification for linked leads")
            db.execute("UPDATE leads SET updated_at = ? WHERE id = ?", (now, lead_id))
            cancel_outreach(db, lead_id, now)

        _attach(db, lead_id, keys)
        db.execute(
            """INSERT INTO events (event_id, lead_id, source, payload, received_at)
               VALUES (?, ?, ?, ?, ?)""",
            (event.event_id, lead_id, event.source, event.model_dump_json(), now),
        )
        if is_new:
            db.execute(
                """INSERT INTO transitions (event_id, from_status, to_status, changed_at)
                   VALUES (?, NULL, 'new', ?)""", (event.event_id, now)
            )
        db.execute(
            """INSERT INTO actions (event_id, kind, status)
               VALUES (?, 'extract_facts', 'pending')""", (event.event_id,)
        )
        return lead_id
