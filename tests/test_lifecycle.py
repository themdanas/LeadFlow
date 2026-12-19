import sqlite3
from contextlib import closing
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from app.delivery import deliver
from app.extraction import Extraction, qualify
from app.lifecycle import confirm, process_ready
from app.schemas import LeadInput
from app.storage import ingest, initialize
from app.worker import process_pending

START = datetime(2027, 1, 1, tzinfo=UTC)
DAY = timedelta(days=1)
HOT = "Quote for CRM this week with approved budget"
WARM = "Quote for CRM"
ASK = "Quote please"
DETAIL = "CRM this week with approved budget"
QUOTES = {
    HOT: dict(buying_intent="Quote", business_need="CRM", service_relevance="CRM",
              timeline="this week", urgency="this week", budget="approved budget"),
    WARM: dict(buying_intent="Quote", business_need="CRM", service_relevance="CRM"),
    ASK: dict(buying_intent="Quote"),
    DETAIL: dict(business_need="CRM", service_relevance="CRM", timeline="this week",
                 urgency="this week", budget="approved budget"),
    "Quote for CRM?": dict(business_need="CRM", buying_intent="Quote"),
    "Browsing": {},
    "Human please": dict(sensitive_content="Human please"),
    "Stop": dict(opt_out="Stop"),
}


def mocked(message: str):
    data = None
    if message != "failure":
        data = Extraction.model_validate(
            {**dict.fromkeys(Extraction.model_fields), **QUOTES[message]}, context={"message": message}
        )
    return qualify(message, data, prompt_version="v2", model_version="mock", attempts=1,
                   error=None if data else "timeout")


@pytest.fixture
def path(tmp_path: Path) -> Path:
    db = tmp_path / "test.db"
    initialize(db)
    return db


def send(path: Path, message: str, key: int = 1) -> int:
    return ingest(path, LeadInput(source="website", event_id=f"website:{key}",
                                  message=message, email="demo@example.test"))


def step(path: Path, now: datetime = START) -> int:
    process_pending(path, mocked)
    return process_ready(path, now=now)


def rows(path: Path, query: str) -> list[tuple]:
    with closing(sqlite3.connect(path)) as db:
        return db.execute(query).fetchall()


def state(path: Path) -> tuple:
    return rows(path, """SELECT status, action, classification, points FROM leads
                          JOIN lifecycle_steps ON leads.id = lead_id
                          ORDER BY lifecycle_steps.rowid DESC LIMIT 1""")[0]


def tasks(path: Path) -> list[tuple]:
    return rows(path, "SELECT kind, status FROM actions WHERE kind != 'extract_facts' ORDER BY rowid")


def test_reply_combines_evidence_and_cancels_timeout(path: Path):
    lead = send(path, ASK)
    assert step(path) == 1
    assert state(path) == ("awaiting_reply", "clarify", "Cold", 10)
    assert rows(path, "SELECT draft FROM lifecycle_steps")[0][0].count("?") == 2
    send(path, DETAIL, 2)
    assert tasks(path) == [("clarify", "cancelled")]
    assert process_ready(path, now=START + DAY) == 0
    with pytest.raises(ValueError, match="outstanding"):
        confirm(path, lead, "booked", now=START + DAY)
    assert step(path, START + DAY) == 1
    assert state(path) == ("booking", "book", "Hot", 85)
    assert "Google Meet" in rows(path, "SELECT draft FROM lifecycle_steps WHERE action='book'")[0][0]
    assert confirm(path, lead, "booked", now=START + DAY)
    assert not confirm(path, lead, "booked", now=START + DAY)
    assert tasks(path) == [("clarify", "cancelled"), ("book", "cancelled")]
    send(path, HOT, 3)
    step(path, START + 2 * DAY)
    assert state(path)[:2] == ("booked", "hold")
    assert rows(path, "SELECT to_status FROM transitions ORDER BY id") == [
        ("new",), ("awaiting_reply",), ("booking",), ("booked",)
    ]


