"""Evaluation: classification, ranking (Precision@K, Recall@K, NDCG@K), calibration and
per-group error analysis. Groups are job attributes only (seniority, workplace, job family) —
no personal or protected attributes exist in the data.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.metrics import (
    average_precision_score,
    brier_score_loss,
    confusion_matrix,
    f1_score,
    log_loss,
    precision_recall_curve,
    precision_score,
    recall_score,
    roc_auc_score,
    roc_curve,
)


def _r(x: float, n: int = 4) -> float:
    return round(float(x), n)


def choose_threshold(y: np.ndarray, p: np.ndarray) -> float:
    """Threshold that maximises F1 on the validation split (never on test)."""
    precision, recall, thresholds = precision_recall_curve(y, p)
    f1 = 2 * precision * recall / np.clip(precision + recall, 1e-9, None)
    best = int(np.argmax(f1[:-1])) if len(thresholds) else 0
    return float(thresholds[best]) if len(thresholds) else 0.5


def classification(y: np.ndarray, p: np.ndarray, threshold: float) -> dict:
    pred = (p >= threshold).astype(int)
    tn, fp, fn, tp = confusion_matrix(y, pred, labels=[0, 1]).ravel()
    return {
        "roc_auc": _r(roc_auc_score(y, p)),
        "average_precision": _r(average_precision_score(y, p)),
        "brier": _r(brier_score_loss(y, p)),
        "log_loss": _r(log_loss(y, np.clip(p, 1e-6, 1 - 1e-6))),
        "precision": _r(precision_score(y, pred, zero_division=0)),
        "recall": _r(recall_score(y, pred, zero_division=0)),
        "f1": _r(f1_score(y, pred, zero_division=0)),
        "threshold": _r(threshold),
        "confusion": {"tn": int(tn), "fp": int(fp), "fn": int(fn), "tp": int(tp)},
        "positive_rate": _r(y.mean()),
        "n": len(y),
    }


def _dcg(rel: np.ndarray) -> float:
    return float(np.sum(rel / np.log2(np.arange(2, len(rel) + 2))))


def ranking(groups: np.ndarray, y: np.ndarray, p: np.ndarray, k: int = 5) -> dict:
    """Mean Precision@K, Recall@K and NDCG@K over people with at least one relevant job."""
    df = pd.DataFrame({"g": groups, "y": y, "p": p})
    precisions, recalls, ndcgs = [], [], []
    for _, g in df.groupby("g", sort=False):
        positives = int(g["y"].sum())
        if positives == 0:
            continue
        top = g.sort_values("p", ascending=False)["y"].to_numpy()[:k]
        ideal = np.sort(g["y"].to_numpy())[::-1][:k]
        precisions.append(top.sum() / k)
        recalls.append(top.sum() / positives)
        ndcgs.append(_dcg(top) / _dcg(ideal) if ideal.sum() else 0.0)
    return {
        f"precision_at_{k}": _r(np.mean(precisions) if precisions else 0),
        f"recall_at_{k}": _r(np.mean(recalls) if recalls else 0),
        f"ndcg_at_{k}": _r(np.mean(ndcgs) if ndcgs else 0),
        "people": len(precisions),
    }


def _downsample(xs: np.ndarray, ys: np.ndarray, points: int = 40) -> list[list[float]]:
    if len(xs) <= points:
        idx = np.arange(len(xs))
    else:
        idx = np.unique(np.linspace(0, len(xs) - 1, points).round().astype(int))
    return [[_r(xs[i], 3), _r(ys[i], 3)] for i in idx]


def curves(y: np.ndarray, p: np.ndarray, bins: int = 10) -> dict:
    precision, recall, _ = precision_recall_curve(y, p)
    fpr, tpr, _ = roc_curve(y, p)
    edges = np.linspace(0, 1, bins + 1)
    which = np.clip(np.digitize(p, edges[1:-1]), 0, bins - 1)
    calibration = []
    for b in range(bins):
        mask = which == b
        if mask.sum() == 0:
            continue
        calibration.append(
            {
                "predicted": _r(p[mask].mean(), 3),
                "observed": _r(y[mask].mean(), 3),
                "count": int(mask.sum()),
            }
        )
    return {
        # recall on x, precision on y
        "pr": _downsample(recall[::-1], precision[::-1]),
        "roc": _downsample(fpr, tpr),
        "calibration": calibration,
    }


def per_group(frame: pd.DataFrame, column: str, p: np.ndarray, threshold: float) -> list[dict]:
    out = []
    df = frame.assign(_p=p, _pred=(p >= threshold).astype(int))
    for value, g in df.groupby(column, sort=True):
        y = g["label"].to_numpy()
        row = {
            "group": str(value),
            "n": len(g),
            "positive_rate": _r(y.mean()),
            "predicted_positive_rate": _r(g["_pred"].mean()),
            "recall": _r(recall_score(y, g["_pred"], zero_division=0)),
            "precision": _r(precision_score(y, g["_pred"], zero_division=0)),
        }
        row["average_precision"] = (
            _r(average_precision_score(y, g["_p"])) if 0 < y.sum() < len(y) else None
        )
        out.append(row)
    return out
