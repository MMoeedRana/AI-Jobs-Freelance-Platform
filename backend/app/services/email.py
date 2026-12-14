"""Transactional email behind an adapter. Phase 1 ships a console sender for local dev;
a real provider (Resend, Postmark, SES…) plugs in by implementing ``EmailSender``."""

from __future__ import annotations

import logging
from typing import Protocol

logger = logging.getLogger("nuvra.email")


class EmailSender(Protocol):
    async def send(self, to: str, subject: str, body: str) -> None: ...


class ConsoleEmailSender:
    async def send(self, to: str, subject: str, body: str) -> None:
        # Local development only: prints the link so flows can be tested without SMTP.
        logger.info("email_outbox", extra={"to": to, "subject": subject, "body": body})


def get_email_sender() -> EmailSender:
    return ConsoleEmailSender()
