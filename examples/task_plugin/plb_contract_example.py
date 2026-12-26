"""Synthetic, local-only contract fixture for the development SDK."""

from privatelabbench.core.registry import TaskContract, TaskSpec
from privatelabbench.runner import run_prediction_workflow


def run(config):
    return run_prediction_workflow(config)


def provide():
    return TaskSpec(
        id="example-regression",
        description="Evaluate approved local regression predictions",
        runner=run,
        contract=TaskContract(
            api_version="task-contract/v1",
            metrics=("mae", "rmse", "r2", "spearman"),
            config_schema={
                "type": "object",
                "required": ["input", "report"],
                "properties": {
                    "report": {"type": "object", "required": ["json", "markdown"]},
                },
            },
            input_schema={
                "type": "object",
                "required": ["path", "task_type", "target_column", "prediction_column"],
                "properties": {
                    "path": {"type": "string", "minLength": 1},
                    "task_type": {"const": "regression"},
                    "target_column": {"type": "string", "minLength": 1},
                    "prediction_column": {"type": "string", "minLength": 1},
                },
                "additionalProperties": False,
            },
            result_schema={
                "type": "object",
                "required": ["clean_metrics", "json_report", "markdown_report"],
                "properties": {
                    "clean_metrics": {
                        "type": "object",
                        "required": ["mae"],
                        "properties": {"mae": {"type": "number", "minimum": 0}},
                    }
                },
            },
        ),
    )
