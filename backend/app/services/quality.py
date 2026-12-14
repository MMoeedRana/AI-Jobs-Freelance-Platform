"""Deterministic (non-AI) posting quality & safety checks.

Blocking flags route a listing to human moderation (pending_review) instead of publishing.
Advisory flags are shown to the poster so they can improve the listing.
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass
from decimal import Decimal

_PAYMENT_SCAM = re.compile(
    r"\b(western\s+union|money\s*gram|gift\s*cards?|wire\s+(the\s+)?(money|funds)|"
    r"(registration|training|application|joining|security)\s+(fee|deposit)|"
    r"pay\s+(an?\s+)?(upfront|advance)|send\s+(us\s+)?(bitcoin|btc|usdt|crypto))\b",
    re.IGNORECASE,
)
_OFF_PLATFORM = re.compile(r"\b(telegram|whats\s?app|signal\s+app|wechat)\b", re.IGNORECASE)
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
_PHONE = re.compile(r"(?:\+?\d[\s-]?){9,}")
_TOO_GOOD = re.compile(
    r"\b(earn|make)\s+\$?\d[\d,]*\s*(k|,000)?\s*(per|a|/)\s*(day|week)\b|no\s+experience\s+needed.*\$",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class Flag:
    code: str
    severity: str  # "block" | "warn"
    message: str


def check_listing(
    *,
    title: str,
    description: str,
    pay_min: Decimal | None,
    pay_max: Decimal | None,
    pay_required: bool = True,
) -> list[dict]:
    flags: list[Flag] = []
    text = f"{title}\n{description}"

    if _PAYMENT_SCAM.search(text):
        flags.append(
            Flag(
                "payment_request",
                "block",
                "Mentions fees or unusual payment methods for candidates.",
            )
        )
    if _OFF_PLATFORM.search(text):
        flags.append(
            Flag("off_platform_contact", "block", "Asks people to move to an external chat app.")
        )
    if _TOO_GOOD.search(text):
        flags.append(
            Flag("unrealistic_pay_claim", "block", "Contains unrealistic earnings claims.")
        )
    if _EMAIL.search(description) or _PHONE.search(description):
        flags.append(
            Flag(
                "contact_details",
                "warn",
                "Contact details in the description — candidates can message you on-platform.",
            )
        )
    if len(description.strip()) < 200:
        flags.append(
            Flag(
                "short_description",
                "warn",
                "Short descriptions get fewer, less relevant applicants.",
            )
        )
    if pay_required and pay_min is None and pay_max is None:
        flags.append(Flag("missing_pay", "warn", "Listings with a pay range build more trust."))
    if pay_min and pay_max and pay_min > 0 and pay_max / pay_min > 4:
        flags.append(Flag("wide_pay_range", "warn", "The pay range is very wide."))
    letters = [c for c in title if c.isalpha()]
    if len(letters) > 8 and sum(c.isupper() for c in letters) / len(letters) > 0.7:
        flags.append(Flag("shouting_title", "warn", "Avoid writing the title in capitals."))
    return [asdict(f) for f in flags]


def has_blocking(flags: list[dict]) -> bool:
    return any(f.get("severity") == "block" for f in flags)
