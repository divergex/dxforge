from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from typer.testing import CliRunner

from dxforge.api.main import create_app
from dxforge.cli import main as cli_main
from dxforge.cli import repo
from dxforge.client.api import Client

server = TestClient(create_app(version="test"))
runner = CliRunner()


def _run(*args: str) -> str:
    result = runner.invoke(cli_main.app, list(args))
    assert result.exit_code == 0, result.output
    return result.output


@pytest.fixture
def project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, Client]:
    tenant = server.post("/api/v1/tenants", json={"name": "cli"}).json()
    api = TestClient(create_app(version="test"), base_url="http://testserver/api/v1")
    monkeypatch.setattr(repo, "client_for", lambda _url, key: Client(api, key))
    monkeypatch.setenv("FORGE_CONFIG_DIR", str(tmp_path / "config"))
    monkeypatch.setenv("FORGE_REMOTE_KEY", tenant["api_key"])
    work = tmp_path / "work"
    work.mkdir()
    monkeypatch.chdir(work)
    _ = (work / "main.py").write_text("print('hi')\n")
    return work, Client(api, tenant["api_key"])


def test_push_and_deploy_create_then_update_the_functions(project: tuple[Path, Client]) -> None:
    _, client = project
    _ = _run("init", "--name", "demo", "--command", "python main.py", "--kind", "service")
    _ = _run("command", "set", "run", "--health", "http://127.0.0.1:9000/health", "--alive-timeout", "15")
    _ = _run("remote", "add", "origin", "http://testserver")

    assert "built version 1 of demo" in _run("push")
    assert "created demo/run (version 1)" in _run("deploy")

    function = next(f for f in client.functions() if f["name"] == "demo/run")
    assert function["command"] == ["python", "main.py"]
    assert function["health_url"] == "http://127.0.0.1:9000/health"
    assert function["alive_timeout_seconds"] == 15
    assert function["hard_timeout_seconds"] is None  # a service is not killed on elapsed time

    _ = _run("command", "set", "run", "--hard-timeout", "600", "--unset", "health")
    assert "built version 2" in _run("push", "--deploy")
    assert "updated demo/run (version 2)" in _run("deploy")

    functions = [f for f in client.functions() if f["name"] == "demo/run"]
    assert len(functions) == 1
    assert functions[0]["health_url"] is None
    assert functions[0]["hard_timeout_seconds"] == 600
    assert "v2" in _run("log")


def test_errors_are_reported_without_a_traceback(project: tuple[Path, Client]) -> None:
    _ = _run("init", "--name", "demo")
    result = runner.invoke(cli_main.app, ["push"])
    assert result.exit_code == 1
    assert "no remote 'origin'" in result.output

    _ = _run("remote", "add", "origin", "http://testserver")
    result = runner.invoke(cli_main.app, ["deploy"])
    assert result.exit_code == 1
    assert "no commands to deploy" in result.output
