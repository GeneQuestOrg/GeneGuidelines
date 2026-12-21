"""Pydantic contracts for the subscriptions API."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, field_validator


def _normalize_email(value: str) -> str:
    trimmed = value.strip().lower()
    if "@" not in trimmed or trimmed.startswith("@") or trimmed.endswith("@"):
        raise ValueError("Invalid email address")
    return trimmed


class AlertPrefsRequest(BaseModel):
    guidelines: bool = True
    trials: bool = True
    therapies: bool = False
    doctors: bool = True


class SubscribeRequest(BaseModel):
    email: str = Field(..., min_length=3, max_length=320)
    prefs: AlertPrefsRequest = Field(default_factory=AlertPrefsRequest)
    radius_km: int | None = Field(default=500, ge=50, le=2000)
    # Random reference the browser generated and keeps; only its hash is stored, and only it can read this subscription's status.
    client_ref: str | None = Field(default=None, min_length=16, max_length=128)
    # Separate consent to be contacted about testing GeneGuidelines / the community. Off unless the visitor ticks it.
    community: bool = False

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        return _normalize_email(value)


class WaitingListRequest(BaseModel):
    """A waiting-list sign-up: the address and the language to write in. Nothing else is read or stored."""

    email: str = Field(..., min_length=3, max_length=320)
    lang: Literal["pl", "en"] = "en"

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        return _normalize_email(value)


class SubscribeResponse(BaseModel):
    status: str
    message: str
    dev_confirm_url: str | None = None


class SubscriptionStatusResponse(BaseModel):
    status: str | None = None


class ConfirmResponse(BaseModel):
    disease_slug: str | None
    status: str
    message: str


__all__ = [
    "AlertPrefsRequest",
    "ConfirmResponse",
    "SubscribeRequest",
    "SubscribeResponse",
    "SubscriptionStatusResponse",
    "WaitingListRequest",
]
