"""Regression and classification evaluation metrics using NumPy."""

from __future__ import annotations

import numpy as np


def regression_metrics(y_true, y_pred) -> dict[str, float]:
    truth, pred = np.asarray(y_true, dtype=float), np.asarray(y_pred, dtype=float)
    if truth.shape != pred.shape or truth.size == 0:
        raise ValueError("Truth and prediction arrays must have matching non-empty shape")
    error = pred - truth
    denom = float(np.sum((truth - truth.mean()) ** 2))
    return {"MAE": float(np.mean(np.abs(error))), "RMSE": float(np.sqrt(np.mean(error**2))), "R2": float(1 - np.sum(error**2) / denom) if denom else float("nan")}


def classification_metrics(y_true, y_pred) -> dict[str, float]:
    truth, pred = np.asarray(y_true, dtype=bool), np.asarray(y_pred, dtype=bool)
    if truth.shape != pred.shape or truth.size == 0:
        raise ValueError("Truth and prediction arrays must have matching non-empty shape")
    tp = int(np.sum(truth & pred)); fp = int(np.sum(~truth & pred)); fn = int(np.sum(truth & ~pred))
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return {"precision": precision, "recall": recall, "F1": f1}
