from sqlite3 import OperationalError

from fastapi import APIRouter, HTTPException, Request

from app.normalizers import normalize_instagram, normalize_website
from app.schemas import InstagramPayload, LeadInput, WebsitePayload
from app.storage import IntakeConflict, ingest


router = APIRouter(prefix="/webhooks")


def _accept(request: Request, event: LeadInput) -> LeadInput:
    try:
        ingest(request.app.state.database, event)
    except IntakeConflict as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except OperationalError as exc:
        raise HTTPException(status_code=503, detail="Intake storage unavailable") from exc
    return event


@router.post("/instagram")
def instagram_webhook(payload: InstagramPayload, request: Request) -> LeadInput:
    return _accept(request, normalize_instagram(payload))


@router.post("/website")
def website_webhook(payload: WebsitePayload, request: Request) -> LeadInput:
    return _accept(request, normalize_website(payload))
