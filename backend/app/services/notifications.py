"""Email notifications. If SMTP is not configured the email is only logged,
so the system works fine in development and before email is set up."""

import logging
import smtplib
from email.message import EmailMessage

from app.core.config import settings

log = logging.getLogger("partyplay.email")


def send_email(to: str | None, subject: str, body: str) -> None:
    if not to:
        return
    if not settings.smtp_host:
        log.info("EMAIL (not sent, SMTP not configured) to=%s subject=%s\n%s", to, subject, body)
        return
    msg = EmailMessage()
    msg["From"], msg["To"], msg["Subject"] = settings.smtp_from, to, subject
    msg.set_content(body)
    try:
        with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=15) as smtp:
            smtp.starttls()
            if settings.smtp_user:
                smtp.login(settings.smtp_user, settings.smtp_password)
            smtp.send_message(msg)
    except Exception:  # never let an email problem break a booking
        log.exception("Could not send email to %s", to)


def snapshot(booking) -> dict:
    """Plain data copy, safe to use after the database session is closed."""
    return {
        "reference": booking.reference,
        "status": booking.status.value,
        "customer_name": booking.contact_name or booking.customer.full_name,
        "customer_phone": booking.customer.phone,
        "customer_email": booking.contact_email or booking.customer.email,
        "start_date": booking.start_date.isoformat(),
        "end_date": booking.end_date.isoformat(),
        "total": f"KES {booking.total_amount:,.2f}",
        "items": [f"{i.quantity} x {i.name}" for i in booking.items],
        "admin_note": booking.admin_note,
        "hold_expires_at": booking.hold_expires_at.isoformat() if booking.hold_expires_at else None,
    }


def _summary(s: dict) -> str:
    return (
        f"Reference: {s['reference']}\nDates: {s['start_date']} to {s['end_date']}\n"
        f"Items: {', '.join(s['items'])}\nTotal: {s['total']}"
    )


def notify_owner_new_request(s: dict, owner_email: str) -> None:
    send_email(
        owner_email,
        f"New booking request {s['reference']}",
        f"New booking request from {s['customer_name']} ({s['customer_phone']}).\n\n{_summary(s)}\n\n"
        "Open the admin dashboard to approve or reject it before the hold expires.",
    )


def notify_customer_received(s: dict) -> None:
    send_email(
        s["customer_email"],
        f"We received your request {s['reference']}",
        f"Hi {s['customer_name']},\n\nThanks for choosing PartyPlay! Your request is waiting for approval. "
        f"We will confirm shortly.\n\n{_summary(s)}",
    )


def notify_customer_decision(s: dict) -> None:
    status = s["status"]
    if status == "approved":
        subject, intro = f"Booking {s['reference']} confirmed", "Great news - your booking is confirmed."
    elif status == "rejected":
        subject, intro = f"Booking {s['reference']} could not be confirmed", "Sorry, we could not confirm this booking."
    elif status == "cancelled":
        subject, intro = f"Booking {s['reference']} cancelled", "Your booking has been cancelled."
    else:
        return
    note = f"\n\nNote from PartyPlay: {s['admin_note']}" if s.get("admin_note") else ""
    send_email(s["customer_email"], subject, f"Hi {s['customer_name']},\n\n{intro}{note}\n\n{_summary(s)}")


def notify_customer_expired(s: dict) -> None:
    send_email(
        s["customer_email"],
        f"Booking request {s['reference']} expired",
        f"Hi {s['customer_name']},\n\nThe hold on your booking request ran out before it was confirmed, so the "
        f"items are available again. If you still need them, please send a new request.\n\n{_summary(s)}",
    )


def notify_owner_customer_change(s: dict, what: str, owner_email: str) -> None:
    send_email(
        owner_email,
        f"Booking {s['reference']} {what} by the customer",
        f"{s['customer_name']} ({s['customer_phone']}) {what} their booking.\n\n{_summary(s)}",
    )


def notify_password_reset(email: str, link: str) -> None:
    send_email(
        email,
        "Reset your PartyPlay admin password",
        f"Someone asked to reset the password for this admin account.\n\nOpen this link within 30 minutes:\n{link}\n\n"
        "If it was not you, ignore this email: nothing changes.",
    )
