"""Interview coach: load_target → plan_questions ⏸ (assess ⏸)… → study_plan.

The candidate picks a published job or types a target role. The coach writes role-specific
practice questions (model, or a curated question bank without one) and pauses the run, waiting
for an answer (`awaiting_input`). Each answer resumes the same run at **assess**:

- the score comes from a transparent rubric computed by rules (structure, ownership, result,
  relevance, reasoning, specifics, length — depending on the question kind), so the same answer
  always gets the same score and the person can see why;
- a model may add coaching notes; notes that mention numbers the answer never contained are
  dropped, and answers with injection signals are scored by the rubric only.

When every question has an answer (or the person finishes early), **study_plan** turns the
weakest rubric areas and any missing job skills into a short plan, with career-guide passages
from the knowledge base as further reading. All feedback is labelled as simulated practice: it is
not an employer's assessment and never predicts an outcome.
"""

from __future__ import annotations

import random
import re
import uuid
from typing import Literal

from langgraph.graph import END, START, StateGraph
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.ai.agents.runtime import Runtime, ToolDenied, node
from app.ai.prompts import INTERVIEW_FEEDBACK, INTERVIEW_QUESTIONS
from app.ai.safety import clean, injection_signals, untrusted
from app.ai.tools import COMPUTE_FIT, GET_JOB, GET_PROFILE_FACTS, SEARCH_GUIDES
from app.models import Skill

WORKFLOW = "interview_coach"
MAX_ANSWERS = 12
MAX_STEPS = 4 + MAX_ANSWERS + 2  # load, plan, one assess per answer, study plan
DISCLAIMER = (
    "Simulated practice: this feedback comes from Nuvra's coach, not from any employer. "
    "It can't predict an interview outcome."
)

Kind = Literal["behavioural", "technical", "role"]

# ── Question bank (used without a model, and to top up model questions) ────────

_BEHAVIOURAL: list[tuple[str, list[str]]] = [
    (
        "Tell me about a time you had to deliver something under a tight deadline. "
        "What did you do?",
        ["What was at stake", "What you did yourself", "The result", "What you'd repeat"],
    ),
    (
        "Describe a disagreement with a teammate or client. How did you handle it?",
        ["The situation, briefly", "How you listened and responded", "How it was resolved"],
    ),
    (
        "Tell me about a mistake you made at work and what you learned from it.",
        ["Owning the mistake", "How you fixed it", "What you changed afterwards"],
    ),
    (
        "Give an example of a time you improved a process or a piece of work without being asked.",
        ["What wasn't working", "What you changed", "The measurable effect"],
    ),
    (
        "Tell me about a time you had to learn something new quickly.",
        ["Why you had to learn it", "How you learned", "How you applied it"],
    ),
    (
        "Describe a time you received difficult feedback. What did you do with it?",
        ["The feedback", "How you responded", "What changed as a result"],
    ),
]
_TECHNICAL: list[tuple[str, list[str]]] = [
    (
        "Walk me through a real piece of work where you used {skill}. "
        "What decisions did you make, and why?",
        ["The problem", "Your choices and alternatives", "The outcome"],
    ),
    (
        "If a part of the product built with {skill} started failing in production, "
        "how would you find the cause?",
        ["How you'd narrow it down", "Tools or signals you'd use", "How you'd prevent a repeat"],
    ),
    (
        "What are common pitfalls or trade-offs with {skill}, and how do you avoid them?",
        ["A concrete pitfall", "Why it happens", "How you handle it in practice"],
    ),
    (
        "How do you make sure work you deliver with {skill} is good quality?",
        ["Testing or review habits", "An example", "How you handle feedback"],
    ),
]
_ROLE: list[tuple[str, list[str]]] = [
    (
        "Why are you interested in this {title} role{at_org}?",
        ["What draws you to the work", "How it fits your experience", "What you'd bring"],
    ),
    (
        "What would you aim to achieve in your first 90 days as {title}?",
        ["How you'd learn the context", "Early, realistic wins", "How you'd measure progress"],
    ),
]

