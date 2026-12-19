import json
import sqlite3
import subprocess
import sys
from contextlib import closing
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.schemas import LeadInput

WEB = "/webhooks/website"
IG = "/webhooks/instagram"
DM = {"message_id": "a", "sender_id": "demo-7", "text": "Hello"}
FORM = {"submission_id": "b", "email": "Demo@example.test", "message": "Following up"}
PHONE = "+12025550123"


def run_demo(path: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "app.link_demo", str(path)], capture_output=True, text=True
    )


def test_trusted_demo(client: TestClient) -> None:
    path = client.app.state.database
    assert run_demo(path).returncode != 0
    assert client.post(IG, json=DM).status_code == 200
    for _ in range(2):
        result = run_demo(path)
        assert result.returncode == 0, result.stderr
        assert client.post(WEB, json=FORM).status_code == 200
    extra = {**FORM, "submission_id": "c", "phone": PHONE}
    assert client.post(WEB, json=extra).status_code == 409
    with closing(sqlite3.connect(path)) as db:
        assert db.execute("SELECT count(*), count(DISTINCT lead_id) FROM events").fetchone() == (2, 1)
        assert db.execute("SELECT count(*) FROM identities").fetchone() == (2,)
        assert db.execute("SELECT count(*) FROM transitions").fetchone() == (1,)
        assert db.execute("SELECT count(*) FROM actions").fetchone() == (2,)


def test_public_claims_cannot_link_or_merge(client: TestClient) -> None:
    path = client.app.state.database
    assert client.post(IG, json={**DM, "email": FORM["email"]}).status_code == 422
    for claim in ({"sender_id": DM["sender_id"]}, {"verified": True}, {"instagram_sender_id": "demo-7"}):
        assert client.post(WEB, json={**FORM, **claim}).status_code == 422
    assert client.post(IG, json=DM).status_code == 200
    assert client.post(WEB, json={**FORM, "message": DM["text"]}).status_code == 200
    assert "different leads" in run_demo(path).stderr
    with closing(sqlite3.connect(path)) as db:
        assert db.execute("SELECT count(DISTINCT lead_id) FROM events").fetchone() == (2,)


def test_phone_matching_and_replays(client: TestClient) -> None:
    form = {"submission_id": "1", "message": "Hello"}
    for number in ("(202) 555-0123", "+1 202 555 0123", "2025550123", PHONE):
        response = client.post(WEB, json={**form, "phone": number})
        assert response.status_code == 200
        assert response.json()["phone"] == PHONE
    other = "+12025550124"
    assert client.post(WEB, json={**form, "phone": other}).status_code == 409
    for key, number in (("2", "202.555.0123"), ("3", other)):
        assert client.post(WEB, json={**form, "submission_id": key, "phone": number}).status_code == 200
    with closing(sqlite3.connect(client.app.state.database)) as db:
        rows = db.execute("SELECT lead_id, payload FROM events ORDER BY event_id").fetchall()
        assert [json.loads(p)["phone"] for _, p in rows] == [PHONE, PHONE, other]
        assert rows[0][0] == rows[1][0] != rows[2][0]
        assert dict(db.execute("SELECT value, lead_id FROM identities WHERE kind='phone'")) == {
            PHONE: rows[0][0], other: rows[2][0]
        }
        assert db.execute("SELECT count(*) FROM actions").fetchone() == (3,)


def test_explicit_country_code_overrides_us_default() -> None:
    event = LeadInput(source="website", event_id="website:uk", message="Hi", phone="+44 20 7946 0123")
    assert event.phone == "+442079460123"


def test_invalid_legacy_phone_cannot_be_overwritten_on_retry(client: TestClient) -> None:
    assert client.post(WEB, json=FORM).status_code == 200
    with closing(sqlite3.connect(client.app.state.database)) as db:
        legacy = json.loads(db.execute("SELECT payload FROM events").fetchone()[0])
        legacy["phone"] = "123"
        with db:
            db.execute("UPDATE events SET payload = ?", (json.dumps(legacy),))
        assert client.post(WEB, json={**FORM, "phone": PHONE}).status_code == 409
        assert json.loads(db.execute("SELECT payload FROM events").fetchone()[0]) == legacy


@pytest.mark.parametrize("number", [
    "", "123", "0000000000", "+999123456789", "call 2025550123", "2025550123 x4"
])
def test_invalid_phone_rejected_before_storage(client: TestClient, number: str) -> None:
    response = client.post(WEB, json={**FORM, "phone": number})
    assert response.status_code == 422
    with closing(sqlite3.connect(client.app.state.database)) as db:
        assert db.execute("SELECT count(*) FROM leads").fetchone() == (0,)
