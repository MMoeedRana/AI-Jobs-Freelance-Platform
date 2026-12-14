"""Turn heterogeneous source records into one shape. Pure functions, unit tested."""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation

from bs4 import BeautifulSoup

MAX_DESCRIPTION = 20_000


@dataclass
class NormalizedJob:
    external_id: str
    url: str
    title: str
    company_name: str
    description: str
    workplace: str = "remote"
    location: str | None = None
    employment_type: str | None = None
    seniority: str | None = None
    category: str | None = None
    tags: list[str] = field(default_factory=list)
    salary_min: Decimal | None = None
    salary_max: Decimal | None = None
    currency: str | None = None
    pay_period: str | None = None
    posted_at: datetime | None = None

    def content_hash(self) -> str:
        parts = [
            self.title,
            self.company_name,
            self.description,
            self.location or "",
            self.workplace,
            str(self.salary_min),
            str(self.salary_max),
            ",".join(sorted(self.tags)),
        ]
        return hashlib.sha256("\x1f".join(parts).encode()).hexdigest()


class InvalidItem(ValueError):
    """A record that cannot be normalised; counted, never stored."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


_WS = re.compile(r"[ \t\r\f\v]+")
_BLANKS = re.compile(r"\n{3,}")


def html_to_text(html: str | None) -> str:
    """Strip markup completely (scripts, styles, attributes). The result is plain text."""
    if not html:
        return ""
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(["script", "style", "noscript", "iframe", "object", "embed", "svg"]):
        tag.decompose()
    for br in soup.find_all("br"):
        br.replace_with("\n")
    for block in soup.find_all(["p", "div", "li", "h1", "h2", "h3", "h4", "h5", "h6", "tr"]):
        if block.name == "li":
            block.insert(0, "• ")
        block.append("\n")
    text = soup.get_text()
    lines = [_WS.sub(" ", line).strip() for line in text.splitlines()]
    text = _BLANKS.sub("\n\n", "\n".join(lines)).strip()
    return text[:MAX_DESCRIPTION]


def clean_line(value: object, limit: int) -> str:
    text = html_to_text(str(value)) if value is not None else ""
    return _WS.sub(" ", text.replace("\n", " ")).strip()[:limit]


_SENIORITY = (
    (re.compile(r"\b(intern|internship|trainee)\b", re.I), "intern"),
    (re.compile(r"\b(junior|jr\.?|graduate|entry[- ]level)\b", re.I), "junior"),
    (re.compile(r"\b(director|vp|vice president|chief|head of)\b", re.I), "executive"),
    (re.compile(r"\b(lead|principal|staff|architect)\b", re.I), "lead"),
    (re.compile(r"\b(senior|sr\.?)\b", re.I), "senior"),
    (re.compile(r"\b(mid[- ]level|intermediate)\b", re.I), "mid"),
)


def infer_seniority(title: str) -> str | None:
    """From the title only. Unknown stays unknown — we don't guess a level."""
    for pattern, level in _SENIORITY:
        if pattern.search(title):
            return level
    return None


_EMPLOYMENT = (
    (re.compile(r"intern", re.I), "internship"),
    (re.compile(r"part[\s_-]?time|teilzeit", re.I), "part_time"),
    (re.compile(r"contract|freelance|contractor", re.I), "contract"),
    (re.compile(r"temporary|temp\b", re.I), "temporary"),
    (re.compile(r"full[\s_-]?time|vollzeit|permanent", re.I), "full_time"),
)


def infer_employment(values: list[str] | str | None) -> str | None:
    text = " ".join(values) if isinstance(values, list) else (values or "")
    for pattern, kind in _EMPLOYMENT:
        if pattern.search(text):
            return kind
    return None


_CURRENCY = {
    "$": "USD",
    "usd": "USD",
    "€": "EUR",
    "eur": "EUR",
    "£": "GBP",
    "gbp": "GBP",
    "pkr": "PKR",
    "rs": "PKR",
    "cad": "CAD",
    "aed": "AED",
}
_AMOUNT = re.compile(r"(\d{1,3}(?:[,.\s]\d{3})+|\d+(?:\.\d+)?)\s*(k)?", re.I)


def _amount(raw: str, k: str | None) -> Decimal | None:
    digits = re.sub(r"[,\s]", "", raw)
    if digits.count(".") == 1 and len(digits.split(".")[1]) == 3:
        digits = digits.replace(".", "")  # 50.000 (European thousands)
    try:
        value = Decimal(digits)
    except InvalidOperation:
        return None
    return value * 1000 if k else value


def parse_salary(text: str | None) -> tuple[Decimal | None, Decimal | None, str | None, str | None]:
    """Best effort: '$40k - $60k', '40,000-60,000 USD per year', '€25/hour'. Unclear → Nones."""
    if not text or not text.strip():
        return None, None, None, None
    low = text.lower()
    currency = next((code for sym, code in _CURRENCY.items() if sym in low), None)
    amounts = [a for a in (_amount(m.group(1), m.group(2)) for m in _AMOUNT.finditer(low)) if a]
    amounts = [a for a in amounts if a >= 5][:2]
    if not amounts or currency is None:
        return None, None, None, None
    if re.search(r"/\s*h|hour|hr\b", low):
        period = "hour"
    elif re.search(r"month|/\s*mo\b|monthly", low):
        period = "month"
    else:
        period = "year"
    lo, hi = (amounts[0], amounts[-1]) if len(amounts) == 2 else (amounts[0], None)
    if hi is not None and lo > hi:
        lo, hi = hi, lo
    if any(a > Decimal("9999999999") for a in (lo, hi) if a is not None):
        return None, None, None, None
    return lo, hi, currency, period


def parse_datetime(value: object) -> datetime | None:
    if value is None or value == "":
        return None
    try:
        if isinstance(value, int | float):
            return datetime.fromtimestamp(float(value), UTC)
        text = str(value).strip().replace("Z", "+00:00")
        parsed = datetime.fromisoformat(text)
        return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)
    except (ValueError, OverflowError, OSError):
        return None


_COMPANY_NOISE = re.compile(
    r"\b(inc|llc|ltd|limited|gmbh|pvt|private|co|corp|corporation|company|plc|ag|sa)\b\.?", re.I
)


def company_key(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", _COMPANY_NOISE.sub("", name.lower()))


def safe_url(url: object) -> str | None:
    text = str(url or "").strip()
    if not text.startswith("https://") or len(text) > 600 or any(c.isspace() for c in text):
        return None
    return text
