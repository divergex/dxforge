import json
import sys
from pathlib import Path

import pytest

from dxforge.config import settings
from dxforge.executor import host_process
from dxforge.executor.environment import child_environment, to_env


@pytest.mark.parametrize(
    ("value", "text"),
    [(True, "true"), (False, "false"), (365, "365"), (0.0005, "0.0005"), ("x", "x"), (["a", "b"], "a,b"), ([], "")],
)
def test_values_become_what_a_settings_file_reads(value: object, text: str) -> None:
    assert to_env(value) == text


def test_the_platforms_own_configuration_is_not_passed_to_a_run(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("FORGE_BAO_EXEC_TOKEN", "root-secret")
    monkeypatch.setenv("KEEP_ME", "1")

    env = child_environment({"RECORDS_KEY": "k"})

    assert "FORGE_BAO_EXEC_TOKEN" not in env
    assert env["KEEP_ME"] == "1" and env["RECORDS_KEY"] == "k"


def test_a_spawned_process_sees_the_injected_variables_and_not_the_platforms(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("FORGE_BAO_EXEC_TOKEN", "root-secret")
    out = tmp_path / "out"
    with out.open("wb") as stdout, (tmp_path / "err").open("wb") as stderr:
        process = host_process.spawn(
            [sys.executable, "-c", "import os;print(os.environ.get('DAYS'), os.environ.get('FORGE_BAO_EXEC_TOKEN'))"],
            tmp_path,
            stdout,
            stderr,
            {"DAYS": "30"},
        )
        _ = process.wait(timeout=20)

    assert out.read_text().strip() == "30 None"


def _spawned_environment(tmp_path: Path, extra: dict[str, str]) -> dict[str, str]:
    out = tmp_path / "out"
    with out.open("wb") as stdout, (tmp_path / "err").open("wb") as stderr:
        process = host_process.spawn(
            [sys.executable, "-c", "import json, os; print(json.dumps(dict(os.environ)))"],
            tmp_path,
            stdout,
            stderr,
            extra,
        )
        _ = process.wait(timeout=20)
    return json.loads(out.read_text())


def test_a_spawned_process_inherits_the_workers_environment_by_default(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("KEEP_ME", "1")

    assert _spawned_environment(tmp_path, {})["KEEP_ME"] == "1"


def test_a_clean_environment_holds_the_fixed_names_and_the_functions_own(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "host_inherit_environment", False)
    monkeypatch.setenv("FORGE_BAO_EXEC_TOKEN", "root-secret")
    monkeypatch.setenv("WORKER_ONLY", "1")

    env = _spawned_environment(tmp_path, {"DAYS": "30"})

    fixed = host_process.sandbox_environment(tmp_path)
    assert {name: env[name] for name in fixed} == fixed
    assert env["HOME"] == str(tmp_path.absolute())
    assert env["DAYS"] == "30"
    assert "WORKER_ONLY" not in env and "FORGE_BAO_EXEC_TOKEN" not in env
