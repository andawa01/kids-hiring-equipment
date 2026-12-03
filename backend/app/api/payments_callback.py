import hmac
import logging

from fastapi import APIRouter, Request

from app.api.deps import DbDep
from app.core.config import settings
from app.core.errors import NotFound
from app.services import payments

router = APIRouter(prefix="/payments", tags=["payments"])
log = logging.getLogger("partyplay.payments")


@router.post("/mpesa/callback/{secret}", include_in_schema=False)
async def mpesa_callback(secret: str, request: Request, db: DbDep):
    """Called by Safaricom. The secret in the URL keeps strangers out; the answer is always 'accepted' so Safaricom stops retrying."""
    if not settings.mpesa_callback_secret or not hmac.compare_digest(secret, settings.mpesa_callback_secret):
        raise NotFound()
    try:
        result = payments.handle_mpesa_callback(db, await request.json())
        log.info("mpesa callback: %s", result)
    except Exception:
        db.rollback()
        log.exception("mpesa callback failed")  # logged; Safaricom still gets 200 so we investigate instead of looping
    return {"ResultCode": 0, "ResultDesc": "Accepted"}


@router.get("/mpesa/status", tags=["payments"], summary="Is online M-Pesa switched on?")
def mpesa_status():
    return {"enabled": settings.mpesa_enabled}
