"""Public website contact form (sales, support and data-protection
requests). Stored in MongoDB; optionally emailed via SMTP."""

import asyncio
import logging
import smtplib
import uuid
from datetime import datetime, timezone
from email.message import EmailMessage

from fastapi import APIRouter, Request

from app.api.deps import db_from, redis_from
from app.core.config import get_settings
from app.core.guards import ApiError, client_ip, origin_allowed
from app.core.rate_limit import parse_rule, rate_limit
from app.schemas.requests import ContactIn

log = logging.getLogger("evalix.contact")
settings = get_settings()
router = APIRouter(prefix="/contact", tags=["contact"])

TOPIC_LABELS = {
    "demo": "Product demo",
    "pricing": "Pricing",
    "support": "Support",
    "data_request": "Data access / deletion request",
    "other": "Other",
}


def _send_notification(doc: dict) -> None:
    safe_name = str(doc.get("name") or "").replace("\r", " ").replace("\n", " ").strip()
    safe_email = str(doc.get("email") or "").replace("\r", "").replace("\n", "").strip()
    msg = EmailMessage()
    msg["Subject"] = f"[EvalixAI] {TOPIC_LABELS[doc['topic']]} — {safe_name}"
    msg["From"] = settings.smtp_from or settings.smtp_user
    msg["To"] = settings.contact_notify_to
    msg["Reply-To"] = safe_email
    msg.set_content(
        f"Name: {safe_name}\nEmail: {safe_email}\nCompany: {doc.get('company') or '-'}\n"
        f"Topic: {TOPIC_LABELS[doc['topic']]}\nReference: {doc['id']}\n\n{doc['message']}\n"
    )
    with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=15) as smtp:
        smtp.starttls()
        if settings.smtp_user:
            smtp.login(settings.smtp_user, settings.smtp_password)
        smtp.send_message(msg)


@router.post("", status_code=201)
async def submit_contact(body: ContactIn, request: Request):
    if not origin_allowed(request):
        raise ApiError(403, "Cross-origin request rejected")

    limit, window = parse_rule(settings.rate_contact)
    ok, _, retry_after = await rate_limit(
        redis_from(request), f"contact:{client_ip(request)}", limit, window
    )
    if not ok:
        raise ApiError(
            429,
            "Too many messages from your network. Please try again later.",
            retryAfter=retry_after,
        )

    reference = uuid.uuid4().hex[:10]
    # Honeypot tripped: pretend success so bots learn nothing.
    if body.website:
        return {"ok": True, "reference": reference}

    db = db_from(request)
    if db is None:
        raise ApiError(503, "We couldn't send your message right now. Please email us instead.")

    doc = {
        "id": reference,
        "name": body.name,
        "email": body.email,
        "company": body.company or None,
        "topic": body.topic,
        "message": body.message,
        "status": "NEW",
        "created_at": datetime.now(timezone.utc),
    }
    await db.contact_requests.insert_one(doc)
    # Never log message bodies or email addresses — reference + topic only.
    log.info("contact request %s (%s)", reference, body.topic)

    if settings.smtp_host and settings.contact_notify_to:
        try:
            await asyncio.to_thread(_send_notification, doc)
        except Exception as exc:  # stored already — email is best-effort
            log.warning("contact notification email failed for %s: %s", reference, type(exc).__name__)

    return {"ok": True, "reference": reference}
