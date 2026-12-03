"""Safaricom Daraja (M-Pesa Express / STK push) client. Optional: only used when the MPESA_* settings are filled in.
Tested against the documented request/response shapes with a fake HTTP layer; verify with the Daraja SANDBOX first."""

import base64
import math
import time
from datetime import datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

import httpx

from app.core.config import settings
from app.core.errors import DomainError

BASES = {"sandbox": "https://sandbox.safaricom.co.ke", "production": "https://api.safaricom.co.ke"}


class MpesaError(DomainError):
    def __init__(self, message: str):
        super().__init__(message, 502, "mpesa_error")


def to_msisdn(phone: str) -> str:
    """'+254712345678' -> '254712345678' (Daraja wants digits only, Kenyan numbers)."""
    digits = "".join(c for c in phone if c.isdigit())
    if not (digits.startswith("254") and len(digits) == 12):
        raise DomainError("M-Pesa payments need a Kenyan (Safaricom) phone number.", 422, "invalid_mpesa_phone")
    return digits


def whole_shillings(amount: Decimal) -> int:
    return max(1, math.ceil(amount))  # Daraja only accepts whole shillings


def callback_url() -> str:
    return (
        f"{settings.mpesa_callback_base_url.rstrip('/')}{settings.api_prefix}"
        f"/payments/mpesa/callback/{settings.mpesa_callback_secret}"
    )


class MpesaClient:
    def __init__(self, http: httpx.Client | None = None):
        self.http = http or httpx.Client(timeout=20)
        self.base = BASES[settings.mpesa_env]
        self._token: str | None = None
        self._expires = 0.0

    def _access_token(self) -> str:
        if self._token and time.time() < self._expires - 30:
            return self._token
        r = self.http.get(
            f"{self.base}/oauth/v1/generate",
            params={"grant_type": "client_credentials"},
            auth=(settings.mpesa_consumer_key, settings.mpesa_consumer_secret),
        )
        if r.status_code != 200:
            raise MpesaError("Could not authenticate with M-Pesa.")
        data = r.json()
        self._token, self._expires = data["access_token"], time.time() + int(data.get("expires_in", 3599))
        return self._token

    def stk_push(self, *, amount: int, msisdn: str, reference: str, description: str = "PartyPlay") -> dict:
        timestamp = datetime.now(ZoneInfo(settings.timezone)).strftime("%Y%m%d%H%M%S")
        password = base64.b64encode(f"{settings.mpesa_shortcode}{settings.mpesa_passkey}{timestamp}".encode()).decode()
        body = {
            "BusinessShortCode": settings.mpesa_shortcode,
            "Password": password,
            "Timestamp": timestamp,
            "TransactionType": "CustomerPayBillOnline",
            "Amount": amount,
            "PartyA": msisdn,
            "PartyB": settings.mpesa_shortcode,
            "PhoneNumber": msisdn,
            "CallBackURL": callback_url(),
            "AccountReference": reference[:12],
            "TransactionDesc": description[:13],
        }
        try:
            r = self.http.post(
                f"{self.base}/mpesa/stkpush/v1/processrequest",
                json=body,
                headers={"Authorization": f"Bearer {self._access_token()}"},
            )
            data = r.json()
        except (httpx.HTTPError, ValueError):
            raise MpesaError("M-Pesa is not reachable right now. Please try again.") from None
        if r.status_code != 200 or str(data.get("ResponseCode")) != "0":
            raise MpesaError(data.get("errorMessage") or data.get("ResponseDescription") or "M-Pesa rejected the request.")  # noqa: E501
        return data


_client: MpesaClient | None = None


def get_client() -> MpesaClient:
    """Replaced by a fake in tests."""
    global _client
    if _client is None:
        _client = MpesaClient()
    return _client
