"""Help centre, policy and career-guide articles: Markdown files in ``app/ai/knowledge``.

The files are the source of truth: they are reviewed like code, served to the help centre, and
indexed into the knowledge store by `sync_knowledge_base`. Folder → source type:
help → ``help``, policy → ``policy``, career → ``career_guide``.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent / "knowledge"
FOLDERS = {"help": "help", "policy": "policy", "career": "career_guide"}
SOURCE_LABELS = {
    "help": "Help centre",
    "policy": "Policies",
    "career_guide": "Career guides",
    "resume": "Your CV",
}
_FRONT = re.compile(r"^---\n(.*?)\n---\n", re.S)


def anchor(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:80]


@dataclass(frozen=True)
class Section:
    heading: str
    anchor: str
    text: str


@dataclass(frozen=True)
class Article:
    slug: str
    source_type: str
    title: str
    summary: str
    sections: tuple[Section, ...]
    checksum: str

    @property
    def uri(self) -> str:
        return f"/app/help/{self.slug}"

    @property
    def body(self) -> str:
        return "\n\n".join(f"## {s.heading}\n{s.text}" for s in self.sections)


def parse(slug: str, source_type: str, raw: str) -> Article:
    meta: dict[str, str] = {}
    m = _FRONT.match(raw)
    body = raw
    if m:
        for line in m.group(1).splitlines():
            if ":" in line:
                k, v = line.split(":", 1)
                meta[k.strip()] = v.strip()
        body = raw[m.end() :]
    sections: list[Section] = []
    heading, buf = "Overview", []
    for line in body.splitlines():
        if line.startswith("## "):
            if "".join(buf).strip():
                sections.append(Section(heading, anchor(heading), "\n".join(buf).strip()))
            heading, buf = line[3:].strip(), []
        else:
            buf.append(line)
    if "".join(buf).strip():
        sections.append(Section(heading, anchor(heading), "\n".join(buf).strip()))
    if "title" not in meta:
        raise ValueError(f"{slug}: missing title")
    return Article(
        slug=slug,
        source_type=source_type,
        title=meta["title"],
        summary=meta.get("summary", ""),
        sections=tuple(sections),
        checksum=hashlib.sha256(raw.encode()).hexdigest(),
    )


@lru_cache(maxsize=1)
def load_articles() -> tuple[Article, ...]:
    out = []
    for folder, source_type in FOLDERS.items():
        for path in sorted((ROOT / folder).glob("*.md")):
            out.append(parse(path.stem, source_type, path.read_text(encoding="utf-8")))
    slugs = [a.slug for a in out]
    if len(slugs) != len(set(slugs)):
        raise ValueError("article slugs must be unique across folders")
    return tuple(out)


def get_article(slug: str) -> Article | None:
    return next((a for a in load_articles() if a.slug == slug), None)