OUTLINES: dict[str, list[str]] = {
    "behavioural": [
        "Situation: where were you, and what was at stake?",
        "Task: what were you responsible for?",
        "Action: what did you do yourself? Say 'I', not only 'we'.",
        "Result: what changed? Add a number if you have one.",
        "Reflection: what would you repeat or do differently?",
    ],
    "technical": [
        "Name the skill and the context where you used it.",
        "Explain your approach and why you chose it over an alternative.",
        "Give one concrete example from your own work.",
        "Close with the result or what you learned.",
    ],
    "role": [
        "Say what interests you about this role specifically.",
        "Connect it to one or two things you have done.",
        "Say what you would bring in the first months.",
    ],
}

# ── Rubric (rules) ─────────────────────────────────────────────────────────────

_WORD = re.compile(r"[A-Za-z0-9][A-Za-z0-9'+#.-]*")
_NUM = re.compile(r"\b\d+(?:[.,]\d+)?%?")
_SITUATION = re.compile(
    r"\b(when|while|at (my|our|a|the)|in my (last|previous|current|first)|project|team|client|"
    r"customer|situation|faced|challenge|deadline|problem)\b",
    re.I,
)
_ACTION = re.compile(
    r"\b(?:I|we) (?:\w+ly )?(built|led|wrote|designed|decided|created|implemented|organi[sz]ed|fixed|"
    r"proposed|reviewed|set up|talked|spoke|negotiated|analy[sz]ed|tested|migrated|automated|"
    r"started|changed|asked|took|prioriti[sz]ed|split|planned|refactored|documented|met|"
    r"explained|coordinated|introduced|added|removed|rewrote|trained|mentored|researched)\b",
    re.I,
)
_RESULT = re.compile(
    r"\b(result(ed|s)?|as a result|outcome|so that|which (meant|led)|reduced|increased|improved|"
    r"saved|cut|grew|delivered|launched|shipped|learned|learnt|feedback|on time|finished|"
    r"completed|faster|fewer|in the end|ended up|turned out|resolved|agreed|since then|now I|"
    r"from then on)\b",
    re.I,
)
_REASONING = re.compile(
    r"\b(because|so that|trade-?offs?|instead of|rather than|pros?|cons?|it depends|the reason|"
    r"which means|downside|alternative|risk|cost)\b",
    re.I,
)
_EXAMPLE = re.compile(
    r"\b(for example|for instance|e\.g\.|in (my|a|one) (last |previous |recent )?(project|role|"
    r"job)|I (used|built|implemented|have used|worked on)|once|at work)\b",
    re.I,
)
_MOTIVATION = re.compile(
    r"\b(interested|interest|excit\w*|motivat\w*|enjoy|passion\w*|want to|looking forward|"
    r"drawn to|care about|keen)\b",
    re.I,
)
_I = re.compile(r"\b(I|I'm|I've|I'd|my|me)\b")
_WE = re.compile(r"\b(we|we're|we've|our|us)\b", re.I)

LABELS = {
    "structure": "Structure (situation, action, result)",
    "ownership": "Your own contribution",
    "result": "Result and impact",
    "relevance": "Relevance to the question",
    "reasoning": "Reasoning and trade-offs",
    "example": "Concrete example",
    "motivation": "Motivation",
    "specifics": "Specific detail",
    "length": "Length",
}
PLAN_TIPS: dict[str, tuple[str, list[str]]] = {
    "structure": (
        "Practise the STAR structure",
        [
            "Write three stories from your work as Situation, Task, Action, Result.",
            "Keep the situation to one or two sentences; spend most time on the action.",
        ],
    ),
    "ownership": (
        "Make your own contribution clear",
        [
            "For each story, list what you did yourself, then say it with 'I'.",
            "Credit the team briefly, then explain your part.",
        ],
    ),
    "result": (
        "End every answer with a result",
        [
            "Note what changed after each story: time saved, quality, feedback, delivery.",
            "Use a number only if you know it; otherwise describe the change plainly.",
        ],
    ),
    "relevance": (
        "Answer the question that was asked",
        [
            "Repeat the key words of the question in your first sentence.",
            "Name the skill or tool the question is about, then show how you used it.",
        ],
    ),
    "reasoning": (
        "Explain why, not only what",
        [
            "For each technical choice, prepare one alternative and why you didn't pick it.",
            "Practise saying the trade-off in one sentence: 'I chose X because…, at the cost of…'.",
        ],
    ),
    "example": (
        "Back answers with examples from your work",
        [
            "Prepare one real example per key skill on the job description.",
            "Keep each example under a minute when spoken.",
        ],
    ),
    "motivation": (
        "Prepare why you want this role",
        [
            "Read the role description and pick two things that genuinely interest you.",
            "Link each to something you've done or want to grow in.",
        ],
    ),
    "specifics": (
        "Add specific detail",
        [
            "Name the tools, the size of the task and the people involved.",
            "Replace general words ('things', 'stuff', 'various') with the real items.",
        ],
    ),
    "length": (
        "Find the right length",
        [
            "Aim for 90-250 words (about one to two minutes spoken).",
            "Practise out loud with a timer, then cut what doesn't support the point.",
        ],
    ),
}


