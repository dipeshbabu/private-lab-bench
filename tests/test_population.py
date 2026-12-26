import json
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace

import pytest

from privatelabbench.privacy.opendp_backend import OpenDPBoundedMean
from privatelabbench.privacy.population import PopulationPlan
from privatelabbench.privacy.sqlite_budget import SQLitePrivacyBudget


def ledger(tmp_path):
    return SQLitePrivacyBudget.create(
        tmp_path / "budget.sqlite", scope_id="local-population", epsilon_limit=1
    )


def test_one_reservation_survives_concurrent_retries_and_reopen(tmp_path):
    budget = ledger(tmp_path)
    budget.spend(label="legacy", epsilon=0.25)
    query = {"request_digest": "a" * 64, "plan_digest": "b" * 64, "epsilon": 0.25}

    def reserve(_):
        try:
            budget.reserve(**query)
        except ValueError as exc:
            assert "already charged" in str(exc)
            return False
        return True

    with ThreadPoolExecutor(max_workers=4) as pool:
        assert sum(pool.map(reserve, range(8))) == 1
    reopened = SQLitePrivacyBudget.open(
        tmp_path / "budget.sqlite", scope_id="local-population", epsilon_limit=1
    )
    assert reopened.epsilon_spent == 0.5 and reopened.has_reservation(**query)
    with pytest.raises(ValueError, match="already charged"):
        reopened.reserve(**{**query, "plan_digest": "c" * 64})
    assert not reopened.has_reservation(**{**query, "epsilon": 0.5})


def test_failure_after_reservation_stays_charged(tmp_path, monkeypatch):
    budget = ledger(tmp_path)
    plan = PopulationPlan(
        "local-population", "v1", OpenDPBoundedMean("mae", 0, 1, 2, 0.25)
    )

    class BrokenSampler:
        def __init__(self):
            self.input_domain = self

        def member(self, values):
            return True

        def __call__(self, values):
            assert budget.epsilon_spent == 0.25
            raise RuntimeError("sampler interrupted")

    monkeypatch.setattr(
        OpenDPBoundedMean, "measurement", lambda self: (BrokenSampler(), 0.5)
    )
    with pytest.raises(ValueError, match="finite"):
        plan.release([0, float("nan")], request_id="r1", ledger=budget)
    assert not budget.spends
    with pytest.raises(RuntimeError, match="interrupted"):
        plan.release([0, 1], request_id="r1", ledger=budget)
    with pytest.raises(ValueError, match="already charged"):
        replace(plan, lineage="v2").release([0, 1], request_id="r1", ledger=budget)
    assert budget.epsilon_spent == 0.25


def test_artifact_binding_and_no_local_fields(tmp_path):
    pytest.importorskip("opendp.prelude")
    budget = ledger(tmp_path)
    plan = PopulationPlan(
        "local-population",
        "private-lineage",
        OpenDPBoundedMean("local-slice", 0, 1, 2, 0.25),
    )
    artifact, checkpoint = plan.release(
        [0.3, 0.5], request_id="private-request", ledger=budget
    )
    assert not any(
        text in json.dumps(artifact)
        for text in (
            "private-request",
            "private-lineage",
            "local-slice",
            "local-population",
        )
    )
    options = dict(request_id="private-request", checkpoint=checkpoint, ledger=budget)
    assert plan.verify_checkpoint(artifact, **options)
    assert not plan.verify_checkpoint({**artifact, "extra": 1}, **options)
    assert not replace(plan, lineage="changed").verify_checkpoint(artifact, **options)
    assert not plan.verify_checkpoint(artifact, **{**options, "request_id": "other"})
    with pytest.raises(ValueError, match="already charged"):
        plan.release([0.3, 0.5], request_id="private-request", ledger=budget)
