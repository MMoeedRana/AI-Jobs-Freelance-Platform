"""The job-fit model: TF-IDF text similarity + structured features → logistic regression.

Logistic regression is deliberately chosen over the (slightly stronger) gradient-boosting
comparison model: each feature's contribution to a score is exact and additive, so explanations
are faithful rather than approximated.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from app.ml.features import (
    FEATURE_BY_KEY,
    FEATURE_KEYS,
    CandidateSnapshot,
    FeatureBuilder,
    JobSnapshot,
)

ARTIFACT_FORMAT = 1

# Probability bands shown to people instead of a falsely precise percentage.
BANDS: tuple[tuple[float, str, str], ...] = (
    (0.60, "strong", "Strong fit"),
    (0.35, "good", "Good fit"),
    (0.15, "partial", "Partial fit"),
    (0.0, "low", "Low fit"),
)


def band(probability: float) -> tuple[str, str]:
    for cut, key, label in BANDS:
        if probability >= cut:
            return key, label
    return "low", "Low fit"


def make_estimator(alpha: float) -> Pipeline:
    return Pipeline(
        [
            ("scale", StandardScaler()),
            ("clf", LogisticRegression(alpha=alpha, max_iter=2000)),
        ]
    )


@dataclass
class Contribution:
    key: str
    label: str
    value: float  # the raw feature value in [0, 1]
    contribution: float  # log-odds relative to an average pair
    text: str


class JobFitModel:
    """Everything needed at inference time, pickled as one artifact."""

    def __init__(
        self,
        builder: FeatureBuilder,
        estimator: Pipeline,
        threshold: float,
        feature_keys: Sequence[str] = FEATURE_KEYS,
    ) -> None:
        self.format = ARTIFACT_FORMAT
        self.builder = builder
        self.estimator = estimator
        self.threshold = float(threshold)
        self.feature_keys = tuple(feature_keys)

    def features(self, pairs: Sequence[tuple[CandidateSnapshot, JobSnapshot]]) -> np.ndarray:
        return self.builder.transform(pairs)

    def predict(self, X: np.ndarray) -> np.ndarray:
        if len(X) == 0:
            return np.zeros(0)
        return self.estimator.predict_proba(X)[:, 1]

    @property
    def weights(self) -> dict[str, float]:
        clf: LogisticRegression = self.estimator.named_steps["clf"]
        return dict(zip(self.feature_keys, clf.coef_[0].tolist(), strict=True))

    def explain(self, x: np.ndarray, top: int = 4) -> list[Contribution]:
        """Exact per-feature log-odds contributions for one row, largest first."""
        scaler: StandardScaler = self.estimator.named_steps["scale"]
        clf: LogisticRegression = self.estimator.named_steps["clf"]
        z = (x - scaler.mean_) / np.where(scaler.scale_ == 0, 1, scaler.scale_)
        parts = clf.coef_[0] * z
        out = []
        for key, value, part in zip(self.feature_keys, x, parts, strict=True):
            feature = FEATURE_BY_KEY[key]
            out.append(
                Contribution(
                    key=key,
                    label=feature.label,
                    value=round(float(value), 3),
                    contribution=round(float(part), 3),
                    text=feature.up if part >= 0 else feature.down,
                )
            )
        out.sort(key=lambda c: abs(c.contribution), reverse=True)
        return [c for c in out if abs(c.contribution) >= 0.05][:top]