class Criterion(BaseModel):
    key: str
    label: str
    score: int
    max: int = 2
    note: str


def _crit(key: str, score: int, note: str) -> Criterion:
    return Criterion(key=key, label=LABELS[key], score=score, note=note)


def _mentions(text: str, terms: list[str]) -> list[str]:
    low = text.lower()
    return [
        t
        for t in terms
        if len(t) >= 2 and re.search(rf"(?<![a-z0-9]){re.escape(t.lower())}(?![a-z0-9])", low)
    ]


def score_answer(
    kind: Kind,
    answer: str,
    *,
    skill: str | None,
    skills: list[str],
    title: str,
    organization: str | None,
) -> list[Criterion]:
    """The rubric. Deterministic, explainable, and identical with or without a model."""
    words = len(_WORD.findall(answer))
    nums = _NUM.findall(answer)
    named = _mentions(answer, skills)
    out: list[Criterion] = []

    if kind == "behavioural":
        parts = [bool(_SITUATION.search(answer)), bool(_ACTION.search(answer))]
        parts.append(bool(_RESULT.search(answer)))
        have = sum(parts)
        missing = [
            n for n, ok in zip(("situation", "action", "result"), parts, strict=True) if not ok
        ]
        out.append(
            _crit(
                "structure",
                2 if have == 3 else (1 if have == 2 else 0),
                "Situation, action and result are all there."
                if have == 3
                else "Missing: " + ", ".join(missing) + ".",
            )
        )
        i, we = len(_I.findall(answer)), len(_WE.findall(answer))
        own = 2 if i >= 2 and i >= we else (1 if i >= 1 else 0)
        out.append(
            _crit(
                "ownership",
                own,
                "Your own actions are clear."
                if own == 2
                else "Say more about what you did yourself (use 'I').",
            )
        )
        res = bool(_RESULT.search(answer))
        out.append(
            _crit(
                "result",
                2 if res and nums else (1 if res else 0),
                "Clear, measurable result."
                if res and nums
                else (
                    "There's a result; quantify it if you can."
                    if res
                    else "Close with what changed because of your work."
                ),
            )
        )
    elif kind == "technical":
        if skill and _mentions(answer, [skill]):
            rel, note = 2, f"You address {skill} directly."
        elif named:
            rel, note = (
                1,
                f"Relevant skills mentioned, but tie it back to {skill or 'the question'}.",
            )
        else:
            rel, note = 0, f"Name {skill or 'the skill'} and how you used it."
        out.append(_crit("relevance", rel, note))
        r = len(_REASONING.findall(answer))
        out.append(
            _crit(
                "reasoning",
                2 if r >= 2 else r,
                "You explain why, including trade-offs."
                if r >= 2
                else "Explain why you'd choose this approach and what the alternative is.",
            )
        )
        ex = bool(_EXAMPLE.search(answer))
        out.append(
            _crit(
                "example",
                2 if ex and (nums or named) else (1 if ex else 0),
                "Grounded in a concrete example."
                if ex and (nums or named)
                else (
                    "Add detail to your example." if ex else "Give one real example from your work."
                ),
            )
        )
    else:
        hooks = [w for w in re.findall(r"[a-z]{4,}", title.lower())]
        if organization:
            hooks.append(organization.lower())
        hits = len(_mentions(answer, hooks)) + len(named)
        out.append(
            _crit(
                "relevance",
                2 if hits >= 2 else hits,
                "Clearly tied to this role."
                if hits >= 2
                else "Connect your answer to this role and its skills.",
            )
        )
        mot = bool(_MOTIVATION.search(answer))
        why = bool(re.search(r"\bbecause\b", answer, re.I))
        out.append(
            _crit(
                "motivation",
                2 if mot and why else (1 if mot else 0),
                "Genuine reasons, explained."
                if mot and why
                else ("Say why it interests you." if mot else "Say what draws you to this work."),
            )
        )
        ex = bool(_EXAMPLE.search(answer) or _ACTION.search(answer))
        out.append(
            _crit(
                "example",
                2 if ex and (nums or named) else (1 if ex else 0),
                "Backed by your own experience."
                if ex
                else "Link to something you've actually done.",
            )
        )

    spec = (
        len(nums)
        + len(named)
        + len(re.findall(r"\b(for example|for instance|specifically)\b", answer, re.I))
    )
    out.append(
        _crit(
            "specifics",
            2 if spec >= 2 else spec,
            "Good specific detail."
            if spec >= 2
            else "Add specific details: tools, sizes, numbers.",
        )
    )
    if words < 25:
        ln, note = 0, "Too short to judge: aim for 90-250 words."
    elif words < 60:
        ln, note = 1, "Brief: add a little more detail."
    elif words <= 320:
        ln, note = 2, "A good length for a spoken answer."
    else:
        ln, note = 1, "Long: tighten it to the essentials."
    out.append(_crit("length", ln, note))
    return out


