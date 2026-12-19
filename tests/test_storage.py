import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.schemas import LeadInput
from app.storage import IntakeConflict, ingest, link_verified_email

WEB = "/webhooks/website"
IG = "/webhooks/instagram"
FORM = {"submission_id": "1", "message": "Hello", "email": "Demo@example.test"}
DM = {"message_id": "1", "text": "Hello", "sender_id": "demo"}


def counts(db: sqlite3.Connection) -> tuple[int, ...]:
    tables = ("leads", "identities", "events", "transitions", "actions")
    return tuple(db.execute(f"SELECT count(*) FROM {table}").fetchone()[0] for table in tables)


def test_known_identity_across_restart(client: TestClient) -> None:
    path = client.app.state.database
    assert client.post(IG, json=DM).status_code == 200
    link_verified_email(path, sender_id="demo", email="demo@example.test")
    with TestClient(create_app(path)) as restarted:
        assert restarted.post(WEB, json=FORM).status_code == 200
        assert restarted.post(IG, json=DM).status_code == 200
    with closing(sqlite3.connect(path)) as db:
        assert counts(db) == (1, 2, 2, 1, 2)
        assert db.execute("SELECT status FROM leads").fetchone() == ("new",)
        assert db.execute("SELECT from_status, to_status FROM transitions").fetchone() == (None, "new")
        assert db.execute("SELECT DISTINCT kind, status FROM actions").fetchall() == [
            ("extract_facts", "pending")
        ]


def test_unrelated_and_anonymous_events_stay_distinct(client: TestClient) -> None:
    assert client.post(IG, json=DM).status_code == 200
    assert client.post(WEB, json=FORM).status_code == 200
    for key in ("2", "3", "3"):
        assert client.post(WEB, json={"submission_id": key, "message": "Hello"}).status_code == 200
    with closing(sqlite3.connect(client.app.state.database)) as db:
        assert counts(db) == (4, 2, 4, 4, 4)


def test_conflicts_do_not_merge_or_overwrite(client: TestClient) -> None:
    path = client.app.state.database
    phone = {"submission_id": "2", "message": "Hello", "phone": "+12025550123"}
    assert client.post(WEB, json=FORM).status_code == 200
    assert client.post(WEB, json=phone).status_code == 200
    assert client.post(IG, json=DM).status_code == 200
    assert client.post(WEB, json={**FORM, "message": "Changed"}).status_code == 409
    mixed = {**phone, "submission_id": "3", "email": FORM["email"]}
    assert client.post(WEB, json=mixed).status_code == 409
    with pytest.raises(IntakeConflict):
        link_verified_email(path, sender_id="demo", email=FORM["email"])
    assert client.post(WEB, json=FORM).status_code == 200
    with closing(sqlite3.connect(path)) as db:
        assert counts(db) == (3, 3, 3, 3, 3)


def test_simultaneous_retries(client: TestClient) -> None:
    path = client.app.state.database
    event = LeadInput(source="website", event_id="website:4", message="Demo")
    with ThreadPoolExecutor(max_workers=4) as pool:
        ids = list(pool.map(lambda _: ingest(path, event), range(8)))
    assert len(set(ids)) == 1
    with closing(sqlite3.connect(path)) as db:
        assert counts(db) == (1, 0, 1, 1, 1)


def test_failed_action_rolls_back_and_allows_retry(client: TestClient) -> None:
    with closing(sqlite3.connect(client.app.state.database)) as db:
        db.execute("""CREATE TRIGGER fail BEFORE INSERT ON actions
                      BEGIN SELECT * FROM missing_table; END""")
        assert client.post(WEB, json=FORM).status_code == 503
        assert counts(db) == (0, 0, 0, 0, 0)
        db.execute("DROP TRIGGER fail")
        assert client.post(WEB, json=FORM).status_code == 200
        assert counts(db) == (1, 1, 1, 1, 1)


def test_new_contact_on_matching_submission_becomes_searchable(client: TestClient) -> None:
    phone = "+12025550123"
    assert client.post(WEB, json=FORM).status_code == 200
    assert client.post(WEB, json={**FORM, "submission_id": "2", "phone": phone}).status_code == 200
    third = {"submission_id": "3", "message": "Follow up", "phone": phone}
    assert client.post(WEB, json=third).status_code == 200
    with closing(sqlite3.connect(client.app.state.database)) as db:
        assert counts(db) == (1, 2, 3, 1, 3)


def test_transient_intake_error_recovers(client, monkeypatch):
    from app import webhooks

    calls = []

    def flaky(path, event):
        calls.append(event.event_id)
        if len(calls) == 1:
            raise sqlite3.OperationalError("busy")
        return ingest(path, event)

    monkeypatch.setattr(webhooks, "ingest", flaky)
    assert client.post(WEB, json=FORM).status_code == 200
    assert calls == ["website:1", "website:1"]
    with closing(sqlite3.connect(client.app.state.database)) as db:
        assert counts(db) == (1, 1, 1, 1, 1)


def test_persistent_intake_error_masks_reconciliation_key(client, monkeypatch):
    from app import webhooks

    def fail(path, event):
        raise sqlite3.OperationalError("offline")

    monkeypatch.setattr(webhooks, "ingest", fail)
    for _ in range(2):
        assert client.post(WEB, json=FORM).status_code == 503
    path = client.app.state.database
    with closing(sqlite3.connect(path.with_name(path.name + ".failures"))) as db:
        records = db.execute("SELECT * FROM failed_intake").fetchall()
        assert len(records) == 1 and records[0][1] == 4
        assert FORM["email"] not in str(records) and "website:1" not in str(records)
