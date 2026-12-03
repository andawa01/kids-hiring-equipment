from fastapi import APIRouter

from app.api import admins, auth, bookings, equipment, offers, packages, payments_callback, settings, system, transport

api_router = APIRouter()
for module in (auth, equipment, packages, offers, bookings, transport, settings, payments_callback):
    api_router.include_router(module.router) if hasattr(module, "router") else None
    if hasattr(module, "admin_router"):
        api_router.include_router(module.admin_router)
api_router.include_router(admins.router)
api_router.include_router(system.admin_router)