def level_for(score: int, max_score: int) -> str:
    ratio = score / max_score if max_score else 0
    return "strong" if ratio >= 0.75 else ("developing" if ratio >= 0.45 else "needs_work")


# ── State ──────────────────────────────────────────────────────────────────────


class TargetOut(BaseModel):
    title: str
    organization: str | None = None
    seniority: str | None = None
    skills: list[str] = []
    skill_source: Literal["job", "you", "profile", "none"] = "none"


class Question(BaseModel):
    id: str
    kind: Kind
    text: str
    skill: str | None = None
    good_answer: list[str] = []


class Feedback(BaseModel):
    question_id: str
    attempt: int
    answer: str
    answer_words: int
    criteria: list[Criterion]
    score: int
    max_score: int
    level: Literal["needs_work", "developing", "strong"]
    strengths: list[str] = []
    improvements: list[str] = []
    stronger_outline: list[str] = []
    notes_source: Literal["llm", "rules"] = "rules"
    flagged: bool = False


class PendingAnswer(BaseModel):
    question_id: str
    text: str = Field(max_length=4000)


class PlanItem(BaseModel):
    title: str
    why: str
    actions: list[str]


class Resource(BaseModel):
    title: str
    section: str
    link: str | None = None


class InterviewState(BaseModel):
    job_id: uuid.UUID | None = None
    role: str | None = None
    skills_in: list[str] = []
    focus: Literal["mixed", "behavioural", "technical"] = "mixed"
    count: int = Field(default=5, ge=3, le=6)
    seed: str = ""
    target: TargetOut | None = None
    job_description: str = ""
    questions: list[Question] = []
    questions_source: Literal["llm", "bank", "mixed"] | None = None
    feedback: list[Feedback] = []
    pending: PendingAnswer | None = None
    finish: bool = False
    answers_used: int = 0
    missing_skills: list[str] = []
    plan: list[PlanItem] = []
    resources: list[Resource] = []
    stage: Literal["practising", "done"] = "practising"
    awaiting_input: bool = False

    def latest(self) -> dict[str, Feedback]:
        out: dict[str, Feedback] = {}
        for f in self.feedback:
            out[f.question_id] = f
        return out


class QuestionOut(BaseModel):
    kind: Kind
    text: str = Field(max_length=400)
    skill: str | None = None
    good_answer: list[str] = Field(default_factory=list, max_length=5)


class QuestionsOut(BaseModel):
    questions: list[QuestionOut] = Field(min_length=1, max_length=8)


class NotesOut(BaseModel):
    strengths: list[str] = Field(default_factory=list, max_length=3)
    improvements: list[str] = Field(default_factory=list, max_length=3)
    stronger_outline: list[str] = Field(default_factory=list, max_length=5)


# ── Nodes ──────────────────────────────────────────────────────────────────────


