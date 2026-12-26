"""Local population-level accounting for approved bounded-mean plans."""

from __future__ import annotations

import hashlib
import json
import math
import re
from dataclasses import dataclass
from importlib.metadata import version
from itertools import islice
from typing import Protocol

from privatelabbench.privacy.opendp_backend import OpenDPBoundedMean


class PopulationLedger(Protocol):
    """An operator-provided ledger must serialize reservations across all callers."""

    scope_id: str

    def reserve(self, *, request_digest: str, plan_digest: str, epsilon: float) -> None:
        """Persist the spend before returning or reject without sampling."""
        ...

    def has_reservation(
        self, *, request_digest: str, plan_digest: str, epsilon: float
    ) -> bool:
        """Look up an exact reservation in the protected transaction history."""
        ...


def _digest(value):
    return hashlib.sha256(
        json.dumps(
            value, sort_keys=True, separators=(",", ":"), allow_nan=False
        ).encode()
    ).hexdigest()


def _local_id(value):
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9_.-]{1,128}", value):
        raise ValueError("A local opaque request, population or lineage ID is required")
    return value


@dataclass(frozen=True)
class PopulationPlan:
    """One public bounded-mean query on one locally governed population."""

    population: str
    lineage: str
    query: OpenDPBoundedMean

    def __post_init__(self):
        _local_id(self.population)
        _local_id(self.lineage)
        if type(self.query) is not OpenDPBoundedMean:
            raise ValueError("Only bounded OpenDP means are supported")
        if any(
            type(x) not in (int, float)
            for x in (
                self.query.epsilon,
                self.query.lower,
                self.query.upper,
            )
        ):
            raise ValueError("Plan bounds and epsilon must be numeric")

    def _bindings(self, request_id):
        request = _digest(
            ["population-request/v1", self.population, _local_id(request_id)]
        )
        plan = _digest(
            {
                "schema_version": "population-plan/v1",
                "population": self.population,
                "lineage": self.lineage,
                "adjacency": "replace_one_fixed_size",
                "mechanism": "opendp-bounded-mean/v1",
                "query": vars(self.query),
            }
        )
        return request, plan

    def release(self, values, *, request_id: str, ledger: PopulationLedger):
        """Return a public primitive and a private checkpoint for the operator."""
        if ledger.scope_id != self.population:
            raise ValueError("Population ledger scope mismatch")
        request, plan = self._bindings(request_id)
        snapshot = list(islice(values, self.query.public_size + 1))
        if len(snapshot) != self.query.public_size or any(
            type(value) not in (int, float) for value in snapshot
        ):
            raise ValueError("Expected a complete finite fixed-size population")
        try:
            snapshot = [float(value) for value in snapshot]
        except OverflowError as exc:
            raise ValueError("Measurement exceeds the numeric range") from exc
        if not all(math.isfinite(value) for value in snapshot):
            raise ValueError("Expected finite observations")
        mechanism, sensitivity = self.query.measurement()
        if not mechanism.input_domain.member(snapshot):
            raise ValueError("Input outside the OpenDP measurement domain")
        ledger.reserve(
            request_digest=request, plan_digest=plan, epsilon=self.query.epsilon
        )
        noisy = float(mechanism(snapshot))
        if not math.isfinite(noisy):
            raise ValueError("Invalid sampler output, request remains charged")
        result = {
            "schema_version": "population-mean/v1",
            "mechanism": "bounded_mean_laplace",
            "backend_version": version("opendp"),
            "value": noisy,
            "epsilon": self.query.epsilon,
            "delta": 0.0,
            "sensitivity_bound": sensitivity,
            "public_size": self.query.public_size,
            "bounds": [self.query.lower, self.query.upper],
        }
        return result, self._checkpoint(result, request_id=request_id)

    def _checkpoint(self, result, *, request_id):
        """Bind a private checkpoint to the exact public result for local audit."""
        request, plan = self._bindings(request_id)
        return {
            "schema_version": "population-checkpoint/v1",
            "request_sha256": request,
            "plan_sha256": plan,
            "artifact_sha256": _digest(result),
        }

    def verify_checkpoint(
        self, result, *, request_id, checkpoint, ledger: PopulationLedger
    ):
        """Match a candidate output to a trusted, separately retained checkpoint."""
        if ledger.scope_id != self.population:
            return False
        expected = self._checkpoint(result, request_id=request_id)
        return checkpoint == expected and ledger.has_reservation(
            request_digest=expected["request_sha256"],
            plan_digest=expected["plan_sha256"],
            epsilon=self.query.epsilon,
        )
