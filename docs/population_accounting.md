---
icon: material/database-lock-outline
---

# Local population accounting

Use one protected SQLite budget for all bounded-mean releases concerning
the same people, including repeated queries, different slices and later
dataset revisions. When overlap is unknown, route the cohorts to the same
ledger and add the spends. This interface takes no output path and gives
no automatic parallel-composition credit.

## Migrate without resetting spend

1. Stop concurrent writers. Identify the existing authoritative database,
   its protected scope ID, limits, spend history and backups. Reconcile
   any releases outside the database before using it for a population.
   If previous spending cannot be established, stop releases for review.
2. Reopen the existing ledger with `SQLitePrivacyBudget.open`. Confirm its
   expected scope and limits and reconcile the full history with retained
   records. Keep the database and rollback journal on protected local storage.
   Never initialize a replacement on a missing-file or storage error.
3. Keep one private population identifier across snapshots and cohorts.
   Use a separate local lineage ID for each revision. Reserve the
   `population-query/v1:` label prefix for these requests. Existing spends
   keep their labels and count against the same limit.
4. Before sampling, fix the eligible roster, public bounds, size, adjacency
   and epsilon, and authorize the query independently of the data. This
   primitive requires one bounded contribution per individual with a fixed
   public size and replace-one adjacency. Repeated visits must already be
   reduced to the authorized contribution. All fields in the returned
   metric, including the public size and bounds, need disclosure review.

```python
from privatelabbench.privacy.opendp_backend import OpenDPBoundedMean
from privatelabbench.privacy.population import PopulationPlan
from privatelabbench.privacy.sqlite_budget import SQLitePrivacyBudget

ledger = SQLitePrivacyBudget.open("private/ledger.sqlite",
                                  scope_id="cohort-a", epsilon_limit=1.0)
query = OpenDPBoundedMean("reviewed-error", 0.0, 1.0, 100, 0.125)
plan = PopulationPlan("cohort-a", "snapshot-2", query)
artifact, checkpoint = plan.release(values, request_id="round-3", ledger=ledger)
assert plan.verify_checkpoint(artifact, request_id="round-3",
                              checkpoint=checkpoint, ledger=ledger)
```

## Retry and recovery

The SQLite writer serializes request lookup, exact budget reconstruction
and charging in a single transaction. The local request digest covers
population and request ID. The plan digest covers population, lineage,
adjacency, mechanism and query parameters. A repeated ID is rejected even
if the plan changes. Invalid inputs fail before reservation. A crash after
reservation consumes the budget, including when the release outcome is
unknown. Reconcile the journal before authorizing another request.

Keep the checkpoint in trusted local storage before releasing anything.
It binds the exact noisy result to the charge. The caller must compare
against the original checkpoint and the current ledger before reuse.
An attacker who can replace a checkpoint can recompute its hashes.
If the checkpoint is lost, withhold the result and retain the charge.
The checkpoint and ledger contain linkable information and stay private.
Review the noisy artifact alone. Do not add exact metrics, input hashes,
internal identifiers, raw counts or diagnostics. Ordinary export approvals
do not provide budget accounting.

An alternate ledger must enforce the same atomic, durable request uniqueness
and sequential accounting contract as `PopulationLedger`. Operators control
the population mapping, filesystem, authoritative database and checkpoint
store. Cloning, restoring or bypassing them can defeat local accounting.
This design covers one trusted administration domain. Cross-institution
coordination is tracked in [#133](https://github.com/dipeshbabu/private-lab-bench/issues/133).
