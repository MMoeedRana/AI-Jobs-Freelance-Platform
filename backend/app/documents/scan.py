"""Safety scan before any parsing (blueprint: quarantine before processing).

Two layers:
1. **Structural checks** (always): active content in PDFs (JavaScript, launch actions, embedded
   files), macros, ActiveX/OLE objects and remote templates in DOCX, zip and image decompression
   bombs, and the industry-standard EICAR test signature.
2. **ClamAV** (when ``CLAMAV_HOST`` is set): the file is streamed to clamd with INSTREAM.

A CV never needs active content, so any blocking finding quarantines the file. Quarantined files are
never parsed and never served back.
"""

from __future__ import annotations

import asyncio
import io
import re
import struct
import warnings
import zipfile
from dataclasses import dataclass, field

from app.core.config import get_settings
from app.documents.validation import DOCX, JPEG, PDF, PNG

EICAR = rb"X5O!P%@AP[4\PZX54(P^)7CC)7}$EICAR-STANDARD-ANTIVIRUS-TEST-FILE!$H+H*"
_PDF_ACTIVE = re.compile(rb"/(JavaScript|JS|Launch|EmbeddedFiles?|RichMedia)(?![A-Za-z])")
_MAX_UNZIPPED = 100 * 1024 * 1024
_MAX_RATIO = 150
_MAX_ENTRIES = 2000
_MAX_PIXELS = 60_000_000


@dataclass
class ScanResult:
    engine: str
    infected: bool = False
    findings: list[str] = field(default_factory=list)

    def block(self, finding: str) -> None:
        self.infected = True
        self.findings.append(finding)


def _scan_pdf(data: bytes, result: ScanResult) -> None:
    hits = {m.group(1).decode() for m in _PDF_ACTIVE.finditer(data)}
    for hit in sorted(hits):
        result.block(f"pdf_active_content:{hit.lower()}")
    # Object streams can hide those keywords from a byte scan, so also walk the parsed catalogue.
    try:
        from pypdf import PdfReader

        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            reader = PdfReader(io.BytesIO(data), strict=False)
            if reader.is_encrypted:
                return  # handled by extraction (asks for an unlocked copy)
            root = reader.trailer["/Root"]
            names = root.get("/Names")
            names = names.get_object() if names is not None else {}
            for key in ("/JavaScript", "/EmbeddedFiles"):
                if key in names:
                    result.block(f"pdf_catalog:{key[1:].lower()}")
            action = root.get("/OpenAction")
            action = action.get_object() if action is not None else None
            if isinstance(action, dict) and action.get("/S") in ("/JavaScript", "/Launch"):
                result.block("pdf_open_action")
            if "/AA" in root:
                result.block("pdf_additional_actions")
    except Exception:  # noqa: BLE001, S110 - unparseable PDFs fail later, in extraction
        pass
    result.findings = sorted(set(result.findings))


def _scan_docx(data: bytes, result: ScanResult) -> None:
    try:
        zf = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile:
        result.block("docx_corrupt")
        return
    with zf:
        infos = zf.infolist()
        if len(infos) > _MAX_ENTRIES:
            result.block("archive_too_many_entries")
            return
        total = sum(i.file_size for i in infos)
        packed = max(1, sum(i.compress_size for i in infos))
        if total > _MAX_UNZIPPED or total / packed > _MAX_RATIO:
            result.block("archive_bomb")
            return
        for info in infos:
            name = info.filename.lower()
            if name.endswith("vbaproject.bin"):
                result.block("docx_macros")
            elif "/activex/" in name:
                result.block("docx_activex")
            elif "/embeddings/" in name and (name.endswith(".bin") or "oleobject" in name):
                result.block("docx_ole_object")
            elif name.endswith(".rels"):
                rels = zf.read(info)
                if b'TargetMode="External"' in rels and re.search(
                    rb"relationships/(attachedTemplate|oleObject|frame|subDocument)", rels
                ):
                    result.block("docx_remote_template")
    result.findings = sorted(set(result.findings))


def _scan_image(data: bytes, result: ScanResult) -> None:
    from PIL import Image

    Image.MAX_IMAGE_PIXELS = _MAX_PIXELS
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(data)) as img:
                img.verify()
    except (Image.DecompressionBombError, Image.DecompressionBombWarning):
        result.block("image_bomb")
    except Exception:  # noqa: BLE001
        result.block("image_corrupt")


def structural_scan(data: bytes, content_type: str) -> ScanResult:
    result = ScanResult(engine="structural")
    if EICAR in data:
        result.block("eicar_test_signature")
        return result
    if content_type == PDF:
        _scan_pdf(data, result)
    elif content_type == DOCX:
        _scan_docx(data, result)
    elif content_type in (PNG, JPEG):
        _scan_image(data, result)
    return result


_CLAMD_TIMEOUT = 20.0


async def clamav_scan(data: bytes, host: str, port: int) -> str | None:
    """Return the signature name if clamd reports a hit, None when clean. Raises on transport errors."""
    async with asyncio.timeout(_CLAMD_TIMEOUT):
        return await _clamd_instream(data, host, port)


async def _clamd_instream(data: bytes, host: str, port: int) -> str | None:
    reader, writer = await asyncio.open_connection(host, port)
    try:
        writer.write(b"zINSTREAM\0")
        view = memoryview(data)
        for i in range(0, len(view), 64 * 1024):
            chunk = view[i : i + 64 * 1024]
            writer.write(struct.pack("!L", len(chunk)) + bytes(chunk))
        writer.write(struct.pack("!L", 0))
        await writer.drain()
        reply = (await reader.read(4096)).rstrip(b"\0").decode()
    finally:
        writer.close()
    if reply.endswith("FOUND"):
        return reply.split(":", 1)[-1].removesuffix("FOUND").strip() or "malware"
    if not reply.endswith("OK"):
        raise RuntimeError(f"clamd error: {reply[:80]}")
    return None


async def scan(data: bytes, content_type: str) -> ScanResult:
    result = await asyncio.to_thread(structural_scan, data, content_type)
    settings = get_settings()
    if settings.clamav_host and not result.infected:
        signature = await clamav_scan(data, settings.clamav_host, settings.clamav_port)
        result.engine = "clamav+structural"
        if signature:
            result.block(f"clamav:{signature}")
    return result
