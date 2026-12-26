import json
import subprocess
from pathlib import Path

import pytest

from scripts import check_gpu_host as gpu


def test_non_linux_does_not_contact_runtime(monkeypatch, capsys):
    monkeypatch.setattr(gpu.platform, "system", lambda: "Windows")
    monkeypatch.setattr(gpu, "_probe", lambda *args: pytest.fail("unexpected probe"))
    assert gpu.main() == 1
    report = json.loads(capsys.readouterr().out)
    assert report["checks"] == {"linux": False}
    assert report["gpu_isolation_validated"] is False


@pytest.mark.parametrize(
    "driver, qualified, runtimes, expected",
    [
        ("570.12.01\n570.12.01", "570.12.01", '{"runsc":{}}', 0),
        ("570.12.01", "570.12.010", '{"runsc":{}}', 1),
        ("570.12.01\n570.12.02", "570.12.01 570.12.02", '{"runsc":{}}', 1),
        ("", "", '{"runsc":{}}', 1),
        ("570.12.01", "570.12.01", "private error", 1),
        ("570.12.01", "570.12.01", '{"runsc":null}', 1),
    ],
)
def test_preflight_never_certifies_gpu(
    monkeypatch, capsys, driver, qualified, runtimes, expected
):
    monkeypatch.setattr(gpu.platform, "system", lambda: "Linux")
    monkeypatch.setattr(Path, "is_char_device", lambda path: True)
    monkeypatch.setattr(Path, "glob", lambda path, pattern: [path / "nvidia2"])
    monkeypatch.setattr(Path, "is_socket", lambda path: True)

    def probe(tool, *args):
        if tool == "docker":
            assert args[:3] == ("--host", "unix:///var/run/docker.sock", "info")
        return {
            "nvidia-ctk": "toolkit",
            "nvidia-smi": driver,
            "runsc": qualified,
            "docker": runtimes,
        }[tool]

    monkeypatch.setattr(gpu, "_probe", probe)
    assert gpu.main() == expected
    text = capsys.readouterr().out
    assert "private error" not in text and "570." not in text
    assert json.loads(text)["gpu_isolation_validated"] is False


def test_probe_timeout_fails_closed(monkeypatch):
    def timeout(*args, **kwargs):
        raise subprocess.TimeoutExpired(args, kwargs["timeout"])

    monkeypatch.setattr(subprocess, "run", timeout)
    assert gpu._probe("runsc", "--version") == ""
