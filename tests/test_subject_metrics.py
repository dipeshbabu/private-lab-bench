import json
import math

import pytest

from privatelabbench.privacy.formal import PrivacyBudget
from privatelabbench.privacy.subject_metrics import SubjectMetric


@pytest.mark.parametrize(
    "metric, expected",
    [("mae", [1.5, 2]), ("mse", [2.5, 4]), ("rmse", [2.5, 4])],
)
def test_subject_weighting_clips_before_squaring_and_caps_repeats(metric, expected):
    rows = [("first", 0, 1), ("second", -1e308, 1e308), ("first", 0, 10)]
    rows.extend([("first", 0, 0)] * 10000)
    query = SubjectMetric(metric, 2, 0.1, 2, error_cap=2.0)
    assert query._contributions(iter(rows)) == expected


@pytest.mark.parametrize(
    "metric, expected",
    [("tn", [0.5, 0]), ("fp", [0.5, 0]), ("tp", [0, 1]), ("fn", [0, 0])],
)
def test_binary_contributions_are_subject_fractions(metric, expected):
    rows = [("a", 0, 0), ("a", 0, 1), ("b", 1, 1)]
    assert SubjectMetric(metric, 2, 0.125, 2)._contributions(rows) == expected


@pytest.mark.parametrize(
    "rows",
    [
        [],
        [("a", 1, 1)],
        [("a", 1, 1), ("b", 0, 0), ("c", 1, 0)],
        [("a", 0, 0), ("b", 1, None)],
        [("a", 1, 0), ("b", math.inf, 1)],
        [("a", 0, 0), ("b", 0, True)],
        [("a", 1, 0), (" ", 1, 0)],
        [("a", 2, 1), ("b", 0, 0)],
        [("a", 0, 0), ("a", 1, math.nan), ("b", 1, 1)],
    ],
)
def test_invalid_rows_cannot_spend_or_release(rows):
    budget = PrivacyBudget(1)
    with pytest.raises(ValueError):
        SubjectMetric("tp", 2, 0.25, 1).release(rows, budget=budget)
    assert not budget.spends


@pytest.mark.parametrize("cap", [0, -1, True, "10", math.inf, math.nan, 1e250, 1e-250])
def test_invalid_or_unrepresentable_error_bounds(cap):
    with pytest.raises(ValueError):
        SubjectMetric("mse", 2, 0.25, 1, cap)


def test_unsupported_metric_and_no_implicit_budget():
    with pytest.raises(ValueError):
        SubjectMetric("auroc", 2, 0.1, 1)
    with pytest.raises(ValueError):
        SubjectMetric("tp", 2, 0.1, 1).release([("a", 1, 1), ("b", 0, 0)], budget=None)


def test_upstream_map_composition_and_public_fields():
    pytest.importorskip("opendp.prelude")
    rows = [("private-first", 1, 1), ("private-first", 0, 1), ("private-second", 0, 0)]
    budget = PrivacyBudget(0.875)
    for name in ("mae", "mse", "rmse", "tp", "fp", "tn", "fn"):
        cap = 2 if name in ("mae", "mse", "rmse") else None
        query = SubjectMetric(name, 2, 0.125, 2, cap)
        measurement, _ = query._query().measurement()
        assert measurement.check(2, 0.125)
        result = query.release(rows, budget=budget)
        assert 0 <= result["value"] <= (4 if name == "mse" else 2)
        assert "private-" not in json.dumps(result)
        assert "rows" not in result and "exact" not in result
    assert budget.epsilon_remaining == 0
    with pytest.raises(ValueError, match="exceeded"):
        SubjectMetric("tp", 2, 0.125, 1).release(rows, budget=budget)
