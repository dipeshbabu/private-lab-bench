# Maintenance assessment for v0.1.6 users

Decision requested in [#123](https://github.com/dipeshbabu/private-lab-bench/issues/123).
The current release hold applies while the maintainer considers this proposal.
The published wheel, source archive and tag are immutable.

## Candidate scope

Start from tag `v0.1.6` at `9a574993bac16f23b892eb83904e94d91ebf1a6c`.
This inventory ends at `258e5b44e88d4842546cb6f3a3f199deac3fb1c0`.
Inspect each change together with its regression tests using
`git log --reverse --oneline v0.1.6..258e5b4` and `git show COMMIT -- PATH`.

| Source | Proposed treatment | Compatibility and review |
| --- | --- | --- |
| #104, `3c5d0b0` | Backport binary input validation, single-class prediction and aggregation edge cases with the numeric and aggregation tests. | Check positive-class probabilities for both one-class fits. Previously accepted invalid binary values can now fail early. |
| #105, `a688799` | Keep verification, release-state checks and aggregate population metadata together with the cross-site schema and trust/export regressions. | Security-sensitive. Check old signed examples, duplicate populations, replay, digest binding and aggregate readers. Require review of these boundaries before inclusion. |
| #106, `e70b674` | Select the paired comparison configuration validation and pandas serialization compatibility changes. | Invalid or nonfinite options must fail. Check that quoted newlines and audited-frame digests agree on both supported pandas lines. Carry forward all current release protections independently. |
| #110, `8fc867e` | Select the runner summary and related tests. | Scripts parsing human-readable screening messages may need updates. Check the structured reports and actual export decision. |
| #114, `4549abe` | Select missing-value rejection and CLI diagnostics with their tests, including input preservation. | Incomplete required values now reject the cohort. Check valid tables, explicit eligibility, paired alignment, malformed receipts and stale output handling. Port CLI hunks individually because the newer CLI also supports package execution. |
| #116, `9b0ef5e` | Select only the Apple Silicon RDKit exclusions in the optional extra. | Verify wheel metadata and real macOS scaffold tests. Keep the reference TDC stack separate. |
| #118, `8608cec` | Keep the corrected instructions and example scripts available from the repository. | The released wheel already supports a three-column CSV. These assets alone do not require a distribution rebuild. |

## Changes to exclude

Exclude #107 (`08dba8d`) including SQLite accounting, multi-file model loading,
new execution paths, scientific profiles, adapters and benchmark expansion.
Together they change runtime trust, ledger and upstream parity assumptions.
Exclude the navigation and branding work in #108 and #109, later tool-only
updates (#112, #113, #117, #119, #120, #140 and #141), the new labeling
implementation in #116 and unrelated package-discovery changes in #114 from
the proposed runtime delta. Maintain the reviewed build and CI configuration
separately from that list. Compare the actual archive members and metadata
against the original wheel before accepting any packaging change.

## Decision and required evidence

The conservative choice is to retain the existing hold. The alternative is an
explicitly authorized maintenance policy limited to reviewed fixes above.
The old source tag predates the current readiness check. Building directly
from its release workflow would omit that protection. A maintenance proposal
must first specify the reviewed release rules, retain exact-commit CI and
preserve the original hold for the broader changes. Changing a version string
cannot authorize publication.

If the maintainer retains the hold, record that decision in #123 and defer
the backport. If the maintainer approves a policy proposal, review the policy
and the selected diff before choosing a release candidate. Require clean
wheel and sdist installs outside the checkout, minimum and current dependency
matrices, CLI and receipt compatibility, affected upstream parity, security
review and CI on the exact candidate. Record any excluded fix and its impact
on v0.1.6 users. Stop on a boundary change that lacks review.

The existing [readiness criteria](../docs/release_readiness.md) and the
[release record](release-readiness.json) govern publication until a decision
and corresponding policy change have been reviewed.
