"""Training pipeline for the job-fit model.

    python -m app.ml.train                 # train on the synthetic dataset, register as candidate
    python -m app.ml.train --activate      # ... and make it the serving version
    python -m app.ml.train --source platform   # real feedback (refuses until there is enough)

Steps: dataset → split by person (60/20/20, no person in two splits) → TF-IDF fitted on training
text only → regularisation chosen on validation (with a weight-direction sanity check) → threshold
chosen on validation → refit on train+validation → one evaluation on the untouched test split,
against baselines → artifact + model card → model registry.
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import io
import logging
import platform as _platform
import time
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime

import joblib
import numpy as np
import pandas as pd
import sklearn
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.metrics import average_precision_score, roc_auc_score
from sklearn.model_selection import GroupShuffleSplit

from app.ml import evaluate as ev
from app.ml.features import (
    FEATURE_BY_KEY,
    FEATURE_KEYS,
    CandidateSnapshot,
    FeatureBuilder,
    JobSnapshot,
    candidate_text,
    job_text,
)
from app.ml.model import BANDS, JobFitModel, make_estimator

logger = logging.getLogger("nuvra.ml")

MODEL_NAME = "job-fit"
ALPHAS = (1.0, 10.0, 100.0)
K = 5


class InsufficientData(Exception):
    pass


@dataclass
class TrainingSet:
    """Snapshots plus labelled pairs. `pairs` needs: candidate, job, label and group columns."""

    kind: str  # synthetic | platform
    candidates: dict[int | str, CandidateSnapshot]
    jobs: dict[int | str, JobSnapshot]
    pairs: pd.DataFrame
    provenance: dict


@dataclass
class TrainingOutput:
    model: JobFitModel
    metrics: dict
    params: dict
    dataset: dict
    card: str
    algorithm: str = "TF-IDF cosine + logistic regression (scikit-learn)"
    seconds: float = 0.0
    features: list = field(default_factory=list)


def synthetic_training_set(seed: int = 7, small: bool = False) -> TrainingSet:
    from app.ml.synthetic import generate

    ds = generate(seed, 220, 160, 20) if small else generate(seed)
    return TrainingSet(
        kind="synthetic",
        candidates={c.id: c.snapshot for c in ds.candidates},
        jobs={j.id: j.snapshot for j in ds.jobs},
        pairs=ds.pairs,
        provenance=ds.provenance(),
    )


def _split(pairs: pd.DataFrame, seed: int) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    groups = pairs["candidate"].to_numpy()
    outer = GroupShuffleSplit(n_splits=1, test_size=0.2, random_state=seed)
    rest, test = next(outer.split(pairs, groups=groups))
    inner = GroupShuffleSplit(n_splits=1, test_size=0.25, random_state=seed + 1)
    tr, va = next(inner.split(rest, groups=groups[rest]))
    return rest[tr], rest[va], test


def _sign_violations(model: JobFitModel) -> list[str]:
    bad = []
    for key, w in model.weights.items():
        if w * FEATURE_BY_KEY[key].direction < -0.02:
            bad.append(key)
    return bad


def train_job_fit(data: TrainingSet, seed: int = 7) -> TrainingOutput:
    start = time.perf_counter()
    pairs = data.pairs.reset_index(drop=True)
    if pairs["label"].nunique() < 2:
        raise InsufficientData("Training data needs both positive and negative examples.")
    train_idx, val_idx, test_idx = _split(pairs, seed)

    # Vocabulary from training people and all job texts (jobs are shared; people are not).
    train_people = set(pairs.loc[train_idx, "candidate"])
    builder = FeatureBuilder().fit(
        [job_text(j) for j in data.jobs.values()]
        + [candidate_text(c) for k, c in data.candidates.items() if k in train_people]
    )
    pair_list = [(data.candidates[r.candidate], data.jobs[r.job]) for r in pairs.itertuples()]
    X = builder.transform(pair_list)
    y = pairs["label"].to_numpy()

    # Model selection on validation.
    trials = []
    for alpha in ALPHAS:
        est = make_estimator(alpha).fit(X[train_idx], y[train_idx])
        probe = JobFitModel(builder, est, 0.5)
        p_val = est.predict_proba(X[val_idx])[:, 1]
        trials.append(
            {
                "alpha": alpha,
                "val_average_precision": round(
                    float(average_precision_score(y[val_idx], p_val)), 4
                ),
                "sign_violations": _sign_violations(probe),
                "p_val": p_val,
            }
        )
    sane = [t for t in trials if not t["sign_violations"]] or trials
    best = max(sane, key=lambda t: t["val_average_precision"])
    threshold = ev.choose_threshold(y[val_idx], best["p_val"])
    validation = ev.classification(y[val_idx], best["p_val"], threshold) | ev.ranking(
        pairs.loc[val_idx, "candidate"].to_numpy(), y[val_idx], best["p_val"], K
    )

    # Refit on train + validation, evaluate once on test.
    fit_idx = np.concatenate([train_idx, val_idx])
    estimator = make_estimator(best["alpha"]).fit(X[fit_idx], y[fit_idx])
    model = JobFitModel(builder, estimator, threshold)
    p_test = model.predict(X[test_idx])
    y_test = y[test_idx]
    g_test = pairs.loc[test_idx, "candidate"].to_numpy()
    test = ev.classification(y_test, p_test, threshold) | ev.ranking(g_test, y_test, p_test, K)

    def summary(p: np.ndarray) -> dict:
        return {
            "roc_auc": round(float(roc_auc_score(y_test, p)), 4),
            "average_precision": round(float(average_precision_score(y_test, p)), 4),
            **{k: v for k, v in ev.ranking(g_test, y_test, p, K).items() if k != "people"},
        }

    col = {k: i for i, k in enumerate(FEATURE_KEYS)}
    gbm = HistGradientBoostingClassifier(random_state=seed, max_iter=200).fit(
        X[fit_idx], y[fit_idx]
    )
    rng = np.random.default_rng(seed)
    baselines = {
        "random": summary(rng.random(len(test_idx))),
        "skills_only": summary(X[test_idx, col["required_coverage"]]),
        "text_only": summary(X[test_idx, col["text_similarity"]]),
        "gradient_boosting": summary(gbm.predict_proba(X[test_idx])[:, 1]),
        "logistic_regression": summary(p_test),
    }

    test_frame = pairs.loc[test_idx].reset_index(drop=True)
    group_cols = [c for c in ("seniority", "workplace", "job_family") if c in test_frame]
    metrics = {
        "test": test,
        "validation": validation,
        "baselines": baselines,
        "curves": ev.curves(y_test, p_test),
        "per_group": {c: ev.per_group(test_frame, c, p_test, threshold) for c in group_cols},
        "weights": [
            {"key": k, "label": FEATURE_BY_KEY[k].label, "weight": round(w, 4)}
            for k, w in model.weights.items()
        ],
        "selection": [{k: v for k, v in t.items() if k != "p_val"} for t in trials],
        "sanity": {"sign_violations": _sign_violations(model)},
        "split": {
            "unit": "person",
            "train": len(train_idx),
            "validation": len(val_idx),
            "test": len(test_idx),
            "train_people": len(train_people),
            "test_people": len(set(g_test)),
        },
        "k": K,
    }
    params = {
        "alpha": best["alpha"],
        "alphas_tried": list(ALPHAS),
        "threshold": round(threshold, 4),
        "seed": seed,
        "tfidf": {"ngram_range": [1, 2], "min_df": 2, "sublinear_tf": True},
        "bands": [{"min": cut, "key": key, "label": label} for cut, key, label in BANDS],
        "versions": {
            "python": _platform.python_version(),
            "scikit_learn": sklearn.__version__,
            "numpy": np.__version__,
            "pandas": pd.__version__,
        },
    }
    out = TrainingOutput(
        model=model,
        metrics=metrics,
        params=params,
        dataset=data.provenance,
        card="",
        seconds=round(time.perf_counter() - start, 2),
        features=[
            {"key": k, "label": FEATURE_BY_KEY[k].label, "direction": FEATURE_BY_KEY[k].direction}
            for k in FEATURE_KEYS
        ],
    )
    out.card = model_card(out)
    return out


def model_card(out: TrainingOutput) -> str:
    t, d, b = out.metrics["test"], out.dataset, out.metrics["baselines"]
    synthetic = d.get("kind") == "synthetic"
    lines = [
        "# Model card — job-fit",
        "",
        "## Purpose",
        "Ranks open jobs for a signed-in candidate and explains each suggestion. The score is "
        "advisory: it orders a list the person can still browse in full. It is never used to "
        "accept, reject or rank applicants for employers.",
        "",
        "## Data",
        f"- Dataset: **{d.get('name', d.get('kind'))}** v{d.get('version', '-')} "
        f"({d.get('pairs')} labelled pairs, {d.get('candidates')} people, {d.get('jobs')} jobs, "
        f"positive rate {d.get('positive_rate')}).",
    ]
    if synthetic:
        lines += [
            "- **Synthetic demo data.** People, jobs and labels are generated by "
            "`app/ml/synthetic.py`; labels come from a documented simulator of recruiter "
            "shortlisting with noise. Metrics below show that the pipeline works; they are **not** "
            "real-world accuracy.",
        ]
    else:
        lines += ["- Labels from real on-platform feedback (applies, saves, dismissals)."]
    lines += [
        "",
        "## Inputs",
        "Job-relevant signals only: "
        + ", ".join(f["label"].lower() for f in out.features)
        + ". No name, age, gender, photo, nationality, school or other personal trait is used.",
        "",
        "## Method",
        f"{out.algorithm}. Split by person 60/20/20; regularisation alpha={out.params['alpha']} "
        f"chosen on validation; decision threshold {out.params['threshold']} chosen on "
        "validation; final fit on train+validation; one evaluation on the untouched test split.",
        "",
        "## Test results",
        f"- ROC-AUC {t['roc_auc']}, average precision {t['average_precision']}, "
        f"Brier {t['brier']}, F1 {t['f1']} at the chosen threshold.",
        f"- Ranking: Precision@{K} {t[f'precision_at_{K}']}, Recall@{K} {t[f'recall_at_{K}']}, "
        f"NDCG@{K} {t[f'ndcg_at_{K}']} over {t['people']} test people.",
        "",
        "| Model | ROC-AUC | Avg precision | NDCG@5 |",
        "|---|---|---|---|",
    ]
    for name, m in b.items():
        lines.append(
            f"| {name.replace('_', ' ')} | {m['roc_auc']} | {m['average_precision']} | "
            f"{m[f'ndcg_at_{K}']} |"
        )
    lines += [
        "",
        "Logistic regression is served instead of gradient boosting because its explanations are "
        "exact; the accuracy difference is reported above so the trade-off is visible.",
        "",
        "## Limitations",
        "- Skills are self-reported or extracted from a CV the person approved; missing skills on "
        "a profile lower the score.",
        "- Text similarity favours people who describe themselves in the listing's words.",
        "- Group results (by seniority, workplace and job family) are in the metrics; review them "
        "before activating a version.",
    ]
    if out.metrics["sanity"]["sign_violations"]:
        lines.append(
            "- Weight-direction check failed for: "
            + ", ".join(out.metrics["sanity"]["sign_violations"])
        )
    return "\n".join(lines) + "\n"


def serialize(model: JobFitModel) -> bytes:
    buf = io.BytesIO()
    joblib.dump({"format": model.format, "model": model}, buf, compress=3)
    return buf.getvalue()


def make_version(data: bytes) -> str:
    now = datetime.now(UTC)
    return f"{MODEL_NAME}-{now:%Y%m%d-%H%M%S}-{hashlib.sha256(data).hexdigest()[:8]}"


# ── Registry integration ───────────────────────────────────────────────────────


async def train_and_register(
    *,
    source: str = "synthetic",
    seed: int = 7,
    small: bool = False,
    activate: bool = False,
    trained_by_id: uuid.UUID | None = None,
    version_id: uuid.UUID | None = None,
) -> uuid.UUID:
    """Train, store the artifact and record a ModelVersion. Returns its id.

    With ``version_id`` an existing TRAINING row (created when staff queued the job) is filled in.
    """
    from app.db.session import standalone_session
    from app.ml import registry
    from app.models import ModelStatus, ModelVersion
    from app.services.storage import get_storage

    async with standalone_session() as db:
        row = await db.get(ModelVersion, version_id) if version_id else None
        if row is None:
            row = ModelVersion(
                name=MODEL_NAME,
                version=f"{MODEL_NAME}-pending-{uuid.uuid4().hex[:12]}",
                status=ModelStatus.TRAINING,
                dataset_kind=source,
                trained_by_id=trained_by_id,
            )
            db.add(row)
            await db.commit()
        try:
            if source == "platform":
                data = await registry.platform_training_set(db)
            else:
                data = synthetic_training_set(seed, small)
            out = await asyncio.to_thread(train_job_fit, data, seed)
            blob = serialize(out.model)
            version = make_version(blob)
            key = f"ml/{MODEL_NAME}/{version}"
            await get_storage().put(key, blob, "application/octet-stream")
            row.version = version
            row.status = ModelStatus.CANDIDATE
            row.algorithm = out.algorithm
            row.dataset_kind = data.kind
            row.dataset = out.dataset
            row.params = out.params
            row.features = out.features
            row.metrics = out.metrics | {"training_seconds": out.seconds}
            row.model_card = out.card
            row.artifact_key = key
            row.artifact_sha256 = hashlib.sha256(blob).hexdigest()
            row.artifact_bytes = len(blob)
            row.trained_at = datetime.now(UTC)
            row.error = None
            await db.commit()
            if activate:
                await registry.activate(db, row, actor_id=trained_by_id)
                await db.commit()
            logger.info(
                "model trained",
                extra={"version": version, "seconds": out.seconds, "dataset": data.kind},
            )
            return row.id
        except InsufficientData as exc:
            row.status = ModelStatus.FAILED
            row.error = str(exc)[:500]
            await db.commit()
            raise
        except Exception as exc:
            logger.exception("model training failed")
            row.status = ModelStatus.FAILED
            row.error = f"{type(exc).__name__}: training failed"
            await db.commit()
            raise


async def _main(args: argparse.Namespace) -> None:
    from app.db.session import dispose_engine

    try:
        vid = await train_and_register(
            source=args.source, seed=args.seed, small=args.small, activate=args.activate
        )
        print(f"Registered model version {vid}{' (active)' if args.activate else ''}.")
    except InsufficientData as exc:
        raise SystemExit(str(exc)) from exc
    finally:
        await dispose_engine()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    parser.add_argument("--source", choices=["synthetic", "platform"], default="synthetic")
    parser.add_argument("--seed", type=int, default=7)
    parser.add_argument("--small", action="store_true", help="small synthetic set (fast, for CI)")
    parser.add_argument("--activate", action="store_true", help="serve this version")
    asyncio.run(_main(parser.parse_args()))
