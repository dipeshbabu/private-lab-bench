"""Opt-in OpenDP metrics for a fixed public roster of independent subjects."""

from __future__ import annotations

import math
from dataclasses import dataclass
from numbers import Real

from privatelabbench.privacy.opendp_backend import OpenDPBoundedMean

_CELLS = {"tn": (0, 0), "fp": (0, 1), "fn": (1, 0), "tp": (1, 1)}


def _finite(value):
    if isinstance(value, bool) or not isinstance(value, Real):
        raise ValueError("Expected finite numeric measurements")
    try:
        result = float(value)
    except OverflowError as exc:
        raise ValueError("Measurement is outside the supported range") from exc
    if not math.isfinite(result):
        raise ValueError("Expected finite numeric measurements")
    return result


@dataclass(frozen=True)
class SubjectMetric:
    """One predeclared scalar query, with a single bounded mean per subject."""

    metric: str
    public_size: int
    epsilon: float
    max_rows: int
    error_cap: float | None = None

    def __post_init__(self):
        if type(self.max_rows) is not int or self.max_rows < 1:
            raise ValueError("max_rows must be a positive integer")
        if not isinstance(self.metric, str) or self.metric not in (
            *_CELLS,
            "mae",
            "mse",
            "rmse",
        ):
            raise ValueError("Unsupported subject metric")
        if self.metric in _CELLS:
            if self.error_cap is not None:
                raise ValueError("Binary cell queries do not take an error cap")
        elif _finite(self.error_cap) <= 0:
            raise ValueError("Specify a positive public absolute error cap")
        self._query()

    def _query(self):
        upper = 1.0 if self.metric in _CELLS else float(self.error_cap)
        if self.metric in ("mse", "rmse"):
            upper *= upper
        return OpenDPBoundedMean(
            "subject-" + self.metric,
            0.0,
            upper,
            self.public_size,
            _finite(self.epsilon),
        )

    def _contributions(self, rows):
        # The caller fixes the within-subject row order before looking at outcomes.
        # Keep only running means and counters. Extra rows cannot displace another
        # subject, and normalization avoids summing very large squared errors.
        subjects = {}
        for subject, actual, predicted in rows:
            if (
                not isinstance(subject, str)
                or not subject
                or subject.strip() != subject
            ):
                raise ValueError("A nonempty local subject identifier is required")
            actual, predicted = _finite(actual), _finite(predicted)
            if self.metric in _CELLS:
                if actual not in (0, 1) or predicted not in (0, 1):
                    raise ValueError(
                        "Binary cells require zero/one targets and predictions"
                    )
                value = float((actual, predicted) == _CELLS[self.metric])
            else:
                value = min(abs(actual - predicted), float(self.error_cap))
                if self.metric != "mae":
                    value *= value
            count, mean = subjects.get(subject, (0, 0.0))
            if count < self.max_rows:
                count += 1
                subjects[subject] = count, mean + (value - mean) / count
                if len(subjects) > self.public_size:
                    raise ValueError(
                        "Input differs from the declared public roster size"
                    )
        if len(subjects) != self.public_size:
            raise ValueError("Input differs from the declared public roster size")
        return [mean for _, mean in subjects.values()]

    def release(self, rows, *, budget):
        """Release a noisy subject-weighted metric under an explicit shared ledger."""
        query = self._query()
        noisy = query.release(self._contributions(rows), budget=budget)
        value = min(max(noisy.value, 0.0), noisy.upper)
        if self.metric == "rmse":
            value = math.sqrt(value)
        elif self.metric in _CELLS:
            value *= self.public_size
        return {
            "schema_version": "opendp-subject-metric/v1",
            "backend": "opendp",
            "backend_version": noisy.backend_version,
            "metric": self.metric,
            "value": value,
            "adjacency": "replace_one_subject_fixed_roster",
            "public_size": self.public_size,
            "max_rows_per_subject": self.max_rows,
            "absolute_error_cap": None
            if self.error_cap is None
            else float(self.error_cap),
            "epsilon": noisy.epsilon,
            "delta": 0.0,
        }
