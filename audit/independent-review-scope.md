# Independent privacy and sandbox review

[Issue #121](https://github.com/dipeshbabu/private-lab-bench/issues/121) is awaiting a reviewer. This brief freezes the code to inspect and defines what the release maintainer needs back. The [automated review](pre017-automated-security-review.md) covered an earlier snapshot.

## Reproduce the review baseline

Use a clean clone and record the resolved commit, environment and dependency versions. The commands below use Git Bash or a POSIX shell.

```sh
git clone https://github.com/dipeshbabu/private-lab-bench.git
cd private-lab-bench
git checkout --detach 258e5b44e88d4842546cb6f3a3f199deac3fb1c0
git status --porcelain
git rev-parse HEAD HEAD:privatelabbench HEAD:.github/workflows HEAD:tests
```

The status output should be empty. Compare the four IDs with these values before reviewing.

| Object | Git ID |
| --- | --- |
| Review baseline | `258e5b44e88d4842546cb6f3a3f199deac3fb1c0` |
| Package tree | `e37a2db476a456405d9f1ea1b067fabf441a1811` |
| Workflow tree | `16086c55a36cc4f8e21f1ae527a5c27226c1646c` |
| Test tree | `b3c5147b2a6d2f5b4c7694a792ec604e6b3a7d81` |

The [baseline CI run](https://github.com/dipeshbabu/private-lab-bench/actions/runs/51256031927) supplies engineering evidence. In a fresh Python 3.11 environment, start with these reproducible checks.

```sh
python -m pip install -e '.[dev,opendp,signing]'
python -m pytest -q -rs tests/test_export_boundary.py tests/test_release_policy.py tests/test_sqlite_budget.py tests/test_opendp_backend.py
python -m pytest -q -rs tests/test_receipt_trust.py tests/test_hidden_benchmarks.py tests/test_sandbox.py tests/test_sandbox_package.py
```

For the CPU runtime tests, use a dedicated Linux host with the prerequisites in the [sandbox guide](../docs/sandbox.md). Follow the `sandbox-runtime` job in the pinned checkout. Record the kernel, Docker and runsc versions, resolved image ID, enabled controls, skipped checks and cleanup results. Keep the host free of private workloads and credentials. Use synthetic inputs for reproductions.

## Questions for the reviewer

| Boundary and starting points under `privatelabbench/` | Review and record |
| --- | --- |
| Disclosure in `privacy/export.py`, `privacy/release.py`, `reports/receipt.py`, `aggregate.py` | Trace local rows, group counts, metadata and errors through each output. Check suppression, overlapping releases, stale artifacts and failed or concurrent publication. Identify which disclosures the release policy permits. |
| Accounting in `privacy/sqlite_budget.py`, `privacy/opendp_backend.py`, `privacy/formal.py` | Check adjacency, public bounds and size, contribution limits, the population covered by each ledger, charge ordering, crash recovery and concurrent writers. Record assumptions about file ownership, backups, rollback and releases outside this ledger. |
| Guest isolation in `sandbox.py`, `sandbox_package.py` | Follow model bytes from validation through materialization, mounts, execution and cleanup. Check host environment and network isolation, output parsing, resource limits, cancellation and leftover guest state. State which properties depend on the operator, runtime and image. |
| Trust in `reports/trust.py`, `reports/integrity.py`, `hidden_benchmarks.py` | Check the exact bytes verified and consumed, key authorization and revocation, ownership of labels and predictions, and what each trust level lets a recipient infer. |
| Delivery in `.github/workflows/`, `.github/scripts/` and `scripts/check_release_*.py` | Review code provenance, token access, artifact transfer, release holds, immutable revision selection and publication ordering. |

The supported execution boundary here is CPU only. A proposed GPU path needs separate hardware evidence under [#122](https://github.com/dipeshbabu/private-lab-bench/issues/122) and a review of device exposure, driver trust, resource limits and residual channels before inclusion.

## Return and acceptance

Use [private vulnerability reporting](https://github.com/dipeshbabu/private-lab-bench/security/advisories/new) for sensitive findings. Follow [SECURITY.md](../SECURITY.md). Keep secrets, machine identifiers, private data and exploitable details out of public reports.

The reviewer and maintainer should retain the following together.

1. Reviewer identity or privately verifiable reference, independence from implementation, conflicts, date, exact SHA and scope.
2. Method, runtime versions, controls actually exercised, retained evidence with digests, exclusions and residual risks. Identify any untested boundary explicitly.
3. Per finding, an identifier, affected boundary, impact, synthetic reproduction, disposition, fix SHA and regression test. Include reviewer confirmation on the revised code or an explicit risk decision with owner and rationale.
4. A redacted summary linked to the retained report, with reviewer approval for the wording and a list of unresolved items.

Before release, compare the reviewed revision with the **exact proposed release commit** using `git diff --name-status 258e5b44e88d4842546cb6f3a3f199deac3fb1c0 RELEASE_SHA`. Substitute the full candidate SHA. Have the reviewer assess changes to code, dependencies, configuration, packaging, CI and deployment assumptions and record the final scope. A later code change can invalidate an earlier conclusion.

The maintainer checks the report, independence and follow-up evidence before updating the [readiness record](release-readiness.json). Until then the independent audit stays unavailable. The release workflow also requires green CI at the release SHA.
