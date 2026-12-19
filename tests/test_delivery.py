import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from app.delivery import deliver
from app.extraction import Qualification
from app.lifecycle import confirm, process_ready
from app.schemas import LeadInput
from app.storage import ingest, initialize
from app.worker import process_pending
from policy import Facts, decide

START = datetime(2027, 1, 1, tzinfo=UTC)
MINUTE = timedelta(minutes=1)
DAY = timedelta(days=1)
HOT = Facts(need=True, fit=True, intent=True, budget=True, urgent=True)
WARM = Facts(need=True, fit=True)
ASK = Facts(intent=True)


@pytest.fixture
def path(tmp_path: Path) -> Path:
    path = tmp_path / "delivery.db"
    initialize(path)
    return path


def queue(path: Path, facts: Facts = HOT, key: int = 1, *, contact: bool = True,
          now: datetime = START) -> int:
    event = LeadInput(source="website", event_id=f"website:private-{key}",
                      email="synthetic@example.test" if contact else None,
                      message="Private message +12025550123")
    lead_id = ingest(path, event)
    result = Qualification(None, facts, decide(facts), 0.9, "test", "v2", "mock-model", 1, None)
    process_pending(path, lambda _: result)
    process_ready(path, now=now)
    return lead_id


def rows(path: Path, sql: str) -> list[tuple]:
    with closing(sqlite3.connect(path)) as db:
        return db.execute(sql).fetchall()


def test_transient_retry_and_masked_audit(path: Path):
    queue(path)
    assert deliver(path, mode="transient", now=START)["retry"] == 1
    assert not any(deliver(path, now=START + MINUTE - timedelta(seconds=1)).values())
    assert deliver(path, mode="transient", now=START + MINUTE)["sent"] == 1
    queue(path)  # exact webhook replay
    assert not any(deliver(path, now=START + DAY).values())
    assert rows(path, "SELECT attempt, outcome FROM delivery_audit ORDER BY id") == [
        (1, "retry"), (2, "sent")
    ]
    assert rows(path, "SELECT * FROM error_queue") == []
    audit = str(rows(path, "SELECT * FROM masked_delivery_audit"))
    assert "mock-model" in audit and "v2" in audit and "Hot" in audit
    for token in ("Private message", "private-1", "synthetic@example.test", "12025550123"):
        assert token not in audit


def test_exhaustion_is_terminal_and_never_starts_reply_timer(path: Path):
    queue(path, ASK)
    for minute, outcome in [(0, "retry"), (1, "retry"), (3, "failed")]:
        assert deliver(path, mode="persistent", now=START + minute * MINUTE)[outcome] == 1
    assert process_ready(path, now=START + 2 * DAY) == 0
    assert not any(deliver(path, now=START + 2 * DAY).values())
    assert rows(path, "SELECT kind, attempts FROM error_queue") == [("clarify", 3)]
    assert rows(path, "SELECT count(*) FROM delivery_audit") == [(3,)]
    assert rows(path, "SELECT status FROM actions WHERE kind='clarify'") == [("failed",)]


def test_reply_timer_starts_on_success(path: Path):
    queue(path, ASK)
    assert process_ready(path, now=START + DAY) == 0
    deliver(path, mode="transient", now=START + DAY)
    assert deliver(path, now=START + DAY + MINUTE)["sent"] == 1
    assert process_ready(path, now=START + 2 * DAY) == 0
    assert process_ready(path, now=START + 2 * DAY + MINUTE) == 1


