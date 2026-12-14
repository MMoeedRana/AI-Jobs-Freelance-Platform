"""Exploratory data analysis report (pandas + seaborn).

    uv pip install -r pyproject.toml --group eda      # matplotlib + seaborn, offline only
    python -m app.ml.eda                               # synthetic training data
    python -m app.ml.eda --live                        # + live listings from the database

Writes ``var/reports/eda-<timestamp>/report.md`` with PNG charts and ``summary.json``. The
synthetic section is labelled as synthetic in every chart title and table.
"""

from __future__ import annotations

import argparse
import asyncio
import json
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import pandas as pd

from app.ml.features import FEATURE_KEYS, FeatureBuilder, candidate_text, job_text
from app.ml.occupations import BY_KEY
from app.ml.synthetic import generate

# Reference categorical palette (validated: first three slots pass all-pairs in light mode).
BLUE, ORANGE, AQUA = "#257de0", "#f47230", "#00b894"
INK, MUTED = "#191919", "#666666"


def synthetic_frames(seed: int = 7) -> dict[str, pd.DataFrame]:
    ds = generate(seed)
    people = pd.DataFrame(
        [
            {
                "person": c.id,
                "occupation": c.occupation,
                "family": BY_KEY[c.occupation].family,
                "years": c.snapshot.years,
                "skills": len(c.snapshot.skills),
                "location": c.snapshot.location,
                "has_pay": c.snapshot.pay_min is not None,
                "workplace_pref": "/".join(c.snapshot.workplaces) or "no preference",
            }
            for c in ds.candidates
        ]
    )
    jobs = pd.DataFrame(
        [
            {
                "job": j.id,
                "occupation": j.occupation,
                "family": BY_KEY[j.occupation].family,
                "seniority": j.snapshot.seniority,
                "workplace": j.snapshot.workplace,
                "required": len(j.snapshot.required),
                "nice": len(j.snapshot.nice),
                "has_pay": j.snapshot.salary_min is not None,
            }
            for j in ds.jobs
        ]
    )
    supply = pd.Series(
        [n for c in ds.candidates for n in c.snapshot.skill_names], name="skill"
    ).value_counts()
    demand = pd.Series(
        [j.snapshot.skill_names[s] for j in ds.jobs for s in j.snapshot.required], name="skill"
    ).value_counts()
    builder = FeatureBuilder().fit(
        [job_text(j.snapshot) for j in ds.jobs]
        + [candidate_text(c.snapshot) for c in ds.candidates]
    )
    X = builder.transform(
        [
            (ds.candidates[r.candidate].snapshot, ds.jobs[r.job].snapshot)
            for r in ds.pairs.itertuples()
        ]
    )
    pairs = pd.concat(
        [ds.pairs.reset_index(drop=True), pd.DataFrame(X, columns=FEATURE_KEYS)], axis=1
    )
    skills = pd.DataFrame({"supply": supply, "demand": demand}).fillna(0).astype(int)
    return {"people": people, "jobs": jobs, "pairs": pairs, "skills": skills}


async def live_frames() -> dict[str, pd.DataFrame]:
    from sqlalchemy import select

    from app.db.session import standalone_session
    from app.models import ExternalJob, ExternalJobStatus, IngestionSource, Job, JobStatus

    async with standalone_session() as db:
        jobs = (
            await db.execute(
                select(Job.workplace, Job.seniority, Job.is_demo).where(
                    Job.status == JobStatus.PUBLISHED
                )
            )
        ).all()
        ext = (
            await db.execute(
                select(
                    ExternalJob.workplace,
                    ExternalJob.seniority,
                    ExternalJob.is_demo,
                    IngestionSource.key,
                )
                .join(IngestionSource, IngestionSource.id == ExternalJob.source_id)
                .where(ExternalJob.status == ExternalJobStatus.ACTIVE)
            )
        ).all()
    value = lambda v: getattr(v, "value", v)  # noqa: E731
    listings = pd.DataFrame(
        [
            {
                "source": "platform",
                "workplace": value(w),
                "seniority": value(s) or "unknown",
                "demo": d,
            }
            for w, s, d in jobs
        ]
        + [
            {"source": k, "workplace": value(w), "seniority": value(s) or "unknown", "demo": d}
            for w, s, d, k in ext
        ]
    )
    return {"listings": listings}


def _md_table(table: pd.DataFrame) -> str:
    head = "| " + " | ".join([str(table.index.name or ""), *map(str, table.columns)]) + " |"
    rule = "|" + "---|" * (len(table.columns) + 1)
    rows = [
        "| " + " | ".join([str(i), *map(str, r)]) + " |"
        for i, r in zip(table.index, table.values, strict=True)
    ]
    return "\n".join([head, rule, *rows])


