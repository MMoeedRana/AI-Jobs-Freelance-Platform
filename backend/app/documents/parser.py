"""Rule-based resume parser: taxonomy-driven, explainable, and it never invents anything.

It splits the text into sections by heading, then extracts contact details, a headline, skills
(matched against the skills taxonomy and its aliases), work history, education and total years of
experience. Each value keeps its confidence and the exact line it came from, so the user can
check and correct it before anything reaches their profile.

Resume text is untrusted data. It is only pattern-matched here and is never executed or sent to a
model by this module.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date

PARSER_VERSION = "rules-1.0"

# ── Sections ───────────────────────────────────────────────────────────────────

_SECTION_WORDS: dict[str, tuple[str, ...]] = {
    "summary": (
        "summary",
        "professional summary",
        "profile",
        "professional profile",
        "about",
        "about me",
        "objective",
        "career objective",
        "personal statement",
        "career summary",
    ),
    "experience": (
        "experience",
        "work experience",
        "professional experience",
        "employment",
        "employment history",
        "work history",
        "career history",
        "relevant experience",
        "experience history",
    ),
    "education": (
        "education",
        "academic background",
        "qualifications",
        "academic qualifications",
        "education and training",
        "education training",
    ),
    "skills": (
        "skills",
        "technical skills",
        "core skills",
        "key skills",
        "competencies",
        "core competencies",
        "technologies",
        "tech stack",
        "tools",
        "tools and technologies",
        "skills and tools",
        "expertise",
    ),
    "projects": ("projects", "personal projects", "selected projects", "key projects", "portfolio"),
    "certifications": (
        "certifications",
        "certificates",
        "licenses",
        "licenses and certifications",
        "courses",
        "training",
    ),
    "languages": ("languages",),
    "other": (
        "awards",
        "honors",
        "interests",
        "hobbies",
        "references",
        "volunteering",
        "volunteer experience",
        "publications",
        "achievements",
        "activities",
    ),
}
_HEADING_LOOKUP = {w: kind for kind, words in _SECTION_WORDS.items() for w in words}


def _heading_key(line: str) -> str:
    key = line.strip().strip(":").lower().replace("&", "and")
    key = re.sub(r"[^a-z ]+", " ", key)
    return re.sub(r"\s+", " ", key).strip()


def heading_kind(line: str) -> str | None:
    stripped = line.strip()
    if not stripped or len(stripped) > 40 or stripped.startswith("- "):
        return None
    return _HEADING_LOOKUP.get(_heading_key(stripped))


# ── Dates ──────────────────────────────────────────────────────────────────────

_MONTHS = {
    m: i + 1
    for i, names in enumerate(
        [
            ("jan", "january"),
            ("feb", "february"),
            ("mar", "march"),
            ("apr", "april"),
            ("may",),
            ("jun", "june"),
            ("jul", "july"),
            ("aug", "august"),
            ("sep", "sept", "september"),
            ("oct", "october"),
            ("nov", "november"),
            ("dec", "december"),
        ]
    )
    for m in names
}
_MONTH = r"(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\.?"
_DATE = rf"(?:{_MONTH}\s*,?\s*(?:19|20)\d{{2}}|(?:0?[1-9]|1[0-2])\s*[/.]\s*(?:19|20)\d{{2}}|(?:19|20)\d{{2}})"
_OPEN = r"(?:present|current|now|today|ongoing|date)"
DATE_RANGE = re.compile(
    rf"(?P<start>{_DATE})\s*(?:-|–|—|to|until|till)\s*(?P<end>{_DATE}|{_OPEN})", re.I
)
_YEAR = re.compile(r"(19|20)\d{2}")


def parse_date(raw: str) -> tuple[int, int | None] | None:
    """Return (year, month|None) from 'Mar 2021', '03/2021' or '2021'."""
    raw = raw.strip().lower().rstrip(".")
    year = _YEAR.search(raw)
    if not year:
        return None
    y = int(year.group(0))
    m = re.match(r"([a-z]+)", raw)
    if m and m.group(1)[:4] in _MONTHS:
        return y, _MONTHS[m.group(1)[:4]]
    if m and m.group(1)[:3] in _MONTHS:
        return y, _MONTHS[m.group(1)[:3]]
    num = re.match(r"(\d{1,2})\s*[/.]", raw)
    if num:
        return y, int(num.group(1))
    return y, None


def _iso(parts: tuple[int, int | None] | None) -> str | None:
    if parts is None:
        return None
    y, m = parts
    return f"{y:04d}-{m:02d}" if m else f"{y:04d}"


# ── Skills taxonomy ────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class SkillTerm:
    skill_id: str
    name: str
    terms: tuple[str, ...]  # name, slug and aliases, lower-case


# Real words that are also skill names: only trusted inside a skills section.
_AMBIGUOUS = {"go", "swift", "rust", "spring", "express", "dart", "julia", "elm", "r", "c", "ruby"}


class SkillMatcher:
    def __init__(self, skills: list[SkillTerm]) -> None:
        self.by_term: dict[str, SkillTerm] = {}
        for skill in skills:
            for term in skill.terms:
                term = term.strip().lower()
                if term and term not in self.by_term:
                    self.by_term[term] = skill
        terms = sorted(self.by_term, key=len, reverse=True)
        body = "|".join(re.escape(t) for t in terms) or r"(?!x)x"
        # Boundaries that respect skills such as C++, C#, Node.js, .NET and CI/CD.
        self.pattern = re.compile(rf"(?<![\w+#.]){'(?:' + body + ')'}(?![\w+#])", re.I)

    def find(self, text: str) -> list[tuple[SkillTerm, str]]:
        found = []
        for match in self.pattern.finditer(text):
            raw = match.group(0)
            term = raw.lower()
            skill = self.by_term.get(term)
            if skill is None:
                continue
            if (term in _AMBIGUOUS or len(term) <= 2) and not raw[0].isupper():
                continue
            found.append((skill, raw))
        return found

    def lookup(self, text: str) -> SkillTerm | None:
        return self.by_term.get(text.strip().lower())


# ── Output ─────────────────────────────────────────────────────────────────────


@dataclass
class Section:
    kind: str
    heading: str | None
    lines: list[str]
    page: int | None
    position: int

    @property
    def content(self) -> str:
        return "\n".join(self.lines).strip()


@dataclass
class Entity:
    type: str
    value: dict
    confidence: float
    evidence: str | None = None
    section: int | None = None  # index into ParsedResume.sections
    page: int | None = None


@dataclass
class ParsedResume:
    sections: list[Section] = field(default_factory=list)
    entities: list[Entity] = field(default_factory=list)

    def of(self, kind: str) -> list[Entity]:
        return [e for e in self.entities if e.type == kind]


# ── Helpers ────────────────────────────────────────────────────────────────────

EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
PHONE = re.compile(r"(?<![\w/])\+?\(?\d[\d ().-]{6,}\d(?![\w/])")
URL = re.compile(
    r"(?:https?://|www\.)[^\s|,;<>()]+|(?:linkedin\.com/in/|github\.com/|gitlab\.com/|behance\.net/|dribbble\.com/)[^\s|,;<>()]+",
    re.I,
)
_ROLE_WORDS = re.compile(
    r"\b(engineer|developer|designer|manager|analyst|scientist|consultant|specialist|architect|"
    r"lead|director|intern|administrator|officer|coordinator|associate|assistant|writer|editor|"
    r"marketer|accountant|teacher|researcher|technician|founder|head|programmer|tester|"
    r"strategist|recruiter|product owner|freelancer|executive|representative|nurse|advisor)s?\b",
    re.I,
)
_DEGREE = re.compile(
    r"\b(ph\.?\s?d|doctor(?:ate)? of [a-z ]+|master(?:'s)?(?: of [a-z ]+)?|bachelor(?:'s)?(?: of [a-z ]+)?|"
    r"m\.?\s?sc|b\.?\s?sc|m\.?\s?eng|b\.?\s?eng|b\.?\s?tech|m\.?\s?tech|mba|bba|b\.?a|m\.?a|b\.?s|m\.?s|"
    r"associate(?: degree)?(?: of [a-z ]+)?|diploma(?: in [a-z ]+)?|a[- ]levels?|high school|"
    r"intermediate|matriculation|o[- ]levels?|gcse|hnd|certificate in [a-z ]+)\b\.?",
    re.I,
)
_INSTITUTION = re.compile(
    r"\b(university|universit[äé]t|college|institute|school|academy|polytechnic|conservatory|iit|mit)\b",
    re.I,
)
_SEPARATORS = re.compile(r"\s+(?:at|@)\s+|\s+[—–|]\s+|\s+-\s+|\s*\|\s*|,\s+")
_LOCATION = re.compile(r"^[A-Z][A-Za-z .'-]{1,40},\s*[A-Z][A-Za-z .'-]{1,40}$")
_YEARS_CLAIM = re.compile(
    r"(\d{1,2})\+?\s*(?:years|yrs)\b(?:\s+of)?(?:\s+\w+){0,3}\s+experience", re.I
)


def _is_contact_line(line: str) -> bool:
    return bool(EMAIL.search(line) or URL.search(line) or PHONE.search(line))


def _looks_like_name(line: str) -> bool:
    if len(line) > 50 or any(ch.isdigit() for ch in line) or _is_contact_line(line):
        return False
    words = line.replace(",", " ").split()
    if not 2 <= len(words) <= 4:
        return False
    if heading_kind(line) or re.search(r"resume|curriculum|vitae|\bcv\b", line, re.I):
        return False
    if _ROLE_WORDS.search(line):
        return False
    return all(re.fullmatch(r"[A-Z][A-Za-z.'-]*", w) for w in words)


def _title_case(line: str) -> str:
    return " ".join(w.capitalize() if w.isupper() and len(w) > 1 else w for w in line.split())


def _clip(text: str, limit: int) -> str:
    text = text.strip()
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def _bullet(line: str) -> bool:
    return line.startswith("- ")


# ── Parser ─────────────────────────────────────────────────────────────────────


def split_sections(pages: list[tuple[int, str]]) -> list[Section]:
    sections = [Section("header", None, [], pages[0][0] if pages else None, 0)]
    for page_no, text in pages:
        for raw in text.split("\n"):
            line = raw.strip()
            kind = heading_kind(line)
            if kind:
                sections.append(Section(kind, line.strip(":"), [], page_no, len(sections)))
                continue
            if line or sections[-1].lines:
                sections[-1].lines.append(line)
    return [s for s in sections if s.content or s.kind != "header"]


def _contact(header: Section, all_text: str, out: ParsedResume) -> None:
    source = header.content or all_text[:1500]
    idx = header.position
    emails = list(dict.fromkeys(EMAIL.findall(source) or EMAIL.findall(all_text)))
    if emails:
        out.entities.append(
            Entity("email", {"email": emails[0].lower()}, 0.99, emails[0], idx, header.page)
        )
    for match in PHONE.finditer(source):
        raw = match.group(0).strip()
        digits = re.sub(r"\D", "", raw)
        if 8 <= len(digits) <= 15 and not DATE_RANGE.search(raw):
            out.entities.append(Entity("phone", {"phone": raw}, 0.9, raw, idx, header.page))
            break
    seen: set[str] = set()
    for match in URL.finditer(all_text):
        url = match.group(0).rstrip(".")
        full = url if url.lower().startswith("http") else f"https://{url}"
        lower = full.lower()
        kind = (
            "linkedin"
            if "linkedin.com" in lower
            else "github"
            if "github.com" in lower or "gitlab.com" in lower
            else "portfolio"
        )
        if kind in seen or EMAIL.search(url):
            continue
        seen.add(kind)
        out.entities.append(
            Entity("link", {"kind": kind, "url": full[:300]}, 0.95, url, idx, header.page)
        )

    lines = [line for line in header.lines if line][:8]
    name_at = None
    for i, line in enumerate(lines[:5]):
        if _looks_like_name(line):
            name_at = i
            out.entities.append(
                Entity(
                    "name",
                    {"name": _title_case(line)},
                    0.85 if i == 0 else 0.7,
                    line,
                    idx,
                    header.page,
                )
            )
            break

    for i, line in enumerate(lines):
        if i == name_at or _is_contact_line(line) or len(line) > 90:
            continue
        if _ROLE_WORDS.search(line) and not DATE_RANGE.search(line):
            headline = re.split(r"\s+[|•·]\s+", line)[0]
            out.entities.append(
                Entity("headline", {"headline": _clip(headline, 120)}, 0.75, line, idx, header.page)
            )
            break

    for line in lines:
        for piece in re.split(r"\s*[|•·]\s*", line):
            piece = piece.strip()
            if _LOCATION.match(piece) and (name_at is None or piece != lines[name_at]):
                out.entities.append(
                    Entity("location", {"location": piece}, 0.6, line, idx, header.page)
                )
                return


def _summary(section: Section, out: ParsedResume) -> None:
    text = " ".join(line for line in section.lines if line)
    if len(text) >= 40:
        out.entities.append(
            Entity(
                "summary",
                {"summary": _clip(text, 1200)},
                0.8,
                _clip(text, 200),
                section.position,
                section.page,
            )
        )


def _skills(sections: list[Section], matcher: SkillMatcher, out: ParsedResume) -> None:
    best: dict[str, Entity] = {}
    unknown: dict[str, Entity] = {}
    for section in sections:
        in_skills = section.kind == "skills"
        if section.kind not in ("skills", "experience", "projects", "summary", "certifications"):
            continue
        for line in section.lines:
            if not line:
                continue
            for skill, raw in matcher.find(line):
                if not in_skills and (raw.lower() in _AMBIGUOUS or len(raw) <= 2):
                    continue
                base = 0.9 if in_skills else 0.65
                current = best.get(skill.skill_id)
                if current is None:
                    best[skill.skill_id] = Entity(
                        "skill",
                        {"skill_id": skill.skill_id, "name": skill.name, "mentions": 1},
                        base,
                        _clip(line, 200),
                        section.position,
                        section.page,
                    )
                else:
                    current.value["mentions"] += 1
                    current.confidence = min(0.97, max(current.confidence, base) + 0.05)
                    if in_skills and current.confidence < base:
                        current.evidence = _clip(line, 200)
            if in_skills:  # items listed but not in the taxonomy yet: suggest, at low confidence
                label, _, rest = line.partition(":") if ":" in line[:30] else ("", "", line)
                if re.search(r"language|spoken|interest|hobb", label, re.I):
                    continue  # spoken languages and hobbies are not skills
                body = rest
                for item in re.split(r"[,;|•·/]|\s{2,}|\s-\s", body.removeprefix("- ")):
                    item = item.strip(" .()")
                    words = item.split()
                    if not 2 <= len(item) <= 40 or not 1 <= len(words) <= 4:
                        continue
                    if matcher.lookup(item) or matcher.find(item) or item.lower() in unknown:
                        continue
                    if re.search(r"\d{3,}|years?|level|proficien", item, re.I):
                        continue
                    unknown[item.lower()] = Entity(
                        "skill",
                        {"skill_id": None, "name": item, "mentions": 1},
                        0.45,
                        _clip(line, 200),
                        section.position,
                        section.page,
                    )
    ordered = sorted(best.values(), key=lambda e: (-e.confidence, -e.value["mentions"]))
    out.entities.extend(ordered[:60])
    out.entities.extend(list(unknown.values())[:20])


def _split_header(header: str) -> tuple[str | None, str | None, str | None]:
    """Title, company and location from one or two header lines."""
    parts = [p.strip(" ,|") for p in header.split("\n") if p.strip(" ,|")]
    if len(parts) == 1:
        line = parts[0]
        at = re.split(r"\s+(?:at|@)\s+", line, maxsplit=1)
        if len(at) == 2:
            title, rest = at
            company, *loc = re.split(r"\s*[|,—–]\s*|\s+-\s+", rest, maxsplit=1)
            return title, company, (loc[0] if loc else None)
        parts = [p for p in _SEPARATORS.split(line) if p and p.strip()]
    title = next((p for p in parts if _ROLE_WORDS.search(p)), None)
    rest = [p for p in parts if p != title]
    company = rest[0] if rest else None
    location = rest[1] if len(rest) > 1 and _LOCATION.match(f"{rest[1]}") else None
    if location is None and len(rest) > 2 and _LOCATION.match(f"{rest[1]}, {rest[2]}"):
        location = f"{rest[1]}, {rest[2]}"
    if title is None and len(parts) >= 2:
        title, company = parts[0], parts[1]
    elif title is None and parts:
        title = parts[0]
    return title, company, location


def _experience(section: Section, out: ParsedResume) -> list[tuple[date, date]]:
    lines = section.lines
    date_rows = [i for i, line in enumerate(lines) if DATE_RANGE.search(line)]
    intervals: list[tuple[date, date]] = []
    today = date.today()
    taken_until = -1
    entries: list[tuple[int, int, int]] = []  # (header_start, date_row, body_start)
    for row in date_rows:
        start = row
        while (
            start - 1 > taken_until
            and row - (start - 1) <= 2
            and lines[start - 1]
            and not _bullet(lines[start - 1])
        ):
            start -= 1
        entries.append((start, row, row + 1))
        taken_until = row
    for n, (head_start, row, body_start) in enumerate(entries):
        body_end = entries[n + 1][0] if n + 1 < len(entries) else len(lines)
        match = DATE_RANGE.search(lines[row])
        assert match is not None
        start_parts = parse_date(match.group("start"))
        end_raw = match.group("end")
        current = bool(re.fullmatch(_OPEN, end_raw.strip(), re.I))
        end_parts = None if current else parse_date(end_raw)
        remainder = (lines[row][: match.start()] + " " + lines[row][match.end() :]).strip(
            " ,|()–—-"
        )
        header_lines = [line for line in lines[head_start:row] if line]
        if remainder:
            header_lines.append(remainder)
        title, company, location = _split_header("\n".join(header_lines))
        description = "\n".join(line for line in lines[body_start:body_end] if line).strip()
        confidence = 0.45 + (0.2 if title else 0) + (0.15 if company else 0)
        confidence += 0.1 if start_parts and (end_parts or current) else 0
        confidence = round(min(confidence, 0.95), 2)
        evidence = "\n".join([*header_lines[:2], lines[row] if not remainder else ""]).strip()
        out.entities.append(
            Entity(
                "experience",
                {
                    "title": _clip(title or "", 120) or None,
                    "company": _clip(company or "", 160) or None,
                    "location": _clip(location, 120) if location else None,
                    "start": _iso(start_parts),
                    "end": None if current else _iso(end_parts),
                    "current": current,
                    "description": _clip(description, 4000) or None,
                },
                confidence,
                _clip(evidence or lines[row], 300),
                section.position,
                section.page,
            )
        )
        if start_parts:
            s = date(start_parts[0], start_parts[1] or 1, 1)
            e = today if current else None
            if end_parts:
                e = date(end_parts[0], end_parts[1] or 12, 28)
            if e and e >= s:
                intervals.append((s, min(e, today)))
    return intervals


def _education(section: Section, out: ParsedResume) -> None:
    entries: list[list[str]] = []
    current: list[str] = []
    for line in section.lines:
        if not line:
            if current:
                entries.append(current)
                current = []
            continue
        starts_new = bool(_INSTITUTION.search(line) or _DEGREE.search(line))
        has_inst = any(_INSTITUTION.search(x) for x in current)
        has_degree = any(_DEGREE.search(x) for x in current)
        if (
            current
            and starts_new
            and ((_INSTITUTION.search(line) and has_inst) or (_DEGREE.search(line) and has_degree))
        ):
            entries.append(current)
            current = []
        current.append(line)
    if current:
        entries.append(current)

    for lines in entries[:8]:
        text = "\n".join(lines)
        institution = next(
            (
                _clip(re.split(r"\s*[|,]\s*(?=(?:19|20)\d{2})|\s+[—–-]\s+", x)[0], 160)
                for x in lines
                if _INSTITUTION.search(x)
            ),
            None,
        )
        degree_match = _DEGREE.search(text)
        degree = field_name = None
        if degree_match:
            line = next(x for x in lines if _DEGREE.search(x))
            after = line[degree_match.end() :]
            degree = degree_match.group(0).strip(" .")
            field_match = re.match(r"\s*(?:in|of|,|-|–)\s*([A-Za-z &/]{3,80})", after)
            if field_match:
                field_name = field_match.group(1).strip(" ,&")
                field_name = re.split(r"\s+(?:at|from)\s+|\s*\|", field_name)[0].strip() or None
        if not institution and not degree:
            continue
        years = [int(y.group(0)) for y in re.finditer(r"(?:19|20)\d{2}", text)]
        start_year = min(years) if len(years) >= 2 else None
        end_year = max(years) if years else None
        confidence = 0.45 + (0.2 if institution else 0) + (0.2 if degree else 0)
        confidence += 0.05 if years else 0
        out.entities.append(
            Entity(
                "education",
                {
                    "institution": institution,
                    "degree": _clip(degree, 120) if degree else None,
                    "field": _clip(field_name, 120) if field_name else None,
                    "start_year": start_year,
                    "end_year": end_year,
                },
                round(min(confidence, 0.95), 2),
                _clip(text, 300),
                section.position,
                section.page,
            )
        )


def _merge_months(intervals: list[tuple[date, date]]) -> int:
    months = set()
    for start, end in intervals:
        y, m = start.year, start.month
        while (y, m) <= (end.year, end.month):
            months.add((y, m))
            y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return len(months)


def parse_resume(pages: list[tuple[int, str]], matcher: SkillMatcher) -> ParsedResume:
    out = ParsedResume(sections=split_sections(pages))
    all_text = "\n".join(text for _, text in pages)
    header = next(
        (s for s in out.sections if s.kind == "header"), Section("header", None, [], None, 0)
    )
    _contact(header, all_text, out)
    intervals: list[tuple[date, date]] = []
    for section in out.sections:
        if section.kind == "summary":
            _summary(section, out)
        elif section.kind == "experience":
            intervals += _experience(section, out)
        elif section.kind == "education":
            _education(section, out)
    _skills(out.sections, matcher, out)

    months = _merge_months(intervals)
    if months >= 3:
        years = (months // 6) / 2  # rounded down to the half year: never inflate
        out.entities.append(
            Entity(
                "years_experience",
                {"years": years, "basis": "dates"},
                0.8,
                f"{len(intervals)} dated roles, overlaps counted once",
            )
        )
    else:
        claim = _YEARS_CLAIM.search(all_text)
        if claim:
            out.entities.append(
                Entity(
                    "years_experience",
                    {"years": float(claim.group(1)), "basis": "stated"},
                    0.6,
                    _clip(claim.group(0), 200),
                )
            )
    return out