async def load_target(state: InterviewState, rt: Runtime) -> dict:
    if state.job_id:
        brief = await rt.call_tool(GET_JOB.name, {"job_id": state.job_id}, allowed={GET_JOB.name})
        skills = [n for _s, n in brief.required] + [n for _s, n in brief.nice]
        rt.note(target="job", skills=len(skills))
        return {
            "target": TargetOut(
                title=brief.title,
                organization=brief.organization,
                seniority=brief.seniority,
                skills=skills[:8],
                skill_source="job" if skills else "none",
            ),
            "job_description": brief.description[:4000],
        }
    skills: list[str] = []
    source = "none"
    if state.skills_in:
        names = [clean(s, 60) for s in state.skills_in if s.strip()]
        rows = (await rt.db.execute(select(Skill.name, Skill.aliases))).all()
        known = {n.lower(): n for n, _a in rows}
        for n, aliases in rows:
            for a in aliases or []:
                known.setdefault(a.lower(), n)
        skills = list(dict.fromkeys(known.get(n.lower(), n) for n in names))[:8]
        source = "you"
    else:
        facts = await rt.call_tool(GET_PROFILE_FACTS.name, {}, allowed={GET_PROFILE_FACTS.name})
        skills = [f.text.removeprefix("Skill: ").split(" (")[0] for f in facts if f.kind == "skill"]
        skills = skills[:6]
        source = "profile" if skills else "none"
    rt.note(target="role", skills=len(skills))
    return {
        "target": TargetOut(
            title=clean(state.role or "this role", 80), skills=skills, skill_source=source
        )
    }


def bank_questions(state: InterviewState) -> list[Question]:
    t = state.target
    rng = random.Random(state.seed or t.title)  # noqa: S311 - question order, not security
    behav = _BEHAVIOURAL[:]
    techs = _TECHNICAL[:]
    rng.shuffle(behav)
    rng.shuffle(techs)
    skills = t.skills[:]
    at_org = f" at {t.organization}" if t.organization else ""

    def role(i: int) -> Question:
        text, good = _ROLE[i % len(_ROLE)]
        return Question(
            id="", kind="role", text=text.format(title=t.title, at_org=at_org), good_answer=good
        )

    def tech(i: int) -> Question | None:
        if not skills:
            return None
        text, good = techs[i % len(techs)]
        skill = skills[i % len(skills)]
        return Question(
            id="", kind="technical", text=text.format(skill=skill), skill=skill, good_answer=good
        )

    def beh(i: int) -> Question:
        text, good = behav[i % len(behav)]
        return Question(id="", kind="behavioural", text=text, good_answer=good)

    if state.focus == "behavioural":
        seq = [role(0)] + [beh(i) for i in range(state.count - 1)]
    elif state.focus == "technical" and skills:
        seq = [tech(i) for i in range(state.count - 1)] + [beh(0)]
    else:
        seq, b, k = [role(0)], 0, 0
        while len(seq) < state.count:
            q = tech(k) if (len(seq) % 2 == 1) else None
            if q is not None:
                k += 1
            else:
                q, b = beh(b), b + 1
            seq.append(q)
    return [q for q in seq if q is not None][: state.count]


async def plan_questions(state: InterviewState, rt: Runtime) -> dict:
    t = state.target
    content = (
        f"Role: {t.title}" + (f" at {t.organization}" if t.organization else "") + "\n"
        f"Seniority: {t.seniority or 'not stated'}\n"
        f"Skills: {', '.join(t.skills) or 'none listed'}\n"
    )
    if state.job_description:
        content += "Job description:\n" + untrusted(
            "job_description", state.job_description, limit=2500
        )
    out = await rt.llm(
        INTERVIEW_QUESTIONS,
        content,
        QuestionsOut,
        system_vars={"count": state.count, "focus": state.focus},
        temperature=0.5,
        max_output_tokens=900,
    )
    chosen: list[Question] = []
    seen: set[str] = set()
    skill_set = {s.lower(): s for s in t.skills}
    if out is not None:
        for q in out.questions:
            text = clean(q.text, 400).strip()
            key = re.sub(r"\W+", " ", text.lower()).strip()
            if len(text) < 15 or key in seen or injection_signals(text):
                continue
            skill = skill_set.get((q.skill or "").lower())
            if q.kind == "technical" and skill is None:
                continue  # technical questions must be about a listed skill
            seen.add(key)
            chosen.append(
                Question(
                    id="",
                    kind=q.kind,
                    text=text,
                    skill=skill,
                    good_answer=[clean(g, 160) for g in q.good_answer if g.strip()][:4],
                )
            )
            if len(chosen) >= state.count:
                break
    from_model = len(chosen)
    if len(chosen) < state.count:
        for q in bank_questions(state):
            key = re.sub(r"\W+", " ", q.text.lower()).strip()
            if key not in seen:
                seen.add(key)
                chosen.append(q)
            if len(chosen) >= state.count:
                break
    for i, q in enumerate(chosen, 1):
        q.id = f"Q{i}"
    source = "llm" if from_model == len(chosen) else ("bank" if from_model == 0 else "mixed")
    rt.note(questions=len(chosen), source=source)
    return {"questions": chosen, "questions_source": source, "awaiting_input": True}


