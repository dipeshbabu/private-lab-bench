---
icon: material/calculator-variant-outline
---

# Trusted local model scoring

`plb score` runs an explicitly approved, pinned local numeric model and writes a local prediction table. An opt-in pipeline then uses the ordinary evaluator, external-validation profile, and release gate. No private inputs are sent to a model developer or an online evaluator.

**This is trusted in-process execution, with no security sandbox.** Review the model, installed Python environment, and dependencies before approving them. All three CPU adapters accept a constrained numeric JSON linear model. They reject pickle, executable submissions, arbitrary module names, remote model URLs, and untrusted execution requests.

## Run the controlled example

The checkout includes an illustrative solubility formula and synthetic observations. The coefficients are invented to demonstrate the contract; this is not a fitted or validated scientific model.

```sh
plb score --model examples/trusted_scoring/manifest.yaml --data examples/trusted_scoring/inputs.csv --units examples/trusted_scoring/units.yaml --data-version synthetic-v1 --output outputs/scored-predictions.csv
```

The fresh CSV contains stable `sample_id,prediction` columns. Feature values and targets are excluded. The adjacent `.score.json` file records local model/manifest/input/prediction digests, schema and units, adapter version, task, counts, and the absence of isolation. Both files remain local. Existing prediction or provenance files are preserved; choose fresh paths for another run.

Add an explicit target and protocol to evaluate locally:

```sh
plb score --model examples/trusted_scoring/manifest.yaml --data examples/trusted_scoring/inputs.csv --units examples/trusted_scoring/units.yaml --data-version synthetic-v1 --output outputs/scored-evaluation-input.csv --target target --protocol plb://generic/regression@1.0.0 --evaluate-output-dir reports/scored-reference
plb verify reports/scored-reference/evaluation_receipt.json
```

This explicitly copies the declared target into the local evaluation table. The report directory must be empty. A versioned prediction protocol with matching task and class order is required. The default external-validation context declares undisclosed dataset visibility, unknown training overlap, and undisclosed evaluator relationship. Supply `--validation-profile profile.yaml` to describe the actual relationship/provenance; its model identity must exactly match the scored model.

No shareable receipt is created by default. A reviewed `--release-policy release.yaml` goes through the [central release boundary](privacy.md), including its sample, audit, and repeated-query rules. [External-validation metadata](external_validation.md) needs exact `public_validation` approval. Scoring features, inference logs, model provenance text, private IDs, and paths are excluded from public artifacts. Failed pipelines clear previous public receipt/Markdown outputs while preserving colliding inputs; local predictions can remain for inspection.

## Review and pin the manifest

`model-manifest/v1` declares:

- `trust: approved_local`, acknowledging trust in the artifact, adapter, and runtime;
- model ID/revision, actual SHA-256, optional paper/citation, and a local artifact path with the same digest;
- the exact adapter ID/version and `numeric-json/v1` format;
- ordered feature names, `float64` dtype, and units;
- a stable sample-ID column and optional expected input dataset version;
- preprocessing/postprocessing versions and reject-missing semantics;
- deterministic inference and declared input/output/network permissions.

The [reference manifest](https://github.com/dipeshbabu/private-lab-bench/blob/main/examples/trusted_scoring/manifest.yaml) is runnable without model training or chemistry dependencies. Model bytes are preserved across checkouts so its reviewed digest is stable. Units are supplied separately as a YAML mapping of every feature name to its actual unit. A label asserts the supplied data's units; PLB cannot infer the physical truth of those labels. There is no implicit conversion.

Feature values are selected in manifest order, even if CSV columns are reordered. The JSON artifact must contain the exact same ordered `feature_names`, finite `coefficients`, and scalar `intercept`, with schema `linear-model/v1`. `identity/v1` applies the frozen linear formula. `standardize/v1` additionally requires frozen training `mean` and positive `scale` arrays; no statistics are learned from evaluation data.

Regression uses identity output with no class labels. Binary classification requires `sigmoid/v1` and ordered labels `['0', '1']`; output denotes the probability of class `1`. A stable sigmoid handles extreme logits. Missing/duplicate IDs, absent features, missing/nonfinite values, wrong units/version/digest/order, incomplete outputs, and invalid probabilities fail before the prediction table is written. Optional targets must be separate finite numeric values; binary targets must be zero/one.

The reference scorer bounds artifact size at 8 MiB, input CSV size at 64 MiB, and the feature matrix at 20 million values. These are implementation limits, not process isolation or enforceable CPU/memory quotas. Deterministic operations use frozen parameters; bit-level results can still depend on numerical libraries/hardware, whose environment should be recorded for a study.

## Adapter and future execution boundary

`TrustedModelAdapter` exposes the versioned `trusted-model-adapter/v1` interface. An adapter loads approved artifact bytes and maps an explicitly ordered numeric matrix to one prediction per observation. PLB owns ID alignment, schema, units, digest checks, local provenance and evaluation.

### Optional CPU backends in the development checkout

Copy the reference model directory and change only `adapter.id` in its
manifest. Use the same score command with the new manifest and a fresh
output path. All three adapters use version `1.0.0`.

| Adapter | Install from checkout | Reviewed architecture |
| --- | --- | --- |
| `plb.linear-json` | Core package | NumPy affine map |
| `plb.torch-linear` | `python -m pip install '.[torch-cpu]'` | PyTorch CPU linear operation in inference mode |
| `plb.onnx-linear` | `python -m pip install '.[onnx-cpu]'` | ONNX Runtime CPU Gemm, opset 13, IR 8 |

Both optional backends build the fixed operation in memory from the
digest-checked coefficients and intercept. They accept only the numeric
JSON contract. External graphs, Python classes, pickle checkpoints, GPU
execution and custom operators are unsupported. The installed runtime is
trusted. Use the separate sandbox for untrusted model code.

The input is a float64 matrix of at most 256 rows per batch. Only ordered
features reach the computation. The result is one finite scalar per row.
Binary classification applies the same stable sigmoid and ordered classes
as the reference scorer. Pin backend versions for reproducibility and
check numerical tolerance on your hardware. The reference test uses an
absolute tolerance of 1e-12 for the synthetic linear model.

Local provenance records the backend, CPU batch settings and digests for
the model, manifest, preprocessing and predictions. Owner-only hidden
benchmark admission still requires the original reference adapter.

An approved adapter remains trusted code with process access. Untrusted submitted
scripts use the separate [Linux/gVisor executor](sandbox.md), which enforces
runtime controls and keeps predictions local. It has its own script contract and
does not accept this trusted manifest format. An `untrusted_isolated` request to
the trusted scorer is still rejected.

## Hidden benchmark choices

Prediction submissions require that participants have approved access to the
model inputs. For owner-only hidden benchmarks, use the reviewed trusted scorer.
The sandbox executor does not automatically authorize its predictions for that
workflow; valid numeric outputs can encode hidden features and need separate
disclosure review.

Keep local inference logs and artifacts within the lab, review aggregate release separately, and pin [trusted receipt signers](receipt_trust.md) when issuer identity matters. Model digests establish which artifact was selected; they do not prove model quality, honest provenance, or evaluator independence.
