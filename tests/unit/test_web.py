from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from dxforge.api import main
from dxforge.api.main import create_app
from dxforge.config import settings


@pytest.fixture
def root(tmp_path: Path) -> Path:
    (tmp_path / "assets").mkdir()
    _ = (tmp_path / "index.html").write_text("<html>console</html>")
    _ = (tmp_path / "assets" / "app.js").write_text("console.log(1)")
    return tmp_path


def _client(monkeypatch: pytest.MonkeyPatch, root: Path | None) -> TestClient:
    monkeypatch.setattr(main, "web_root", lambda: root)
    return TestClient(create_app(version="test"))


def test_the_console_is_served_with_its_assets(monkeypatch: pytest.MonkeyPatch, root: Path) -> None:
    client = _client(monkeypatch, root)

    assert client.get("/").text == "<html>console</html>"
    assert client.get("/assets/app.js").text == "console.log(1)"


def test_a_page_of_the_single_page_app_gets_the_index(monkeypatch: pytest.MonkeyPatch, root: Path) -> None:
    client = _client(monkeypatch, root)

    for path in ("/functions", "/executions/3f2c", "/settings"):
        response = client.get(path)
        assert response.status_code == 200 and response.text == "<html>console</html>"


def test_a_missing_file_or_api_route_is_not_answered_with_the_index(monkeypatch: pytest.MonkeyPatch, root: Path) -> None:
    client = _client(monkeypatch, root)

    assert client.get("/assets/missing.js").status_code == 404
    assert client.get("/api/v1/nope").status_code == 404
    assert "console" not in client.get("/api/v1/nope").text
    assert client.get("/openapi.json").json()["info"]["title"] == "dxforge"


def test_nothing_is_mounted_without_the_package_or_when_switched_off(
    monkeypatch: pytest.MonkeyPatch, root: Path
) -> None:
    assert _client(monkeypatch, None).get("/").status_code == 404

    monkeypatch.setattr(settings, "serve_web", False)
    assert _client(monkeypatch, root).get("/").status_code == 404