def _rule_notes(q: Question, criteria: list[Criterion]) -> tuple[list[str], list[str]]:
    strengths = [c.note for c in criteria if c.score == c.max][:3]
    improvements = [c.note for c in sorted(criteria, key=lambda c: c.score) if c.score < c.max][:3]
    return strengths, improvements


async def assess(state: InterviewState, rt: Runtime) -> dict:
    p = state.pending
    q = next((x for x in state.questions if x.id == p.question_id), None)
    if q is None:
        rt.note(error="unknown question")
        return {"pending": None}
    answer = clean(p.text, 4000).strip()
    t = state.target
    criteria = score_answer(
        q.kind, answer, skill=q.skill, skills=t.skills, title=t.title, organization=t.organization
    )
    score = sum(c.score for c in criteria)
    max_score = sum(c.max for c in criteria)
    strengths, improvements = _rule_notes(q, criteria)
    outline = OUTLINES[q.kind]
    signals = injection_signals(answer)
    words = len(_WORD.findall(answer))
    source = "rules"
    if not signals and words >= 25:
        rubric = "\n".join(f"- {c.label}: {c.score}/{c.max} ({c.note})" for c in criteria)
        content = (
            f"Question ({q.kind}): {q.text}\n"
            f"A strong answer covers: {'; '.join(q.good_answer) or 'a clear, specific example'}\n"
            f"Rubric results:\n{rubric}\n\nCandidate's answer:\n"
            + untrusted("candidate_answer", answer, limit=4000)
        )
        notes = await rt.llm(
            INTERVIEW_FEEDBACK, content, NotesOut, temperature=0.3, max_output_tokens=600
        )
        if notes is not None:
            have = set(_NUM.findall(answer))

            def grounded(items: list[str], limit: int) -> list[str]:
                kept = []
                for s in items:
                    s = clean(s, 240).strip()
                    if s and set(_NUM.findall(s)) <= have and not injection_signals(s):
                        kept.append(s)
                return kept[:limit]

            s2, i2, o2 = (
                grounded(notes.strengths, 3),
                grounded(notes.improvements, 3),
                grounded(notes.stronger_outline, 5),
            )
            if s2 or i2:
                strengths, improvements, source = s2 or strengths, i2 or improvements, "llm"
                outline = o2 or outline
    attempt = 1 + sum(1 for f in state.feedback if f.question_id == q.id)
    fb = Feedback(
        question_id=q.id,
        attempt=attempt,
        answer=answer,
        answer_words=words,
        criteria=criteria,
        score=score,
        max_score=max_score,
        level=level_for(score, max_score),
        strengths=strengths,
        improvements=improvements,
        stronger_outline=outline,
        notes_source=source,
        flagged=bool(signals),
    )
    rt.note(question=q.id, attempt=attempt, score=f"{score}/{max_score}", notes=source)
    return {
        "feedback": [*state.feedback, fb],
        "pending": None,
        "answers_used": state.answers_used + 1,
    }


