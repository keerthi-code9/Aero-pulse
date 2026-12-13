"""Leakage-aware time-series dataset utilities."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class DatasetSplit:
    train: np.ndarray
    validation: np.ndarray
    test: np.ndarray


def chronological_split(n_samples: int, train_fraction: float = 0.7, validation_fraction: float = 0.15) -> DatasetSplit:
    """Split ordered samples by time/run boundary; do not randomly mix sequences."""
    if n_samples < 3 or not 0 < train_fraction < 1 or not 0 < validation_fraction < 1 or train_fraction + validation_fraction >= 1:
        raise ValueError("Need at least 3 samples and valid non-overlapping split fractions")
    train_end = int(n_samples * train_fraction)
    validation_end = int(n_samples * (train_fraction + validation_fraction))
    if train_end == 0 or validation_end == train_end or validation_end >= n_samples:
        raise ValueError("Fractions leave an empty dataset split")
    return DatasetSplit(np.arange(0, train_end), np.arange(train_end, validation_end), np.arange(validation_end, n_samples))
