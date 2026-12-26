"""Exercise the installed fixture in a fresh working directory."""

import csv
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

import yaml

import privatelabbench


def main():
    if "site-packages" not in Path(privatelabbench.__file__).parts:
        raise RuntimeError("Install the development wheel in a clean environment")
    with TemporaryDirectory() as folder:
        root = Path(folder)
        with (root / "example.csv").open("w", newline="", encoding="utf-8") as stream:
            writer = csv.writer(stream)
            writer.writerow(["sample_id", "target", "prediction"])
            writer.writerows((i, i, i + 1) for i in range(25))
        config = {
            "project": "example",
            "task": "example-regression",
            "input": {
                "path": "example.csv",
                "target_column": "target",
                "prediction_column": "prediction",
                "task_type": "regression",
            },
            "report": {"json": "result.json", "markdown": "result.md"},
        }
        (root / "task.yaml").write_text(yaml.safe_dump(config), encoding="utf-8")
        for command in ("validate-config", "run"):
            subprocess.run(
                [sys.executable, "-m", "privatelabbench.cli", command, "task.yaml"],
                cwd=root,
                check=True,
            )
        if not (root / "result.json").is_file() or list(root.rglob("*.shareable.json")):
            raise RuntimeError("The local-only task output contract failed")


if __name__ == "__main__":
    main()