@pytest.mark.parametrize("message,target,action", [
    (ASK, "parked", "park"), ("Quote for CRM?", "follow_up", "follow_up"),
])
def test_timeout_conservative_and_idempotent(path: Path, message, target, action):
    send(path, message)
    step(path)
    assert deliver(path, now=START)["sent"] == 1
    assert process_ready(path, now=START + DAY - timedelta(seconds=1)) == 0
    assert process_ready(path, now=START + DAY) == 1
    assert state(path)[:2] == (target, action)
    assert process_ready(path, now=START + DAY) == 0
    assert tasks(path)[0] == ("clarify", "sent")
    assert rows(path, "SELECT count(*) FROM events WHERE source='lifecycle'") == [(1,)]


@pytest.mark.parametrize("trigger", ["booked", "handover"])
@pytest.mark.parametrize("due", [False, True])
def test_warm_follow_up_cancelled_even_when_due(path: Path, trigger, due):
    lead = send(path, WARM)
    step(path)
    assert state(path) == ("follow_up", "follow_up", "Warm", 45)
    assert tasks(path) == [("follow_up", "scheduled")]
    now = START
    if due:
        now += DAY
        assert process_ready(path, now=now) == 1
        assert process_ready(path, now=now) == 0
        assert tasks(path) == [("follow_up", "pending")]
    assert confirm(path, lead, trigger, now=now)
    assert not confirm(path, lead, trigger, now=now)
    assert state(path)[0] == trigger
    assert process_ready(path, now=now + 2 * DAY) == 0
    assert tasks(path)[0] == ("follow_up", "cancelled")
    if trigger == "handover":
        assert tasks(path)[1] == ("review", "pending")
        assert rows(path, "SELECT owner FROM leads") == [("human",)]


@pytest.mark.parametrize("reply,target", [
    ("Stop", "opted_out"), ("Human please", "handover"), ("failure", "handover")
])
def test_safety_sticky_across_replies(path: Path, reply, target):
    send(path, WARM)
    step(path)
    send(path, reply, 2)
    step(path)
    send(path, HOT, 3)
    step(path)
    assert state(path)[0] == target
    expected = [("follow_up", "cancelled")]
    if target == "handover":
        expected.append(("review", "pending"))
    assert tasks(path) == expected


def test_park_reopen_and_replay(path: Path):
    lead = send(path, "Browsing")
    step(path)
    assert state(path) == ("parked", "park", "Cold", 0)
    with pytest.raises(ValueError, match="active"):
        confirm(path, lead, "booked", now=START)
    send(path, WARM, 2)
    step(path)
    send(path, WARM, 2)
    assert step(path) == 0
    assert tasks(path) == [("follow_up", "scheduled")]
    assert rows(path, "SELECT count(*) FROM lifecycle_steps") == [(2,)]


def test_atomic_route_failure_then_retry(path: Path):
    send(path, HOT)
    process_pending(path, mocked)
    with closing(sqlite3.connect(path)) as db:
        db.execute("""CREATE TRIGGER fail BEFORE INSERT ON actions WHEN NEW.kind = 'book'
                      BEGIN SELECT RAISE(ABORT, 'synthetic'); END""")
        with pytest.raises(sqlite3.IntegrityError):
            process_ready(path, now=START)
        assert rows(path, "SELECT status FROM leads") == [("new",)]
        assert rows(path, "SELECT * FROM lifecycle_steps") == []
        db.execute("DROP TRIGGER fail")
    assert process_ready(path, now=START) == 1
    assert tasks(path) == [("book", "pending")]


def test_cli_routes_webhook_and_rejects_forged_confirmation(client, monkeypatch):
    from contextlib import nullcontext
    from app import worker

    path = client.app.state.database
    form = {"submission_id": "42", "message": HOT, "email": "demo@example.test"}
    assert client.post("/webhooks/website", json={**form, "booked": True}).status_code == 422
    assert client.post("/webhooks/website", json=form).status_code == 200
    monkeypatch.setattr("sys.argv", ["worker", "--database", str(path)])
    monkeypatch.setattr(worker, "configured_client", nullcontext)
    monkeypatch.setattr(worker, "extract", lambda client, message, **kwargs: mocked(message))
    worker.main()
    worker.main()
    assert state(path) == ("booking", "book", "Hot", 85)
    assert tasks(path) == [("book", "pending")]
