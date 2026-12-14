"""SYNTHETIC job-fit dataset (demo data, clearly labelled — not real people or real outcomes).

Why synthetic: a new marketplace has no labelled hiring feedback, and real CVs cannot be used to
train without consent. The generator draws candidates and jobs from the occupation profiles, then a
documented *labelling simulator* decides whether a recruiter would plausibly shortlist the pair.

The simulator deliberately uses signals the model cannot see directly (occupation family, hidden
"quality", a hard on-site rule, label noise), so the model has to learn an approximation; metrics
therefore show that the pipeline works end to end, not real-world accuracy.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
import pandas as pd

from app.ml.features import CandidateSnapshot, JobSnapshot
from app.ml.occupations import BY_KEY, CITIES, OCCUPATIONS, SENIORITY_YEARS, Occupation
from app.services.skills import slugify_skill

DATASET_NAME = "synthetic-job-fit"
DATASET_VERSION = "1.0"
SENIORITIES = ("intern", "junior", "mid", "senior", "lead")
_SENIORITY_P = (0.06, 0.24, 0.36, 0.26, 0.08)
_TITLE_PREFIX = {"intern": "Intern", "junior": "Junior", "senior": "Senior", "lead": "Lead"}
# Rough monthly pay in USD by seniority — only the relative scale matters.
_PAY = {"intern": 400, "junior": 900, "mid": 1800, "senior": 3200, "lead": 4500}
_FILLER = (
    "You will work with a small, friendly team.",
    "We value clear writing and kind code review.",
    "Flexible hours and a learning budget.",
    "You will own work from idea to release.",
    "We publish the salary range up front.",
    "Expect a short, paid take-home task.",
)


@dataclass
class SyntheticCandidate:
    id: int
    occupation: str
    quality: float  # hidden: not visible to the model
    snapshot: CandidateSnapshot


@dataclass
class SyntheticJob:
    id: int
    occupation: str
    snapshot: JobSnapshot


def _pick(rng: np.random.Generator, items, k: int) -> list:
    k = max(0, min(k, len(items)))
    return [items[i] for i in rng.choice(len(items), size=k, replace=False)]


def _place(rng: np.random.Generator) -> str:
    city, country = CITIES[rng.choice(len(CITIES), p=_CITY_P)]
    return f"{city}, {country}"


_CITY_P = np.array([0.2, 0.2, 0.14, 0.06, 0.05, 0.1, 0.06, 0.07, 0.06, 0.06])
_CITY_P = _CITY_P / _CITY_P.sum()


def _neighbour(rng: np.random.Generator, occ: Occupation) -> Occupation:
    same_family = [o for o in OCCUPATIONS if o.family == occ.family and o.key != occ.key]
    pool = same_family if same_family and rng.random() < 0.7 else list(OCCUPATIONS)
    return pool[rng.integers(len(pool))]


def make_candidate(rng: np.random.Generator, idx: int) -> SyntheticCandidate:
    occ = OCCUPATIONS[rng.integers(len(OCCUPATIONS))]
    years = int(min(25, max(0, round(rng.gamma(2.0, 2.2)))))
    skills: dict[str, int] = {}
    names: list[str] = []
    level_base = 2 + min(2, years // 4)
    for name in occ.core:
        if rng.random() < 0.82:
            skills[slugify_skill(name)] = int(np.clip(level_base + rng.integers(-1, 2), 1, 5))
            names.append(name)
    for name in _pick(rng, occ.optional, int(rng.integers(0, 4))):
        skills[slugify_skill(name)] = int(np.clip(level_base + rng.integers(-2, 1), 1, 5))
        names.append(name)
    if rng.random() < 0.35:  # some people span two areas
        other = _neighbour(rng, occ)
        for name in _pick(rng, other.core, int(rng.integers(1, 3))):
            if slugify_skill(name) not in skills:
                skills[slugify_skill(name)] = int(rng.integers(1, 4))
                names.append(name)
    title = occ.titles[rng.integers(len(occ.titles))]
    level = "Senior " if years >= 6 else ("Junior " if years <= 1 else "")
    past = occ.titles[rng.integers(len(occ.titles))]
    text = f"{level}{title}. I {occ.blurb}. Previously {past}."
    if rng.random() < 0.15:  # sparse profiles exist
        text = title
    prefs_roll = rng.random()
    workplaces: tuple[str, ...] = (
        ()
        if prefs_roll < 0.25
        else ("remote",)
        if prefs_roll < 0.55
        else ("remote", "hybrid")
        if prefs_roll < 0.8
        else ("hybrid", "onsite")
    )
    location = _place(rng) if rng.random() < 0.85 else None
    pay = None
    if rng.random() < 0.6:
        band = (
            "lead" if years >= 9 else "senior" if years >= 5 else "mid" if years >= 2 else "junior"
        )
        pay = round(_PAY[band] * rng.uniform(0.7, 1.3), -1)
    return SyntheticCandidate(
        id=idx,
        occupation=occ.key,
        quality=float(rng.normal(0, 1)),
        snapshot=CandidateSnapshot(
            skills=skills,
            skill_names=tuple(names),
            years=years if rng.random() < 0.9 else None,
            text=text,
            workplaces=workplaces,
            location=location,
            pay_min=pay,
            currency="USD" if pay else None,
            pay_period="month" if pay else None,
        ),
    )


def make_job(rng: np.random.Generator, idx: int) -> SyntheticJob:
    occ = OCCUPATIONS[rng.integers(len(OCCUPATIONS))]
    seniority = SENIORITIES[rng.choice(len(SENIORITIES), p=_SENIORITY_P)]
    core = list(occ.core)
    required = _pick(rng, core, max(1, len(core) - int(rng.integers(0, 2))))
    extra = _pick(rng, occ.optional, int(rng.integers(0, 3)))
    required += extra[:1]
    nice = _pick(rng, [s for s in occ.optional if s not in required], int(rng.integers(0, 4)))
    title = occ.titles[rng.integers(len(occ.titles))]
    if seniority in _TITLE_PREFIX and rng.random() < 0.75:
        title = f"{_TITLE_PREFIX[seniority]} {title}"
    workplace = ("remote", "hybrid", "onsite")[rng.choice(3, p=(0.5, 0.3, 0.2))]
    location = None if workplace == "remote" else _place(rng)
    lo = hi = None
    if rng.random() < 0.7:
        mid = _PAY[seniority] * rng.uniform(0.75, 1.25)
        lo, hi = round(mid * 0.85, -1), round(mid * 1.15, -1)
    filler = " ".join(_pick(rng, _FILLER, 2))
    text = f"{title}. You will {occ.blurb}. Required: {', '.join(required)}. {filler}"
    return SyntheticJob(
        id=idx,
        occupation=occ.key,
        snapshot=JobSnapshot(
            required=tuple(slugify_skill(s) for s in required),
            nice=tuple(slugify_skill(s) for s in nice),
            title=title,
            text=text,
            seniority=seniority,
            workplace=workplace,
            location=location,
            salary_min=lo,
            salary_max=hi,
            currency="USD" if lo else None,
            pay_period="month" if lo else None,
            skill_names={slugify_skill(s): s for s in (*required, *nice)},
        ),
    )


def simulate_shortlist(
    c: SyntheticCandidate, j: SyntheticJob, rng: np.random.Generator
) -> tuple[int, float]:
    """The labelling simulator ("would a recruiter shortlist this pair?").

    Returns (label, latent utility). Documented in the model card.
    """
    cs, js = c.snapshot, j.snapshot
    req = js.required
    covered = sum(1 for s in req if s in cs.skills) / len(req)
    depth = np.mean([cs.skills[s] for s in req if s in cs.skills]) / 5 if covered else 0.0
    nice = (sum(1 for s in js.nice if s in cs.skills) / len(js.nice)) if js.nice else 0.0
    same_occ = c.occupation == j.occupation
    same_family = BY_KEY[c.occupation].family == BY_KEY[j.occupation].family

    u = -3.1
    u += 4.2 * covered**2 + 0.9 * depth + 0.6 * nice
    u += 1.1 if same_occ else 0.45 if same_family else 0.0
    u += 0.45 * c.quality
    if cs.years is not None:
        lo, hi = SENIORITY_YEARS[js.seniority or "mid"]
        if cs.years < lo - 1:
            u -= 0.7 * (lo - 1 - cs.years)
        elif cs.years > hi + 4:
            u -= 0.5
    if js.workplace != "remote" and cs.location and js.location:
        if cs.location.split(",")[-1] != js.location.split(",")[-1]:
            u -= 2.5  # on-site in another country: rarely shortlisted
    if cs.workplaces and js.workplace not in cs.workplaces:
        u -= 0.8
    top = js.salary_max
    if cs.pay_min and top and top < 0.8 * cs.pay_min:
        u -= 0.9
    u += rng.logistic(0, 0.6)
    label = int(u > 0)
    if rng.random() < 0.03:  # recruiters are inconsistent too
        label = 1 - label
    return label, float(u)


@dataclass
class SyntheticDataset:
    candidates: list[SyntheticCandidate]
    jobs: list[SyntheticJob]
    pairs: pd.DataFrame  # candidate, job, label, utility + grouping columns
    seed: int

    def provenance(self) -> dict:
        return {
            "name": DATASET_NAME,
            "version": DATASET_VERSION,
            "kind": "synthetic",
            "seed": self.seed,
            "candidates": len(self.candidates),
            "jobs": len(self.jobs),
            "pairs": len(self.pairs),
            "positive_rate": round(float(self.pairs["label"].mean()), 4),
            "notice": "Synthetic demo data generated by app/ml/synthetic.py. Not real people, "
            "listings or hiring outcomes.",
        }


def generate(
    seed: int = 7, n_candidates: int = 700, n_jobs: int = 450, pairs_per_candidate: int = 24
) -> SyntheticDataset:
    rng = np.random.default_rng(seed)
    candidates = [make_candidate(rng, i) for i in range(n_candidates)]
    jobs = [make_job(rng, i) for i in range(n_jobs)]
    by_occ: dict[str, list[int]] = {}
    for j in jobs:
        by_occ.setdefault(j.occupation, []).append(j.id)
    rows = []
    for c in candidates:
        # Realistic candidate pools: about half from the person's own field, the rest anywhere.
        own = by_occ.get(c.occupation, [])
        k_own = min(len(own), math.ceil(pairs_per_candidate * 0.45))
        picked = set(_pick(rng, own, k_own))
        while len(picked) < pairs_per_candidate:
            picked.add(int(rng.integers(len(jobs))))
        for jid in sorted(picked):
            j = jobs[jid]
            label, utility = simulate_shortlist(c, j, rng)
            rows.append(
                {
                    "candidate": c.id,
                    "job": j.id,
                    "label": label,
                    "utility": utility,
                    "seniority": j.snapshot.seniority,
                    "workplace": j.snapshot.workplace,
                    "job_family": BY_KEY[j.occupation].family,
                    "same_occupation": c.occupation == j.occupation,
                }
            )
    return SyntheticDataset(candidates, jobs, pd.DataFrame(rows), seed)
