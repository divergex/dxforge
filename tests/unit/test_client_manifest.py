from pathlib import Path

import pytest

from dxforge.client import config, manifest

SAMPLE = """\
# my own comment
schema = 1

[project]
name = "demo"

[commands.run]
argv = ["python", "main.py"]  # trailing note
kind = "service"
"""


def _project(tmp_path: Path, text: str = SAMPLE) -> Path:
    path = tmp_path / manifest.MANIFEST
    _ = path.write_text(text)
    return path


def test_edits_keep_comments_and_other_settings(tmp_path: Path) -> None:
    loaded = manifest.load(_project(tmp_path))

    manifest.update_command(loaded.document, "run", None, {"health": "http://127.0.0.1:8080/health"}, [])
    loaded.save()

    text = loaded.path.read_text()
    assert "# my own comment" in text
    assert "# trailing note" in text
    assert 'kind = "service"' in text
    assert manifest.load(loaded.path).manifest.commands["run"].health == "http://127.0.0.1:8080/health"


def test_a_rejected_edit_leaves_the_file_untouched(tmp_path: Path) -> None:
    loaded = manifest.load(_project(tmp_path))
    before = loaded.path.read_bytes()

    manifest.update_command(loaded.document, "run", None, {"health": "http://example.com/health"}, [])
    with pytest.raises(manifest.ManifestError, match="commands.run.health"):
        loaded.save()

    assert loaded.path.read_bytes() == before


@pytest.mark.parametrize(
    "text, message",
    [
        (SAMPLE + 'colour = "red"\n', "colour"),
        (SAMPLE.replace("schema = 1", "schema = 2"), "unsupported schema"),
        (SAMPLE.replace("[commands.run]", "[commands.'-bad name']"), "invalid command name"),
        (SAMPLE.replace('["python", "main.py"]', "[]"), "commands.run.argv"),
        (SAMPLE.replace('kind = "service"', 'kind = "daemon"'), "commands.run.kind"),
    ],
)
def test_invalid_manifests_are_reported_with_the_key(tmp_path: Path, text: str, message: str) -> None:
    with pytest.raises(manifest.ManifestError, match=message):
        _ = manifest.load(_project(tmp_path, text))


def test_unset_removes_only_known_settings(tmp_path: Path) -> None:
    loaded = manifest.load(_project(tmp_path))

    manifest.update_command(loaded.document, "run", None, {}, ["kind"])
    loaded.save()
    assert manifest.load(loaded.path).manifest.commands["run"].kind == "job"

    with pytest.raises(manifest.ManifestError, match="cannot unset"):
        manifest.update_command(loaded.document, "run", None, {}, ["argv"])


def test_find_walks_up_like_git(tmp_path: Path) -> None:
    path = _project(tmp_path)
    nested = tmp_path / "a" / "b"
    nested.mkdir(parents=True)

    assert manifest.find(nested) == path.resolve()
    with pytest.raises(manifest.ManifestError, match="forge init"):
        _ = manifest.find(tmp_path.parent / "nowhere-near")


def test_credentials_are_private_and_the_environment_wins(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv(config.CONFIG_DIR_ENV, str(tmp_path / "cfg"))
    monkeypatch.delenv(config.KEY_ENV, raising=False)

    path = config.set_key("http://host:8000/", "secret")

    assert path.stat().st_mode & 0o777 == 0o600
    assert config.get_key("http://host:8000") == "secret"
    assert config.get_key("http://other:8000") is None
    monkeypatch.setenv(config.KEY_ENV, "from-env")
    assert config.get_key("http://host:8000") == "from-env"
    with pytest.raises(config.ConfigError):
        _ = config.normalize_url("host:8000")
