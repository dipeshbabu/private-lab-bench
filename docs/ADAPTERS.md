---
icon: material/connection
---

# PrivateLabBench Adapters

Adapters connect domain-specific data or models to the common local evaluation workflow.

The simplest integration remains a local prediction table. Model adapters are useful when a reproducible built-in baseline or direct local model integration adds value.

## Extension model

The generic `ModelAdapter` protocol no longer assumes a molecule dataset. Core extension interfaces live under `privatelabbench.core`.

Domain packages should depend on these interfaces rather than adding special cases to the central runner.

## Built-in molecule adapters

### Hashed Random Forest

```yaml
model:
  adapter: hashed_random_forest
  fingerprint: hashed
  n_bits: 256
  n_estimators: 200
```

### RDKit Morgan Random Forest

```yaml
model:
  adapter: rdkit_random_forest
  fingerprint: rdkit_morgan
  n_bits: 2048
  radius: 2
  n_estimators: 200
```

Install with `pip install -e '.[rdkit]'`.

## External predictions

```bash
plb eval-predictions predictions.csv --target target --prediction-column prediction
```

## Third-party tasks

Packages can register tasks through the Python entry-point group `privatelabbench.tasks`.

Useful contributions include scientific foundation-model adapters, proteins, materials, microscopy, robotics/trajectory evaluation, and better molecular featurizers. Heavy dependencies should remain optional.
## Versioned task contracts

An installed task may pass a `TaskContract` to `TaskSpec` or `register_task`.
Use the development checkout with the `plugin-contracts` extra. Discovery
loads installed Python code in the current process. Only install reviewed
extensions. A task schema validates content and cannot isolate plugin code.

| Provider | Compatibility |
| --- | --- |
| Existing `TaskSpec` without a contract | Common validation and existing runner behavior |
| `task-contract/v1` | Self-contained JSON Schema 2020-12 objects for the full configuration, input section and result |
| Other versions, schema references or duplicate IDs | Rejected during discovery |

Declare supported metric names, exact protocol references and optional
import names as tuples. A missing dependency fails before evaluation.
Use `TaskSpec.run(config)` in SDK code for the same contract checks as
`plb run`. The CLI also checks configuration and input schemas during
`plb validate-config`. Plugins must still provide normal runner report
fields and keep private information out of public artifacts. Result checks
cannot undo a plugin's own side effects.

The [fixture package](https://github.com/dipeshbabu/private-lab-bench/tree/main/examples/task_plugin)
wraps the built-in prediction workflow. In a clean environment build and
install both wheels, then exercise discovery, validation and scoring in a
temporary working directory.

```sh
python -m pip install . ./examples/task_plugin
python examples/task_plugin/check_install.py
```

To migrate, add schemas to an existing provider, declare every metric the
runner emits, then test missing fields, invalid metric names, dependency
absence and collisions with other installed providers. Discovery validates
all returned specs before committing the batch to the registry.
