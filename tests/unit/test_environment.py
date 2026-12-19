import sys
from pathlib import Path

import pytest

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
