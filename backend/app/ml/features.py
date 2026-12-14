"""Job-fit features for a (candidate, job) pair.

Only job-relevant signals are used: skills, experience, workplace, location and pay. Nothing that
identifies or proxies a protected trait (name, age, gender, photo, nationality, school prestige)
is ever an input. Every feature is in [0, 1] and has a plain-language description, which is what
the explanation UI shows.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer

from app.ml.occupations import SENIORITY_YEARS

# Hours/months per period, to compare pay quoted in different periods (same currency only).
_MONTHLY = {"hour": 160.0, "month": 1.0, "year": 1 / 12}


@dataclass(frozen=True)
class CandidateSnapshot:
    skills: dict[str, int]  # skill slug -> self-rated level 1..5
    skill_names: tuple[str, ...] = ()
    years: int | None = None
    text: str = ""  # headline, summary and past job titles
    workplaces: tuple[str, ...] = ()
    location: str | None = None
    pay_min: float | None = None
    currency: str | None = None
    pay_period: str | None = None


@dataclass(frozen=True)
class JobSnapshot:
    required: tuple[str, ...]  # skill slugs
    nice: tuple[str, ...] = ()
    title: str = ""
    text: str = ""  # title + description (+ skill names)
    seniority: str | None = None
    workplace: str = "remote"
    location: str | None = None
    salary_min: float | None = None
    salary_max: float | None = None
    currency: str | None = None
    pay_period: str | None = None
    skill_names: dict[str, str] = field(default_factory=dict)  # slug -> display name


@dataclass(frozen=True)
class Feature:
    key: str
    label: str
    up: str  # shown when the factor raises the fit
    down: str  # shown when it lowers it
    direction: int = 1  # expected sign of the learned weight; training checks it


FEATURES: tuple[Feature, ...] = (
    Feature(
        "required_coverage",
        "Required skills you have",
        "You have most of the required skills",
        "Several required skills are missing from your profile",
    ),
    Feature(
        "nice_coverage",
        "Nice-to-have skills you have",
        "You also bring some nice-to-have skills",
        "Few of the nice-to-have skills match",
    ),
    Feature(
        "skill_depth",
        "Level in the matching skills",
        "You rate yourself highly in the matching skills",
        "Your level in the matching skills is modest",
    ),
    Feature(
        "text_similarity",
        "Similarity of your profile to the listing",
        "Your headline and experience read like this role",
        "Your headline and experience read like a different role",
    ),
    Feature(
        "under_experience",
        "Below the usual experience",
        "Your experience fits the level",
        "The role usually asks for more years of experience",
        -1,
    ),
    Feature(
        "over_experience",
        "Above the usual experience",
        "Your experience fits the level",
        "You have more experience than this level usually needs",
        -1,
    ),
    Feature(
        "workplace_fit",
        "Matches your remote/hybrid/on-site preference",
        "It matches your workplace preference",
        "It doesn't match your workplace preference",
    ),
    Feature(
        "location_fit",
        "Location works",
        "The location works for you",
        "The location may not work for you",
    ),
    Feature(
        "pay_fit",
        "Pay meets your expectation",
        "The pay meets your expectation",
        "The pay may be below your expectation",
    ),
)
FEATURE_KEYS: tuple[str, ...] = tuple(f.key for f in FEATURES)
FEATURE_BY_KEY = {f.key: f for f in FEATURES}

_TOKEN = re.compile(r"[a-z]+")


def _place(raw: str | None) -> tuple[str | None, str | None]:
    """'Lahore, Pakistan' -> ('lahore', 'pakistan'). A single token counts as both."""
    if not raw:
        return None, None
    parts = [p.strip().lower() for p in raw.split(",") if p.strip()]
    if not parts:
        return None, None
    return parts[0], parts[-1]


def location_fit(candidate: str | None, workplace: str, job: str | None) -> float:
    if workplace == "remote":
        return 1.0
    c_city, c_country = _place(candidate)
    j_city, j_country = _place(job)
    if c_city is None or j_city is None:
        return 0.5  # unknown: neither helps nor hurts much
    if c_city == j_city or c_city == j_country or c_country == j_city:
        return 1.0
    if c_country == j_country:
        return 0.5 if workplace == "hybrid" else 0.4
    return 0.0


def workplace_fit(preferences: Sequence[str], workplace: str) -> float:
    if not preferences:
        return 0.5
    return 1.0 if workplace in preferences else 0.0


def pay_fit(c: CandidateSnapshot, j: JobSnapshot) -> float:
    top = j.salary_max if j.salary_max is not None else j.salary_min
    if (
        c.pay_min is None
        or top is None
        or not c.currency
        or c.currency != j.currency
        or c.pay_period not in _MONTHLY
        or j.pay_period not in _MONTHLY
        or c.pay_min <= 0
    ):
        return 0.5
    ratio = (top * _MONTHLY[j.pay_period]) / (c.pay_min * _MONTHLY[c.pay_period])
    return float(min(1.0, max(0.0, ratio)) ** 2)


def experience_gaps(years: int | None, seniority: str | None) -> tuple[float, float]:
    if years is None or seniority not in SENIORITY_YEARS:
        return 0.0, 0.0
    lo, hi = SENIORITY_YEARS[seniority]
    under = min(1.0, max(0.0, (lo - years) / 5))
    over = min(1.0, max(0.0, (years - hi) / 10))
    return under, over


def skill_overlap(c: CandidateSnapshot, j: JobSnapshot) -> dict[str, float]:
    have = c.skills
    req = [s for s in j.required if s]
    nice = [s for s in j.nice if s]
    matched = [s for s in req if s in have]
    return {
        "required_coverage": len(matched) / len(req) if req else 0.0,
        "nice_coverage": (sum(1 for s in nice if s in have) / len(nice)) if nice else 0.0,
        "skill_depth": (sum(have[s] for s in matched) / (5 * len(matched))) if matched else 0.0,
    }


def candidate_text(c: CandidateSnapshot) -> str:
    return f"{c.text} {' '.join(c.skill_names)}"


def job_text(j: JobSnapshot) -> str:
    names = " ".join(j.skill_names.get(s, s) for s in (*j.required, *j.nice))
    return f"{j.title} {j.title} {j.text} {names}"


class FeatureBuilder:
    """Fits the TF-IDF vocabulary once, then turns pairs into a feature matrix."""

    def __init__(self) -> None:
        self.vectorizer = TfidfVectorizer(
            lowercase=True,
            stop_words="english",
            ngram_range=(1, 2),
            min_df=2,
            max_features=20_000,
            sublinear_tf=True,
        )
        self.fitted = False

    def fit(self, texts: Iterable[str]) -> FeatureBuilder:
        self.vectorizer.fit(list(texts))
        self.fitted = True
        return self

    def text_similarity(
        self, candidates: Sequence[CandidateSnapshot], jobs: Sequence[JobSnapshot]
    ) -> np.ndarray:
        if not self.fitted:
            raise RuntimeError("FeatureBuilder.fit must be called first")
        a = self.vectorizer.transform([candidate_text(c) for c in candidates])
        b = self.vectorizer.transform([job_text(j) for j in jobs])
        # Rows are L2-normalised by TF-IDF, so the row-wise dot product is the cosine.
        return np.asarray(a.multiply(b).sum(axis=1)).ravel()

    def transform(self, pairs: Sequence[tuple[CandidateSnapshot, JobSnapshot]]) -> np.ndarray:
        if not pairs:
            return np.zeros((0, len(FEATURE_KEYS)))
        cands = [p[0] for p in pairs]
        jobs = [p[1] for p in pairs]
        sims = self.text_similarity(cands, jobs)
        rows = []
        for (c, j), sim in zip(pairs, sims, strict=True):
            f = skill_overlap(c, j)
            under, over = experience_gaps(c.years, j.seniority)
            f |= {
                "text_similarity": float(min(1.0, sim)),
                "under_experience": under,
                "over_experience": over,
                "workplace_fit": workplace_fit(c.workplaces, j.workplace),
                "location_fit": location_fit(c.location, j.workplace, j.location),
                "pay_fit": pay_fit(c, j),
            }
            rows.append([f[k] for k in FEATURE_KEYS])
        return np.asarray(rows, dtype=float)
