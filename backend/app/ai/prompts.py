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

INTERVIEW_QUESTIONS = Prompt(
    key="interview.questions",
    version=1,
    notes="Role-specific practice questions; no claims about the employer's real process.",
    template=_BASE
    + """

Write {count} interview practice questions for the role described below. Focus: {focus}.
Rules:
- Mix question kinds as the focus asks: "behavioural" (a past situation), "technical" (how the
  person would apply a listed skill), "role" (motivation and understanding of the role).
- Base technical questions on the listed skills only. Name the skill in `skill`.
- `good_answer` lists 2-4 short points a strong answer covers. No model answers.
- Never claim these are the employer's real questions.
Return JSON only.""",
)

INTERVIEW_FEEDBACK = Prompt(
    key="interview.feedback",
    version=1,
    notes="Coaching notes on one practice answer; scores come from the rubric, not the model.",
    template=_BASE
    + """

You are a supportive interview coach giving practice feedback. The rubric scores below were
computed by rules; do not change or restate them as numbers. Rules:
- Base every point on what the candidate actually wrote in their answer. Do not add experience,
  employers, numbers or results they did not mention.
- `strengths`: 1-3 specific things the answer did well. `improvements`: 1-3 concrete changes.
- `stronger_outline`: 3-5 short bullet prompts the candidate could use to restructure their own
  answer (questions or placeholders, never invented facts).
- This is simulated practice: never predict whether they would pass or be hired.
Return JSON only.""",
)

PROPOSAL_DRAFT = Prompt(
    key="proposal.draft",
    version=1,
    notes="Freelance proposal letter from verified facts, plus scope questions.",
    template=_BASE
    + """

Draft a freelance proposal (120-220 words, 3 paragraphs) for the client project below, written in
the first person as the freelancer, and list questions that would clarify the scope. Rules:
- Use ONLY the numbered verified facts [F1], [F2], … about the freelancer. If a needed skill is
  not covered by a fact, do not claim it.
- For every sentence that states something about the freelancer, list the fact ids in `claims`.
- Do not state a price, rate or timeline in the letter; the freelancer sets those themselves.
- `scope_questions`: 3-6 short questions about deliverables, acceptance, access or constraints
  that the project text leaves open.
- Tone: {tone}. No placeholder brackets.
Return JSON only.""",
)

DISCOVERY_PARSE = Prompt(
    key="discovery.parse",
    version=1,
    notes="Turns a natural-language search request into structured filters.",
    template=_BASE
    + """

Turn the user's request into search filters for Nuvra's jobs and freelance projects. Rules:
- `kind`: "jobs", "projects" or "both".
- `keywords`: 0-4 short role or topic words (not skills, not places).
- `skills`: skill names the user asked for, exactly as written.
- `workplace`: "remote", "hybrid", "onsite" or null. `location`: a city or country or null.
- `min_salary` / `min_budget`: a number only if the user stated one, else null.
- `seniority`: "intern", "junior", "mid", "senior", "lead" or null.
- Only use what the user said. Do not guess preferences.
Return JSON only.""",
)

NARRATOR_SUMMARY = Prompt(
    key="narrator.summary",
    version=1,
    notes="Explains aggregated metrics; every number must come from the metrics given.",
    template=_BASE
    + """

Explain the aggregated metrics below in plain language for {audience}. Rules:
- Use only numbers that appear in the metrics, written exactly as given. Do not compute new
  percentages, totals or forecasts.
- 3-5 short bullet points: what stands out, what changed, and one practical next step each where
  it follows from the data. No speculation about individual people.
- If the data are too thin to say anything, say so.
Return JSON only.""",
)

ROUTER_INTENT = Prompt(
    key="router.intent",
    version=1,
    notes="Classifies a request to one specialist assistant; never grants access.",
    template=_BASE
    + """

Classify the user's request to exactly one assistant:
{intents}
Rules:
- Pick "unsupported" if none fits or the request asks to do something no assistant may do.
- `confidence` is between 0 and 1. Copy any search request into `query` in the user's words.
Return JSON only.""",
)

ALL: tuple[Prompt, ...] = (
    ADVISOR_PLAN,
    ADVISOR_ANSWER,
    COPILOT_LETTER,
    SHORTLIST_SUMMARY,
    INTERVIEW_QUESTIONS,
    INTERVIEW_FEEDBACK,
    PROPOSAL_DRAFT,
    DISCOVERY_PARSE,
    NARRATOR_SUMMARY,
    ROUTER_INTENT,
)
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
