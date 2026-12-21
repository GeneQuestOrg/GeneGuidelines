"""Domain models for disease alert subscriptions."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

SubscriptionStatus = Literal["pending", "confirmed", "unsubscribed"]


@dataclass(frozen=True, slots=True)
class AlertPrefs:
    guidelines: bool = True
    trials: bool = True
    therapies: bool = False
    doctors: bool = True
    # Separate, opt-in consent: "you may contact me to help test GeneGuidelines / about the community". Never implied by subscribing to a disease.
    community: bool = False


@dataclass(frozen=True, slots=True)
class DiseaseAlertSubscription:
    id: str
    # None: a waiting-list sign-up, which belongs to no disease and so can never receive a disease alert.
    disease_slug: str | None
    email: str
    confirm_token: str
    status: SubscriptionStatus
    prefs: AlertPrefs
    radius_km: int | None
    created_at: str
    confirmed_at: str | None
    unsubscribed_at: str | None
    # SHA-256 of a random reference the subscribing browser keeps, so that browser can ask for its own status without anyone being able to look up an arbitrary email address.
    client_ref_hash: str | None = None


__all__ = [
    "AlertPrefs",
    "DiseaseAlertSubscription",
    "SubscriptionStatus",
]
