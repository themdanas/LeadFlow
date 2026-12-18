from app.schemas import InstagramPayload, LeadInput, WebsitePayload


def normalize_instagram(payload: InstagramPayload) -> LeadInput:
    return LeadInput(
        source="instagram",
        event_id=f"instagram:{payload.message_id}",
        message=payload.text,
        instagram_sender_id=payload.sender_id,
    )


def normalize_website(payload: WebsitePayload) -> LeadInput:
    return LeadInput(
        source="website",
        event_id=f"website:{payload.submission_id}",
        message=payload.message,
        email=payload.email,
        phone=payload.phone,
    )
