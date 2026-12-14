from __future__ import annotations

from fastapi import APIRouter, Depends, Request, status
from sqlalchemy.orm import Session

from alethical.api.problems import problem_exception
from alethical.api.rate_limit import rate_limit, trusted_client_ip
from alethical.api.schemas import ContactMessageRequest, ContactMessageResponse
from alethical.api.services.contact import (
    ContactDeliveryUnavailable,
    send_contact_message,
)
from alethical.db.session import get_db

router = APIRouter()


@router.post(
    "/contact",
    response_model=ContactMessageResponse,
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[Depends(rate_limit("contact_limiter", "contact", trusted_client_ip))],
)
def contact(
    message: ContactMessageRequest, request: Request, db: Session = Depends(get_db)
) -> ContactMessageResponse:
    try:
        send_contact_message(message, db, daily_cap=request.app.state.contact_daily_cap)
    except ContactDeliveryUnavailable as exc:
        raise problem_exception(
            503,
            "Contact Delivery Unavailable",
            "We couldn't send that message. Try again, or email ask@alethical.com directly.",
            type_slug="contact-delivery-unavailable",
        ) from exc
    return ContactMessageResponse(status="accepted")
