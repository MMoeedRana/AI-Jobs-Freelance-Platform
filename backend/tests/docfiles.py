"""Build real test documents in memory: a text PDF, a scanned (image-only) PDF, DOCX and PNG."""

from __future__ import annotations

import io
import shutil
from pathlib import Path

FONT_CANDIDATES = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
    "/Library/Fonts/Arial.ttf",
]

RESUME_LINES = [
    "Amina Khan",
    "Senior Frontend Engineer",
    "Lahore, Pakistan | amina.khan@example.com | +92 300 1234567",
    "linkedin.com/in/aminakhan",
    "",
    "SUMMARY",
    "Frontend engineer focused on accessible, fast interfaces built with React and TypeScript.",
    "",
    "EXPERIENCE",
    "Senior Frontend Engineer at Nimbus Labs",
    "Jan 2021 - Present",
    "- Led the migration to Next.js and TypeScript.",
    "Frontend Developer at Brightside Studio",
    "Mar 2018 - Dec 2020",
    "- Built React and Redux apps for retail clients.",
    "",
    "EDUCATION",
    "BSc in Computer Science",
    "University of the Punjab, 2014 - 2018",
    "",
    "SKILLS",
    "JavaScript, TypeScript, React, Next.js, Node.js, GraphQL, Figma",
]


def _escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def text_pdf(lines: list[str] = RESUME_LINES, extra_catalog: str = "") -> bytes:
    """A minimal, valid PDF with a real text layer (Helvetica), written by hand."""
    ops = ["BT", "/F1 11 Tf", "14 TL", "50 790 Td"]
    for line in lines:
        ops.append(f"({_escape(line)}) Tj T*")
    ops.append("ET")
    stream = "\n".join(ops).encode("latin-1")
    objects = [
        f"<< /Type /Catalog /Pages 2 0 R {extra_catalog}>>".encode(),
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] "
        b"/Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream",
    ]
    out = io.BytesIO()
    out.write(b"%PDF-1.4\n")
    offsets = []
    for i, body in enumerate(objects, start=1):
        offsets.append(out.tell())
        out.write(f"{i} 0 obj\n".encode() + body + b"\nendobj\n")
    xref = out.tell()
    out.write(f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode())
    for off in offsets:
        out.write(f"{off:010d} 00000 n \n".encode())
    out.write(
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    )
    return out.getvalue()


def font_path() -> str | None:
    return next((f for f in FONT_CANDIDATES if Path(f).exists()), None)


def ocr_available() -> bool:
    return shutil.which("tesseract") is not None and font_path() is not None


def page_image(lines: list[str] = RESUME_LINES, rotate: float = 0.0):
    """Render the lines like a 200-dpi scan (A4), optionally slightly skewed."""
    from PIL import Image, ImageDraw, ImageFont

    img = Image.new("L", (1654, 2339), 255)
    draw = ImageDraw.Draw(img)
    font = ImageFont.truetype(font_path(), 34)
    y = 120
    for line in lines:
        draw.text((120, y), line, fill=0, font=font)
        y += 52
    if rotate:
        img = img.rotate(rotate, expand=False, fillcolor=255)
    return img


def scanned_pdf(lines: list[str] = RESUME_LINES, rotate: float = 0.0) -> bytes:
    out = io.BytesIO()
    page_image(lines, rotate).save(out, format="PDF", resolution=200)
    return out.getvalue()


def png(lines: list[str] = RESUME_LINES) -> bytes:
    out = io.BytesIO()
    page_image(lines).save(out, format="PNG")
    return out.getvalue()


def docx_file(lines: list[str] = RESUME_LINES, macro: bool = False) -> bytes:
    import zipfile

    import docx

    document = docx.Document()
    for line in lines:
        document.add_paragraph(line)
    out = io.BytesIO()
    document.save(out)
    if not macro:
        return out.getvalue()
    # Re-pack with a vbaProject.bin part, as a macro-enabled file renamed to .docx would have.
    src = zipfile.ZipFile(io.BytesIO(out.getvalue()))
    packed = io.BytesIO()
    with zipfile.ZipFile(packed, "w", zipfile.ZIP_DEFLATED) as dst:
        for item in src.infolist():
            dst.writestr(item, src.read(item))
        dst.writestr("word/vbaProject.bin", b"\xd0\xcf\x11\xe0fake-macro")
    return packed.getvalue()
