"""Planning-only normal approximations for prospective evaluation protocols."""

from __future__ import annotations

import math
import re
from statistics import NormalDist

from privatelabbench.reports.integrity import attach_integrity_metadata


def _number(value):
    if type(value) not in (float, int):
        raise ValueError("Planning assumptions must be finite numbers")
    try:
        if math.isfinite(value):
            return float(value)
    except OverflowError:
        pass
    raise ValueError("Planning assumptions must be finite numbers")


def plan_evaluation(
    *,
    protocol_sha256,
    estimand,
    half_width=None,
    expected_sd=None,
    expected_accuracy=None,
    improvement=None,
    power=None,
    alpha=0.05,
    family_size=1,
    missing_fraction=0.0,
    mean_cluster_size=1.0,
    cluster_cv=0.0,
    intracluster_correlation=0.0,
):
    """Plan two-sided precision or one-sided superiority for a paired mean."""
    if not isinstance(protocol_sha256, str) or not re.fullmatch(
        "[0-9a-f]{64}", protocol_sha256
    ):
        raise ValueError("A frozen protocol SHA-256 is required")
    if type(family_size) is not int or not 1 <= family_size <= 1000000:
        raise ValueError("Invalid number of predeclared comparisons")
    alpha, missing, size, cv, rho = map(
        _number,
        (
            alpha,
            missing_fraction,
            mean_cluster_size,
            cluster_cv,
            intracluster_correlation,
        ),
    )
    if not (
        0 < alpha < 0.5
        and 0 <= missing < 1
        and size >= 1
        and cv >= 0
        and 0 <= rho <= 1
        and (size > 1 or (cv == 0 and rho == 0))
    ):
        raise ValueError("Invalid significance, missingness or cluster assumptions")
    if estimand == "accuracy":
        accuracy = _number(expected_accuracy)
        if expected_sd is not None or not 0 < accuracy < 1:
            raise ValueError("Accuracy requires an interior planning probability")
        sd = math.sqrt(accuracy * (1 - accuracy))
    elif estimand in ("mae", "paired_mae_improvement"):
        sd = _number(expected_sd)
        if expected_accuracy is not None or sd <= 0:
            raise ValueError(
                "Provide a positive standard deviation of unit contributions"
            )
    else:
        raise ValueError("Unsupported prospective estimand")
    normal = NormalDist()
    if half_width is not None:
        if power is not None or improvement is not None or _number(half_width) <= 0:
            raise ValueError(
                "Choose one positive confidence half-width or a power design"
            )
        design = "two_sided_precision"
        tail = alpha / (2 * family_size)
        offset, target = 0.0, half_width
    else:
        if (
            estimand != "paired_mae_improvement"
            or not 0.5 < _number(power) < 1
            or _number(improvement) <= 0
        ):
            raise ValueError("Power requires a positive paired superiority alternative")
        design = "one_sided_superiority_against_zero"
        tail = alpha / family_size
        offset, target = normal.inv_cdf(power), improvement
    if tail <= 0:
        raise ValueError("Significance level is outside the supported numeric range")
    z = -normal.inv_cdf(tail)
    try:
        independent = ((z + offset) * sd / target) ** 2
        inflation = 1 + ((1 + cv * cv) * size - 1) * rho
        units = math.ceil(independent * inflation / size)
        enrolled = math.ceil(units / (1 - missing))
        if not math.isfinite(inflation) or enrolled > 2**53:
            raise ValueError("Unrepresentable planning estimate")
    except (OverflowError, ValueError) as exc:
        raise ValueError(
            "Planning assumptions exceed the supported numeric range"
        ) from exc
    rare = estimand == "accuracy" and independent * min(accuracy, 1 - accuracy) < 10
    usable = units >= 2 and not rare
    return attach_integrity_metadata(
        {
            "schema_version": "prospective-evaluation-plan/v1",
            "scope": "local",
            "protocol_sha256": protocol_sha256,
            "design": design,
            "estimand": estimand,
            "assumptions": {
                "expected_sd": sd,
                "expected_accuracy": expected_accuracy,
                "half_width": half_width,
                "improvement": improvement,
                "power": power,
                "alpha": alpha,
                "family_size": family_size,
                "missing_fraction": missing,
                "mean_cluster_size": size,
                "cluster_cv": cv,
                "intracluster_correlation": rho,
            },
            "design_effect": inflation,
            "status": "approximation"
            if usable
            else "insufficient_for_normal_approximation",
            "unit": "cluster" if size > 1 else "observation",
            "required_complete_units": units if usable else None,
            "planned_enrollment": enrolled if usable else None,
        }
    )
