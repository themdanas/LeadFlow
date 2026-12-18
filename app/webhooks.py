from fastapi import APIRouter

from app.normalizers import normalize_instagram, normalize_website
from app.schemas import InstagramPayload, LeadInput, WebsitePayload


router = APIRouter(prefix="/webhooks")


@router.post("/instagram")
def instagram_webhook(payload: InstagramPayload) -> LeadInput:
    return normalize_instagram(payload)


@router.post("/website")
def website_webhook(payload: WebsitePayload) -> LeadInput:
    return normalize_website(payload)
