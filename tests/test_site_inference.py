import math
from dataclasses import replace

import numpy as np
import pytest

from privatelabbench.eval.site_inference import SiteEffect, combine_paired_effects

PROTOCOL = "a" * 64
SITE = SiteEffect("a", PROTOCOL, "mae", "cluster", 20, 1.0, 1.0)


def combine(*sites, **options):
    return combine_paired_effects(
        sites, protocol_sha256=PROTOCOL, independent=True, **options
    )


def test_known_variance_reference_and_heterogeneity():
    result = combine(SITE, replace(SITE, site="b", improvement=6.0, variance=4.0))
    assert result["estimate"] == pytest.approx(2)
    assert result["standard_error"] == pytest.approx(math.sqrt(0.8))
    assert result["interval"] == pytest.approx(
        [2 - 1.95996398454 * math.sqrt(0.8), 2 + 1.95996398454 * math.sqrt(0.8)]
    )
    assert result["cochran_q"] == pytest.approx(5)
    assert result["i_squared"] == pytest.approx(0.8)
    assert result["equal_site_weight_sensitivity"] == 3.5
    assert result["scope"] == "local" and "sites" not in result


@pytest.mark.parametrize(
    "change",
    [
        {"site": "a"},
        {"metric": "auroc"},
        {"metric": "f1"},
        {"unit": "observation"},
        {"variance": 0},
        {"variance": -1},
        {"variance": math.nan},
        {"variance": True},
        {"n_units": 1},
        {"improvement": math.inf},
        {"protocol_sha256": "b" * 64},
    ],
)
def test_incompatible_sites_rejected(change):
    other = replace(SITE, site="b")
    with pytest.raises(ValueError):
        combine(SITE, replace(other, **change))


def test_no_assumed_independence():
    with pytest.raises(ValueError, match="independence"):
        combine_paired_effects(
            [SITE, replace(SITE, site="b")], protocol_sha256=PROTOCOL, independent=None
        )


@pytest.mark.parametrize("unit", ["observation", "cluster"])
def test_simulated_coverage_and_centralized_equal_unit_variance(unit):
    rng = np.random.default_rng(123)
    sizes = [12, 70, 350]
    covered = 0
    for _ in range(1000):
        draws = [rng.normal(0.25, 1, size=n) for n in sizes]
        sites = [
            SiteEffect(
                str(i), PROTOCOL, "mae", unit, len(x), float(x.mean()), 1 / len(x)
            )
            for i, x in enumerate(draws)
        ]
        result = combine(*sites)
        assert result["estimate"] == pytest.approx(np.concatenate(draws).mean())
        lower, upper = result["interval"]
        covered += lower <= 0.25 <= upper
    assert 915 <= covered <= 985
