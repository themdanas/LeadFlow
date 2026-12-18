import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.normalizers import normalize_instagram, normalize_website
from app.schemas import InstagramPayload, WebsitePayload


client = TestClient(app)
MESSAGE = "Could we book a consultation?"
CHANNELS = [
    ("instagram", "message_id", "text", {"sender_id": "demo-7"}),
    ("website", "submission_id", "message", {"email": "demo@example.test", "phone": "+12025550123"}),
]


@pytest.mark.parametrize("source,id_field,message_field,contact", CHANNELS)
def test_valid_webhook(source, id_field, message_field, contact):
    payload = {id_field: "e1", message_field: MESSAGE, **contact}
    response = client.post(f"/webhooks/{source}", json=payload)
    assert response.status_code == 200
    assert response.json() == {
        "source": source,
        "event_id": f"{source}:e1",
        "message": MESSAGE,
        "instagram_sender_id": contact.get("sender_id"),
        "email": contact.get("email"),
        "phone": contact.get("phone"),
    }


def test_equivalent_messages_without_contact():
    instagram = normalize_instagram(InstagramPayload(message_id="1", text=f"  {MESSAGE} "))
    website = normalize_website(WebsitePayload(submission_id="1", message=MESSAGE))
    fields = {"source", "event_id"}
    assert instagram.model_dump(exclude=fields) == website.model_dump(exclude=fields) == {
        "message": MESSAGE, "instagram_sender_id": None, "email": None, "phone": None,
    }
    assert instagram.event_id != website.event_id


@pytest.mark.parametrize("source,id_field,message_field,contact", CHANNELS)
def test_event_id_tracks_submission(source, id_field, message_field, contact):
    path = f"/webhooks/{source}"
    payload = {id_field: "event-1", message_field: MESSAGE, **contact}
    first = client.post(path, json=payload)
    replay = client.post(path, json=payload)
    other = client.post(path, json={**payload, id_field: "event-2"})
    assert first.status_code == replay.status_code == other.status_code == 200
    assert first.json()["event_id"] == replay.json()["event_id"] == f"{source}:event-1"
    assert other.json()["event_id"] == f"{source}:event-2"


@pytest.mark.parametrize("source,id_field,message_field,_contact", CHANNELS)
@pytest.mark.parametrize("invalid", ["", "  \t\n", None, 7])
def test_rejects_invalid_message(source, id_field, message_field, _contact, invalid):
    response = client.post(f"/webhooks/{source}", json={id_field: "1", message_field: invalid})
    assert response.status_code == 422


@pytest.mark.parametrize("source,id_field,message_field,_contact", CHANNELS)
@pytest.mark.parametrize("invalid_id", ["", " two ", 12, None])
def test_rejects_invalid_id(source, id_field, message_field, _contact, invalid_id):
    payload = {message_field: MESSAGE}
    if invalid_id is not None:
        payload[id_field] = invalid_id
    assert client.post(f"/webhooks/{source}", json=payload).status_code == 422


def test_rejects_unrecognized_fields():
    payload = {"submission_id": "s1", "message": MESSAGE, "score": "Hot"}
    assert client.post("/webhooks/website", json=payload).status_code == 422
