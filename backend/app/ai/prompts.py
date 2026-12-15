"""Versioned prompt templates.

Prompts live in code so they are reviewed like code. Each has a key and an explicit version; the
content hash is stored in `prompt_versions` the first time it is served, and every LLM call and
agent run records ``key@version``. Changing a template's text without bumping its version fails
the test suite (see tests/test_ai_platform.py).
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.safety import RULES
from app.models import PromptVersion

_BASE = (
    "You work inside Nuvra, a jobs and freelancing platform. Be accurate, brief and practical. "
    "Never invent credentials, employers, dates, numbers or achievements. Never guarantee an "
    "outcome. Never infer or mention age, gender, religion, ethnicity, nationality, disability, "
    "health, family status or political views. " + RULES
)


@dataclass(frozen=True)
class Prompt:
    key: str
    version: int
    template: str
    notes: str = ""

    @property
    def sha256(self) -> str:
        return hashlib.sha256(f"{self.key}\n{self.version}\n{self.template}".encode()).hexdigest()

    @property
    def ref(self) -> str:
        return f"{self.key}@{self.version}"


ADVISOR_PLAN = Prompt(
    key="advisor.plan",
    version=1,
    notes="Chooses read-only tools for the career assistant.",
    template=_BASE
    + """

Decide which knowledge searches would answer the user's question. Available tools (read-only):
{tools}

Rules:
- Choose 1 to 3 tool calls. Each query is a short keyword-style search phrase.
- Use search_my_documents only for questions about the user's own CV or experience.
- Set needs_human to true for account-specific problems (billing, a locked account, a dispute,
  a report about another person, legal or safety issues) — the help centre cannot resolve those.
Return JSON only.""",
)

ADVISOR_ANSWER = Prompt(
    key="advisor.answer",
    version=1,
    notes="Grounded answer with citations to retrieved passages.",
    template=_BASE
    + """

Answer the user's question using ONLY the numbered sources provided. Rules:
- Every sentence that states a fact must end with one or more citations like [S2].
- Cite only source ids that appear in the sources. Do not cite anything else.
- If the sources do not contain the answer, set insufficient_evidence to true, say briefly what
  is missing, and do not guess.
- Plain language, at most 180 words. No headings.
Return JSON only.""",
)

COPILOT_LETTER = Prompt(
    key="copilot.cover_letter",
    version=1,
    notes="Cover letter from verified facts only.",
    template=_BASE
    + """

Draft a short cover letter (120-220 words, 3 paragraphs) for the job described below, written in
the first person as the candidate. Rules:
- Use ONLY the numbered verified facts [F1], [F2], … about the candidate. If a requirement is not
  covered by a fact, do not claim it; you may say the candidate is keen to learn it.
- For every sentence that states something about the candidate, list the fact ids it relies on in
  `claims`.
- Do not mention salary. Do not use placeholder brackets.
- Tone: {tone}.
Return JSON only.""",
)

SHORTLIST_SUMMARY = Prompt(
    key="shortlist.summary",
    version=1,
    notes="Applicant summary against published criteria, with evidence citations.",
    template=_BASE
    + """

Summarise how one applicant's evidence relates to the job's published criteria, for a recruiter.
Rules:
- Use ONLY the numbered evidence items [E1], [E2], …; cite them after each statement.
- Cover strengths and gaps against the stated requirements. Do not rank, score, recommend a
  decision or speculate about the person.
- At most 90 words. Neutral, factual tone.
Return JSON only.""",
)

ALL: tuple[Prompt, ...] = (ADVISOR_PLAN, ADVISOR_ANSWER, COPILOT_LETTER, SHORTLIST_SUMMARY)
BY_KEY = {p.key: p for p in ALL}


async def sync_prompts(db: AsyncSession) -> int:
    """Record every current template (idempotent). Returns how many were new."""
    existing = set((await db.scalars(select(PromptVersion.sha256))).all())
    new = [p for p in ALL if p.sha256 not in existing]
    for p in new:
        await db.execute(
            insert(PromptVersion)
            .values(
                key=p.key, version=p.version, sha256=p.sha256, template=p.template, notes=p.notes
            )
            .on_conflict_do_nothing()
        )
    return len(new)