@pytest.mark.parametrize("trigger", ["booked", "handover", "reply"])
def test_cancel_during_backoff(path: Path, trigger: str):
    lead = queue(path, WARM)
    assert not any(deliver(path, now=START).values())
    process_ready(path, now=START + DAY)
    assert deliver(path, mode="persistent", now=START + DAY)["retry"] == 1
    if trigger == "reply":
        ingest(path, LeadInput(source="website", event_id="website:2", message="Stop",
                               email="synthetic@example.test"))
    else:
        confirm(path, lead, trigger, now=START + DAY)
    assert not any(deliver(path, now=START + DAY + MINUTE).values())
    assert rows(path, "SELECT outcome FROM delivery_audit WHERE kind='follow_up' ORDER BY id") == [
        ("retry",), ("blocked",)
    ]
    assert rows(path, "SELECT * FROM error_queue") == []


def test_cap_only_counts_successes_and_expires(path: Path):
    for key in range(1, 5):
        queue(path, key=key)
        assert deliver(path, now=START)["sent"] == int(key <= 3)
    assert rows(path, "SELECT reason FROM delivery_audit WHERE outcome='blocked'") == [("message_cap",)]
    queue(path, key=5, now=START + DAY)
    assert deliver(path, now=START + DAY)["sent"] == 1


@pytest.mark.parametrize("facts,reason", [
    (Facts(opted_out=True), "opted_out"), (Facts(sensitive=True), "handover"),
    (Facts(uncertain=True), "handover"), (Facts(), "parked"),
])
def test_no_outreach_for_suppressed_leads(path: Path, facts: Facts, reason: str):
    queue(path, facts)
    assert not any(deliver(path, now=START).values())
    assert rows(path, "SELECT outcome, reason FROM delivery_audit") == [("blocked", reason)]


@pytest.mark.parametrize("change,reason", [
    ("UPDATE lifecycle_steps SET draft = 'unapproved offer'", "unapproved_template"),
    ("UPDATE leads SET status = 'opted_out'", "inactive_lead"),
    ("UPDATE lifecycle_steps SET facts = '{\"opted_out\":true}'", "policy"),
])
def test_recheck_on_retry(path: Path, change: str, reason: str):
    queue(path)
    deliver(path, mode="transient", now=START)
    with closing(sqlite3.connect(path)) as db, db:
        db.execute(change)
    assert deliver(path, now=START + MINUTE)["blocked"] == 1
    assert rows(path, "SELECT reason FROM delivery_audit WHERE outcome='blocked'") == [(reason,)]


def test_missing_contact(path: Path):
    queue(path, contact=False)
    assert deliver(path, now=START)["blocked"] == 1
    assert rows(path, "SELECT reason FROM delivery_audit") == [("missing_contact",)]


def test_concurrent_delivery_and_rollback(path: Path):
    queue(path)
    with closing(sqlite3.connect(path)) as db:
        db.execute("""CREATE TRIGGER fail BEFORE UPDATE ON actions WHEN NEW.status = 'sent'
                      BEGIN SELECT RAISE(ABORT, 'synthetic'); END""")
        with pytest.raises(sqlite3.IntegrityError):
            deliver(path, now=START)
        assert rows(path, "SELECT * FROM delivery_audit") == []
        db.execute("DROP TRIGGER fail")
    with ThreadPoolExecutor(max_workers=2) as pool:
        counts = list(pool.map(lambda _: deliver(path, now=START)["sent"], range(2)))
    assert sorted(counts) == [0, 1]
    assert rows(path, "SELECT count(*) FROM delivery_audit") == [(1,)]


def test_timeout_follow_up_keeps_model_provenance(path: Path):
    queue(path, Facts(need=True, intent=True))
    assert deliver(path, now=START)["sent"] == 1
    assert process_ready(path, now=START + DAY) == 1
    assert not any(deliver(path, now=START + DAY).values())
    assert process_ready(path, now=START + 2 * DAY) == 1
    assert deliver(path, now=START + 2 * DAY)["sent"] == 1
    assert rows(path, """SELECT kind, outcome, prompt_version, model_version
                         FROM masked_delivery_audit ORDER BY id""") == [
        ("clarify", "sent", "v2", "mock-model"),
        ("follow_up", "sent", "v2", "mock-model"),
    ]
