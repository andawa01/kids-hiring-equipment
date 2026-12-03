"""Cloudinary signed uploads: the browser uploads photos straight to Cloudinary
using a signature made here, so the API secret never leaves the server."""

import hashlib
import time

from app.core.config import settings
from app.core.errors import DomainError


def sign_upload(folder: str = "partyplay") -> dict:
    if not (settings.cloudinary_cloud_name and settings.cloudinary_api_key and settings.cloudinary_api_secret):
        raise DomainError("Image uploads are not configured yet (Cloudinary keys missing).", 503, "uploads_disabled")
    timestamp = int(time.time())
    to_sign = f"folder={folder}&timestamp={timestamp}{settings.cloudinary_api_secret}"
    return {
        "cloud_name": settings.cloudinary_cloud_name,
        "api_key": settings.cloudinary_api_key,
        "timestamp": timestamp,
        "folder": folder,
        "signature": hashlib.sha1(to_sign.encode()).hexdigest(),  # noqa: S324 (Cloudinary requires SHA-1 signatures)
        "upload_url": f"https://api.cloudinary.com/v1_1/{settings.cloudinary_cloud_name}/image/upload",
    }
