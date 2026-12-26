from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, replace
from importlib import metadata, util
from typing import TYPE_CHECKING, Any, Callable

if TYPE_CHECKING:
    from privatelabbench.config import RunnerConfig

TaskRunner = Callable[["RunnerConfig"], dict[str, Any]]
ENTRYPOINT_GROUP = "privatelabbench.tasks"


@dataclass(frozen=True)
class TaskContract:
    """An optional contract for installed, trusted task code."""

    api_version: str
    config_schema: dict
    input_schema: dict
    result_schema: dict
    metrics: tuple[str, ...]
    protocols: tuple[str, ...] = ()
    dependencies: tuple[str, ...] = ()

    def __post_init__(self):
        if self.api_version != "task-contract/v1":
            raise ValueError("Unsupported task contract version. Use task-contract/v1")
        for values in (self.metrics, self.protocols, self.dependencies):
            if (
                not isinstance(values, tuple)
                or any(not isinstance(v, str) or not v.strip() for v in values)
                or len(values) != len(set(values))
            ):
                raise ValueError(
                    "Contract declarations require unique nonempty strings"
                )
        if not self.metrics:
            raise ValueError("Declare supported task metrics")
        for schema in (self.config_schema, self.input_schema, self.result_schema):
            if not isinstance(schema, dict) or schema.get("type") != "object":
                raise ValueError("Task schemas must describe JSON objects")
            if (
                schema.get("$schema", "https://json-schema.org/draft/2020-12/schema")
                != "https://json-schema.org/draft/2020-12/schema"
            ):
                raise ValueError("Task schemas require JSON Schema 2020-12")
            _check_local_schema(schema)
            validator = _validator()
            try:
                validator.check_schema(schema)
            except Exception as exc:
                raise ValueError("Malformed task schema") from exc

    def validate_config(self, config):
        for name in self.dependencies:
            if util.find_spec(name) is None:
                raise ValueError(f"Install the plugin dependency '{name}'")
        if config.protocol and config.protocol.ref not in self.protocols:
            raise ValueError("Plugin does not support this protocol revision")
        raw = config.raw
        _validate(self.config_schema, raw, "configuration")
        _validate(self.input_schema, raw.get("input"), "input")
        metrics = (
            config.protocol.as_dict()["metrics"]
            if config.protocol
            else raw.get("metrics", [])
        )
        if not isinstance(metrics, list) or any(
            name not in self.metrics for name in metrics
        ):
            raise ValueError("Unsupported task metric")

    def validate_result(self, result):
        _validate(self.result_schema, result, "result")
        for field in ("metrics", "clean_metrics", "reported_metrics"):
            metrics = result.get(field, {})
            if not isinstance(metrics, dict) or not metrics.keys() <= set(self.metrics):
                raise ValueError("Undeclared task result metrics")


def _validator():
    try:
        from jsonschema import Draft202012Validator
    except ImportError as exc:
        raise ValueError(
            "Install the plugin-contracts extra to validate task schemas"
        ) from exc
    return Draft202012Validator


def _check_local_schema(node):
    if isinstance(node, dict):
        if any(k in node for k in ("$ref", "$dynamicRef", "$recursiveRef")):
            raise ValueError("Task schemas must be self-contained without references")
        for value in node.values():
            _check_local_schema(value)
    elif isinstance(node, list):
        for value in node:
            _check_local_schema(value)


def _validate(schema, value, label):
    if not _validator()(schema).is_valid(value):
        raise ValueError(f"Plugin {label} does not match its declared schema")


@dataclass(frozen=True)
class TaskSpec:
    """A registered evaluation task."""

    id: str
    runner: TaskRunner
    description: str = ""
    source: str = "builtin"
    contract: TaskContract | None = None

    def run(self, config):
        if self.contract:
            self.contract.validate_config(config)
        result = self.runner(config)
        if self.contract:
            self.contract.validate_result(result)
        return result


