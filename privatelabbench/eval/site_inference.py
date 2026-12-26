"""Local fixed-effect synthesis of independent, predeclared paired site effects."""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from statistics import NormalDist
from typing import Sequence


@dataclass(frozen=True)
class SiteEffect:
    site: str
    protocol_sha256: str
    metric: str
    unit: str
    n_units: int
    improvement: float
    variance: float


def _finite(value):
    if type(value) not in (float, int):
        raise ValueError("Site inference requires finite numbers")
    try:
        if math.isfinite(value):
            return float(value)
    except OverflowError:
        pass
    raise ValueError("Site inference requires finite numbers")


def combine_paired_effects(
    sites: Sequence[SiteEffect],
    *,
    protocol_sha256: str,
    independent: bool,
    confidence_level: float = 0.95,
) -> dict:
    """Synthesize paired improvements with known site-level sampling variances.

    All sites must use the same paired contrast and independent-unit definition.
    No variance is inferred from an interval, site count or marginal score.
    """
    sites = tuple(sites)
    if independent is not True or not 2 <= len(sites) <= 1000:
        raise ValueError("Declare independence for 2 to 1000 compatible sites")
    if not isinstance(protocol_sha256, str) or not re.fullmatch(
        "[a-f0-9]{64}", protocol_sha256
    ):
        raise ValueError("Pin a protocol SHA-256 digest")
    confidence = _finite(confidence_level)
    if not 0 < confidence < 1:
        raise ValueError("Invalid confidence level")
    seen = set()
    effects, variances = [], []
    for site in sites:
        if not isinstance(site, SiteEffect) or site.protocol_sha256 != protocol_sha256:
            raise ValueError("Incompatible site or protocol")
        if (
            not isinstance(site.site, str)
            or not site.site.strip()
            or site.site.strip() != site.site
            or site.site in seen
        ):
            raise ValueError("Site identifiers must be nonempty and unique")
        seen.add(site.site)
        if (
            site.metric not in ("mae", "log_loss", "accuracy")
            or site.unit not in ("observation", "cluster")
            or (site.metric, site.unit) != (sites[0].metric, sites[0].unit)
            or type(site.n_units) is not int
            or site.n_units < 2
        ):
            raise ValueError(
                "Incompatible paired estimand or insufficient independent units"
            )
        effect, variance = _finite(site.improvement), _finite(site.variance)
        if variance <= 0 or (site.metric == "accuracy" and abs(effect) > 1):
            raise ValueError("Invalid paired improvement or sampling variance")
        effects.append(effect)
        variances.append(variance)
    # Scale by the smallest variance so no reciprocal overflows.
    scale = min(variances)
    weights = [scale / v for v in variances]
    total = math.fsum(weights)
    if min(weights) == 0 or scale / total == 0:
        raise ValueError("Sampling variances exceed the supported numeric range")
    try:
        estimate = math.fsum(w / total * y for w, y in zip(weights, effects))
        se = math.sqrt(scale / total)
        half_width = -NormalDist().inv_cdf((1 - confidence) / 2) * se
        q = math.fsum(
            ((y - estimate) / math.sqrt(v)) ** 2 for y, v in zip(effects, variances)
        )
        equal_weight = math.fsum(y / len(effects) for y in effects)
    except OverflowError as exc:
        raise ValueError("Site inference exceeds the supported numeric range") from exc
    lower, upper = estimate - half_width, estimate + half_width
    if (
        not all(math.isfinite(x) for x in (lower, upper, q, equal_weight))
        or lower >= upper
    ):
        raise ValueError("Site interval exceeds the supported numeric range")
    df = len(sites) - 1
    return {
        "schema_version": "paired-site-inference/v1",
        "scope": "local",
        "protocol_sha256": protocol_sha256,
        "metric": sites[0].metric,
        "unit": sites[0].unit,
        "method": "fixed_effect_inverse_variance_normal",
        "n_sites": len(sites),
        "estimate": estimate,
        "standard_error": se,
        "confidence_level": confidence,
        "interval": [lower, upper],
        "cochran_q": q,
        "degrees_of_freedom": df,
        "i_squared": max(0.0, 1 - df / q) if q else 0.0,
        "equal_site_weight_sensitivity": equal_weight,
        "assumptions": [
            "independent_sites",
            "common_paired_effect",
            "known_sampling_variances",
            "normal_site_effects",
        ],
    }
