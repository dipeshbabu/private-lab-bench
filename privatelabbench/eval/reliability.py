"""Local calibration, selective classification and split-conformal diagnostics."""

from __future__ import annotations

import math
from decimal import ROUND_CEILING, Decimal

import numpy as np


def _array(values, dimensions):
    array = np.asarray(values)
    if array.ndim != dimensions or not array.size or array.dtype.kind not in "iuf":
        raise ValueError("Expected nonempty numeric measurements")
    array = array.astype(float, copy=False)
    if not np.isfinite(array).all():
        raise ValueError("Measurements must be finite")
    return array


def _wilson(hits, size):
    """Nominal two-sided 95% interval for independent binary observations."""
    if not size:
        return None
    z = 1.959963984540054
    proportion = hits / size
    center = proportion + z * z / (2 * size)
    radius = z * math.sqrt((proportion * (1 - proportion) + z * z / (4 * size)) / size)
    denominator = 1 + z * z / size
    return [
        max(0.0, (center - radius) / denominator),
        min(1.0, (center + radius) / denominator),
    ]


def classification_reliability(targets, probabilities, *, classes, thresholds, bins=10):
    """Top-label calibration and error risk at fixed confidence cutoffs."""
    if type(bins) is not int or not 1 <= bins <= 1000:
        raise ValueError("Use 1 to 1000 fixed-width confidence bins")
    if isinstance(classes, (str, bytes)):
        raise ValueError("Declare distinct ordered class labels")
    labels = tuple(classes)
    if (
        len(labels) < 2
        or any(not isinstance(x, str) or not x.strip() for x in labels)
        or len(set(labels)) != len(labels)
    ):
        raise ValueError("Declare distinct ordered class labels")
    y = tuple(targets)
    scores = _array(probabilities, 2)
    if scores.shape != (len(y), len(labels)):
        raise ValueError("Expected one probability per row and ordered class")
    if (
        (scores < 0).any()
        or (scores > 1).any()
        or not np.allclose(scores.sum(axis=1), 1, rtol=0, atol=1e-10)
    ):
        raise ValueError("Invalid class probabilities")
    indices = {name: i for i, name in enumerate(labels)}
    if any(not isinstance(x, str) or x not in indices for x in y):
        raise ValueError("Targets must match the declared labels")
    cutoffs = _array(thresholds, 1)
    if (cutoffs < 0).any() or (cutoffs > 1).any() or (np.diff(cutoffs) <= 0).any():
        raise ValueError("Provide strictly increasing confidence thresholds in [0,1]")
    predicted = scores.argmax(axis=1)
    correct = predicted == np.array([indices[x] for x in y])
    confidence = scores.max(axis=1)
    buckets = np.minimum((confidence * bins).astype(int), bins - 1)
    counts = np.bincount(buckets, minlength=bins)
    confidence_sum = np.bincount(buckets, weights=confidence, minlength=bins)
    correct_sum = np.bincount(buckets, weights=correct, minlength=bins)
    diagram = [
        {
            "bin": i,
            "count": int(n),
            "mean_confidence": float(confidence_sum[i] / n),
            "accuracy": float(correct_sum[i] / n),
        }
        for i, n in enumerate(counts)
        if n
    ]
    order = confidence.argsort()
    errors = np.concatenate(([0], np.cumsum(~correct[order])))
    curve = []
    for cutoff, start in zip(cutoffs, np.searchsorted(confidence[order], cutoffs)):
        accepted = len(y) - int(start)
        mistakes = int(errors[-1] - errors[start])
        curve.append(
            {
                "threshold": float(cutoff),
                "accepted": accepted,
                "coverage": accepted / len(y),
                "risk": mistakes / accepted if accepted else None,
                "risk_interval_95": _wilson(mistakes, accepted),
            }
        )
    return {
        "scope": "local",
        "metric": "top_label_calibration",
        "bin_count": bins,
        "ece": float(np.abs(confidence_sum - correct_sum).sum() / len(y)),
        "diagram": diagram,
        "risk_coverage": curve,
        "assumptions": ["fixed_thresholds", "independent_observations"],
    }


def _errors(rows):
    ids = set()
    errors = []
    for identifier, actual, predicted in rows:
        if (
            not isinstance(identifier, str)
            or not identifier.strip()
            or identifier != identifier.strip()
            or identifier in ids
        ):
            raise ValueError("Each independent unit requires a unique nonempty ID")
        ids.add(identifier)
        if any(
            isinstance(x, bool)
            or not isinstance(x, (int, float, np.integer, np.floating))
            for x in (actual, predicted)
        ):
            raise ValueError("Expected numeric targets and predictions")
        residual = abs(float(actual) - float(predicted))
        if not math.isfinite(residual):
            raise ValueError("Nonfinite absolute error")
        errors.append(residual)
    if not ids:
        raise ValueError("Each split must contain independent units")
    return ids, np.asarray(errors)


def split_conformal_regression(calibration, test, *, alpha, exchangeable):
    """Evaluate a fixed model using disjoint (unit ID, target, prediction) triples."""
    if (
        type(exchangeable) is not bool
        or type(alpha) not in (float, int)
        or not 0 < alpha < 1
    ):
        raise ValueError(
            "Declare exchangeability and an alpha strictly between zero and one"
        )
    cal_ids, residuals = _errors(calibration)
    rank = int(
        ((len(residuals) + 1) * (1 - Decimal(str(alpha)))).to_integral_value(
            rounding=ROUND_CEILING
        )
    )
    if rank > len(residuals):
        raise ValueError(
            "Too few calibration units for a finite interval at this alpha"
        )
    radius = float(np.partition(residuals, rank - 1)[rank - 1])
    if not math.isfinite(2 * radius):
        raise ValueError("Nonfinite prediction interval width")
    test_ids, observed = _errors(test)
    if not cal_ids.isdisjoint(test_ids):
        raise ValueError("Calibration and test units overlap")
    hits = int(np.count_nonzero(observed <= radius))
    return {
        "scope": "local",
        "method": "split_conformal_absolute_error",
        "alpha": alpha,
        "calibration_rank": rank,
        "radius": radius,
        "width": 2 * radius,
        "coverage": hits / len(observed),
        "exchangeability_declared": exchangeable,
        "interpretation": "marginal_under_exchangeability"
        if exchangeable
        else "descriptive_only",
    }
