"""Transactional email for disease subscriptions: the double opt-in confirmation and the one alert we actually send — the guideline summary for this disease changed. The waiting list (an address with no disease) shares the confirm and unsubscribe links and has its own confirmation text.

Every email carries a one-click unsubscribe link, and no log line carries the subscriber's address.
"""

from __future__ import annotations

import logging

from ..config import API_PUBLIC_URL, PUBLIC_APP_URL
from ..shared.outbound_email import send_email

logger = logging.getLogger(__name__)


def _lang_param(lang: str | None) -> str:
    return f"&lang={lang}" if lang else ""


def build_confirm_url(token: str, lang: str | None = None) -> str:
    return f"{API_PUBLIC_URL}/api/subscriptions/confirm?token={token}{_lang_param(lang)}"


def build_unsubscribe_url(token: str, lang: str | None = None) -> str:
    return f"{API_PUBLIC_URL}/api/subscriptions/unsubscribe?token={token}{_lang_param(lang)}"


def build_disease_url(disease_slug: str) -> str:
    return f"{PUBLIC_APP_URL}/diseases/{disease_slug}/guidelines"


def send_confirmation_email(
    *,
    to_email: str,
    disease_name: str,
    disease_slug: str,
    confirm_token: str,
) -> bool:
    """Send double opt-in confirmation. Returns True if an email was dispatched."""
    confirm_url = build_confirm_url(confirm_token)
    unsubscribe_url = build_unsubscribe_url(confirm_token)
    subject = f"Confirm: email me when the {disease_name} summary changes"
    text = (
        f"You asked GeneGuidelines to email you when the guideline summary for {disease_name} changes. "
        f"That is the only email we will send.\n\n"
        f"Confirm (one click):\n{confirm_url}\n\n"
        f"Did not ask for this, or changed your mind? Remove your address:\n{unsubscribe_url}\n\n"
        f"— GeneQuest Foundation"
    )
    html = (
        f"<p>You asked GeneGuidelines to email you when the guideline summary for <b>{disease_name}</b> "
        f"changes. That is the only email we will send.</p>"
        f'<p><a href="{confirm_url}">Confirm</a></p>'
        f'<p>Did not ask for this, or changed your mind? <a href="{unsubscribe_url}">Remove your address</a>.</p>'
        f"<p>— GeneQuest Foundation</p>"
    )
    return send_email(to=to_email, subject=subject, text=text, html=html, purpose=f"subscription confirmation ({disease_slug})")


# The waiting-list confirmation, in the language the visitor signed up in. It says what the list is and the two messages it will bring, as the sign-up form does.
WAITING_LIST_EMAIL = {
    "pl": {
        "subject": "Potwierdź zapis na listę oczekujących GeneGuidelines",
        "lead": "Ten adres zapisano na listę oczekujących GeneGuidelines, bezpłatnej mapy dla rodziców dziecka z chorobą rzadką. Napiszemy, gdy mapa będzie gotowa, i najwyżej raz zapytamy, czego najbardziej Ci brakuje.",
        "confirm": "Potwierdź zapis (jedno kliknięcie):",
        "remove": "To nie Ty albo zmiana zdania? Usuń adres z listy:",
        "sign": "Fundacja GeneQuest",
    },
    "en": {
        "subject": "Confirm your place on the GeneGuidelines waiting list",
        "lead": "This address was put on the GeneGuidelines waiting list, a free map for parents of a child with a rare disease. We will write when the map is ready, and at most once to ask what you miss most.",
        "confirm": "Confirm (one click):",
        "remove": "Not you, or changed your mind? Remove your address from the list:",
        "sign": "GeneQuest Foundation",
    },
}


def send_waiting_list_confirmation_email(*, to_email: str, confirm_token: str, lang: str) -> bool:
    """Double opt-in for the waiting list. Returns True if an email was dispatched."""
    copy = WAITING_LIST_EMAIL["pl" if lang == "pl" else "en"]
    confirm_url = build_confirm_url(confirm_token, lang)
    unsubscribe_url = build_unsubscribe_url(confirm_token, lang)
    text = f"{copy['lead']}\n\n{copy['confirm']}\n{confirm_url}\n\n{copy['remove']}\n{unsubscribe_url}\n\n{copy['sign']}"
    html = (
        f"<p>{copy['lead']}</p>"
        f'<p>{copy["confirm"]} <a href="{confirm_url}">{confirm_url}</a></p>'
        f'<p>{copy["remove"]} <a href="{unsubscribe_url}">{unsubscribe_url}</a></p>'
        f"<p>{copy['sign']}</p>"
    )
    return send_email(to=to_email, subject=copy["subject"], text=text, html=html, purpose="waiting-list confirmation")


def send_summary_changed_email(
    *,
    to_email: str,
    disease_name: str,
    disease_slug: str,
    unsubscribe_token: str,
) -> bool:
    """Tell a confirmed subscriber the guideline summary for their disease was rewritten."""
    page_url = build_disease_url(disease_slug)
    unsubscribe_url = build_unsubscribe_url(unsubscribe_token)
    subject = f"The {disease_name} guideline summary on GeneGuidelines has changed"
    text = (
        f"The AI summary of the guidelines and literature for {disease_name} has been rewritten:\n{page_url}\n\n"
        f"It is not an official guideline and nobody formally signs it off — read it with your doctor.\n\n"
        f"Stop these emails (one click, your address is deleted):\n{unsubscribe_url}\n\n"
        f"— GeneQuest Foundation"
    )
    html = (
        f"<p>The AI summary of the guidelines and literature for <b>{disease_name}</b> has been rewritten: "
        f'<a href="{page_url}">read it on GeneGuidelines</a>.</p>'
        f"<p>It is not an official guideline and nobody formally signs it off — read it with your doctor.</p>"
        f'<p><a href="{unsubscribe_url}">Stop these emails</a> (one click, your address is deleted).</p>'
        f"<p>— GeneQuest Foundation</p>"
    )
    return send_email(to=to_email, subject=subject, text=text, html=html, purpose=f"summary changed ({disease_slug})")


def _waiting_list_page(lang: str | None, outcome: str) -> str:
    return f"{PUBLIC_APP_URL}{'/pl' if lang == 'pl' else '/'}?waitlist={outcome}"


def redirect_after_confirm(disease_slug: str | None, lang: str | None = None) -> str:
    if disease_slug is None:
        return _waiting_list_page(lang, "confirmed")
    return f"{PUBLIC_APP_URL}/diseases/{disease_slug}?alert=confirmed"


def redirect_after_unsubscribe(disease_slug: str | None, lang: str | None = None) -> str:
    if disease_slug is None:
        return _waiting_list_page(lang, "unsubscribed")
    return f"{PUBLIC_APP_URL}/diseases/{disease_slug}?alert=unsubscribed"


__all__ = [
    "build_confirm_url",
    "build_disease_url",
    "build_unsubscribe_url",
    "redirect_after_confirm",
    "redirect_after_unsubscribe",
    "send_confirmation_email",
    "send_summary_changed_email",
    "send_waiting_list_confirmation_email",
]