_TASKS: dict[str, TaskSpec] = {}
_ENTRYPOINTS_DISCOVERED = False


def _normalize_task_id(task_id: str) -> str:
    if not isinstance(task_id, str):
        raise ValueError("Task id must be a string")
    normalized = task_id.strip().lower()
    if not normalized:
        raise ValueError("Task id cannot be empty.")
    if any(char.isspace() for char in normalized):
        raise ValueError("Task id cannot contain whitespace.")
    return normalized


def register_task(
    task_id: str,
    runner: TaskRunner,
    *,
    description: str = "",
    source: str = "builtin",
    replace: bool = False,
    contract: TaskContract | None = None,
) -> TaskSpec:
    """Register one evaluation task."""

    normalized = _normalize_task_id(task_id)
    if not callable(runner) or (
        contract is not None and not isinstance(contract, TaskContract)
    ):
        raise ValueError("Invalid task runner or contract")
    if normalized in _TASKS and not replace:
        raise ValueError(f"Task '{normalized}' is already registered.")
    spec = TaskSpec(
        id=normalized,
        runner=runner,
        description=description.strip(),
        source=source,
        contract=contract,
    )
    _TASKS[normalized] = spec
    return spec


def has_task(task_id: str) -> bool:
    return _normalize_task_id(task_id) in _TASKS


def get_task(task_id: str) -> TaskSpec:
    normalized = _normalize_task_id(task_id)
    try:
        return _TASKS[normalized]
    except KeyError as exc:
        available = ", ".join(sorted(_TASKS)) or "(none registered)"
        raise ValueError(
            f"Unknown task '{normalized}'. Available tasks: {available}"
        ) from exc


def list_tasks() -> tuple[TaskSpec, ...]:
    return tuple(_TASKS[key] for key in sorted(_TASKS))


def clear_tasks() -> None:
    """Clear the in-process registry. Intended for tests."""

    global _ENTRYPOINTS_DISCOVERED
    _TASKS.clear()
    _ENTRYPOINTS_DISCOVERED = False


def _coerce_entrypoint(value: Any, *, source: str) -> Iterable[TaskSpec]:
    if isinstance(value, TaskSpec):
        yield replace(value, source=source)
        return

    if callable(value):
        produced = value()
        if isinstance(produced, TaskSpec):
            yield replace(produced, source=source)
            return
        if isinstance(produced, Iterable):
            for item in produced:
                if not isinstance(item, TaskSpec):
                    raise TypeError(
                        f"Task entry point {source} returned a non-TaskSpec item."
                    )
                yield replace(item, source=source)
            return

    raise TypeError(
        f"Task entry point {source} must expose a TaskSpec or a callable returning TaskSpec objects."
    )


def discover_entrypoint_tasks(*, force: bool = False) -> tuple[TaskSpec, ...]:
    """Discover third-party task plugins through Python entry points."""

    global _ENTRYPOINTS_DISCOVERED
    if _ENTRYPOINTS_DISCOVERED and not force:
        return ()

    discovered: dict[str, TaskSpec] = {}
    entry_points = metadata.entry_points()
    selected = (
        entry_points.select(group=ENTRYPOINT_GROUP)
        if hasattr(entry_points, "select")
        else entry_points.get(ENTRYPOINT_GROUP, ())
    )
    for entry_point in selected:
        source = f"entrypoint:{entry_point.name}"
        for spec in _coerce_entrypoint(entry_point.load(), source=source):
            task_id = _normalize_task_id(spec.id)
            if task_id in _TASKS or task_id in discovered:
                raise ValueError(f"Task '{task_id}' is already registered.")
            if not callable(spec.runner) or (
                spec.contract is not None
                and not isinstance(spec.contract, TaskContract)
            ):
                raise ValueError("Invalid task runner or contract")
            discovered[task_id] = replace(
                spec, id=task_id, description=spec.description.strip()
            )

    _TASKS.update(discovered)
    _ENTRYPOINTS_DISCOVERED = True
    return tuple(discovered.values())
