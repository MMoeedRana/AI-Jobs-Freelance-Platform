"""Job-fit model: features, synthetic data, training/evaluation discipline, artifact safety."""

from __future__ import annotations

import hashlib

import numpy as np
import pytest

from app.ml.features import (
    FEATURE_KEYS,
    CandidateSnapshot,
    FeatureBuilder,
    JobSnapshot,
    experience_gaps,
    location_fit,
    pay_fit,
    skill_overlap,
    workplace_fit,
)
from app.ml.model import band
from app.ml.occupations import OCCUPATIONS
from app.ml.synthetic import generate
from app.ml.train import serialize, synthetic_training_set, train_job_fit
from app.scripts.seed import SKILLS
from app.services.skills import slugify_skill


def test_occupation_skills_exist_in_taxonomy():
    names = {name for name, _cat, _aliases in SKILLS}
    for occ in OCCUPATIONS:
        for skill in (*occ.core, *occ.optional):
            assert skill in names, f"{occ.key}: {skill} is not in the seeded taxonomy"


def test_feature_functions():
    c = CandidateSnapshot(
        skills={"python": 4, "sql": 2},
        years=3,
        workplaces=("remote",),
        location="Lahore, Pakistan",
        pay_min=1000,
        currency="USD",
        pay_period="month",
    )
    j = JobSnapshot(
        required=("python", "sql", "docker"),
        nice=("redis",),
        seniority="mid",
        workplace="onsite",
        location="Karachi, Pakistan",
        salary_max=12000,
        currency="USD",
        pay_period="year",
    )
    f = skill_overlap(c, j)
    assert f["required_coverage"] == pytest.approx(2 / 3)
    assert f["nice_coverage"] == 0
    assert f["skill_depth"] == pytest.approx((4 + 2) / 10)
    assert experience_gaps(3, "mid") == (0.0, 0.0)
    assert experience_gaps(0, "senior")[0] == pytest.approx(1.0)
    assert experience_gaps(30, "junior")[1] == pytest.approx(1.0)
    assert workplace_fit(("remote",), "onsite") == 0.0 and workplace_fit((), "onsite") == 0.5
    assert location_fit("Lahore, Pakistan", "remote", None) == 1.0
    assert location_fit("Lahore, Pakistan", "onsite", "Lahore, Pakistan") == 1.0
    assert location_fit("Lahore, Pakistan", "onsite", "Karachi, Pakistan") == 0.4
    assert location_fit("Berlin, Germany", "onsite", "Karachi, Pakistan") == 0.0
    assert pay_fit(c, j) == pytest.approx(1.0)  # 12000/yr = 1000/month
    assert pay_fit(
        c, JobSnapshot(required=(), salary_max=500, currency="USD", pay_period="month")
    ) == pytest.approx(0.25)
    # Different currencies are not compared.
    assert (
        pay_fit(c, JobSnapshot(required=(), salary_max=9, currency="EUR", pay_period="month"))
        == 0.5
    )


def test_feature_builder_text_similarity():
    a = CandidateSnapshot(skills={}, text="Frontend developer building React interfaces")
    b = CandidateSnapshot(skills={}, text="Accountant preparing financial statements")
    job = JobSnapshot(
        required=(), title="React Frontend Engineer", text="Build React interfaces for our frontend"
    )
    builder = FeatureBuilder().fit(
        [
            "react frontend interfaces",
            "react frontend developer",
            "financial statements accountant",
            "accountant financial",
        ]
    )
    X = builder.transform([(a, job), (b, job)])
    sim = X[:, FEATURE_KEYS.index("text_similarity")]
    assert sim[0] > 0.3 > sim[1]
    assert ((X >= 0) & (X <= 1)).all()


def test_synthetic_dataset_is_labelled_and_reproducible():
    one, two = generate(3, 60, 50, 10), generate(3, 60, 50, 10)
    assert one.pairs.equals(two.pairs)
    prov = one.provenance()
    assert prov["kind"] == "synthetic" and "Synthetic" in prov["notice"]
    assert 0.05 < prov["positive_rate"] < 0.6
    # Skill names in snapshots are taxonomy slugs.
    slugs = {slugify_skill(n) for n, _c, _a in SKILLS}
    assert all(s in slugs for c in one.candidates for s in c.snapshot.skills)


def test_training_beats_baselines_and_keeps_test_untouched():
    out = train_job_fit(synthetic_training_set(seed=5, small=True), seed=5)
    m = out.metrics
    split = m["split"]
    assert split["unit"] == "person"
    assert split["train"] + split["validation"] + split["test"] == out.dataset["pairs"]
    b = m["baselines"]
    assert b["logistic_regression"]["roc_auc"] > b["skills_only"]["roc_auc"]
    assert b["logistic_regression"]["roc_auc"] > b["random"]["roc_auc"] + 0.2
    assert m["test"]["roc_auc"] > 0.8
    assert {"precision_at_5", "recall_at_5", "ndcg_at_5"} <= set(m["test"])
    assert m["sanity"]["sign_violations"] == []
    assert {"seniority", "workplace", "job_family"} <= set(m["per_group"])
    assert m["curves"]["calibration"] and m["curves"]["pr"]
    assert "Synthetic demo data" in out.card and "not** real-world" in out.card

    # Explanations are exact: contributions + intercept reproduce the model's log-odds.
    model = out.model
    data = synthetic_training_set(seed=5, small=True)
    row = data.pairs.iloc[0]
    x = model.features([(data.candidates[row.candidate], data.jobs[row.job])])[0]
    scaler, clf = model.estimator.named_steps["scale"], model.estimator.named_steps["clf"]
    z = (x - scaler.mean_) / scaler.scale_
    logit = clf.intercept_[0] + float(np.dot(clf.coef_[0], z))
    assert model.predict(x[None, :])[0] == pytest.approx(1 / (1 + np.exp(-logit)))
    for reason in model.explain(x, top=10):
        assert reason.text and reason.label


def test_bands():
    assert band(0.9)[0] == "strong" and band(0.4)[0] == "good"
    assert band(0.2)[0] == "partial" and band(0.01)[0] == "low"


async def test_artifact_checksum_is_enforced(tmp_path):
    from app.ml import registry
    from app.models import ModelStatus, ModelVersion
    from app.services.storage import get_storage

    out = train_job_fit(synthetic_training_set(seed=9, small=True), seed=9)
    blob = serialize(out.model)
    await get_storage().put("ml/test/tampered", blob + b"x", "application/octet-stream")
    row = ModelVersion(
        name="job-fit",
        version="job-fit-test-tampered",
        status=ModelStatus.CANDIDATE,
        dataset_kind="synthetic",
        artifact_key="ml/test/tampered",
        artifact_sha256=hashlib.sha256(blob).hexdigest(),
    )
    with pytest.raises(registry.ArtifactError):
        await registry.load_artifact(row)


def test_eda_report(tmp_path):
    pytest.importorskip("seaborn")
    from app.ml.eda import build_report

    summary = build_report(tmp_path, seed=7)
    report = (tmp_path / "report.md").read_text()
    assert "synthetic demo data" in report and summary["quality"]["features_out_of_range"] == 0
    assert summary["quality"]["duplicate_pairs"] == 0
    for png in ("experience.png", "coverage_vs_label.png", "correlation.png", "skill_gap.png"):
        assert (tmp_path / png).stat().st_size > 5000
