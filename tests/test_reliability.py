import math

import numpy as np
import pytest

from privatelabbench.eval.reliability import (
    classification_reliability,
    split_conformal_regression,
)


def test_top_label_ties_empty_bins_and_abstention():
    result = classification_reliability(
        ["a", "a", "c"],
        [[0.5, 0.5, 0], [0.1, 0.8, 0.1], [0, 0.2, 0.8]],
        classes=["a", "b", "c"],
        thresholds=[0.5, 0.8, 1],
    )
    assert result["ece"] == pytest.approx((0.5 + 0.6) / 3)
    first, second, last = result["risk_coverage"]
    assert first["risk"] == pytest.approx(1 / 3) and first["coverage"] == 1
    assert second["risk"] == 0.5 and second["accepted"] == 2
    assert last["risk"] is None and last["risk_interval_95"] is None
    assert len(result["diagram"]) == 2


def test_known_binary_calibration_and_shift():
    labels = ["a"] * 75 + ["b"] * 25

    def ece(p):
        return classification_reliability(
            labels, [[p, 1 - p]] * 100, classes=["a", "b"], thresholds=[0]
        )["ece"]

    assert ece(0.75) == 0
    assert ece(1.0) == 0.25


@pytest.mark.parametrize(
    "p", [[0, 0], [1.1, -0.1], [math.nan, 0], [0.9, 0.2], [True, False]]
)
def test_reject_invalid_predictions(p):
    with pytest.raises(ValueError):
        classification_reliability(["a"], [p], classes=["a", "b"], thresholds=[0.5])


def test_corrected_rank_disjointness_and_shift():
    calibration = [(str(i), i, 0) for i in range(1, 10)]
    test = [("t", 9, 0), ("u", 10, 0)]
    result = split_conformal_regression(
        calibration, test, alpha=0.1, exchangeable=False
    )
    assert result["calibration_rank"] == 9 and result["radius"] == 9
    assert result["coverage"] == 0.5 and result["interpretation"] == "descriptive_only"
    with pytest.raises(ValueError, match="overlap"):
        split_conformal_regression(
            calibration, calibration, alpha=0.1, exchangeable=True
        )
    with pytest.raises(ValueError, match="Too few"):
        split_conformal_regression(calibration[:-1], test, alpha=0.1, exchangeable=True)


def test_exchangeable_marginal_coverage_simulation():
    rng = np.random.default_rng(130)
    results = []
    for _ in range(1000):
        draws = rng.normal(size=20)
        result = split_conformal_regression(
            [(str(i), x, 0) for i, x in enumerate(draws[:-1])],
            [("holdout", draws[-1], 0)],
            alpha=0.1,
            exchangeable=True,
        )
        results.append(result["coverage"])
    assert 0.86 <= np.mean(results) <= 0.94
