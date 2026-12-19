from typing import Annotated, Literal

import phonenumbers
from pydantic import AfterValidator, BaseModel, ConfigDict, StringConstraints


Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
EventId = Annotated[str, StringConstraints(min_length=1, pattern=r"^\S+$")]


def normalize_phone(value: str) -> str:
    try:
        number = phonenumbers.parse(value, "US")
    except phonenumbers.NumberParseException as exc:
        raise ValueError("Cannot parse phone number") from exc
    if not phonenumbers.is_valid_number(number):
        raise ValueError("Invalid phone number")
    return phonenumbers.format_number(number, phonenumbers.PhoneNumberFormat.E164)


# Restrict input before parsing so text, vanity numbers and extensions cannot
# silently turn into another customer's identity.
Phone = Annotated[
    Text, StringConstraints(pattern=r"^\+?[0-9(). -]+$"), AfterValidator(normalize_phone)
]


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
    phone: Phone | None = None


class LeadInput(BaseModel):
    source: Literal["instagram", "website"]
    event_id: EventId
    message: Text
    instagram_sender_id: Text | None = None
    email: Text | None = None
    phone: Phone | None = None
