"""Section-aware chunking.

Chunks never cross a section heading, so every chunk can be cited as "Article › Section" and
linked to its anchor. Inside a section, paragraphs are packed up to ``max_chars``; a paragraph
that is too long is split on sentence boundaries. Consecutive chunks of one section share a short
overlap so a fact split across the boundary is still retrievable.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

_SENT = re.compile(r"(?<=[.!?])\s+")


@dataclass(frozen=True)
class Chunk:
    section: str
    anchor: str | None
    content: str


def _pieces(text: str, max_chars: int) -> list[str]:
    out: list[str] = []
    for para in [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]:
        if len(para) <= max_chars:
            out.append(para)
            continue
        buf = ""
        for sent in _SENT.split(para):
            if buf and len(buf) + 1 + len(sent) > max_chars:
                out.append(buf)
                buf = sent
            else:
                buf = f"{buf} {sent}".strip()
            while len(buf) > max_chars:  # a single enormous "sentence"
                out.append(buf[:max_chars])
                buf = buf[max_chars:]
        if buf:
            out.append(buf)
    return out


def chunk_section(
    section: str,
    text: str,
    *,
    anchor: str | None = None,
    max_chars: int = 900,
    overlap: int = 150,
) -> list[Chunk]:
    chunks: list[Chunk] = []
    buf = ""
    for piece in _pieces(text, max_chars):
        if buf and len(buf) + 2 + len(piece) > max_chars:
            chunks.append(Chunk(section, anchor, buf))
            tail = buf[-overlap:]
            tail = tail[tail.find(" ") + 1 :] if " " in tail else tail
            buf = f"{tail} {piece}".strip() if overlap else piece
        else:
            buf = f"{buf}\n\n{piece}".strip()
    if buf:
        chunks.append(Chunk(section, anchor, buf))
    return chunks
