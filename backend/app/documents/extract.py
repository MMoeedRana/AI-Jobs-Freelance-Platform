"""Text extraction with OCR only where needed.

* Text PDFs: the embedded text layer (pypdf), page by page.
* Scanned PDF pages (almost no text layer) and images: rendered at 300 dpi (pypdfium2), cleaned
  up with OpenCV (grayscale, orientation, deskew, despeckle, flat-field lighting), then read
  with Tesseract.
  Each OCR page reports a word-level mean confidence and image-quality checks.
* DOCX: paragraphs and table cells, in document order.

OpenCV is used only on the document page: quality checks and cleanup. Photos of people on a CV
are never analysed or scored.
"""

from __future__ import annotations

import io
import logging
import os
import re
import unicodedata
import warnings
from dataclasses import dataclass, field

import numpy as np

from app.documents.validation import DOCX, JPEG, PDF, PNG

logger = logging.getLogger("nuvra.documents")

# One OpenMP thread per Tesseract call. Workers already run pages in parallel, and multi-threaded
# Tesseract degrades badly when cores are busy: measured on 4 cores, one scanned page took >200 s
# under load instead of 2.6 s. Tesseract's docs recommend this setting for parallel use.
os.environ.setdefault("OMP_THREAD_LIMIT", "1")

MIN_TEXT_CHARS = 40  # below this a PDF page is treated as scanned
OCR_DPI = 300


class ExtractionError(Exception):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass
class PageText:
    page: int
    method: str  # text | ocr | docx
    text: str
    ocr_confidence: float | None = None
    quality: dict = field(default_factory=dict)
    flags: list[str] = field(default_factory=list)

    def summary(self) -> dict:
        return {
            "page": self.page,
            "method": self.method,
            "chars": len(self.text),
            "ocr_confidence": self.ocr_confidence,
            "quality": self.quality,
            "flags": self.flags,
        }


@dataclass
class Extraction:
    pages: list[PageText]

    @property
    def text(self) -> str:
        return "\n\n".join(p.text for p in self.pages if p.text).strip()

    @property
    def ocr_pages(self) -> int:
        return sum(1 for p in self.pages if p.method == "ocr")


_BULLETS = re.compile(r"^[ \t]*[•▪●◦‣∙·■□➢►▶✓✔\-–—*]+\s*", re.M)
_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def normalize(text: str) -> str:
    """Unicode-normalise (fixes ligatures such as ﬁ), unify bullets, collapse spacing."""
    text = unicodedata.normalize("NFKC", text).replace(" ", " ").replace("\r", "\n")
    text = _CONTROL.sub("", text)
    text = _BULLETS.sub("- ", text)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r" *\n *", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


# ── OpenCV preprocessing ───────────────────────────────────────────────────────


def _profile_score(ink: np.ndarray, angle: float) -> float:
    import cv2

    h, w = ink.shape
    matrix = cv2.getRotationMatrix2D((w / 2, h / 2), angle, 1.0)
    rotated = cv2.warpAffine(ink, matrix, (w, h), flags=cv2.INTER_NEAREST, borderValue=0)
    rows = rotated.sum(axis=1, dtype=np.float64)
    return float(np.square(np.diff(rows)).sum())


