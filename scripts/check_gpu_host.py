"""Inspect local prerequisites for a future gVisor GPU hardware trial."""

from __future__ import annotations

import json
import platform
import re
import subprocess
from pathlib import Path


def _probe(*command: str) -> str:
    try:
        result = subprocess.run(
            command,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            timeout=10,
            check=True,
            encoding="utf-8",
        )
    except (OSError, subprocess.SubprocessError, UnicodeError):
        return ""
    return result.stdout.strip()


def inspect_host() -> dict:
    checks = {"linux": platform.system() == "Linux"}
    if checks["linux"]:
        dev = Path("/dev")
        checks["nvidia_devices"] = (
            (dev / "nvidiactl").is_char_device()
            and (dev / "nvidia-uvm").is_char_device()
            and any(
                path.is_char_device()
                for path in dev.glob("nvidia[0-9]*")
                if re.fullmatch(r"nvidia[0-9]+", path.name)
            )
        )
        checks["local_docker_socket"] = Path("/var/run/docker.sock").is_socket()
        checks["container_toolkit"] = bool(_probe("nvidia-ctk", "--version"))
        drivers = set(
            _probe(
                "nvidia-smi", "--query-gpu=driver_version", "--format=csv,noheader"
            ).splitlines()
        )
        qualified = set(_probe("runsc", "nvproxy", "list-supported-drivers").split())
        checks["qualified_driver"] = (
            len(drivers) == 1
            and all(re.fullmatch(r"[0-9]+(?:\.[0-9]+){2}", d) for d in drivers)
            and drivers <= qualified
        )
        checks["docker_runsc"] = False
        if checks["local_docker_socket"]:
            runtimes = _probe(
                "docker",
                "--host",
                "unix:///var/run/docker.sock",
                "info",
                "--format",
                "{{json .Runtimes}}",
            )
            try:
                installed = json.loads(runtimes)
            except (ValueError, RecursionError):
                installed = {}
            checks["docker_runsc"] = isinstance(installed, dict) and isinstance(
                installed.get("runsc"), dict
            )
    return {
        "schema_version": "gpu-host-preflight/v1",
        "checks": checks,
        "status": "needs_operator_review" if all(checks.values()) else "blocked",
        "gpu_isolation_validated": False,
    }


def main() -> int:
    try:
        report = inspect_host()
    except OSError:
        report = {
            "schema_version": "gpu-host-preflight/v1",
            "status": "blocked",
            "checks": {"host_inspection": False},
            "gpu_isolation_validated": False,
        }
    print(json.dumps(report, sort_keys=True))
    return int(report["status"] == "blocked")


if __name__ == "__main__":
    raise SystemExit(main())
