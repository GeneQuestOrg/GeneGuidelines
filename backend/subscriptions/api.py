"""FastAPI routes for disease alert subscriptions and the waiting list (double opt-in)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import RedirectResponse

from .. import config
from ..shared.rate_limit import check_rate_limit
from .contracts import (
    ConfirmResponse,
    SubscribeRequest,
    SubscribeResponse,
    SubscriptionStatusResponse,
    WaitingListRequest,
)
from .deps import provide_subscription_service
from .email import redirect_after_confirm, redirect_after_unsubscribe
from .models import AlertPrefs
from .service import SubscriptionService

router = APIRouter(tags=["subscriptions"])


@router.post(
    "/diseases/{slug}/subscriptions",
    response_model=SubscribeResponse,
    status_code=201,
)
def subscribe_to_disease(
    slug: str,
    body: SubscribeRequest,
    service: SubscriptionService = Depends(provide_subscription_service),
) -> SubscribeResponse:
    """Request email alerts for a disease. Sends a confirmation link (double opt-in)."""
    prefs = AlertPrefs(
        guidelines=body.prefs.guidelines,
        trials=body.prefs.trials,
        therapies=body.prefs.therapies,
        doctors=body.prefs.doctors,
        community=body.community,
    )
    result = service.subscribe(
        disease_slug=slug.strip().lower(),
        email=body.email,
        prefs=prefs,
        radius_km=body.radius_km,
        client_ref=body.client_ref,
    )
    if result is None:
        raise HTTPException(status_code=404, detail="Disease not found")

    message = (
        "Check your inbox — we sent a confirmation link. "
        "No alerts until you click it."
    )
    if not result.email_sent and result.dev_confirm_url:
        message = (
            "Subscription saved. Email delivery is not configured in this environment — "
            "use the dev confirmation link below to confirm."
        )

    return SubscribeResponse(
        status="pending",
        message=message,
        dev_confirm_url=result.dev_confirm_url,
    )


@router.post("/waiting-list", response_model=SubscribeResponse, status_code=201)
def join_waiting_list(
    body: WaitingListRequest,
    request: Request,
    service: SubscriptionService = Depends(provide_subscription_service),
) -> SubscribeResponse:
    """Put an address on the waiting list. Sends a confirmation link (double opt-in); the address is all we take."""
    # Each call sends an email to an address the caller chooses, so a caller gets a few per hour.
    check_rate_limit(request, bucket="waiting-list", max_calls=5, window_sec=3600)
    result = service.join_waiting_list(email=body.email, lang=body.lang)
    if not result.email_sent and config.RESEND_API_KEY:
        # Mail is configured but this send failed: say so, and never hand the confirm link to a caller who may not own the address.
        raise HTTPException(status_code=502, detail="We could not send the confirmation email. Please try again later.")
    return SubscribeResponse(
        status="pending",
        message="Check your inbox: we sent a confirmation link.",
        dev_confirm_url=result.dev_confirm_url,
    )


@router.get(
    "/diseases/{slug}/subscriptions/status",
    response_model=SubscriptionStatusResponse,
)
def subscription_status(
    slug: str,
    ref: str = Query(..., min_length=16, max_length=128),
    service: SubscriptionService = Depends(provide_subscription_service),
) -> SubscriptionStatusResponse:
    """Pending/confirmed for the subscription this browser made (by its private reference), or null.

    It used to take ``?email=``, which let anyone check whether any address was subscribed to any disease. An email address is no longer accepted here at all.
    """
    status = service.status(disease_slug=slug.strip().lower(), client_ref=ref.strip())
    if status is None:
        return SubscriptionStatusResponse(status=None)
    return SubscriptionStatusResponse(status=status)


@router.get("/subscriptions/confirm")
def confirm_subscription(
    token: str = Query(..., min_length=16, max_length=128),
    lang: str | None = Query(None, pattern="^(pl|en)$"),
    service: SubscriptionService = Depends(provide_subscription_service),
):
    """Confirm a pending subscription via email link; redirect back to the disease page, or to the waiting-list page in the sign-up's language."""
    sub = service.confirm(token.strip())
    if sub is None:
        raise HTTPException(status_code=404, detail="Invalid or expired confirmation link")
    return RedirectResponse(url=redirect_after_confirm(sub.disease_slug, lang), status_code=302)


@router.get("/subscriptions/unsubscribe")
def unsubscribe(
    token: str = Query(..., min_length=16, max_length=128),
    lang: str | None = Query(None, pattern="^(pl|en)$"),
    service: SubscriptionService = Depends(provide_subscription_service),
):
    """One-click unsubscribe: the subscription and its address are deleted."""
    sub = service.unsubscribe(token.strip())
    if sub is None:
        raise HTTPException(status_code=404, detail="Invalid unsubscribe link")
    return RedirectResponse(url=redirect_after_unsubscribe(sub.disease_slug, lang), status_code=302)


@router.get("/subscriptions/confirm.json", response_model=ConfirmResponse)
def confirm_subscription_json(
    token: str = Query(..., min_length=16, max_length=128),
    service: SubscriptionService = Depends(provide_subscription_service),
) -> ConfirmResponse:
    """JSON confirm endpoint for tests and API clients (no redirect)."""
    sub = service.confirm(token.strip())
    if sub is None:
        raise HTTPException(status_code=404, detail="Invalid or expired confirmation link")
    return ConfirmResponse(
        disease_slug=sub.disease_slug,
        status=sub.status,
        message="Subscription confirmed.",
    )


__all__ = ["router"]
