import math

import numpy as np
import pytest

from privatelabbench.eval.planning import plan_evaluation
from privatelabbench.reports.integrity import verify_payload


def plan(**overrides):
    return plan_evaluation(
        **{
            "protocol_sha256": "a" * 64,
            "estimand": "mae",
            "expected_sd": 1.0,
            "half_width": 0.1,
            **overrides,
        }
    )


def test_precision_reference_and_integrity():
    record = plan()
    assert record["planned_enrollment"] == 385
    assert verify_payload(record)["valid"]
    record["assumptions"]["half_width"] = 0.5
    assert not verify_payload(record)["valid"]
    assert plan(family_size=5)["planned_enrollment"] > 385
    assert plan(missing_fraction=0.2)["planned_enrollment"] == 482


def test_superiority_power_simulation():
    result = plan(
        estimand="paired_mae_improvement", half_width=None, improvement=0.2, power=0.8
    )
    assert result["required_complete_units"] == 155
    rng = np.random.default_rng(137)
    means = rng.normal(0.2, 1 / math.sqrt(155), size=30000)
    assert np.mean(means * math.sqrt(155) > 1.64485362695) == pytest.approx(
        0.8, abs=0.012
    )


def test_cluster_imbalance_and_dependent_measurements():
    balanced = plan(mean_cluster_size=5, intracluster_correlation=0.2)
    imbalanced = plan(mean_cluster_size=5, intracluster_correlation=0.2, cluster_cv=1)
    assert imbalanced["design_effect"] == pytest.approx(2.8)
    assert imbalanced["required_complete_units"] > balanced["required_complete_units"]
    assert (
        plan(mean_cluster_size=5, intracluster_correlation=1)["required_complete_units"]
        == 385
    )


def test_rare_accuracy_and_small_design_withhold_counts():
    assert (
        plan(estimand="accuracy", expected_accuracy=0.001, expected_sd=None)[
            "planned_enrollment"
        ]
        is None
    )
    assert plan(half_width=10)["planned_enrollment"] is None


@pytest.mark.parametrize(
    "options",
    [
        {"estimand": "equivalence"},
        {"estimand": "noninferiority"},
        {"estimand": "auc"},
        {"half_width": 0},
        {"power": 0.9},
        {"alpha": math.nan},
        {"expected_sd": 0},
        {"expected_sd": True},
        {"family_size": False},
        {"missing_fraction": 1},
        {"mean_cluster_size": 1, "cluster_cv": 1},
        {"intracluster_correlation": 1.2},
        {"protocol_sha256": "unknown"},
        {"half_width": 1e-300},
    ],
)
def test_reject_impossible_or_unsupported_plans(options):
    with pytest.raises(ValueError):
        plan(**options)
