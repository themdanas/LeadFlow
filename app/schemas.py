from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, StringConstraints


Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
EventId = Annotated[str, StringConstraints(min_length=1, pattern=r"^\S+$")]


class InstagramPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    message_id: EventId
    text: Text
    sender_id: Text | None = None


class WebsitePayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    submission_id: EventId
    message: Text
    email: Text | None = None
    phone: Text | None = None


class LeadInput(BaseModel):
    source: Literal["instagram", "website"]
    event_id: EventId
    message: Text
    instagram_sender_id: Text | None = None
    email: Text | None = None
    phone: Text | None = None
