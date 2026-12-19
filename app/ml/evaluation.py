"""Forecast metrics."""

from __future__ import annotations

import numpy as np


def mean_absolute_error(actual: np.ndarray, predicted: np.ndarray) -> float:
    return float(np.mean(np.abs(actual - predicted)))


def root_mean_squared_error(actual: np.ndarray, predicted: np.ndarray) -> float:
    return float(np.sqrt(np.mean(np.square(actual - predicted))))


def symmetric_mean_absolute_percentage_error(
    actual: np.ndarray,
    predicted: np.ndarray,
) -> float | None:
    denominator = np.abs(actual) + np.abs(predicted)
    usable = denominator > 0
    if not usable.any():
        return None
    values = 2.0 * np.abs(actual[usable] - predicted[usable]) / denominator[usable]
    return float(np.mean(values) * 100.0)
