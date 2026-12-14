"""Upload validation: the type comes from the file's bytes, never from its name or browser header."""

from __future__ import annotations

import io
import re
import unicodedata
import zipfile
from dataclasses import dataclass

PDF = "application/pdf"
DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
PNG = "image/png"
JPEG = "image/jpeg"

ALLOWED = {PDF: "pdf", DOCX: "docx", PNG: "png", JPEG: "jpg"}


class UploadRejected(ValueError):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass(frozen=True)
class SniffedFile:
    content_type: str
    extension: str


def sniff(data: bytes) -> SniffedFile:
    """Identify PDF / DOCX / PNG / JPEG from magic bytes and container structure."""
    head = data[:1024]
    if head.lstrip(b"\x00\t\r\n ").startswith(b"%PDF-"):
        return SniffedFile(PDF, "pdf")
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return SniffedFile(PNG, "png")
    if head.startswith(b"\xff\xd8\xff"):
        return SniffedFile(JPEG, "jpg")
    if head.startswith(b"PK\x03\x04"):
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as zf:
                names = set(zf.namelist())
                if "[Content_Types].xml" in names and "word/document.xml" in names:
                    return SniffedFile(DOCX, "docx")
        except zipfile.BadZipFile:
            pass
        raise UploadRejected(
            "unsupported_file_type",
            "Only Word .docx files are supported among Office formats.",
        )
    raise UploadRejected(
        "unsupported_file_type",
        "Upload a PDF, Word (.docx), PNG or JPEG file.",
    )


_UNSAFE = re.compile(r"[^A-Za-z0-9._ ()-]+")


def clean_filename(raw: str | None, extension: str) -> str:
    """A display-safe ASCII name with the extension we detected, not the one the user sent."""
    name = unicodedata.normalize("NFKD", raw or "").encode("ascii", "ignore").decode()
    name = name.replace("\\", "/").rsplit("/", 1)[-1]
    stem = name.rsplit(".", 1)[0] if "." in name else name
    stem = _UNSAFE.sub("-", stem).strip(" .-_")[:120] or "document"
    return f"{stem}.{extension}"