async def study_plan(state: InterviewState, rt: Runtime) -> dict:
    latest = state.latest()
    totals: dict[str, list[float]] = {}
    for f in latest.values():
        for c in f.criteria:
            totals.setdefault(c.key, []).append(c.score / c.max)
    weakest = sorted(
        ((k, sum(v) / len(v)) for k, v in totals.items() if sum(v) / len(v) < 0.75),
        key=lambda kv: kv[1],
    )
    plan: list[PlanItem] = []
    for key, avg in weakest[:3]:
        title, actions = PLAN_TIPS[key]
        plan.append(
            PlanItem(
                title=title,
                why=f"{LABELS[key]} scored {round(avg * 100)}% of the rubric across your answers.",
                actions=actions,
            )
        )
    missing: list[str] = []
    if state.job_id:
        try:
            fit = await rt.call_tool(
                COMPUTE_FIT.name, {"job_id": state.job_id}, allowed={COMPUTE_FIT.name}
            )
        except ToolDenied:
            fit = None
        missing = list(fit.missing[:3]) if fit else []
        for skill in missing:
            plan.append(
                PlanItem(
                    title=f"Prepare to talk about {skill}",
                    why=f"The job lists {skill}, and it isn't on your profile.",
                    actions=[
                        f"Be honest about your level with {skill}; say how you'd get up to speed.",
                        "Prepare a related example that shows you learn new tools quickly.",
                    ],
                )
            )
    skipped = [q for q in state.questions if q.id not in latest]
    if skipped:
        plan.append(
            PlanItem(
                title="Finish the questions you skipped",
                why=f"{len(skipped)} of {len(state.questions)} questions weren't answered.",
                actions=[f"{q.id}: {q.text}" for q in skipped[:3]],
            )
        )
    if not plan:
        plan.append(
            PlanItem(
                title="Keep your answers sharp",
                why="Your answers met most of the rubric in this practice session.",
                actions=[
                    "Practise the same stories out loud, timed, once more before the interview.",
                    "Prepare two questions to ask the interviewer about the team and the work.",
                ],
            )
        )
    resources: list[Resource] = []
    try:
        query = f"interview preparation answers {state.target.title}"[:200]
        passages = await rt.call_tool(
            SEARCH_GUIDES.name, {"query": query}, allowed={SEARCH_GUIDES.name}
        )
        for p in passages[:3]:
            if not p.signals:
                resources.append(Resource(title=p.title, section=p.section, link=p.link))
    except ToolDenied:
        pass
    rt.note(plan=len(plan), resources=len(resources), answered=len(latest))
    return {
        "plan": plan,
        "resources": resources,
        "missing_skills": missing,
        "stage": "done",
        "awaiting_input": False,
        "finish": False,
    }


def _route(state: InterviewState) -> str:
    if state.pending is not None:
        return "assess"
    if state.finish:
        return "study_plan"
    return "load_target"


def _after_assess(state: InterviewState) -> str:
    answered = set(state.latest())
    if state.finish or all(q.id in answered for q in state.questions):
        return "study_plan"
    return END


def build():
    g = StateGraph(InterviewState)
    fns = {
        "load_target": load_target,
        "plan_questions": plan_questions,
        "assess": assess,
        "study_plan": study_plan,
    }
    for name, fn in fns.items():
        g.add_node(name, node(name, fn))
    g.add_conditional_edges(
        START,
        _route,
        {"assess": "assess", "study_plan": "study_plan", "load_target": "load_target"},
    )
    g.add_edge("load_target", "plan_questions")
    g.add_edge("plan_questions", END)
    g.add_conditional_edges("assess", _after_assess, {"study_plan": "study_plan", END: END})
    g.add_edge("study_plan", END)
    return g.compile()


GRAPH = build()
NODES = ["load_target", "plan_questions", "assess", "study_plan"]


def public(state: InterviewState) -> dict:
    latest = state.latest()
    scored = list(latest.values())
    return {
        "disclaimer": DISCLAIMER,
        "target": state.target.model_dump() if state.target else None,
        "focus": state.focus,
        "questions": [q.model_dump() for q in state.questions],
        "questions_source": state.questions_source,
        "feedback": [f.model_dump() for f in state.feedback],
        "latest": {k: len([x for x in state.feedback if x.question_id == k]) for k in latest},
        "practice_score": sum(f.score for f in scored),
        "practice_max": sum(f.max_score for f in scored),
        "answers_used": state.answers_used,
        "answers_max": MAX_ANSWERS,
        "stage": state.stage,
        "plan": [p.model_dump() for p in state.plan],
        "resources": [r.model_dump() for r in state.resources],
        "missing_skills": state.missing_skills,
    }