def estimate_skew(gray: np.ndarray, limit: float = 8.0) -> float:
    """Projection-profile deskew: text lines are sharpest when they run exactly horizontal.

    Tries angles on a downscaled ink mask (coarse 0.5° steps, then 0.1° around the best one).
    Returns the correction in degrees (counter-clockwise positive), or 0.0 for pages with too
    little text to decide.
    """
    import cv2

    h, w = gray.shape[:2]
    scale = 900 / max(h, w)
    small = cv2.resize(gray, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    _, ink = cv2.threshold(small, 0, 1, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
    if ink.sum() < 400:
        return 0.0
    coarse = np.arange(-limit, limit + 0.01, 0.5)
    best = max(coarse, key=lambda a: _profile_score(ink, float(a)))
    fine = np.arange(best - 0.5, best + 0.51, 0.1)
    best = max(fine, key=lambda a: _profile_score(ink, float(a)))
    return round(float(best), 2)


def assess_and_clean(gray: np.ndarray) -> tuple[np.ndarray, dict, list[str]]:
    """Measure quality, then straighten, despeckle and even out the lighting of a page for OCR."""
    import cv2

    h, w = gray.shape[:2]
    blur = float(cv2.Laplacian(gray, cv2.CV_64F).var())
    contrast = float(gray.std())
    flags: list[str] = []
    if min(h, w) < 900:
        flags.append("low_resolution")
    if blur < 50:
        flags.append("blurry")
    if contrast < 25:
        flags.append("low_contrast")

    angle = estimate_skew(gray)
    if abs(angle) >= 0.3:
        matrix = cv2.getRotationMatrix2D((w / 2, h / 2), angle, 1.0)
        gray = cv2.warpAffine(
            gray, matrix, (w, h), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE
        )
        flags.append("deskewed")

    if min(h, w) < 1500:  # upscale small scans: Tesseract prefers ~30px x-height
        gray = cv2.resize(gray, None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC)
    # A 3×3 median removes scanner speckle and grain in about a millisecond. (Non-local means was
    # measured too: no better OCR on our test pages, and seconds slower per page.)
    smooth = cv2.medianBlur(gray, 3)
    noise = float(cv2.absdiff(gray, smooth).mean())
    if noise > 6:
        flags.append("noisy")
    # Flat-field: divide by the estimated paper background so shadows and uneven phone lighting
    # disappear. The grayscale result goes to Tesseract, which binarises it itself; a fixed
    # adaptive threshold was measured to hurt noisy pages.
    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (25, 25))
    background = cv2.medianBlur(cv2.dilate(smooth, kernel), 21)
    clean = cv2.divide(smooth, background, scale=255)
    quality = {
        "width": int(w),
        "height": int(h),
        "sharpness": round(blur, 1),
        "contrast": round(contrast, 1),
        "skew_degrees": round(float(angle), 2),
    }
    return clean, quality, flags


def _fix_orientation(gray: np.ndarray, flags: list[str]) -> np.ndarray:
    """Rotate pages scanned sideways or upside down (Tesseract OSD), when OSD data is installed."""
    import cv2
    import pytesseract

    try:
        osd = pytesseract.image_to_osd(gray, output_type=pytesseract.Output.DICT)
    except Exception:  # noqa: BLE001 - OSD missing or too little text to decide
        return gray
    rotate = int(osd.get("rotate", 0)) % 360
    if rotate and float(osd.get("orientation_conf", 0)) >= 2.0:
        code = {
            90: cv2.ROTATE_90_CLOCKWISE,
            180: cv2.ROTATE_180,
            270: cv2.ROTATE_90_COUNTERCLOCKWISE,
        }.get(rotate)
        if code is not None:
            flags.append(f"rotated_{rotate}")
            return cv2.rotate(gray, code)
    return gray


def ocr_image(rgb_or_gray: np.ndarray, languages: str) -> tuple[str, float | None, dict, list]:
    import cv2
    import pytesseract

    gray = cv2.cvtColor(rgb_or_gray, cv2.COLOR_RGB2GRAY) if rgb_or_gray.ndim == 3 else rgb_or_gray
    flags: list[str] = []
    gray = _fix_orientation(gray, flags)
    clean, quality, quality_flags = assess_and_clean(gray)
    flags.extend(quality_flags)
    data = pytesseract.image_to_data(
        clean, lang=languages, config="--psm 3", output_type=pytesseract.Output.DICT
    )
    lines: dict[tuple[int, int, int], list[str]] = {}
    confidences: list[float] = []
    for i, word in enumerate(data["text"]):
        word = (word or "").strip()
        conf = float(data["conf"][i])
        if not word or conf < 0:
            continue
        key = (data["block_num"][i], data["par_num"][i], data["line_num"][i])
        lines.setdefault(key, []).append(word)
        confidences.append(conf)
    text_lines: list[str] = []
    previous_block = None
    for key in sorted(lines):
        if previous_block is not None and key[0] != previous_block:
            text_lines.append("")
        text_lines.append(" ".join(lines[key]))
        previous_block = key[0]
    confidence = round(sum(confidences) / len(confidences) / 100, 3) if confidences else None
    if confidence is not None and confidence < 0.6:
        flags.append("low_ocr_confidence")
    return "\n".join(text_lines), confidence, quality, flags


# ── Formats ────────────────────────────────────────────────────────────────────


def _extract_pdf(data: bytes, max_pages: int, languages: str) -> Extraction:
    import pypdfium2 as pdfium
    from pypdf import PdfReader
    from pypdf.errors import PdfReadError

    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            reader = PdfReader(io.BytesIO(data), strict=False)
            if reader.is_encrypted and not reader.decrypt(""):
                raise ExtractionError(
                    "encrypted_pdf", "This PDF is password-protected. Upload an unlocked copy."
                )
            count = len(reader.pages)
    except PdfReadError as exc:
        raise ExtractionError("corrupt_file", "We couldn't read this PDF.") from exc
    if count == 0:
        raise ExtractionError("empty_document", "This PDF has no pages.")
    if count > max_pages:
        raise ExtractionError(
            "too_many_pages", f"CVs can be at most {max_pages} pages. This one has {count}."
        )

    pages: list[PageText] = []
    rendered = None
    for index in range(count):
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                raw = reader.pages[index].extract_text() or ""
        except Exception:  # noqa: BLE001 - a broken text layer falls back to OCR
            raw = ""
        text = normalize(raw)
        if len(text) >= MIN_TEXT_CHARS:
            pages.append(PageText(page=index + 1, method="text", text=text))
            continue
        if rendered is None:
            rendered = pdfium.PdfDocument(data)
        bitmap = rendered[index].render(scale=OCR_DPI / 72, grayscale=True)
        image = np.array(bitmap.to_pil().convert("L"))
        ocr_text, confidence, quality, flags = ocr_image(image, languages)
        pages.append(
            PageText(
                page=index + 1,
                method="ocr",
                text=normalize(ocr_text),
                ocr_confidence=confidence,
                quality=quality,
                flags=flags,
            )
        )
    if rendered is not None:
        rendered.close()
    return Extraction(pages)


def _extract_image(data: bytes, languages: str) -> Extraction:
    from PIL import Image, ImageOps

    with Image.open(io.BytesIO(data)) as img:
        img = ImageOps.exif_transpose(img)  # honour camera orientation
        array = np.array(img.convert("RGB"))
    text, confidence, quality, flags = ocr_image(array, languages)
    return Extraction(
        [
            PageText(
                page=1,
                method="ocr",
                text=normalize(text),
                ocr_confidence=confidence,
                quality=quality,
                flags=flags,
            )
        ]
    )


def _extract_docx(data: bytes) -> Extraction:
    import docx
    from docx.table import Table
    from docx.text.paragraph import Paragraph

    try:
        document = docx.Document(io.BytesIO(data))
    except Exception as exc:  # noqa: BLE001
        raise ExtractionError("corrupt_file", "We couldn't read this Word document.") from exc
    parts: list[str] = []
    for block in document.element.body.iterchildren():
        tag = block.tag.rsplit("}", 1)[-1]
        if tag == "p":
            parts.append(Paragraph(block, document).text)
        elif tag == "tbl":
            for row in Table(block, document).rows:
                cells: list[str] = []
                for cell in row.cells:
                    value = cell.text.strip()
                    if value and value not in cells:  # merged cells repeat their text
                        cells.append(value)
                parts.append(" | ".join(cells))
    return Extraction([PageText(page=1, method="docx", text=normalize("\n".join(parts)))])


def extract(data: bytes, content_type: str, *, max_pages: int, languages: str) -> Extraction:
    if content_type == PDF:
        result = _extract_pdf(data, max_pages, languages)
    elif content_type == DOCX:
        result = _extract_docx(data)
    elif content_type in (PNG, JPEG):
        result = _extract_image(data, languages)
    else:
        raise ExtractionError("unsupported_file_type", "Unsupported file type.")
    if len(result.text) < 20:
        raise ExtractionError(
            "no_text_found",
            "We couldn't find readable text. Try a clearer scan or a text-based PDF.",
        )
    return result