def _style():
    import matplotlib

    matplotlib.use("Agg")
    import seaborn as sns

    sns.set_theme(
        style="whitegrid",
        rc={
            "axes.edgecolor": "#d9d9d9",
            "grid.color": "#ececec",
            "axes.labelcolor": MUTED,
            "xtick.color": MUTED,
            "ytick.color": MUTED,
            "text.color": INK,
            "font.size": 10,
            "axes.titleweight": "bold",
            "axes.titlesize": 11,
        },
    )
    return sns


def build_report(out_dir: Path, seed: int = 7, live: dict[str, pd.DataFrame] | None = None) -> dict:
    sns = _style()
    import matplotlib.pyplot as plt

    out_dir.mkdir(parents=True, exist_ok=True)
    f = synthetic_frames(seed)
    people, jobs, pairs, skills = f["people"], f["jobs"], f["pairs"], f["skills"]
    charts: list[tuple[str, str]] = []

    def save(fig, name: str, caption: str) -> None:
        fig.tight_layout()
        fig.savefig(out_dir / name, dpi=160)
        plt.close(fig)
        charts.append((name, caption))

    # 1. Experience distribution
    fig, ax = plt.subplots(figsize=(6.4, 3.4))
    sns.histplot(people["years"].dropna(), bins=range(0, 27), color=BLUE, edgecolor="white", ax=ax)
    ax.set(title="Years of experience — SYNTHETIC people", xlabel="years", ylabel="people")
    yrs = people["years"].dropna()
    save(
        fig,
        "experience.png",
        f"Right-skewed: median {yrs.median():.0f} years, "
        f"{(yrs < 6).mean():.0%} of people have under 6 years.",
    )

    # 2. Positive rate by required-skill coverage (the strongest single signal)
    pairs["coverage_bin"] = pd.cut(
        pairs["required_coverage"],
        [-0.01, 0.25, 0.5, 0.75, 0.99, 1.0],
        labels=["0–25%", "25–50%", "50–75%", "75–99%", "100%"],
    )
    rate = (
        pairs.groupby("coverage_bin", observed=False)["label"].agg(["mean", "size"]).reset_index()
    )
    fig, ax = plt.subplots(figsize=(6.4, 3.4))
    sns.barplot(data=rate, x="coverage_bin", y="mean", color=BLUE, ax=ax, width=0.6)
    for i, row in rate.iterrows():
        ax.text(
            i,
            row["mean"] + 0.01,
            f"{row['mean']:.0%}\nn={row['size']}",
            ha="center",
            va="bottom",
            fontsize=8,
            color=MUTED,
        )
    ax.set(
        title="Shortlist rate by required-skill coverage — SYNTHETIC labels",
        xlabel="share of required skills the person has",
        ylabel="shortlist rate",
        ylim=(0, 1.05),
    )
    save(
        fig,
        "coverage_vs_label.png",
        "Shortlist rate climbs steeply with coverage — skills dominate the simulated decision.",
    )

    # 3. Feature correlation
    corr = pairs[[*FEATURE_KEYS, "label"]].corr()
    fig, ax = plt.subplots(figsize=(7.2, 5.8))
    sns.heatmap(
        corr,
        cmap=sns.diverging_palette(250, 25, as_cmap=True),
        center=0,
        vmin=-1,
        vmax=1,
        annot=True,
        fmt=".2f",
        annot_kws={"size": 7},
        linewidths=2,
        linecolor="white",
        cbar_kws={"shrink": 0.7},
        ax=ax,
    )
    ax.set_title("Feature correlations (with label) — SYNTHETIC pairs")
    r_ct = corr.loc["required_coverage", "text_similarity"]
    save(
        fig,
        "correlation.png",
        f"Required coverage and text similarity correlate at {r_ct:.2f}; the regularised model "
        "keeps both and the weight-direction check guards against collinearity flipping signs.",
    )

    # 4. Skills supply vs demand
    top = skills.assign(
        gap=skills["demand"] / skills["demand"].sum() - skills["supply"] / skills["supply"].sum()
    )
    top = top.reindex(top["gap"].abs().sort_values(ascending=False).index).head(12)
    fig, ax = plt.subplots(figsize=(6.4, 4.2))
    colors = [ORANGE if g > 0 else BLUE for g in top["gap"]]
    ax.barh(top.index[::-1], top["gap"][::-1] * 100, color=colors[::-1], height=0.6)
    ax.axvline(0, color=MUTED, linewidth=1)
    ax.set(
        title="Skill demand minus supply (share points) — SYNTHETIC",
        xlabel="← more common in profiles   |   more common in jobs →",
    )
    save(fig, "skill_gap.png", "Orange: asked for more than people list it. Blue: the reverse.")

    # 5. Shortlist rate by job seniority and workplace (group view used in model evaluation)
    grp = pairs.groupby(["seniority", "workplace"])["label"].mean().unstack()
    grp = grp.reindex(["intern", "junior", "mid", "senior", "lead"])
    fig, ax = plt.subplots(figsize=(6.4, 3.4))
    sns.heatmap(
        grp,
        cmap=sns.light_palette(BLUE, as_cmap=True),
        annot=True,
        fmt=".0%",
        linewidths=2,
        linecolor="white",
        cbar=False,
        ax=ax,
    )
    ax.set(title="Shortlist rate by job level × workplace — SYNTHETIC", xlabel="", ylabel="")
    by_wp = pairs.groupby("workplace")["label"].mean()
    save(
        fig,
        "groups.png",
        f"Remote roles are shortlisted at {by_wp.get('remote', 0):.0%} vs "
        f"{by_wp.get('onsite', 0):.0%} on-site: the simulator penalises on-site roles in another "
        "country and workplace mismatches.",
    )

    quality = {
        "people_missing_years": int(people["years"].isna().sum()),
        "people_missing_location": int(people["location"].isna().sum()),
        "people_without_pay": int((~people["has_pay"]).sum()),
        "jobs_without_pay": int((~jobs["has_pay"]).sum()),
        "duplicate_pairs": int(pairs.duplicated(["candidate", "job"]).sum()),
        "features_out_of_range": int(
            ((pairs[list(FEATURE_KEYS)] < 0) | (pairs[list(FEATURE_KEYS)] > 1)).sum().sum()
        ),
    }
    summary = {
        "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "dataset": "synthetic-job-fit v1.0 (synthetic demo data)",
        "seed": seed,
        "people": len(people),
        "jobs": len(jobs),
        "pairs": len(pairs),
        "positive_rate": round(float(pairs["label"].mean()), 4),
        "quality": quality,
        "label_by_coverage": {
            str(r["coverage_bin"]): round(float(r["mean"]), 3) for _, r in rate.iterrows()
        },
    }

    lines = [
        "# EDA report — job-fit data",
        "",
        f"Generated {summary['generated_at']}. **The first section uses synthetic demo data** "
        "(`app/ml/synthetic.py`): no real people, listings or hiring outcomes.",
        "",
        "## Synthetic training data",
        "",
        f"- {len(people)} people, {len(jobs)} jobs, {len(pairs)} labelled pairs, positive rate "
        f"{summary['positive_rate']:.1%}.",
        "- Data quality: "
        + ", ".join(f"{k.replace('_', ' ')} = {v}" for k, v in quality.items())
        + ".",
        "",
        "| Required-skill coverage | Shortlist rate |",
        "|---|---|",
        *[f"| {k} | {v:.0%} |" for k, v in summary["label_by_coverage"].items()],
        "",
    ]
    for name, caption in charts:
        lines += [f"![{caption}]({name})", "", f"*{caption}*", ""]

    if live is not None:
        listings = live["listings"]
        summary["live"] = {
            "listings": len(listings),
            "demo": int(listings["demo"].sum()) if len(listings) else 0,
        }
        lines += ["## Live listings (database)", ""]
        if listings.empty:
            lines += ["No live listings yet.", ""]
        else:
            table = listings.groupby(["source", "workplace"]).size().unstack(fill_value=0)
            lines += [_md_table(table), ""]
            lines += [
                f"{summary['live']['demo']} of {len(listings)} live listings are labelled demo.",
                "",
            ]
            fig, ax = plt.subplots(figsize=(6.4, 3.2))
            order = listings["seniority"].value_counts().index
            sns.countplot(data=listings, y="seniority", order=order, color=BLUE, ax=ax, width=0.6)
            ax.set(title="Live listings by level", xlabel="listings", ylabel="")
            save(
                fig,
                "live_seniority.png",
                "Levels of live listings; 'unknown' when a source gives none.",
            )
            lines += ["![Live listings by level](live_seniority.png)", ""]

    (out_dir / "report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    (out_dir / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    parser.add_argument("--seed", type=int, default=7)
    parser.add_argument(
        "--live", action="store_true", help="include live listings from the database"
    )
    parser.add_argument("--out", default=None)
    args = parser.parse_args()
    out = Path(args.out or f"var/reports/eda-{datetime.now(UTC):%Y%m%d-%H%M%S}")
    live = asyncio.run(live_frames()) if args.live else None
    summary = build_report(out, args.seed, live)
    print(f"EDA report written to {out / 'report.md'} ({summary['pairs']} pairs).")


if __name__ == "__main__":
    np.seterr(all="ignore")
    main()
