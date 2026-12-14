"""Opaque cursors. Clients treat them as tokens, so the server can switch strategy freely."""

from __future__ import annotations

import base64
import json

from app.core.errors import AppError


def encode_cursor(payload: dict) -> str:
    raw = json.dumps(payload, separators=(",", ":"), default=str).encode()
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def decode_cursor(cursor: str | None) -> dict:
    if not cursor:
        return {}
    try:
        pad = "=" * (-len(cursor) % 4)
        data = json.loads(base64.urlsafe_b64decode(cursor + pad))
        if not isinstance(data, dict):
            raise ValueError
        return data
    except ValueError as exc:
        raise AppError("Invalid pagination cursor.", code="invalid_cursor") from exc


def offset_from(cursor: str | None) -> int:
    off = decode_cursor(cursor).get("o", 0)
    if not isinstance(off, int) or off < 0 or off > 10_000:
        raise AppError("Invalid pagination cursor.", code="invalid_cursor")
    return off


def next_offset_cursor(offset: int, limit: int, fetched: int) -> str | None:
    return encode_cursor({"o": offset + limit}) if fetched > limit else None
